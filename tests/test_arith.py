"""Round-trip del codificador aritmético con distribuciones sintéticas (sin modelo)."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from src.arith import (ArithDecoder, ArithEncoder, TOTAL, decode_token, encode_token,
                       freqs_from_top, varint_decode, varint_encode)

ID_BITS = 18


def sintetico(rng, concentracion):
    """Top-64 con logprobs normalizados sobre un vocabulario de 152k (masa fuera del top-64)."""
    ids = rng.sample(range(151936), 64)
    w = sorted((rng.random() ** concentracion for _ in range(64)), reverse=True)
    mass_top = rng.choice([1.0, 0.999, 0.9, 0.5])
    s = sum(w)
    return [(i, math.log(x / s * mass_top)) for i, x in zip(ids, w)]


def test_freqs_suman_total():
    rng = random.Random(1)
    for c in (0.2, 1, 5, 40):
        for _ in range(200):
            f, fe = freqs_from_top(sintetico(rng, c))
            assert sum(f) + fe == TOTAL and min(f) >= 1 and fe >= 1


def test_roundtrip_tokens():
    rng = random.Random(7)
    for caso in range(60):
        n = rng.choice([1, 2, 5, 40, 300])
        tops = [sintetico(rng, rng.choice([0.2, 1, 5, 40])) for _ in range(n)]
        elegidos = []
        for top in tops:
            u = rng.random()
            if u < 0.55:
                elegidos.append(top[0][0])
            elif u < 0.9:
                elegidos.append(top[rng.randrange(64)][0])
            else:  # fuera del top → escape
                ids = {i for i, _ in top}
                x = rng.randrange(151936)
                while x in ids:
                    x = rng.randrange(151936)
                elegidos.append(x)
        enc = ArithEncoder()
        for top, tid in zip(tops, elegidos):
            encode_token(enc, top, tid, ID_BITS)
        datos = enc.finish()
        dec = ArithDecoder(datos)
        out = [decode_token(dec, top, ID_BITS)[1] for top in tops]
        assert out == elegidos, f"caso {caso}"


def test_cero_tokens_y_ceros_finales():
    enc = ArithEncoder()
    assert ArithDecoder(enc.finish()) is not None
    # distribución muy concentrada → payload diminuto, sin ceros finales
    top = [(i, math.log(0.9999 if i == 0 else 1e-7)) for i in range(64)]
    enc = ArithEncoder()
    for _ in range(100):
        encode_token(enc, top, 0, ID_BITS)
    datos = enc.finish()
    assert not datos.endswith(b"\x00")
    dec = ArithDecoder(datos)
    assert all(decode_token(dec, top, ID_BITS)[1] == 0 for _ in range(100))
    assert len(datos) <= 3


def test_varint():
    for n in (0, 1, 127, 128, 300, 16383, 16384, 65535):
        assert varint_decode(varint_encode(n), 0) == (n, len(varint_encode(n)))


if __name__ == "__main__":
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print("ok", nombre)
