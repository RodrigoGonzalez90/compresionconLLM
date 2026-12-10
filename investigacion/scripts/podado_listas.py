"""
Prueba con el modelo real listas de vocabulario podado ya calculadas (analizar_poda.py).
Por lista: ms/token (forward puro), compresión con aritmético sobre los 253 textos del proyecto
e inflación de tokens. Uso (contenedor, proyecto en /proj, listas en /listas, salida en /out):
  python investigacion/scripts/podado_listas.py ORIG.gguf /listas/mezcla_24000.json ... [es29k]
"""
import collections, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np
from llama_cpp import Llama

from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppPodadoBackend
from src.vocab_prune import huella, podar_gguf

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = sys.argv[1]
LISTAS = sys.argv[2:]
OUT = "/app/.cache/podado"
os.makedirs(OUT, exist_ok=True)

# ── 2. corpus de evaluación (hold-out) ────────────────────────────────────────
items = []
for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"),
             ("postcut", "../../notebooks/corpus_postcutoff.json"),
             ("chat", "../datos/corpus_chat.json")]:
    items += [(g, t) for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8"))]


def evaluar(be):
    enc = LMEncoder(be)
    tot = collections.defaultdict(lambda: [0, 0, 0])
    for g, t in items:
        p = enc.comprimir(t, arit=True)
        s = tot[g]; s[0] += p.bytes_originales; s[1] += p.bytes_transmitidos; s[2] += p.n_tokens
    return tot


def ms_por_token(llm, reps=4, n=100):
    best = 1e9
    for _ in range(reps):
        llm.reset(); llm.eval([llm.token_bos()])
        t = time.perf_counter()
        for i in range(n):
            llm.eval([200 + i])
        best = min(best, 1000 * (time.perf_counter() - t) / n)
    return best


os.environ["LLM_THREADS"] = "4"
ref = Llama(model_path=ORIG, n_ctx=512, n_threads=4, logits_all=True, verbose=False)
ms_ref = ms_por_token(ref)
del ref
print(f"referencia completo: {ms_ref:.1f} ms/tok", flush=True)

resumen = []
for l in LISTAS:
    ruta = "/proj/vocab/qwen2.5.es29k.json" if l == "es29k" else l
    keep = sorted(json.load(open(ruta, encoding="utf-8"))["keep"])
    nombre = "es29k" if l == "es29k" else os.path.basename(l)[:-5]
    dst = f"{OUT}/qwen05-{nombre}.gguf"
    podar_gguf(ORIG, dst, keep)
    be = LlamaCppPodadoBackend(orig_path=ORIG, podado_path=dst)
    ms = ms_por_token(be._llm)
    tot = evaluar(be)
    fila = {"lista": nombre, "n": len(keep), "huella": huella(keep), "ms_tok": round(ms, 1),
            "mb": os.path.getsize(dst) // 2**20,
            "grupos": {g: {"ratio": round(100 * v[1] / v[0], 2), "tokens": v[2], "bytes_tx": v[1]} for g, v in tot.items()}}
    resumen.append(fila)
    print(json.dumps(fila, ensure_ascii=False), flush=True)
    del be
    os.remove(dst); os.remove(dst + ".keep.json")
json.dump({"ms_ref": ms_ref, "filas": resumen}, open("/out/podado_listas.json", "w"), indent=1)
