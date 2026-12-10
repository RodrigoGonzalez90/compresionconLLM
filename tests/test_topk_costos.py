"""El costo analítico del experimento de top-K coincide con lo que paga el codificador real (sin modelo)."""
import importlib.util
import math
import os

import numpy as np

from src.arith import ArithEncoder, encode_token

_RUTA = os.path.join(os.path.dirname(__file__), "..", "investigacion", "scripts", "experimento_topk.py")
_spec = importlib.util.spec_from_file_location("experimento_topk", _RUTA)
topk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(topk)

VOCAB = 5000
ID_BITS = VOCAB.bit_length()


def _filas(n, seed):
    """n posiciones con logits tipo Zipf barajados y un token real (a veces improbable)."""
    rng = np.random.default_rng(seed)
    filas = []
    for _ in range(n):
        base = -np.log(np.arange(1, VOCAB + 1)) * 1.6 + rng.normal(0, 0.3, VOCAB)
        arr = rng.permutation(base).astype(np.float32)
        orden = np.argsort(-arr)
        # 85 % de las veces el token real está entre los 5 primeros; el resto, en la cola
        tok = int(orden[rng.integers(0, 5)]) if rng.random() < 0.85 else int(orden[rng.integers(5, VOCAB)])
        filas.append((arr, tok))
    return filas


def test_costo_analitico_coincide_con_el_codificador_real():
    filas = _filas(60, 1)
    for K in (16, 64, 256):
        enc = ArithEncoder()
        total = 0.0
        for arr, tok in filas:
            _, por_k = topk.costos_fila(arr, tok, [K], ID_BITS)
            total += por_k[K][0]
            idx = np.argpartition(arr, -K)[-K:]
            idx = idx[np.argsort(-arr[idx], kind="stable")]
            m = float(arr[idx[0]])
            log_z = m + float(np.log(np.exp(arr - m).sum(dtype=np.float64)))
            top = [(int(i), float(arr[i]) - log_z) for i in idx]
            encode_token(enc, top, tok, ID_BITS)
        real = len(enc.finish()) * 8
        # el cierre del codificador agrega unos pocos bits y el redondeo a bytes hasta 8
        assert abs(real - total) < 16, (K, real, total)


def test_ideal_es_cota_inferior_y_el_exceso_baja_al_subir_k():
    # Los tokens se muestrean de la propia distribución del modelo: solo así la entropía es cota
    # inferior del costo medio (con tokens arbitrarios, el sobrante de redondeo que recibe el rank 0
    # puede dejar un token puntual por debajo de su −log2 p).
    rng = np.random.default_rng(2)
    ks = [4, 16, 64, 512]
    ideal = 0.0
    bits = {K: 0.0 for K in ks}
    for _ in range(300):
        base = -np.log(np.arange(1, VOCAB + 1)) * 1.6
        arr = rng.permutation(base).astype(np.float32)
        p = np.exp(arr.astype(np.float64) - arr.max())
        p /= p.sum()
        tok = int(rng.choice(VOCAB, p=p))
        i, por_k = topk.costos_fila(arr, tok, ks, ID_BITS)
        ideal += i
        for K in ks:
            bits[K] += por_k[K][0]
    assert all(bits[K] >= ideal * 0.99 for K in ks)           # la cota ideal vale en media (1 % de holgura)
    assert bits[512] < bits[4]                                 # más K ayuda cuando la cola tiene masa
    assert bits[64] <= bits[16] * 1.001


def test_escape_cuando_el_token_esta_fuera():
    arr = np.full(VOCAB, -10.0, dtype=np.float32)
    arr[:3] = [5, 4, 3]
    _, por_k = topk.costos_fila(arr, 4000, [2, 8], ID_BITS)
    for K in (2, 8):
        bits, esc, _ = por_k[K]
        assert esc and bits > ID_BITS and math.isfinite(bits)
    _, por_k = topk.costos_fila(arr, 1, [2], ID_BITS)
    assert not por_k[2][1] and por_k[2][0] < 3
