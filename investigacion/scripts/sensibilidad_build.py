"""
Sensibilidad del aritmético a diferencias de cálculo entre dos nodos.

Mismo modelo (0,5B podado), mismo código, distinto binario de llama.cpp. Dos modos:

  dump ETIQUETA SALIDA.json
      Comprime el corpus con el aritmético y guarda, por mensaje: el paquete, los ids de los
      tokens y el top-64 (id, logprob) que vio el codificador en cada posición.

  decode ENTRADA.json ETIQUETA SALIDA.json
      Decodifica con ESTE binario los paquetes que generó otro y cuenta cuántos fallan.

Uso (dentro del contenedor, proyecto en /proj, caché de modelos en /app/.cache, salida en /out):
  python investigacion/scripts/sensibilidad_build.py dump nativo /out/dump_nativo.json
  python investigacion/scripts/sensibilidad_build.py decode /out/dump_nativo.json generico /out/dec_generico.json
Variable LLM_THREADS: hilos (por defecto 4).
"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import llama_cpp

from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppPodadoBackend

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("LLM_THREADS", "4")


def corpus():
    items = []
    for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"),
                 ("postcut", "../../notebooks/corpus_postcutoff.json"),
                 ("chat", "../datos/corpus_chat.json")]:
        items += [(g, t) for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8"))]
    chat = [t for g, t in items if g == "chat"]
    post = [t for g, t in items if g == "postcut" and 80 < len(t) < 400][:12]
    wiki = [t for g, t in items if g == "wiki" and 80 < len(t) < 400][:12]
    return chat + post + wiki


def backend():
    orig = glob.glob("/app/.cache/huggingface/models--Qwen--Qwen2.5-0.5B-Instruct-GGUF/snapshots/*/"
                     "qwen2.5-0.5b-instruct-q4_k_m.gguf")[0]
    pod = "/app/.cache/podado/qwen2.5-0.5b-instruct-q4_k_m.es29k.d4b824be2008.gguf"
    return LlamaCppPodadoBackend(orig_path=orig, podado_path=pod)


modo = sys.argv[1]
if modo == "dump":
    etiqueta, salida = sys.argv[2:4]
    be = backend()
    enc = LMEncoder(be)
    rec = []
    sb, adv = be.start_block, be.advance

    def sb2():
        t = sb(); rec.append(t); return t

    def adv2(i):
        t = adv(i); rec.append(t); return t

    be.start_block, be.advance = sb2, adv2
    textos = corpus()
    out = {"etiqueta": etiqueta, "llama_cpp": llama_cpp.__version__, "hilos": os.environ["LLM_THREADS"],
           "id_bits": be.vocab_size.bit_length(), "textos": textos, "paquetes": [], "ids": [], "tops": []}
    t0 = time.time()
    for n, t in enumerate(textos, 1):
        rec.clear()
        p = enc.comprimir(t, arit=True)
        ids = [i for _, i in be.tokenize_with_ids(t)]
        assert len(rec) == len(ids), (len(rec), len(ids))
        out["paquetes"].append(p.datos.hex())
        out["ids"].append(ids)
        out["tops"].append([[[i, lp] for i, lp in top] for top in rec])
        if n % 10 == 0:
            print(f"[{etiqueta}] {n}/{len(textos)} mensajes, {time.time() - t0:.0f} s", flush=True)
    json.dump(out, open(salida, "w"))
    print(f"[{etiqueta}] listo: {sum(len(i) for i in out['ids'])} tokens, {time.time() - t0:.0f} s", flush=True)

elif modo == "decode":
    entrada, etiqueta, salida = sys.argv[2:5]
    src = json.load(open(entrada))
    be = backend()
    dec = LMDecoder(be)
    detalle, t0 = [], time.time()
    for n, (texto, h) in enumerate(zip(src["textos"], src["paquetes"]), 1):
        try:
            d = dec.decodificar(bytes.fromhex(h))
            ok = d.texto_reconstruido == texto
            detalle.append({"i": n - 1, "ok": bool(ok), "crc_ok": bool(d.crc_ok)})
        except Exception as e:  # un decodificador desincronizado puede fallar de cualquier forma
            detalle.append({"i": n - 1, "ok": False, "crc_ok": False, "error": type(e).__name__})
        if n % 10 == 0:
            print(f"[{etiqueta}] {n}/{len(src['textos'])} decodificados, {time.time() - t0:.0f} s", flush=True)
    res = {"emisor": src["etiqueta"], "receptor": etiqueta, "mensajes": len(detalle),
           "fallos": sum(not d["ok"] for d in detalle),
           "crc_detecta": sum((not d["ok"]) and (not d["crc_ok"]) for d in detalle),
           "crc_no_detecta": sum((not d["ok"]) and d["crc_ok"] for d in detalle),
           "detalle": detalle}
    json.dump(res, open(salida, "w"), indent=1)
    print(f"[{etiqueta}] emisor {src['etiqueta']}: {res['fallos']} fallos de {res['mensajes']}", flush=True)
