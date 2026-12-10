"""K de la tabla del aritmético (LM_TOP_K_ARIT): separación del TOP_K del rank, prefijo, huella del handshake y round-trip."""
import importlib
import math
import random
import re

import numpy as np

import src.llm_backend as lb
from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.sync import Sincronizador

POOL, VOCAB_SIZE = 4000, 4095
_ID, _PAL = {}, {}          # vocabulario compartido por todos los modelos de mentira: token -> id y al revés


def _id(token):
    if token not in _ID:
        _ID[token] = len(_ID)
        _PAL[_ID[token]] = token
    return _ID[token]


def _fila(seed, n=VOCAB_SIZE):
    rng = np.random.default_rng(seed)
    return (-np.log(np.arange(1, n + 1)) * 1.6 + rng.normal(0, 0.3, n)).astype(np.float32)


def test_valor_por_defecto_y_variable_de_entorno(monkeypatch):
    assert lb.TOP_K == 64                      # el esquema por rank no cambia
    assert lb.TOP_K_ARIT == 256                # valor por defecto del aritmético
    for valor, esperado in (("64", 64), ("512", 512), ("0", 1), ("xyz", 256)):
        monkeypatch.setenv("LM_TOP_K_ARIT", valor)
        assert lb._leer_top_k_arit() == esperado
    monkeypatch.delenv("LM_TOP_K_ARIT")
    assert lb._leer_top_k_arit() == 256


def test_row_top_k_menor_es_prefijo_del_mayor():
    fila = _fila(1)
    f = lb.LlamaCppBackend._row_top
    t64, t256, t1024 = f(None, fila), f(None, fila, 256), f(None, fila, 1024)
    assert len(t64) == 64 and len(t256) == 256 and len(t1024) == 1024      # k=None usa TOP_K
    assert t256[:64] == t64 and t1024[:256] == t256                        # mismo orden y mismos logprobs
    assert all(t256[i][1] >= t256[i + 1][1] for i in range(255))           # ordenado por probabilidad


def test_fila_mas_corta_que_k():
    assert len(lb.LlamaCppBackend._row_top(None, _fila(2, 100), 256)) == 100


class ModeloK:
    """Modelo de mentira con top-K variable: devuelve el prefijo de K de una misma distribución."""
    vocab_size = VOCAB_SIZE

    def __init__(self, k_arit=None):
        if k_arit is not None:
            self.top_k_arit = k_arit
        self.estado = 0
        self.llamadas = []                       # (método, k) para ver qué K se pidió

    def reset(self):
        self.estado = 0

    def tokenize_with_ids(self, texto):
        return [(w, _id(w)) for w in re.findall(r"\s*\S+", texto)]

    def id_to_bytes(self, tid):
        return _PAL[tid].encode()

    def _top(self, k):
        fila = _fila(self.estado % 1000)
        return lb.LlamaCppBackend._row_top(None, fila, k)

    def start_block(self, k=None):
        self.llamadas.append(("start", k))
        self.estado = 0
        return self._top(k)

    def advance(self, tid, k=None):
        self.llamadas.append(("advance", k))
        self.estado = (self.estado * 31 + tid + 1) & 0xFFFFFF
        return self._top(k)


def test_encoder_y_decoder_piden_el_k_del_backend():
    be = ModeloK(k_arit=256)
    enc, dec = LMEncoder(be), LMDecoder(be)
    p = enc.comprimir("uno dos tres cuatro cinco seis", arit=True)
    assert p.codec == "arit"
    assert {k for _, k in be.llamadas} == {256}
    be.llamadas.clear()
    dec.decodificar(p.datos)
    assert {k for _, k in be.llamadas} == {256}


def test_backend_sin_atributo_sigue_funcionando():
    """Un backend que no expone top_k_arit (los de prueba, p. ej.) se llama sin argumento."""
    be = ModeloK(k_arit=None)
    LMEncoder(be).comprimir("uno dos tres", arit=True)
    assert {k for _, k in be.llamadas} == {None}


def test_roundtrip_con_distintos_k_y_k_distinto_no_decodifica():
    rnd = random.Random(5)
    palabras = [f"p{rnd.randrange(POOL)}" for _ in range(40)]
    texto = " ".join(palabras)
    for k in (16, 64, 256, 1024):
        be_e, be_d = ModeloK(k), ModeloK(k)
        p = LMEncoder(be_e).comprimir(texto, arit=True)
        d = LMDecoder(be_d).decodificar(p.datos)
        assert d.crc_ok and d.texto_reconstruido == texto, k
    # emisor con K=256 y receptor con K=64: las tablas difieren y el CRC lo detecta
    p = LMEncoder(ModeloK(256)).comprimir(texto, arit=True)
    d = LMDecoder(ModeloK(64)).decodificar(p.datos)
    assert not d.crc_ok


def test_huella_del_handshake_depende_de_k():
    def perfil(k):
        be = ModeloK(k)
        be.model_id = "falso"
        s = Sincronizador.__new__(Sincronizador)
        s.backend, s._cal, s._perfil, s.peers, s.verificados = be, None, None, {}, set()
        return s.perfil(), s.calibracion()
    (p64, c64), (p256, c256), (p256b, _) = perfil(64), perfil(256), perfil(256)
    assert p64["fpa"] != p256["fpa"]                   # K distinto: el par no habilita el aritmético
    assert p256["fpa"] == p256b["fpa"]                 # mismo K: determinista
    assert p64["top_k_arit"] == 64 and p256["top_k_arit"] == 256
    assert all(len(x["i"]) == lb.TOP_K for x in c256["pos"])   # la calibración para rank sigue en 64
    assert p64["fp"] == p256["fp"]                     # la huella del orden (rank) no cambia
