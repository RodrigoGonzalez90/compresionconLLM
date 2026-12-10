"""
Barrido de poda por frecuencia: para cada N conserva los N tokens más usados en una muestra
de español (+ 256 bytes + especiales), genera el GGUF podado, y mide
  - ms/token (bucle de eval, mejor de varias repeticiones, junto al modelo completo)
  - compresión con aritmético sobre el corpus del proyecto (hold-out: no se usó para elegir)
  - inflación de tokens (tokens que genera el texto vs el tokenizador original)

Uso (contenedor, proyecto en /proj, muestra en /es/muestra_es.json, gguf en /app/.cache):
  PYTHONPATH=/tmp/pk python bench/podado_sweep.py ORIG.gguf 24000 32000 48000
"""
import collections, glob, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np
from llama_cpp import Llama

from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppPodadoBackend
from src.vocab_prune import TT_CONTROL, TT_USER, huella, podar_gguf, token_bytes

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = sys.argv[1]
NS = [int(x) for x in sys.argv[2:]]
OUT = "/app/.cache/podado"
os.makedirs(OUT, exist_ok=True)
CHAT_PESO = 20   # la muestra conversacional es chica: pesa más al contar frecuencias

# ── 1. frecuencias de tokens ──────────────────────────────────────────────────
from gguf import GGUFReader
r = GGUFReader(ORIG)
ttype = [int(x) for x in r.fields["tokenizer.ggml.token_type"].contents()]
tokens = r.fields["tokenizer.ggml.tokens"].contents()
tok = Llama(model_path=ORIG, vocab_only=True, verbose=False)
muestra = json.load(open("/es/muestra_es.json", encoding="utf-8"))
cnt = collections.Counter()
t0 = time.time()
for grupo, peso in (("wiki", 1), ("chat", CHAT_PESO)):
    for t in muestra[grupo]:
        for i in tok.tokenize(t.encode("utf-8"), add_bos=False, special=False):
            cnt[i] += peso
total = sum(cnt.values())
print(f"muestra: {total} tokens ponderados, {len(cnt)} distintos, {time.time()-t0:.0f}s", flush=True)

obligatorios = {i for i, tt in enumerate(ttype) if tt in (TT_CONTROL, TT_USER)}
obligatorios |= {i for i, s in enumerate(tokens) if (b := token_bytes(s)) is not None and len(b) == 1}
orden = [i for i, _ in cnt.most_common() if i not in obligatorios]


def keep_top(n):
    return sorted(obligatorios | set(orden[: max(0, n - len(obligatorios))]))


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
for n in NS:
    keep = keep_top(n)
    dst = f"{OUT}/qwen05-top{n}.gguf"
    podar_gguf(ORIG, dst, keep)
    cobertura = sum(cnt[i] for i in keep) / total
    be = LlamaCppPodadoBackend(orig_path=ORIG, podado_path=dst)
    ms = ms_por_token(be._llm)
    tot = evaluar(be)
    fila = {"n": len(keep), "huella": huella(keep), "cobertura_muestra": round(100 * cobertura, 2),
            "ms_tok": round(ms, 1), "mb": os.path.getsize(dst) // 2**20,
            "grupos": {g: {"ratio": round(100 * v[1] / v[0], 1), "tokens": v[2]} for g, v in tot.items()}}
    resumen.append(fila)
    print(json.dumps(fila, ensure_ascii=False), flush=True)
    del be
json.dump({"ms_ref": ms_ref, "filas": resumen}, open("/es/sweep.json", "w"), indent=1)
