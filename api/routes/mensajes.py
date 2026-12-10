from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import List

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from api.cola_recepcion import ColaLlena, Entrada
from api.models import EnviarRequest, EstadoNodo, Mensaje, RecibirRequest, RecibirResponse
from api.routes.ws import manager as ws_manager
from api.peers import H_INSTANCIA, aprender_par, cabeceras_propias
from api.routes.memoria import proponer_en_segundo_plano
from api.routes.sync import asegurar_sync
from src.memoria import es_marcador_mem

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)

# Verificación del envío: tras entregar el paquete, el emisor consulta al par si ya lo descomprimió.
VERIF_BASE_S = 600.0        # espera mínima total, aunque el mensaje sea corto (cola larga, nodo lento)
VERIF_POR_TOKEN_S = 0.2     # más espera por cada token del mensaje (el receptor descomprime unos 15 a 30 ms por token)
VERIF_FALLOS_SEGUIDOS = 20  # consultas seguidas sin respuesta antes de rendirse
_tareas: set = set()


def _st(request: Request):
    return request.app.state


def _lanzar(coro) -> None:
    """Corre una tarea en segundo plano y la mantiene referenciada hasta que termina."""
    t = asyncio.create_task(coro)
    _tareas.add(t)
    t.add_done_callback(_tareas.discard)


async def _enviar_http(st, peer_url: str, paquete, msg, body, seq) -> dict:
    """Entrega el paquete al par por HTTP.

    Un par con cola de recepción contesta enseguida {"aceptado": true, ...}; el resultado se consulta después
    (ver `_verificar`). Un par anterior descomprime en esta misma petición y contesta con el resultado final.
    """
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{peer_url}/api/recibir",
            headers=cabeceras_propias(st),
            json={
                "bytes_hex":       paquete.datos.hex(),
                "id_mensaje":      msg.id,
                "nodo_origen":     st.node_id,
                "nodo_origen_url": st.own_url,
                "contexto":        body.contexto,
                "timestamp_envio": msg.timestamp.isoformat(),
                "seq":             seq,
                "async_ok":        True,
            },
        )
        resp.raise_for_status()
        return resp.json()


def _texto_cola(posicion: int) -> str:
    if posicion <= 0:
        return "El nodo destino lo recibió y lo está por descomprimir"
    return f"El nodo destino lo recibió; hay {posicion} mensaje(s) antes en su cola"


async def _difundir_estado(st, msg_id: str) -> None:
    m = st.store.obtener(msg_id)
    if m is not None:
        await ws_manager.broadcast("estado_actualizado", m.dict_ui())


async def _confirmar_envio(st, peer_url: str, msg_id: str, paquete, seq, par_mem, res: dict) -> None:
    """El par descomprimió el paquete: cierra el envío (y, si corresponde, aprenden el mensaje con la memoria)."""
    ok = res.get("crc_ok", True)
    # El par decodificó bien un paquete aritmético: los dos aprenden este mensaje
    if (par_mem and ok and paquete.codec == "arit"
            and paquete.modo == "lossless" and paquete.tok_ids):
        st.memoria.confirmar(par_mem, seq, paquete.tok_ids)
        proponer_en_segundo_plano(st, peer_url, par_mem)
    await st.store.actualizar(
        msg_id,
        estado="confirmado" if ok else "error_rx",
        texto_reconstruido=res.get("texto_reconstruido"),
        confianza_ml=res.get("confianza_ml", 1.0),
        timestamp_confirmacion=datetime.now(timezone.utc),
        decode_ms=res.get("decode_ms", 0.0),
        detalle="" if ok else "El par no pudo verificar el texto (CRC)",
    )
    await _difundir_estado(st, msg_id)


async def _reenviar_sin_memoria(st, peer_url: str, msg_id: str, body, par_mem, seq):
    """El par no tiene la memoria que usé: vuelvo a "sin memoria" y reenvío el mismo mensaje."""
    st.memoria.descartar_tx(par_mem)
    paquete = await asyncio.to_thread(st.lm_encoder.comprimir, body.texto, arit=True)
    await st.store.actualizar(
        msg_id, esqueleto=paquete.esqueleto, bytes_hex=paquete.datos.hex(),
        bytes_tx=paquete.bytes_transmitidos, ratio_pct=paquete.porcentaje_ahorro,
        encode_ms=paquete.encode_ms)
    msg = st.store.obtener(msg_id)
    ack = await _enviar_http(st, peer_url, paquete, msg, body, seq)
    return paquete, ack


async def _fallar_envio(st, msg_id: str, detalle: str) -> None:
    await st.store.actualizar(msg_id, estado="error_tx", detalle=detalle)
    await _difundir_estado(st, msg_id)


async def _verificar(st, peer_url: str, msg_id: str, body, paquete, seq, par_mem, id_rx: str) -> None:
    """Consulta al par hasta saber si descomprimió el mensaje, y cierra el envío. Nunca lanza."""
    try:
        limite = VERIF_BASE_S + VERIF_POR_TOKEN_S * max(paquete.tokens_count, 1)
        t0 = time.monotonic()
        intervalo, fallos, reenviado, ultima_pos = 0.4, 0, False, None
        async with httpx.AsyncClient(timeout=30.0, headers=cabeceras_propias(st)) as client:
            while True:
                if time.monotonic() - t0 > limite:
                    await _fallar_envio(st, msg_id, "El nodo destino no confirmó a tiempo")
                    return
                await asyncio.sleep(intervalo)
                intervalo = min(intervalo * 1.5, 2.5)
                try:
                    r = await client.get(f"{peer_url}/api/recepcion/{id_rx}")
                except httpx.RequestError as exc:
                    fallos += 1
                    if fallos >= VERIF_FALLOS_SEGUIDOS:
                        await _fallar_envio(st, msg_id, f"Se perdió el contacto con el nodo destino: {exc}")
                        return
                    continue
                fallos = 0
                if r.status_code == 404:
                    await _fallar_envio(st, msg_id, "El nodo destino no conoce el mensaje (¿se reinició?)")
                    return
                r.raise_for_status()
                res = r.json()
                estado = res.get("estado")

                if estado in ("en_cola", "decodificando"):
                    pos = res.get("posicion", 0)
                    if pos != ultima_pos:
                        ultima_pos = pos
                        await st.store.actualizar(msg_id, detalle=_texto_cola(pos))
                        await _difundir_estado(st, msg_id)
                    continue

                if estado == "memoria_error" and par_mem and not reenviado:
                    reenviado = True
                    paquete, ack = await _reenviar_sin_memoria(st, peer_url, msg_id, body, par_mem, seq)
                    if ack.get("aceptado"):
                        id_rx = ack.get("id_mensaje") or id_rx
                        t0, intervalo = time.monotonic(), 0.4
                        continue
                    await _confirmar_envio(st, peer_url, msg_id, paquete, seq, par_mem, ack)   # par anterior
                    return

                if estado in ("verificado", "error_crc"):
                    await _confirmar_envio(st, peer_url, msg_id, paquete, seq, par_mem, res)
                    return

                await _fallar_envio(st, msg_id, f"El nodo destino no pudo descomprimirlo ({estado})")
                return
    except Exception as exc:
        log.exception("Verificación del envío %s", msg_id)
        await _fallar_envio(st, msg_id, f"Error al verificar el envío: {exc}")


@router.post("/enviar", response_model=dict)
async def enviar(body: EnviarRequest, request: Request):
    st = _st(request)

    peer_url  = st.gestor_canales.peer_url_de(body.canal_id or None)
    destino   = peer_url or "—"
    canal_obj = st.gestor_canales.obtener(body.canal_id) if body.canal_id else None
    usar_radio = canal_obj is not None and canal_obj.tipo != "http"

    # Handshake con el par (solo la primera vez por sesión; el resultado se guarda)
    sync_rec = None
    if peer_url and not usar_radio:
        sync_rec = await asegurar_sync(st, peer_url)
    modo_sync = sync_rec["modo"] if sync_rec else None

    # Memoria adaptativa: solo con un par verificado que también la soporta (ver api/memoria_pares.py).
    par_mem = None
    memoria = None
    if modo_sync == "rapido" and sync_rec.get("memoria") and st.memoria.activo:
        par_mem = (sync_rec.get("remoto") or {}).get("instancia")
        if par_mem:
            memoria = st.memoria.punto_para_enviar(par_mem)

    # La compresión corre en un hilo para no frenar al servidor (la web y los demás pares siguen respondiendo)
    paquete  = await asyncio.to_thread(
        st.lm_encoder.comprimir,
        body.texto,
        gap_min=sync_rec.get("gap_min") if modo_sync == "compensado" else None,
        force_raw=modo_sync == "incompatible",
        # Aritmético solo con pares verificados (mismas tablas de frecuencias); sin handshake
        # (radio) decide LM_ARIT.
        arit=bool(sync_rec.get("arit")) if modo_sync == "rapido" else None,
        memoria=memoria,
    )
    seq = st.memoria.nuevo_seq(par_mem) if par_mem else None

    msg = Mensaje(
        texto_original=body.texto,
        esqueleto=paquete.esqueleto,
        bytes_hex=paquete.datos.hex(),
        estado="enviando",
        bytes_original=paquete.bytes_originales,
        bytes_tx=paquete.bytes_transmitidos,
        n_tokens=paquete.tokens_count,
        ratio_pct=paquete.porcentaje_ahorro,
        nodo_origen=st.node_id,
        nodo_destino=destino,
        canal_id=body.canal_id,
        encoding=f"lossless/{paquete.modo}",
        direccion="saliente",
        rank_dist=paquete.rank_distribution if paquete.modo == "lossless" else None,
        rangos_seq=paquete.rangos if paquete.modo == "lossless" else [],
        encode_ms=paquete.encode_ms,
    )
    await st.store.guardar(msg)
    await ws_manager.broadcast("nuevo_mensaje", msg.dict_ui())

    if usar_radio:
        # ── Envío por un medio de radio/serie (LoRa, RF, Bluetooth, ...) ─────
        medio = st.medios.obtener(canal_obj.medio_id or "lora")
        if medio is None:
            await st.store.actualizar(msg.id, estado="error_tx")
            raise HTTPException(status_code=503, detail=f"Medio '{canal_obj.medio_id}' no existe")
        try:
            dest = int(canal_obj.peer_url)
        except (ValueError, AttributeError):
            dest = 0
        try:
            lora_msg_id = await medio.transporte.send(paquete.datos, dest_address=dest)
            medio.transporte.register_pending(lora_msg_id, msg.id)
            await st.store.actualizar(msg.id, estado="transmitido")
        except Exception as exc:
            await st.store.actualizar(msg.id, estado="error_tx")
            raise HTTPException(status_code=503, detail=f"{medio.nombre} TX error: {exc}")
        await ws_manager.broadcast("estado_actualizado", st.store.obtener(msg.id).dict_ui())

    elif peer_url:
        # ── Envío por HTTP ────────────────────────────────────────────────────
        try:
            ack = await _enviar_http(st, peer_url, paquete, msg, body, seq)
            if ack.get("aceptado"):
                # El par lo recibió y lo descomprime en segundo plano: queda "verificando" hasta que confirme
                await st.store.actualizar(msg.id, estado="verificando", detalle=_texto_cola(ack.get("posicion", 0)))
                _lanzar(_verificar(st, peer_url, msg.id, body, paquete, seq, par_mem, ack.get("id_mensaje") or msg.id))
            else:
                # Par anterior: descomprimió en la misma petición y esta es la respuesta final
                if ack.get("memoria_error") and par_mem:
                    paquete, ack = await _reenviar_sin_memoria(st, peer_url, msg.id, body, par_mem, seq)
                await _confirmar_envio(st, peer_url, msg.id, paquete, seq, par_mem, ack)

        except httpx.RequestError as exc:
            await st.store.actualizar(msg.id, estado="error_tx")
            raise HTTPException(status_code=503, detail=f"No se pudo contactar al par: {exc}")

        except httpx.HTTPStatusError as exc:
            await st.store.actualizar(msg.id, estado="error_tx")
            raise HTTPException(status_code=502, detail=f"El par respondió {exc.response.status_code}")

        await ws_manager.broadcast("estado_actualizado", st.store.obtener(msg.id).dict_ui())

    else:
        await st.store.actualizar(msg.id, estado="transmitido")
        await ws_manager.broadcast("estado_actualizado", st.store.obtener(msg.id).dict_ui())

    return st.store.obtener(msg.id).dict_ui()


async def _recibir_en_cola(st, request: Request, body: RecibirRequest, datos: bytes,
                           par, con_memoria: bool) -> RecibirResponse:
    """Acepta el paquete enseguida y lo deja en la cola de recepción (ver api/cola_recepcion.py)."""
    if not st.cola_rx.hay_lugar():
        raise HTTPException(status_code=503, detail="La cola de recepción de este nodo está llena; reintentá en unos minutos")

    # Aprende la dirección real del emisor (y crea/actualiza el canal de vuelta). El canal es la conversación
    # a la que pertenece el mensaje: cada canal muestra solo lo suyo.
    canal = await aprender_par(st, request, nombre=body.nodo_origen, declarada=body.nodo_origen_url)

    # Si el id ya existe aquí (el canal apunta a este mismo nodo), no pisar el saliente
    extra = {} if st.store.obtener(body.id_mensaje) else {"id": body.id_mensaje}
    msg = Mensaje(
        **extra,
        texto_original="",
        bytes_hex=body.bytes_hex,
        canal_id=canal.id if canal else "",
        par_instancia=par or "",
        estado="en_cola",
        bytes_tx=len(datos),
        nodo_origen=body.nodo_origen,
        nodo_destino=st.node_id,
        encoding="lossless",
        direccion="entrante",
        timestamp=datetime.fromisoformat(body.timestamp_envio)
        if body.timestamp_envio else datetime.now(timezone.utc),
        detalle=f"Recibido ({len(datos)} B). A la espera de descomprimirse",
    )
    await st.store.guardar(msg)
    pos = st.cola_rx.encolar(Entrada(msg.id, datos, par, con_memoria, body.seq))
    if pos:
        await st.store.actualizar(msg.id, detalle=f"Recibido ({len(datos)} B). Hay {pos} mensaje(s) antes en la cola")
    await ws_manager.broadcast("nuevo_mensaje", st.store.obtener(msg.id).dict_ui())

    return RecibirResponse(
        aceptado=True, estado="en_cola", posicion=pos,
        id_mensaje=msg.id, texto_reconstruido="", esqueleto="", confianza_ml=0.0,
        bytes_tx=len(datos),
    )


@router.post("/recibir", response_model=RecibirResponse)
async def recibir(body: RecibirRequest, request: Request):
    st = _st(request)

    try:
        datos = bytes.fromhex(body.bytes_hex)
    except ValueError:
        raise HTTPException(status_code=422, detail="bytes_hex inválido")

    # Memoria adaptativa: el marcador del paquete indica la época; la memoria es la de ESTE emisor
    par = request.headers.get(H_INSTANCIA)
    con_memoria = bool(datos) and es_marcador_mem(datos[0])

    # Emisor con soporte para la cola: se acepta ya y se descomprime en segundo plano
    if body.async_ok and getattr(st, "cola_rx", None) is not None:
        return await _recibir_en_cola(st, request, body, datos, par, con_memoria)

    # Emisor anterior: descomprime en esta misma petición (en un hilo, para no frenar al servidor)
    memoria = st.memoria.memoria_para(par, datos[0]) if (con_memoria and par) else None
    decoded = await asyncio.to_thread(st.lm_decoder.decodificar, datos, memoria=memoria)
    if con_memoria and not decoded.crc_ok:
        # No tengo esa memoria (o no coincide): no guardo nada y pido que reenvíen sin memoria
        return RecibirResponse(ok=False, memoria_error=True, id_mensaje=body.id_mensaje,
                               texto_reconstruido="", esqueleto=decoded.esqueleto, confianza_ml=0.0,
                               bytes_tx=len(datos), crc_ok=False, decode_ms=decoded.decode_ms)
    if par and body.seq is not None and decoded.crc_ok and decoded.tok_ids:
        st.memoria.registrar(par, body.seq, decoded.tok_ids)

    # Aprende la dirección real del emisor (y crea/actualiza el canal de vuelta)
    canal = await aprender_par(st, request, nombre=body.nodo_origen, declarada=body.nodo_origen_url)

    bytes_orig = len(decoded.texto_reconstruido.encode("utf-8"))
    bytes_rx   = len(datos)
    ratio      = round((1 - bytes_rx / bytes_orig) * 100, 1) if bytes_orig else 0.0

    # Si el id ya existe aquí (el canal apunta a este mismo nodo), no pisar el saliente
    extra = {} if st.store.obtener(body.id_mensaje) else {"id": body.id_mensaje}
    msg = Mensaje(
        **extra,
        texto_original=decoded.texto_reconstruido,
        esqueleto=decoded.esqueleto,
        bytes_hex=body.bytes_hex,
        texto_reconstruido=decoded.texto_reconstruido,
        canal_id=canal.id if canal else "",
        par_instancia=par or "",
        estado="recibido",
        bytes_original=bytes_orig,
        bytes_tx=bytes_rx,
        ratio_pct=ratio,
        n_tokens=len(decoded.ids_tokens),
        confianza_ml=decoded.confianza_modelo,
        nodo_origen=body.nodo_origen,
        nodo_destino=st.node_id,
        encoding=f"lossless/{decoded.modo}",
        direccion="entrante",
        timestamp=datetime.fromisoformat(body.timestamp_envio)
        if body.timestamp_envio else datetime.now(timezone.utc),
        decode_ms=decoded.decode_ms,
    )
    await st.store.guardar(msg)
    await ws_manager.broadcast("nuevo_mensaje", msg.dict_ui())

    return RecibirResponse(
        id_mensaje=msg.id,
        texto_reconstruido=decoded.texto_reconstruido,
        esqueleto=decoded.esqueleto,
        confianza_ml=decoded.confianza_modelo,
        bytes_tx=len(datos),
        crc_ok=decoded.crc_ok,
        decode_ms=decoded.decode_ms,
    )


@router.get("/recepcion/{msg_id}")
async def estado_recepcion(msg_id: str, request: Request):
    """Resultado de la descompresión de un mensaje aceptado en la cola. Lo consulta el emisor."""
    cola = getattr(_st(request), "cola_rx", None)
    r = cola.estado(msg_id) if cola is not None else None
    if r is None:
        raise HTTPException(status_code=404, detail="Mensaje desconocido")
    return r


@router.get("/mensajes")
async def listar_mensajes(request: Request):
    return [m.dict_ui() for m in _st(request).store.listar()]


@router.delete("/mensajes/{msg_id}", status_code=204)
async def eliminar_mensaje(msg_id: str, request: Request):
    if not await _st(request).store.eliminar(msg_id):
        raise HTTPException(status_code=404, detail="Mensaje no encontrado")


@router.delete("/mensajes", status_code=204)
async def limpiar_mensajes(request: Request, canal_id: List[str] = Query(default=[])):
    """Sin parámetros borra todo el historial. Con `canal_id` (repetible) borra solo la conversación de esos canales;
    un `canal_id` vacío incluye los mensajes que todavía no pertenecen a ningún canal."""
    await _st(request).store.limpiar(set(canal_id) if canal_id else None)


@router.get("/estado", response_model=EstadoNodo)
async def estado_nodo(request: Request):
    st = _st(request)
    return EstadoNodo(
        node_id=st.node_id,
        peer_url=st.gestor_canales.peer_url_de(None),
        backend=st.backend,
        **st.store.stats(),
    )
