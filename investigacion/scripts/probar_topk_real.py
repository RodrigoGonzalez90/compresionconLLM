"""
Prueba REAL de K en el codificador aritmético: fija `top_k_arit` del backend en memoria (por instancia),
codifica y decodifica de verdad y mide bytes transmitidos, exactitud y tiempos.

El decodificador corre en OTRA instancia del modelo y con OTRO número de hilos (1), como en e2e_arit.py.
Además mide la sensibilidad numérica: en qué fracción de las posiciones cambia la tabla de frecuencias
si los logits se perturban un poco (proxy de la diferencia entre builds o entre hilos), según K.

Uso (dentro del contenedor, proyecto en /proj, volumen de caché en /app/.cache):
  python investigacion/scripts/probar_topk_real.py NOMBRE MODELO ORIG.gguf [podado]
         [--ks 64 128 256 512 1024] [--wiki 30] [--sens-textos 20]
Solo el camino aritmético sin memoria. El esquema por rank y el handshake no se tocan ni se prueban.
Salida: investigacion/resultados/topk_real_NOMBRE.json
"""
import argparse
import collections
import json
import os
import statistics
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

ap = argparse.ArgumentParser()
ap.add_argument("nombre")
ap.add_argument("modelo")
ap.add_argument("gguf")
ap.add_argument("opciones", nargs="*")
ap.add_argument("--ks", type=int, nargs="*", default=[64, 128, 256, 512, 1024])
ap.add_argument("--wiki", type=int, default=30, help="cuántos textos de Wikipedia (los demás grupos van completos)")
ap.add_argument("--sens-textos", type=int, default=20)
args = ap.parse_args()
podado = "podado" in args.opciones

import llama_cpp  # noqa: E402

import src.llm_backend as lb  # noqa: E402
from src.arith import freqs_from_top  # noqa: E402
from src.decoder.lm_decoder import LMDecoder  # noqa: E402
from src.encoder.lm_encoder import LMEncoder  # noqa: E402


def crear_backend(hilos):
    os.environ["LLM_THREADS"] = str(hilos)
    if podado:
        from src.vocab_prune import asegurar_podado
        pod = asegurar_podado(args.gguf, os.path.join(HERE, "..", "..", "vocab", "qwen2.5.es29k.json"),
                              "/app/.cache/podado")
        return lb.LlamaCppPodadoBackend(orig_path=args.gguf, podado_path=pod)
    llama_cpp.Llama.from_pretrained = classmethod(
        lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=args.gguf, **kw))
    return lb.LlamaCppBackend(args.modelo)


# ── corpus ────────────────────────────────────────────────────────────────────
items, cuenta = [], collections.Counter()
for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"),
             ("postcut", "../../notebooks/corpus_postcutoff.json"),
             ("chat", "../datos/corpus_chat.json")]:
    for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8")):
        if g == "wiki" and cuenta[g] >= args.wiki:
            continue
        cuenta[g] += 1
        items.append((g, t))
print(f"[{args.nombre}] {len(items)} textos {dict(cuenta)} · K = {args.ks}", flush=True)

be_enc, be_dec = crear_backend(4), crear_backend(1)
enc, dec = LMEncoder(be_enc), LMDecoder(be_dec)
res = {}

# ── 1. codificar y decodificar de verdad ──────────────────────────────────────
for K in args.ks:
    be_enc.top_k_arit = be_dec.top_k_arit = K   # el backend lo lee el encoder, el decoder y el handshake
    tot =collections.defaultdict(lambda: {"orig": 0, "bytes": 0, "tok": 0, "n": 0, "ok": 0, "raw": 0})
    te = td = 0.0
    for g, t in items:
        p = enc.comprimir(t, arit=True)
        d = dec.decodificar(p.datos)
        ok = d.texto_reconstruido == t and d.crc_ok
        for k in (g, "TODOS"):
            a = tot[k]
            a["orig"] += p.bytes_originales
            a["bytes"] += p.bytes_transmitidos
            a["tok"] += p.n_tokens
            a["n"] += 1
            a["ok"] += int(ok)
            a["raw"] += int(p.modo == "raw")
        te += p.encode_ms
        td += d.decode_ms
    res[K] = {"grupos": {g: dict(a, ratio_pct=100 * a["bytes"] / a["orig"]) for g, a in tot.items()},
              "ms_tok_codificar": te / tot["TODOS"]["tok"], "ms_tok_decodificar": td / tot["TODOS"]["tok"]}
    a = tot["TODOS"]
    print(f"[K={K:>4}] bytes {a['bytes']} ({100 * a['bytes'] / a['orig']:.2f} % del original) · exactos {a['ok']}/{a['n']} "
          f"· raw {a['raw']} · {te / a['tok']:.1f} + {td / a['tok']:.1f} ms/tok", flush=True)

# ── 2. sensibilidad numérica de la tabla de frecuencias ───────────────────────
def tabla(arr, K):
    arr = np.asarray(arr, dtype=np.float32)
    idx = np.argpartition(arr, -K)[-K:]
    idx = idx[np.argsort(-arr[idx], kind="stable")]
    m = float(arr[idx[0]])
    log_z = m + float(np.log(np.exp(arr - m).sum(dtype=np.float64)))
    top = [(int(i), float(arr[i]) - log_z) for i in idx]
    f, fe = freqs_from_top(top)
    return (tuple(i for i, _ in top), tuple(f), fe)


EPS = [1e-7, 1e-6, 1e-5, 1e-4]
rng = np.random.default_rng(0)
cambios = {K: {e: 0 for e in EPS} for K in args.ks}
pos_total = 0
llm = be_enc._llm
usados = [t for g, t in items if g != "wiki"][:args.sens_textos]
for t in usados:
    ids = [i for _, i in be_enc.tokenize_with_ids(t)]
    be_enc.reset()
    llm.eval([be_enc._bos])
    for k, tok in enumerate(ids):
        row = np.asarray(llm.scores[llm.n_tokens - 1], dtype=np.float32).copy()
        ruido = rng.standard_normal(row.shape).astype(np.float32)
        pos_total += 1
        for K in args.ks:
            base = tabla(row, K)
            for e in EPS:
                if tabla(row * (1 + e * ruido), K) != base:
                    cambios[K][e] += 1
        if k + 1 < len(ids):
            llm.eval([tok])
sens = {K: {str(e): 100 * c / pos_total for e, c in cambios[K].items()} for K in args.ks}
print(f"\nSensibilidad: % de posiciones donde cambia la tabla si cada logit se perturba un {EPS} relativo "
      f"({pos_total} posiciones)")
print(f"{'K':>6} " + " ".join(f"{e:>9}" for e in EPS))
for K in args.ks:
    print(f"{K:>6} " + " ".join(f"{sens[K][str(e)]:>9.1f}" for e in EPS))

salida = os.path.join(HERE, "..", "resultados", f"topk_real_{args.nombre}.json")
json.dump({"nombre": args.nombre, "modelo": args.modelo, "podado": podado, "textos": dict(cuenta),
           "ks": args.ks, "real": {str(K): v for K, v in res.items()},
           "sensibilidad_pct_posiciones": {str(K): v for K, v in sens.items()}, "posiciones": pos_total},
          open(salida, "w", encoding="utf-8"), indent=1)
print("\nescrito", os.path.normpath(salida))
