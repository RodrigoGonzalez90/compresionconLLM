"""
Experimento: ¿cuánto cuesta recortar la tabla del aritmético a los K tokens más probables?

Con los logits reales del modelo, para cada token del corpus calcula los bits EXACTOS que pagaría el
codificador aritmético con distintos K (misma función que usa el sistema: src.arith.freqs_from_top, tabla
de 65.536, escape + id uniforme) y los compara con la cota ideal (−log2 p con el softmax completo).
No codifica ni decodifica: mide el costo analítico, que coincide con el tamaño real salvo ~2 bits por
mensaje del cierre del codificador (ver tests/test_topk_costos.py).

Mide por K:
  - bits por token y exceso sobre la cota ideal (%)
  - fracción de tokens que caen fuera del top-K (pagan escape + id)
  - parte del costo total que se va en escapes
  - cobertura media del top-K (masa de probabilidad que contiene)

Uso (dentro del contenedor, proyecto en /proj, volumen de caché en /app/.cache):
  python investigacion/scripts/experimento_topk.py NOMBRE MODELO ORIG.gguf [podado] [--csv corpus.csv]
         [--ks 16 32 64 128 256 512 1024] [--max-textos 400]
    MODELO: clave de GGUF_MODELS (p. ej. qwen2.5:0.5b); 'podado' aplica vocab/qwen2.5.es29k.json
    --csv:  CSV con columna `texto` (y opcional `estrato`). Si no se pasa, usa los corpus del proyecto
            (Wikipedia, posterior al corte y chat). Para la tesina: SOLO la partición de desarrollo.
Salida: investigacion/resultados/topk_NOMBRE.json y una tabla por pantalla.
"""
import argparse
import collections
import csv
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from src.arith import TOTAL, freqs_from_top  # noqa: E402

LN2 = math.log(2)
KS_DEFECTO = [16, 32, 64, 128, 256, 512, 1024]


def costos_fila(arr, tok, ks, id_bits):
    """Logits de una posición y token real → (bits ideales, {K: (bits, fue_escape, cobertura)}).

    Reproduce el cálculo de LlamaCppBackend._row_top y de src.arith.encode_token para cada K.
    """
    arr = np.asarray(arr, dtype=np.float32)
    kmax = min(max(ks), len(arr))
    m = float(arr.max())
    log_z = m + float(np.log(np.exp(arr - m).sum(dtype=np.float64)))
    ideal = -(float(arr[tok]) - log_z) / LN2
    idx = np.argpartition(arr, -kmax)[-kmax:]
    idx = idx[np.argsort(-arr[idx], kind="stable")]
    ids = [int(i) for i in idx]
    lps = [float(arr[i]) - log_z for i in idx]
    rank = ids.index(tok) if tok in ids else None
    out = {}
    for K in ks:
        K = min(K, kmax)
        top = list(zip(ids[:K], lps[:K]))
        f, fe = freqs_from_top(top)
        cobertura = sum(math.exp(lp) for lp in lps[:K])
        if rank is not None and rank < K:
            out[K] = (-math.log2(f[rank] / TOTAL), False, cobertura)
        else:
            out[K] = (-math.log2(fe / TOTAL) + id_bits, True, cobertura)
    return ideal, out


def acumular(tabla, grupo, ideal, por_k):
    g = tabla[grupo]
    g["tokens"] += 1
    g["ideal_bits"] += ideal
    for K, (bits, esc, cob) in por_k.items():
        r = g["k"][K]
        r["bits"] += bits
        r["cobertura"] += cob
        if esc:
            r["escapes"] += 1
            r["bits_escape"] += bits


def nueva_tabla(ks):
    return collections.defaultdict(lambda: {
        "tokens": 0, "ideal_bits": 0.0,
        "k": {K: {"bits": 0.0, "escapes": 0, "bits_escape": 0.0, "cobertura": 0.0} for K in ks}})


def resumen(tabla, ks):
    res = {}
    for g, v in tabla.items():
        n = v["tokens"]
        res[g] = {"tokens": n, "bits_por_token_ideal": v["ideal_bits"] / n, "k": {}}
        for K in ks:
            r = v["k"][K]
            res[g]["k"][K] = {
                "bits_por_token": r["bits"] / n,
                "exceso_sobre_ideal_pct": 100 * (r["bits"] / v["ideal_bits"] - 1),
                "fuera_del_topk_pct": 100 * r["escapes"] / n,
                "bits_en_escapes_pct": 100 * r["bits_escape"] / r["bits"] if r["bits"] else 0.0,
                "cobertura_media_pct": 100 * r["cobertura"] / n,
            }
    return res


def imprimir(res, ks):
    for g, v in res.items():
        print(f"\n== {g}: {v['tokens']} tokens · cota ideal {v['bits_por_token_ideal']:.3f} bits/token")
        print(f"{'K':>6} {'bits/tok':>9} {'exceso %':>9} {'fuera %':>8} {'bits en escape %':>17} {'cobertura %':>12}")
        for K in ks:
            r = v["k"][K]
            print(f"{K:>6} {r['bits_por_token']:>9.3f} {r['exceso_sobre_ideal_pct']:>9.2f} {r['fuera_del_topk_pct']:>8.2f} "
                  f"{r['bits_en_escapes_pct']:>17.1f} {r['cobertura_media_pct']:>12.2f}")


def cargar_textos(args):
    if args.csv:
        filas = list(csv.DictReader(open(args.csv, encoding="utf-8", newline="")))
        return [(f.get("estrato") or "todos", f["texto"]) for f in filas]
    items = []
    for g, p in [("wiki", "../../notebooks/corpus_wikipedia.json"),
                 ("postcut", "../../notebooks/corpus_postcutoff.json"),
                 ("chat", "../datos/corpus_chat.json")]:
        items += [(g, t) for _, _, t in json.load(open(os.path.join(HERE, p), encoding="utf-8"))]
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nombre")
    ap.add_argument("modelo")
    ap.add_argument("gguf")
    ap.add_argument("opciones", nargs="*", help="'podado' para usar el vocabulario podado")
    ap.add_argument("--csv")
    ap.add_argument("--ks", type=int, nargs="*", default=KS_DEFECTO)
    ap.add_argument("--max-textos", type=int, default=400, help="tope de textos por grupo")
    args = ap.parse_args()
    ks = sorted(set(args.ks))
    podado = "podado" in args.opciones
    os.environ.setdefault("LLM_THREADS", "4")

    import llama_cpp
    from src.llm_backend import BLOCK_TOKENS, LlamaCppBackend, LlamaCppPodadoBackend

    if podado:
        from src.vocab_prune import asegurar_podado
        pod = asegurar_podado(args.gguf, os.path.join(HERE, "..", "..", "vocab", "qwen2.5.es29k.json"),
                              "/app/.cache/podado")
        be = LlamaCppPodadoBackend(orig_path=args.gguf, podado_path=pod)
    else:
        llama_cpp.Llama.from_pretrained = classmethod(
            lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=args.gguf, **kw))
        be = LlamaCppBackend(args.modelo)
    id_bits = be.vocab_size.bit_length()
    print(f"[{args.nombre}] vocab {be.vocab_size}, id_bits {id_bits}, K = {ks}", flush=True)

    llm = be._llm
    tabla, por_grupo = nueva_tabla(ks), collections.Counter()
    for g, texto in cargar_textos(args):
        if por_grupo[g] >= args.max_textos:
            continue
        ids = [i for _, i in be.tokenize_with_ids(texto)]
        if not ids or len(ids) >= BLOCK_TOKENS:
            continue
        por_grupo[g] += 1
        be.reset()
        llm.eval([be._bos])
        for k, tok in enumerate(ids):
            row = llm.scores[llm.n_tokens - 1]
            ideal, por_k = costos_fila(row, tok, ks, id_bits)
            acumular(tabla, g, ideal, por_k)
            acumular(tabla, "TODOS", ideal, por_k)
            if k + 1 < len(ids):
                llm.eval([tok])
        if sum(por_grupo.values()) % 25 == 0:
            print(f"  {sum(por_grupo.values())} textos", flush=True)

    res = resumen(tabla, ks)
    imprimir(res, ks)
    salida = os.path.join(HERE, "..", "resultados", f"topk_{args.nombre}.json")
    json.dump({"nombre": args.nombre, "modelo": args.modelo, "podado": podado, "vocab": be.vocab_size,
               "id_bits": id_bits, "ks": ks, "textos_por_grupo": dict(por_grupo), "resultados": res},
              open(salida, "w", encoding="utf-8"), indent=1)
    print("\nescrito", os.path.normpath(salida))


if __name__ == "__main__":
    main()
