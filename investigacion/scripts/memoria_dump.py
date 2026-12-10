"""
Vuelca, con el modelo real, los ids de token y el top-64 de cada posición para los "flujos de usuario"
que usa la simulación de la memoria adaptativa (memoria_simular.py). El top-64 del modelo no depende de
la memoria (la memoria solo cambia la tabla de frecuencias), así que se calcula una sola vez.

Flujos: operativo, telemetria y tecnico (50 mensajes de dominio cada uno, en el orden de generación),
chat (35 mensajes escritos a mano), postcut (26 fragmentos de Wikipedia posteriores al corte) y wiki
(60 párrafos de Wikipedia, que no se parecen a un usuario y sirven de control).

Uso (dentro del contenedor, proyecto en /proj, caché de modelos en /app/.cache, salida en /out):
  python investigacion/scripts/memoria_dump.py /out/memoria_tops.json
"""
import glob, io, contextlib, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.llm_backend import LlamaCppPodadoBackend

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("LLM_THREADS", "4")
nb = json.load(open(os.path.join(HERE, "..", "..", "notebooks", "analisis_lossless_v2.ipynb"), encoding="utf-8"))
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    for i in (5, 9):
        exec("".join(nb["cells"][i]["source"]), ns)
flujos = {c: [t for _, cat, t in ns["DOM_CORPUS"] if cat == c] for c in ("operativo", "telemetria", "tecnico")}
cargar = lambda p: [t for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8"))]
flujos["chat"] = cargar("../datos/corpus_chat.json")
flujos["postcut"] = cargar("../../notebooks/corpus_postcutoff.json")
flujos["wiki"] = [t for t in cargar("../../notebooks/corpus_wikipedia.json") if 80 < len(t) < 600][:60]

orig = glob.glob("/app/.cache/huggingface/models--Qwen--Qwen2.5-0.5B-Instruct-GGUF/snapshots/*/qwen2.5-0.5b-instruct-q4_k_m.gguf")[0]
pod = "/app/.cache/podado/qwen2.5-0.5b-instruct-q4_k_m.es29k.d4b824be2008.gguf"
be = LlamaCppPodadoBackend(orig_path=orig, podado_path=pod)
from src.llm_backend import BLOCK_TOKENS
out = {"id_bits": be.vocab_size.bit_length(), "block": BLOCK_TOKENS, "flujos": {}}
t0 = time.time()
for nombre, textos in flujos.items():
    ids_l, tops_l = [], []
    for t in textos:
        ids = [i for tok, i in be.tokenize_with_ids(t) if tok]
        be.reset()
        tops, top = [], []
        for k, tid in enumerate(ids):
            if k % BLOCK_TOKENS == 0:
                top = be.start_block()
            tops.append([[i, lp] for i, lp in top])
            if (k + 1) % BLOCK_TOKENS and k + 1 < len(ids):
                top = be.advance(tid)
        ids_l.append(ids); tops_l.append(tops)
    out["flujos"][nombre] = {"textos": textos, "ids": ids_l, "tops": tops_l}
    print(f"{nombre}: {len(textos)} mensajes, {sum(map(len, ids_l))} tokens, {time.time() - t0:.0f} s", flush=True)
json.dump(out, open(sys.argv[1], "w"))
