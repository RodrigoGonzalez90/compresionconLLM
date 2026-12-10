"""
Fase 0: compromiso bits/velocidad por modelo.

Para cada GGUF y cada texto del corpus replica el camino del encoder (BOS + token a token)
y calcula:
  - bytes con el esquema actual por rank (rank_seguro + bits_de_rank + header de 7 bytes)
  - bytes ideales de un codificador aritmetico sobre el vocabulario completo (-log2 p)
  - bytes de un aritmetico realista: top-64 + escape (masa fuera del top-64 + id de 17-18 bits)
  - ms/token del forward (llm.eval de un token)

Uso (dentro del contenedor, con el proyecto montado en /proj):
  python bench/fase0.py nombre=ruta.gguf [nombre2=ruta2.gguf ...] --out resultados.json
"""
import argparse, json, math, os, sys, time, zlib
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np
from llama_cpp import Llama

from src.encoder.lm_encoder import bits_de_rank, rank_seguro

TOP_K = 64
HDR = 7  # 0x4C + crc32 + n_tokens
HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = [
    ("wiki",     os.path.join(HERE, "..", "..", "notebooks", "corpus_wikipedia.json")),
    ("postcut",  os.path.join(HERE, "..", "..", "notebooks", "corpus_postcutoff.json")),
    ("chat",     os.path.join(HERE, "../datos/corpus_chat.json")),
]


def load_corpus():
    items = []
    for grupo, path in CORPUS:
        for cat, _tipo, texto in json.load(open(path, encoding="utf-8")):
            items.append((grupo, cat, texto))
    return items


def row_stats(row, tok_id, id_bits, log2_v):
    arr = np.asarray(row, dtype=np.float32)
    m = float(arr.max())
    log_z = m + math.log(float(np.exp(arr - m).sum(dtype=np.float64)))
    idx = np.argpartition(arr, -TOP_K)[-TOP_K:]
    idx = idx[np.argsort(-arr[idx], kind="stable")]
    top = [(int(i), float(arr[i]) - log_z) for i in idx]
    lp_tok = float(arr[tok_id]) - log_z
    ideal_bits = -lp_tok / math.log(2)

    rank = next((r for r, (tid, _) in enumerate(top) if tid == tok_id), None)
    if rank is not None and not rank_seguro(top, rank):
        rank = None
    rank_bits = bits_de_rank(rank, id_bits)

    # aritmetico realista: top-64 con su prob; el resto comparte la masa de escape + id plano
    mass_top = sum(math.exp(lp) for _, lp in top)
    p_esc = max(1.0 - mass_top, 1e-4)
    in_top = any(tid == tok_id for tid, _ in top)
    if in_top:
        arit_bits = -(lp_tok) / math.log(2)
    else:
        arit_bits = -math.log2(p_esc) + id_bits
    return ideal_bits, rank_bits, arit_bits


def bench_model(name, path, items, threads):
    llm = Llama(model_path=path, n_ctx=512, n_threads=threads, n_threads_batch=threads,
                logits_all=True, verbose=False)
    n_vocab = llm.n_vocab()
    id_bits = n_vocab.bit_length()
    log2_v = math.log2(n_vocab)
    bos = llm.token_bos()
    agg = defaultdict(lambda: dict(orig=0, rank=0.0, ideal=0.0, arit=0.0, n=0, ntok=0))
    eval_t = 0.0
    eval_n = 0
    # calentamiento
    llm.reset(); llm.eval([bos]); llm.eval([bos])

    for grupo, cat, texto in items:
        ids = llm.tokenize(texto.encode("utf-8"), add_bos=False, special=False)
        if not ids or len(ids) > 440:
            continue
        orig = len(texto.encode("utf-8"))
        llm.reset()
        t = time.perf_counter(); llm.eval([bos]); eval_t += time.perf_counter() - t; eval_n += 1
        bits_rank = bits_ideal = bits_arit = 0.0
        for k, tid in enumerate(ids):
            ideal, rk, ar = row_stats(llm.scores[llm.n_tokens - 1], tid, id_bits, log2_v)
            bits_ideal += ideal; bits_rank += rk; bits_arit += ar
            if k + 1 < len(ids):
                t = time.perf_counter(); llm.eval([tid]); eval_t += time.perf_counter() - t; eval_n += 1
        # bytes por paquete (el esquema actual cae a raw si no gana)
        b_rank = min(HDR + math.ceil(bits_rank / 8), 1 + orig)
        b_ideal = HDR + math.ceil(bits_ideal / 8)
        b_arit = HDR + math.ceil(bits_arit / 8)
        for g in (grupo, "TODO"):
            a = agg[g]
            a["orig"] += orig; a["rank"] += b_rank; a["ideal"] += b_ideal; a["arit"] += b_arit
            a["n"] += 1; a["ntok"] += len(ids)
    res = {
        "modelo": name, "vocab": n_vocab, "threads": threads,
        "ms_por_token": 1000 * eval_t / max(eval_n, 1),
        "grupos": {},
    }
    for g, a in agg.items():
        res["grupos"][g] = {
            "mensajes": a["n"], "tokens": a["ntok"], "bytes_orig": a["orig"],
            "ratio_rank": a["rank"] / a["orig"],
            "ratio_arit_top64": a["arit"] / a["orig"],
            "ratio_ideal": a["ideal"] / a["orig"],
            "bytes_por_tok_rank": a["rank"] / a["ntok"],
            "bytes_por_tok_arit": a["arit"] / a["ntok"],
        }
    del llm
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modelos", nargs="+", help="nombre=ruta.gguf")
    ap.add_argument("--out", default=None)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--max", type=int, default=0, help="limitar mensajes por grupo (0=todos)")
    args = ap.parse_args()

    items = load_corpus()
    if args.max:
        cnt = defaultdict(int); keep = []
        for it in items:
            if cnt[it[0]] < args.max:
                keep.append(it); cnt[it[0]] += 1
        items = keep
    print(f"corpus: {len(items)} mensajes", flush=True)
    out = []
    for spec in args.modelos:
        name, path = spec.split("=", 1)
        r = bench_model(name, path, items, args.threads)
        out.append(r)
        t = r["grupos"]["TODO"]
        print(f"\n== {name}  vocab={r['vocab']}  {r['ms_por_token']:.1f} ms/tok", flush=True)
        for g, v in r["grupos"].items():
            print(f"  {g:8s} n={v['mensajes']:3d} tok={v['tokens']:5d}  "
                  f"rank {v['ratio_rank']*100:5.1f}%  arit-top64 {v['ratio_arit_top64']*100:5.1f}%  "
                  f"ideal {v['ratio_ideal']*100:5.1f}%", flush=True)
    if args.out:
        json.dump(out, open(args.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
