"""
A/B de tiempos controlado: alterna modelo completo y podado sobre los mismos mensajes y
reporta la mediana de ms/token de codificar (aritmético) y de decodificar, con varias repeticiones.
Evita el ruido de comparar corridas largas hechas en momentos distintos.

Uso: python investigacion/scripts/ab_tiempos.py ORIG.gguf PODADO.gguf [reps] [hilos_dec]
"""
import json, os, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppBackend, LlamaCppPodadoBackend
import llama_cpp

ORIG, POD = sys.argv[1], sys.argv[2]
REPS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
llama_cpp.Llama.from_pretrained = classmethod(lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=ORIG, **kw))
HERE = os.path.dirname(os.path.abspath(__file__))
chat = [t for _, _, t in json.load(open(os.path.join(HERE, "..", "datos", "corpus_chat.json"), encoding="utf-8"))]
wiki = [t for _, _, t in json.load(open(os.path.join(HERE, "..", "..", "notebooks", "corpus_wikipedia.json"), encoding="utf-8"))][:40]
textos = [t for t in chat if 40 < len(t) < 400][:12] + [t for t in wiki if 80 < len(t) < 400][:12]

os.environ["LLM_THREADS"] = "4"
modelos = {"completo": LlamaCppBackend("qwen2.5:0.5b"), "podado": LlamaCppPodadoBackend(ORIG, POD)}
res = {k: {"enc": [], "dec": [], "ntok": 0} for k in modelos}
for rep in range(REPS):
    for nombre, be in modelos.items():   # alterna dentro de cada repetición
        enc, dec = LMEncoder(be), LMDecoder(be)
        te = td = n = 0
        for t in textos:
            p = enc.comprimir(t, arit=True)
            d = dec.decodificar(p.datos)
            assert d.texto_reconstruido == t and d.crc_ok, (nombre, t[:40])
            te += p.encode_ms; td += d.decode_ms; n += p.n_tokens
        res[nombre]["enc"].append(te / n); res[nombre]["dec"].append(td / n); res[nombre]["ntok"] = n
        print(f"rep {rep} {nombre:8s} enc {te/n:6.1f} ms/tok  dec {td/n:6.1f} ms/tok  ({n} tokens)", flush=True)
for nombre, r in res.items():
    print(f"MEDIANA {nombre:8s} enc {statistics.median(r['enc']):.1f}  dec {statistics.median(r['dec']):.1f} ms/tok  tokens {r['ntok']}")
json.dump(res, open("/es/ab_tiempos.json", "w"), indent=1)
