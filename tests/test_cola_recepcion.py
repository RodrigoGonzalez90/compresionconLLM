"""Cola de recepción: el receptor acepta enseguida, descomprime en segundo plano y el emisor verifica después.

Sin modelo real: el decodificador y el codificador son de mentira (con una demora configurable) y el envío completo
se prueba entre dos servidores FastAPI reales (uvicorn) en el mismo proceso.
"""
import asyncio
import socket
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

import api.routes.mensajes as mensajes
import api.store as store_mod
from api.cola_recepcion import ColaLlena, ColaRecepcion, Entrada
from api.models import Mensaje
from api.peers import H_INSTANCIA
from api.store import MensajeStore


# ── piezas de mentira ─────────────────────────────────────────────────────────

class DecoderFalso:
    """Devuelve un texto a partir de los bytes. Datos que empiezan con 0x80: simula 'no tengo esa memoria'."""

    def __init__(self, demora=0.0):
        self.demora, self.llamadas, self.fallar_con = demora, [], None

    def decodificar(self, datos, memoria=None):
        self.llamadas.append(datos)
        time.sleep(self.demora)                      # se ejecuta en un hilo: no debe frenar al servidor
        if self.fallar_con is not None and datos == self.fallar_con:
            raise RuntimeError("fallo simulado")
        memoria_perdida = datos[:1] == b"\x80"
        texto = "" if memoria_perdida else datos[1:].decode("utf-8")
        return SimpleNamespace(
            texto_reconstruido=texto, esqueleto="[falso]", ids_tokens=[1] * len(texto.split()),
            confianza_modelo=1.0, modo="lossless", crc_ok=not memoria_perdida, decode_ms=1.0, tok_ids=[1, 2, 3])


class EncoderFalso:
    def __init__(self):
        self.llamadas = []

    def comprimir(self, texto, gap_min=None, force_raw=False, arit=None, memoria=None):
        self.llamadas.append({"arit": arit, "memoria": memoria is not None})
        marca = b"\x80" if memoria is not None else b"A"
        datos = marca + texto.encode("utf-8")
        return SimpleNamespace(
            datos=datos, esqueleto="[falso]", bytes_originales=len(texto.encode("utf-8")),
            bytes_transmitidos=len(datos), tokens_count=len(texto.split()), porcentaje_ahorro=10.0,
            modo="lossless", codec="arit", tok_ids=[1, 2, 3], rank_distribution={}, rangos=[], encode_ms=1.0)


class MemoriaFalsa:
    def __init__(self, activo=False):
        self.activo, self.registrados, self.confirmados, self.descartes = activo, [], [], 0

    def memoria_para(self, par, marcador):
        return None

    def registrar(self, par, seq, ids):
        self.registrados.append((par, seq))

    def punto_para_enviar(self, par):
        return object()

    def nuevo_seq(self, par):
        return 7

    def descartar_tx(self, par):
        self.descartes += 1

    def confirmar(self, par, seq, ids):
        self.confirmados.append((par, seq))


@pytest.fixture(autouse=True)
def sin_disco(monkeypatch):
    monkeypatch.setattr(MensajeStore, "_load", lambda self: None)
    monkeypatch.setattr(MensajeStore, "_save", lambda self: None)
    monkeypatch.setattr(store_mod, "DATA_DIR", store_mod.DATA_DIR)   # (no se escribe nada)

    async def sin_aprender(*a, **k):
        return SimpleNamespace(id="CANAL-RX")      # el canal de vuelta hacia el emisor
    monkeypatch.setattr(mensajes, "aprender_par", sin_aprender)
    monkeypatch.setattr(mensajes, "VERIF_BASE_S", 20.0)


def nuevo_estado(decoder=None, memoria=None):
    eventos = []

    async def difundir(evento, data):
        eventos.append((evento, data))

    st = SimpleNamespace(store=MensajeStore(), memoria=memoria or MemoriaFalsa(), lm_decoder=decoder or DecoderFalso(),
                         node_id="receptor")
    st.cola_rx = ColaRecepcion(st, difundir=difundir)
    return st, eventos


async def esperar(cond, tiempo=10.0):
    t0 = time.monotonic()
    while not cond():
        if time.monotonic() - t0 > tiempo:
            raise AssertionError("la condición no se cumplió a tiempo")
        await asyncio.sleep(0.02)


def entrada(id, texto="hola mundo", par="P", con_memoria=False, seq=None):
    return Entrada(id, b"A" + texto.encode(), par, con_memoria, seq)


async def guardar_en_cola(st, e):
    await st.store.guardar(Mensaje(id=e.id, texto_original="", estado="en_cola", direccion="entrante"))
    return st.cola_rx.encolar(e)


# ── la cola sola ──────────────────────────────────────────────────────────────

def test_descomprime_en_orden_y_actualiza_el_mensaje():
    async def prueba():
        st, eventos = nuevo_estado()
        st.cola_rx.arrancar()
        assert await guardar_en_cola(st, entrada("M1", "uno dos", seq=1)) == 0
        assert await guardar_en_cola(st, entrada("M2", "tres cuatro", seq=2)) == 1
        await esperar(lambda: (st.cola_rx.estado("M2") or {}).get("estado") == "verificado")
        assert [d[1:].decode() for d in st.lm_decoder.llamadas] == ["uno dos", "tres cuatro"]    # orden de llegada
        m = st.store.obtener("M1")
        assert (m.estado, m.texto_reconstruido, m.texto_original) == ("recibido", "uno dos", "uno dos")
        assert m.bytes_original == 7 and m.ratio_pct != 0 and m.detalle == ""
        assert st.cola_rx.estado("M1")["texto_reconstruido"] == "uno dos"
        assert st.memoria.registrados == [("P", 1), ("P", 2)]
        assert any(ev == "estado_actualizado" for ev, _ in eventos)
        await st.cola_rx.detener()
    asyncio.run(prueba())


def test_el_servidor_sigue_respondiendo_mientras_descomprime():
    async def prueba():
        st, _ = nuevo_estado(DecoderFalso(demora=0.5))
        st.cola_rx.arrancar()
        await guardar_en_cola(st, entrada("M1"))
        latidos = 0
        t0 = time.monotonic()
        while (st.cola_rx.estado("M1") or {}).get("estado") != "verificado":
            await asyncio.sleep(0.02)
            latidos += 1
        assert time.monotonic() - t0 >= 0.45 and latidos >= 10      # el bucle de eventos no quedó bloqueado
        await st.cola_rx.detener()
    asyncio.run(prueba())


def test_posicion_en_la_cola_y_cola_llena():
    async def prueba():
        st, _ = nuevo_estado(DecoderFalso(demora=0.3))
        st.cola_rx._max = 2
        st.cola_rx.arrancar()
        await guardar_en_cola(st, entrada("M1"))
        await guardar_en_cola(st, entrada("M2"))
        assert not st.cola_rx.hay_lugar()
        with pytest.raises(ColaLlena):
            st.cola_rx.encolar(entrada("M3"))
        assert st.cola_rx.estado("M2")["posicion"] == 1
        assert st.cola_rx.estado("DESCONOCIDO") is None
        await esperar(lambda: st.cola_rx.hay_lugar())
        await st.cola_rx.detener()
    asyncio.run(prueba())


def test_sin_memoria_el_mensaje_se_borra_y_se_avisa():
    async def prueba():
        st, eventos = nuevo_estado()
        st.cola_rx.arrancar()
        await st.store.guardar(Mensaje(id="M1", texto_original="", estado="en_cola", direccion="entrante"))
        st.cola_rx.encolar(Entrada("M1", b"\x80hola", "P", True, 3))
        await esperar(lambda: (st.cola_rx.estado("M1") or {}).get("estado") == "memoria_error")
        assert st.store.obtener("M1") is None
        assert ("mensaje_eliminado", {"id": "M1"}) in eventos
        assert st.memoria.registrados == []             # no se aprendió nada
        await st.cola_rx.detener()
    asyncio.run(prueba())


def test_un_mensaje_defectuoso_no_para_la_cola():
    async def prueba():
        dec = DecoderFalso()
        dec.fallar_con = b"Amalo"
        st, _ = nuevo_estado(dec)
        st.cola_rx.arrancar()
        await guardar_en_cola(st, entrada("M1", "malo"))
        await guardar_en_cola(st, entrada("M2", "bueno"))
        await esperar(lambda: (st.cola_rx.estado("M2") or {}).get("estado") == "verificado")
        assert st.cola_rx.estado("M1")["estado"] == "error"
        assert st.store.obtener("M1").estado == "error_rx" and "fallo simulado" in st.store.obtener("M1").detalle
        assert st.store.obtener("M2").estado == "recibido"
        await st.cola_rx.detener()
    asyncio.run(prueba())


# ── envío completo entre dos servidores ───────────────────────────────────────

def puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def app_receptor(st):
    @asynccontextmanager
    async def vida(app):
        if getattr(st, "cola_rx", None) is not None:
            st.cola_rx.arrancar()
        yield
        if getattr(st, "cola_rx", None) is not None:
            await st.cola_rx.detener()

    app = FastAPI(lifespan=vida)
    app.include_router(mensajes.router)
    app.state = st
    return app


def estado_emisor(peer_url, encoder, memoria=None):
    gestor = SimpleNamespace(peer_url_de=lambda canal: peer_url, obtener=lambda canal: None)
    st = SimpleNamespace(
        store=MensajeStore(), node_id="emisor", own_url="http://emisor", gestor_canales=gestor, sync=None,
        memoria=memoria or MemoriaFalsa(), lm_encoder=encoder)
    app = FastAPI()
    app.include_router(mensajes.router)
    app.state = st
    return app, st


@asynccontextmanager
async def servidor(app):
    puerto = puerto_libre()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="error"))
    tarea = asyncio.create_task(srv.serve())
    while not srv.started:
        await asyncio.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{puerto}"
    finally:
        srv.should_exit = True
        await tarea


@pytest.fixture
def cabeceras(monkeypatch):
    monkeypatch.setattr(mensajes, "cabeceras_propias", lambda st: {H_INSTANCIA: "EMISOR"})


def test_envio_completo_acepta_enseguida_y_confirma_despues(cabeceras):
    async def prueba():
        rx, _ = nuevo_estado(DecoderFalso(demora=1.0))
        async with servidor(app_receptor(rx)) as url:
            app_tx, tx = estado_emisor(url, EncoderFalso())
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_tx), base_url="http://tx") as c:
                t0 = time.monotonic()
                r = await c.post("/api/enviar", json={"texto": "mensaje bastante largo"})
                assert r.status_code == 200
                assert time.monotonic() - t0 < 0.8                       # no esperó los ~1,0 s de la descompresión
                msg = r.json()
                assert msg["estado"] == "verificando" and "recibió" in msg["detalle"]
                # el receptor ya lo tiene "en cola" o descomprimiéndose, y después recibido
                await esperar(lambda: tx.store.obtener(msg["id"]).estado == "confirmado", tiempo=15)
                m = tx.store.obtener(msg["id"])
                assert m.texto_reconstruido == "mensaje bastante largo" and m.detalle == ""
                assert m.timestamp_confirmacion is not None
                rm = rx.store.obtener(msg["id"])
                assert rm.estado == "recibido" and rm.texto_reconstruido == "mensaje bastante largo"
                # el mensaje entrante queda en la conversación del canal de su emisor
                assert rm.canal_id == "CANAL-RX" and rm.par_instancia == "EMISOR"
    asyncio.run(prueba())


def test_receptor_anterior_sin_cola_sigue_funcionando(cabeceras):
    async def prueba():
        rx, _ = nuevo_estado()
        rx.cola_rx = None                                  # nodo anterior: descomprime en la misma petición
        async with servidor(app_receptor(rx)) as url:
            app_tx, tx = estado_emisor(url, EncoderFalso())
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_tx), base_url="http://tx") as c:
                r = await c.post("/api/enviar", json={"texto": "hola nodo viejo"})
                assert r.status_code == 200 and r.json()["estado"] == "confirmado"
                assert r.json()["texto_reconstruido"] == "hola nodo viejo"
    asyncio.run(prueba())


def test_memoria_perdida_el_emisor_reenvia_sin_memoria(cabeceras, monkeypatch):
    async def sync_falso(st, peer_url):
        return {"modo": "rapido", "arit": True, "memoria": True, "remoto": {"instancia": "RX"}}
    monkeypatch.setattr(mensajes, "asegurar_sync", sync_falso)
    monkeypatch.setattr(mensajes, "proponer_en_segundo_plano", lambda *a: None)

    async def prueba():
        rx, eventos = nuevo_estado()
        async with servidor(app_receptor(rx)) as url:
            mem = MemoriaFalsa(activo=True)
            enc = EncoderFalso()
            app_tx, tx = estado_emisor(url, enc, memoria=mem)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_tx), base_url="http://tx") as c:
                r = await c.post("/api/enviar", json={"texto": "texto con memoria perdida"})
                msg = r.json()
                await esperar(lambda: tx.store.obtener(msg["id"]).estado == "confirmado", tiempo=15)
                assert [x["memoria"] for x in enc.llamadas] == [True, False]     # reenvió sin memoria
                assert mem.descartes == 1 and mem.confirmados == [("RX", 7)]
                assert rx.store.obtener(msg["id"]).estado == "recibido"
                assert len([m for m in rx.store.listar()]) == 1                  # el intento fallido no dejó rastro
                assert ("mensaje_eliminado", {"id": msg["id"]}) in eventos
    asyncio.run(prueba())


def test_cola_llena_el_emisor_marca_error(cabeceras):
    async def prueba():
        rx, _ = nuevo_estado()
        rx.cola_rx._max = 0
        async with servidor(app_receptor(rx)) as url:
            app_tx, tx = estado_emisor(url, EncoderFalso())
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_tx), base_url="http://tx") as c:
                r = await c.post("/api/enviar", json={"texto": "no entra"})
                assert r.status_code == 502
                assert tx.store.listar()[0].estado == "error_tx"
    asyncio.run(prueba())


def test_el_receptor_no_conoce_el_mensaje_el_emisor_lo_marca_error(cabeceras):
    async def prueba():
        rx, _ = nuevo_estado(DecoderFalso(demora=0.3))
        async with servidor(app_receptor(rx)) as url:
            app_tx, tx = estado_emisor(url, EncoderFalso())
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_tx), base_url="http://tx") as c:
                r = await c.post("/api/enviar", json={"texto": "se pierde"})
                msg = r.json()
                await rx.cola_rx.detener()                     # como si el receptor se hubiera reiniciado:
                rx.cola_rx._res.clear()                        # pierde la cola y sus resultados
                await esperar(lambda: tx.store.obtener(msg["id"]).estado == "error_tx", tiempo=15)
                assert "no conoce" in tx.store.obtener(msg["id"]).detalle
    asyncio.run(prueba())


def test_el_limite_de_texto_es_el_de_la_web():
    from api.models import EnviarRequest, MAX_CHARS_MENSAJE
    assert MAX_CHARS_MENSAJE == 50_000
    EnviarRequest(texto="a" * 50_000)
    with pytest.raises(Exception):
        EnviarRequest(texto="a" * 50_001)
