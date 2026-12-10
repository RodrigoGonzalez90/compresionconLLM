"""
Round-trip real: codifica el corpus con el esquema rank y con el aritmético y decodifica
con OTRA instancia del modelo (otro numero de hilos), como lo haria un segundo nodo.
Uso (contenedor, proyecto en /proj): python bench/e2e_arit.py [ruta.gguf]
"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import llama_cpp
from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.sync import Sincronizador  # noqa: F401  (solo para verificar que importa)

path = sys.argv[1] if len(sys.argv) > 1 else glob.glob(
    "/app/.cache/huggingface/models--Qwen--Qwen2.5-1.5B-Instruct-GGUF/snapshots/*/qwen2.5-1.5b-instruct-q4_k_m.gguf")[0]
llama_cpp.Llama.from_pretrained = classmethod(lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=path, **kw))
from src.llm_backend import LlamaCppBackend, LlamaCppPodadoBackend

PODADO = os.environ.get("PODADO")  # ruta del GGUF podado (con .keep.json); path = GGUF original


def nuevo_backend():
    if PODADO:
        return LlamaCppPodadoBackend(orig_path=path, podado_path=PODADO)
    return LlamaCppBackend("qwen2.5:1.5b")


os.environ["LLM_THREADS"] = "4"; be_enc = nuevo_backend()
os.environ["LLM_THREADS"] = "1"; be_dec = nuevo_backend()
print("vocab", be_enc.vocab_size, "podado" if PODADO else "completo", flush=True)
enc, dec = LMEncoder(be_enc), LMDecoder(be_dec)

here = os.path.dirname(os.path.abspath(__file__))
items = []
for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"), ("postcut", "../../notebooks/corpus_postcutoff.json"), ("chat", "../datos/corpus_chat.json")]:
    items += [(g, t) for _, _, t in json.load(open(os.path.join(here, p), encoding="utf-8"))]
extra = ["", "a", "ñandú 日本語 🙂 ÁÉÍ", "x" * 40, "Hola. " * 120]   # bordes: vacio, 1 char, unicode/OOV, repeticion, >1 bloque
items += [("borde", t) for t in extra]

tot = {}
fallos = 0
t0 = time.time()
for g, t in items:
    r = enc.comprimir(t, arit=False)
    a = enc.comprimir(t, arit=True)
    d = dec.decodificar(a.datos)
    ok = d.texto_reconstruido == t and (d.crc_ok or a.modo == "raw")
    if not ok:
        fallos += 1
        print("FALLO", g, repr(t[:60]), "modo", a.modo, d.modo, flush=True)
    s = tot.setdefault(g, [0, 0, 0, 0])
    s[0] += a.bytes_originales; s[1] += r.bytes_transmitidos; s[2] += a.bytes_transmitidos; s[3] += 1
print(f"\n{len(items)} mensajes, fallos={fallos}, {time.time()-t0:.0f}s  (enc 4 hilos / dec 1 hilo, instancias distintas)")
print(f"{'grupo':8s} {'n':>4s} {'orig':>7s} {'rank':>7s} {'arit':>7s}  rank%  arit%  ahorro")
for g, (o, r, a, n) in tot.items():
    print(f"{g:8s} {n:4d} {o:7d} {r:7d} {a:7d} {100*r/o:6.1f} {100*a/o:6.1f} {100*(r-a)/r:6.1f}%")
sys.exit(1 if fallos else 0)
