"""
Evalúa UNA configuración (modelo + vocabulario completo o podado) con una metodología única,
para poder compararlas en igualdad de condiciones.

Mide:
  - ms/token del forward (mejor de 4 bucles de 100 tokens, 4 hilos)
  - ms/token de punta a punta (codificar y decodificar, mediana de 3 repeticiones, 24 mensajes,
    verificando que el texto vuelve exacto)
  - bytes transmitidos con aritmético sobre el corpus del proyecto (codificar, sin decodificar)

Uso (dentro del contenedor, proyecto en /proj, volumen de caché en /app/.cache):
  python investigacion/scripts/evaluar_config.py NOMBRE MODELO ORIG.gguf [podado] [--salida DIR]
    MODELO: clave de GGUF_MODELS (p. ej. qwen2.5:0.5b); 'podado' aplica vocab/qwen2.5.es29k.json
"""
import collections, json, os, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import llama_cpp

from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppBackend, LlamaCppPodadoBackend

nombre, modelo, orig = sys.argv[1:4]
podado = "podado" in sys.argv[4:]
HERE = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(HERE, "..", "resultados")
os.environ["LLM_THREADS"] = "4"

if podado:
    from src.vocab_prune import asegurar_podado
    pod_path = asegurar_podado(orig, os.path.join(HERE, "..", "..", "vocab", "qwen2.5.es29k.json"),
                               "/app/.cache/podado")
    be = LlamaCppPodadoBackend(orig_path=orig, podado_path=pod_path)
else:
    llama_cpp.Llama.from_pretrained = classmethod(
        lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=orig, **kw))
    be = LlamaCppBackend(modelo)
print(f"[{nombre}] vocab {be.vocab_size}", flush=True)

# ── corpus ────────────────────────────────────────────────────────────────────
items = []
for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"),
             ("postcut", "../../notebooks/corpus_postcutoff.json"),
             ("chat", "../datos/corpus_chat.json")]:
    items += [(g, t) for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8"))]
chat = [t for g, t in items if g == "chat" and 40 < len(t) < 400][:12]
wiki = [t for g, t in items if g == "wiki" and 80 < len(t) < 400][:12]
textos_ab = chat + wiki

# ── 1. forward puro ───────────────────────────────────────────────────────────
llm = be._llm
mejor = 1e9
for _ in range(4):
    llm.reset(); llm.eval([be._bos])
    t = time.perf_counter()
    for i in range(100):
        llm.eval([200 + i])
    mejor = min(mejor, 1000 * (time.perf_counter() - t) / 100)
print(f"[{nombre}] forward {mejor:.1f} ms/tok", flush=True)

# ── 2. punta a punta (codificar + decodificar) ────────────────────────────────
enc, dec = LMEncoder(be), LMDecoder(be)
enc_t, dec_t, ntok = [], [], 0
for rep in range(3):
    te = td = n = 0
    for t in textos_ab:
        p = enc.comprimir(t, arit=True)
        d = dec.decodificar(p.datos)
        assert d.texto_reconstruido == t and d.crc_ok, (nombre, t[:40])
        te += p.encode_ms; td += d.decode_ms; n += p.n_tokens
    enc_t.append(te / n); dec_t.append(td / n); ntok = n
print(f"[{nombre}] enc {statistics.median(enc_t):.1f}  dec {statistics.median(dec_t):.1f} ms/tok", flush=True)

# ── 3. compresión sobre el corpus del proyecto ────────────────────────────────
tot = collections.defaultdict(lambda: [0, 0, 0])
for g, t in items:
    p = enc.comprimir(t, arit=True)
    s = tot[g]; s[0] += p.bytes_originales; s[1] += p.bytes_transmitidos; s[2] += p.n_tokens
res = {
    "nombre": nombre, "modelo": modelo, "podado": podado, "vocab": be.vocab_size,
    "ms_forward": mejor,
    "ms_codificar": enc_t, "ms_decodificar": dec_t, "tokens_ab": ntok,
    "grupos": {g: {"bytes_orig": v[0], "bytes_arit": v[1], "tokens": v[2],
                   "ratio_pct": 100 * v[1] / v[0]} for g, v in tot.items()},
}
json.dump(res, open(os.path.join(SALIDA, f"config_{nombre}.json"), "w", encoding="utf-8"), indent=1)
print(f"[{nombre}] " + "  ".join(f"{g} {v['ratio_pct']:.1f}%" for g, v in res["grupos"].items()), flush=True)
