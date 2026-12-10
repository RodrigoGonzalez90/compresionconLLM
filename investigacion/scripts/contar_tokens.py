"""
Cuenta cuántas veces aparece cada token de Qwen2.5 en el corpus de español (Wikipedia es + OPUS-100)
con el tokenizador original (reconstruido desde el GGUF, verificado contra llama.cpp).

Hold-out (nunca entra a la lista): el último shard de Wikipedia (12) y 1 de cada 10 frases de OPUS.
Es reanudable: salta los shards que ya tienen su .npy.

Salida en investigacion/datos/corpus_es/conteos/:
  wiki_<NN>.npy (int64[151936]) por shard, opus_fit.npy, opus_hold.npy
Uso: python contar_tokens.py
"""
import glob, itertools, os, sys, time
import numpy as np
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokenizador_rapido import DATOS, construir

SALIDA = os.path.join(DATOS, "conteos")
os.makedirs(SALIDA, exist_ok=True)
TOK, V = construir()
N = len(V["tokens"])
TOK.no_truncation()


def contar_textos(textos, acc):
    ids = np.fromiter(itertools.chain.from_iterable(e.ids for e in TOK.encode_batch(textos, add_special_tokens=False)),
                      dtype=np.int32)
    acc += np.bincount(ids, minlength=N)
    return len(ids)


def wiki():
    for f in sorted(glob.glob(os.path.join(DATOS, "wikipedia_es", "20231101.es", "train-*.parquet"))):
        nn = os.path.basename(f).split("-")[1]
        dst = os.path.join(SALIDA, f"wiki_{nn}.npy")
        if os.path.exists(dst):
            continue
        t0, acc, total = time.time(), np.zeros(N, dtype=np.int64), 0
        pf = pq.ParquetFile(f)
        for rg in range(pf.num_row_groups):
            textos = pf.read_row_group(rg, columns=["text"]).column("text").to_pylist()
            total += contar_textos(textos, acc)
        np.save(dst, acc)
        print(f"wiki {nn}: {total/1e6:.1f} M tokens, {time.time()-t0:.0f} s", flush=True)


def opus():
    if os.path.exists(os.path.join(SALIDA, "opus_hold.npy")):
        return
    f = os.path.join(DATOS, "opus100_es", "en-es", "train-00000-of-00001.parquet")
    if not os.path.exists(f):
        return
    tr = pq.read_table(f).column("translation").to_pylist()
    es = [d["es"] for d in tr]
    fit = np.zeros(N, dtype=np.int64); hold = np.zeros(N, dtype=np.int64)
    nf = contar_textos([t for i, t in enumerate(es) if i % 10 != 0], fit)
    nh = contar_textos([t for i, t in enumerate(es) if i % 10 == 0], hold)
    np.save(os.path.join(SALIDA, "opus_fit.npy"), fit); np.save(os.path.join(SALIDA, "opus_hold.npy"), hold)
    print(f"opus: fit {nf/1e6:.1f} M tokens, hold {nh/1e6:.1f} M tokens", flush=True)


if __name__ == "__main__":
    wiki()
    opus()
