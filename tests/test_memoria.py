"""Memoria adaptativa: determinismo, validez de las tablas e ida y vuelta (sin modelo)."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from src.arith import ArithDecoder, ArithEncoder, TOTAL, freqs_from_top
from src.memoria import MemoriaAdaptativa, START, decode_token_mem, encode_token_mem

ID_BITS = 15
VOCAB = 29668


def sintetico(rng, ids_forzados=()):
    """Top-64 sintético; `ids_forzados` entra en el top (con poca probabilidad)."""
    ids = list(ids_forzados) + rng.sample([i for i in range(VOCAB) if i not in ids_forzados], 64 - len(ids_forzados))
    rng.shuffle(ids)
    w = sorted((rng.random() ** 3 for _ in range(64)), reverse=True)
    s = sum(w)
    mass = rng.choice([1.0, 0.99, 0.8])
    return [(i, math.log(x / s * mass)) for i, x in zip(ids, w)]


def mensaje(rng, largo):
    return [rng.randrange(VOCAB) for _ in range(largo)]


def memoria_entrenada(rng, n=30):
    m = MemoriaAdaptativa()
    base = mensaje(rng, 12)
    for _ in range(n):
        m.aprender(base if rng.random() < 0.7 else mensaje(rng, 12))
    return m, base


def test_sin_memoria_igual_al_modelo():
    rng = random.Random(1)
    m = MemoriaAdaptativa()
    top = sintetico(rng)
    syms, f, fe = m.tabla(top, [])
    f0, fe0 = freqs_from_top(top)
    assert syms == [t for t, _ in top] and f == f0 and fe == fe0


def test_tabla_valida():
    rng = random.Random(2)
    m, base = memoria_entrenada(rng)
    for k in range(len(base)):
        top = sintetico(rng, ids_forzados=[base[k]] if rng.random() < 0.5 else ())
        syms, f, fe = m.tabla(top, base[max(0, k - 2):k])
        assert sum(f) + fe == TOTAL
        assert min(f) >= 1 and fe >= 1
        assert len(set(syms)) == len(syms)


def test_ida_y_vuelta():
    rng = random.Random(3)
    m, base = memoria_entrenada(rng)
    for _ in range(60):
        ids = base if rng.random() < 0.6 else mensaje(rng, rng.randrange(1, 40))
        tops = [sintetico(rng, ids_forzados=[t] if rng.random() < 0.4 else ()) for t in ids]
        enc = ArithEncoder()
        for k, (t, top) in enumerate(zip(ids, tops)):
            encode_token_mem(enc, top, t, ID_BITS, m, ids[max(0, k - 2):k])
        datos = enc.finish()
        dec = ArithDecoder(datos)
        out = []
        for k, top in enumerate(tops):
            _, t = decode_token_mem(dec, top, ID_BITS, m.copiar(), out[max(0, k - 2):k])
            out.append(t)
        assert out == ids


def test_ida_y_vuelta_con_tokens_extra_de_la_memoria():
    """Un token que el modelo no tiene en su top pero la memoria sí: no debe pasar por el escape."""
    rng = random.Random(4)
    m = MemoriaAdaptativa()
    raro = 12345
    for _ in range(20):
        m.aprender([raro, 7, 9])
    top = sintetico(rng)
    assert raro not in [t for t, _ in top]
    syms, f, fe = m.tabla(top, [])
    assert raro in syms
    enc = ArithEncoder()
    encode_token_mem(enc, top, raro, ID_BITS, m, [])
    dec = ArithDecoder(enc.finish())
    _, t = decode_token_mem(dec, top, ID_BITS, m, [])
    assert t == raro


def test_determinismo_y_huella():
    rng = random.Random(5)
    msgs = [mensaje(rng, 10) for _ in range(20)]
    a, b = MemoriaAdaptativa(), MemoriaAdaptativa()
    for x in msgs:
        a.aprender(x)
        b.aprender(x)
    assert a.huella() == b.huella()
    b.aprender([1, 2, 3])
    assert a.huella() != b.huella()
    c = MemoriaAdaptativa.desde_dict(a.a_dict())
    assert c.huella() == a.huella()
    # los contadores no dependen del orden en que llegan los mensajes (sí el olvido, que aquí está apagado)
    d = MemoriaAdaptativa()
    for x in reversed(msgs):
        d.aprender(x)
    assert d.o1 == a.o1 and d.o2 == a.o2


def test_peor_caso_acotado():
    """Si la memoria se equivoca, el costo extra por token no pasa de -log2(1 - w_max)."""
    rng = random.Random(6)
    m = MemoriaAdaptativa(w_max=0.5)
    for _ in range(50):
        m.aprender([111, 222, 333])          # la memoria cree que siempre viene 111 al inicio
    for _ in range(100):
        top = sintetico(rng)
        real = top[rng.randrange(0, 10)][0]  # el token real es otro
        f0, fe0 = freqs_from_top(top)
        base = -math.log2(f0[[t for t, _ in top].index(real)] / TOTAL)
        syms, f, fe = m.tabla(top, [])
        con = -math.log2(f[syms.index(real)] / TOTAL)
        assert con <= base + (-math.log2(1 - 0.5)) + 0.01


def test_mejora_con_repeticion():
    rng = random.Random(7)
    m = MemoriaAdaptativa()
    for _ in range(15):
        m.aprender([555, 1, 2])
    top = sintetico(rng, ids_forzados=[555])
    f0, _ = freqs_from_top(top)
    base = -math.log2(f0[[t for t, _ in top].index(555)] / TOTAL)
    syms, f, _ = m.tabla(top, [])
    con = -math.log2(f[syms.index(555)] / TOTAL)
    assert con < base - 2


def test_decaer_y_copia():
    m = MemoriaAdaptativa()
    for _ in range(4):
        m.aprender([1, 2])
    m.aprender([3, 4])
    c = m.copiar()
    m.decaer()
    assert m.o1[START] == {1: 2}           # 4 → 2; el que tenía 1 desaparece
    assert c.o1[START] == {1: 4, 3: 1}     # la copia no cambió
    assert START in m.o1 and 3 not in m.o1[START]


def test_decaer_cada_n_mensajes():
    m = MemoriaAdaptativa(decaer_cada=3)
    for _ in range(3):
        m.aprender([9, 9])
    assert m.o1[START][9] == 1             # 3 → 1 por el olvido al tercer mensaje
