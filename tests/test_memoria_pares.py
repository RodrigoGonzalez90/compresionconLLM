"""
Protocolo de puntos de control de la memoria adaptativa entre dos nodos, con un modelo de mentira.

El modelo de mentira (determinista) reemplaza a llama.cpp: da, para cada contexto, un top-64 pseudoaleatorio.
Sirve para probar el protocolo (épocas, pérdidas, reinicios, persistencia) usando el codificador y el
decodificador reales. La simulación de la red reproduce la lógica de api/routes/mensajes.py y api/routes/memoria.py.
"""
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from api.memoria_pares import GestorMemoria, construir_candidato
from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.memoria import MemoriaAdaptativa, es_marcador_mem

POOL = 400          # ids que el modelo de mentira suele poner en su top
VOCAB_SIZE = 1 << 15


class Vocabulario:
    def __init__(self):
        self.a_id, self.a_bytes = {}, {}

    def id(self, palabra):
        if palabra not in self.a_id:
            self.a_id[palabra] = len(self.a_id)
            self.a_bytes[self.a_id[palabra]] = palabra.encode("utf-8")
        return self.a_id[palabra]


class ModeloFalso:
    vocab_size = VOCAB_SIZE

    def __init__(self, vocab):
        self.vocab, self.estado = vocab, 0

    def reset(self):
        self.estado = 0

    def tokenize_with_ids(self, texto):
        return [(w, self.vocab.id(w)) for w in re.findall(r"\s*\S+", texto)]

    def id_to_bytes(self, tid):
        return self.vocab.a_bytes[tid]

    def _top(self):
        rng = random.Random(self.estado)
        ids = rng.sample(range(POOL), 64)
        w = sorted((rng.random() ** 4 for _ in range(64)), reverse=True)
        s = sum(w)
        return [(i, math.log(x / s * 0.95)) for i, x in zip(ids, w)]

    def start_block(self):
        self.estado = 0
        return self._top()

    def advance(self, tid):
        self.estado = hash((self.estado, tid)) & 0xFFFFFFFF
        return self._top()


class Nodo:
    def __init__(self, directorio, vocab, cada=3):
        self.dir, self.vocab, self.cada = directorio, vocab, cada
        self.arrancar()

    def arrancar(self):
        """(Re)inicia el nodo: el estado de la memoria se lee del disco."""
        self.gm = GestorMemoria(self.dir, cada=self.cada)
        be = ModeloFalso(self.vocab)
        self.enc, self.dec = LMEncoder(be), LMDecoder(be)


def enviar(a, b, texto, perder_mensaje=False, perder_ack=False, perder_propuesta=False,
           perder_respuesta=False, par_en_a="B", par_en_b="A"):
    """a envía `texto` a b. Reproduce enviar() y recibir(). Devuelve el texto que reconstruyó b y el paquete."""
    mem = a.gm.punto_para_enviar(par_en_a)
    p = a.enc.comprimir(texto, arit=True, memoria=mem)
    seq = a.gm.nuevo_seq(par_en_a)
    if perder_mensaje:
        return {"texto": None, "paquete": p}

    def recibir(paquete):
        con = es_marcador_mem(paquete.datos[0])
        m = b.gm.memoria_para(par_en_b, paquete.datos[0]) if con else None
        d = b.dec.decodificar(paquete.datos, memoria=m)
        if con and not d.crc_ok:
            return d, {"memoria_error": True, "crc_ok": False}
        if d.crc_ok and d.tok_ids:
            b.gm.registrar(par_en_b, seq, d.tok_ids)
        return d, {"crc_ok": d.crc_ok}

    d, ack = recibir(p)
    if perder_ack:
        return {"texto": d.texto_reconstruido, "paquete": p}
    if ack.get("memoria_error"):
        a.gm.descartar_tx(par_en_a)
        p = a.enc.comprimir(texto, arit=True)
        d, ack = recibir(p)
    if ack["crc_ok"] and p.codec == "arit" and p.modo == "lossless" and p.tok_ids:
        a.gm.confirmar(par_en_a, seq, p.tok_ids)
        r = a.gm.propuesta(par_en_a)
        if r and not perder_propuesta:
            prop, cand = r
            res = b.gm.evaluar_propuesta(par_en_b, prop)
            if perder_respuesta:
                pass
            elif res["ok"]:
                a.gm.comprometer(par_en_a, prop, cand)
            else:
                a.gm.descartar_tx(par_en_a)
    return {"texto": d.texto_reconstruido, "paquete": p}


def mensajes(n, desde=0):
    return [f"Nivel del tanque {(desde + i) % 4}: {40 + (desde + i) % 6} litros, estado normal." for i in range(n)]


def hacer(tmp_path, cada=3):
    v = Vocabulario()
    return Nodo(tmp_path / "A", v, cada), Nodo(tmp_path / "B", v, cada)


def mismas_memorias(a, b):
    t = a.gm._tx["B"]
    r = b.gm._rx["A"]
    return t.punto is not None and t.epoca in r.puntos and t.punto.huella() == r.puntos[t.epoca].huella()


def test_camino_feliz_y_ahorro(tmp_path):
    a, b = hacer(tmp_path)
    textos = mensajes(30)
    con = sin = usos_memoria = 0
    for t in textos:
        r = enviar(a, b, t)
        assert r["texto"] == t
        con += len(r["paquete"].datos)
        usos_memoria += es_marcador_mem(r["paquete"].datos[0])
        sin += len(a.enc.comprimir(t, arit=True).datos)
    assert a.gm._tx["B"].epoca >= 5 and usos_memoria >= 15
    assert mismas_memorias(a, b)
    assert con < sin


def test_mensaje_perdido(tmp_path):
    a, b = hacer(tmp_path)
    for i, t in enumerate(mensajes(18)):
        r = enviar(a, b, t, perder_mensaje=(i % 4 == 1))
        if i % 4 != 1:
            assert r["texto"] == t
    assert a.gm._tx["B"].epoca >= 1 and mismas_memorias(a, b)


def test_ack_perdido(tmp_path):
    """B recibió y registró el mensaje pero A no lo confirma: la lista explícita evita que difieran."""
    a, b = hacer(tmp_path)
    for i, t in enumerate(mensajes(24)):
        r = enviar(a, b, t, perder_ack=(i % 3 == 2))
        assert r["texto"] == t
    assert a.gm._tx["B"].epoca >= 1 and mismas_memorias(a, b)


def test_propuesta_perdida(tmp_path):
    a, b = hacer(tmp_path)
    for i, t in enumerate(mensajes(20)):
        r = enviar(a, b, t, perder_propuesta=(i < 8))
        assert r["texto"] == t
    assert a.gm._tx["B"].epoca >= 1 and mismas_memorias(a, b)


def test_respuesta_de_propuesta_perdida(tmp_path):
    """B ya está en la época nueva pero A no lo supo: sigue con la anterior (B la conserva) y luego se alinean."""
    a, b = hacer(tmp_path)
    for i, t in enumerate(mensajes(30)):
        r = enviar(a, b, t, perder_respuesta=(i % 7 == 2))
        assert r["texto"] == t
    assert a.gm._tx["B"].epoca >= 1 and mismas_memorias(a, b)


def test_receptor_pierde_su_estado(tmp_path):
    """B se reinstala sin memoria: A usa una época que B no tiene, B rechaza, A reenvía sin memoria y rehace la cadena."""
    a, b = hacer(tmp_path)
    for t in mensajes(12):
        assert enviar(a, b, t)["texto"] == t
    antes = a.gm._tx["B"].epoca
    assert antes >= 1
    import shutil
    shutil.rmtree(b.dir)
    b.arrancar()
    r = enviar(a, b, mensajes(1, 12)[0])
    assert r["texto"] == mensajes(1, 12)[0]
    assert not es_marcador_mem(r["paquete"].datos[0])      # el reenvío fue sin memoria
    assert a.gm._tx["B"].epoca == 0
    for t in mensajes(15, 13):
        assert enviar(a, b, t)["texto"] == t
    assert a.gm._tx["B"].epoca > antes and mismas_memorias(a, b)


def test_persistencia_en_reinicios(tmp_path):
    a, b = hacer(tmp_path)
    for t in mensajes(12):
        assert enviar(a, b, t)["texto"] == t
    ep, h = a.gm._tx["B"].epoca, a.gm._tx["B"].punto.huella()
    a.arrancar()
    b.arrancar()
    assert a.gm._tx["B"].epoca == ep and a.gm._tx["B"].punto.huella() == h
    r = enviar(a, b, mensajes(1, 12)[0])
    assert r["texto"] == mensajes(1, 12)[0] and es_marcador_mem(r["paquete"].datos[0])


def test_muchas_epocas_con_vuelta_de_contador(tmp_path):
    """El marcador guarda 6 bits de época: con más de 64 épocas el receptor debe seguir eligiendo la correcta."""
    a, b = hacer(tmp_path, cada=1)
    for t in mensajes(80):
        assert enviar(a, b, t)["texto"] == t
    assert a.gm._tx["B"].epoca > 70 and mismas_memorias(a, b)


def test_borrar_memoria_del_emisor(tmp_path):
    a, b = hacer(tmp_path)
    for t in mensajes(12):
        enviar(a, b, t)
    a.gm.reiniciar("B")
    for t in mensajes(12, 12):
        assert enviar(a, b, t)["texto"] == t
    assert mismas_memorias(a, b)


def test_propuesta_con_huella_falsa_es_rechazada(tmp_path):
    a, b = hacer(tmp_path)
    for t in mensajes(4):
        enviar(a, b, t, perder_propuesta=True)
    prop, _ = a.gm.propuesta("B")
    prop["huella"] = "0" * 16
    assert b.gm.evaluar_propuesta("A", prop) == {"ok": False, "motivo": "huella"}
    prop2, _ = a.gm.propuesta("B")
    prop2["seqs"] = prop2["seqs"] + [999]
    assert b.gm.evaluar_propuesta("A", prop2)["motivo"] == "faltan"


def test_candidato_es_determinista_y_acotado():
    rng = random.Random(1)
    lista = [[rng.randrange(5000) for _ in range(20)] for _ in range(30)]
    c1 = construir_candidato(None, lista, 3)
    c2 = construir_candidato(None, lista, 3)
    assert c1.huella() == c2.huella()
    m = MemoriaAdaptativa()
    for ids in lista:
        m.aprender(ids)
    m.limitar(100)
    assert m.tamano() <= 100
