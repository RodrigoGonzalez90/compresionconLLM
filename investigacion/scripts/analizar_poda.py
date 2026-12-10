"""
Analiza listas de vocabulario podado con los conteos de contar_tokens.py (sin cargar el modelo).

Para cada lista candidata mide, sobre textos HOLD-OUT (que no se usaron para elegirla):
  cobertura   % de los tokens del texto que están conservados
  inflacion   tokens finales / tokens originales al re-expresar los podados, con dos reglas:
                voraz  = prefijo conservado más largo (lo que hace hoy LlamaCppPodadoBackend)
                fusion = deshacer las fusiones BPE hasta llegar a tokens conservados
Más: cuántos tokens de es29k son ruido (poco frecuentes en el corpus grande) y cuántos
frecuentes le faltan, y cómo crece la lista "todo lo visto" con más datos (convergencia).

Uso: python analizar_poda.py            → imprime y guarda resultados/poda_analisis_corpus.json
"""
import glob, json, os, sys
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI); sys.path.insert(0, os.path.join(AQUI, "..", ".."))
from tokenizador_rapido import DATOS, construir
from src.vocab_prune import TT_CONTROL, TT_USER, token_bytes

TOK, V = construir()
TOKENS, TTYPE = V["tokens"], V["token_type"]
N = len(TOKENS)
CONT = os.path.join(DATOS, "conteos")
RES = os.path.join(AQUI, "..", "resultados")

# ── conteos ───────────────────────────────────────────────────────────────────
wikis = sorted(glob.glob(os.path.join(CONT, "wiki_*.npy")))
wiki_fit = sum(np.load(f) for f in wikis[:-1])           # shards 0..11
wiki_hold = np.load(wikis[-1])                            # shard 12
opus_fit, opus_hold = np.load(os.path.join(CONT, "opus_fit.npy")), np.load(os.path.join(CONT, "opus_hold.npy"))

# corpus de evaluación del proyecto (253 textos; no se usan para elegir)
def textos(p):
    return [t for _, _, t in json.load(open(os.path.join(AQUI, p), encoding="utf-8"))]
EVAL = {"eval_wiki": textos("../../notebooks/corpus_wikipedia.json"),
        "eval_postcut": textos("../../notebooks/corpus_postcutoff.json"),
        "eval_chat": textos("../datos/corpus_chat.json")}
eval_cnt = {}
for g, ts in EVAL.items():
    c = np.zeros(N, dtype=np.int64)
    for e in TOK.encode_batch(ts, add_special_tokens=False):
        c += np.bincount(e.ids, minlength=N)
    eval_cnt[g] = c
HOLD = {"wiki_hold": wiki_hold, "opus_hold": opus_hold, **eval_cnt}

# ── tokens obligatorios y bytes ───────────────────────────────────────────────
bytes_de = [token_bytes(s) for s in TOKENS]
obligatorios = {i for i, tt in enumerate(TTYPE) if tt in (TT_CONTROL, TT_USER)}
obligatorios |= {i for i, b in enumerate(bytes_de) if b is not None and len(b) == 1}
validos = np.array([b is not None and TTYPE[i] not in (5,) for i, b in enumerate(bytes_de)])

# fusiones: token → (izq, der), la primera (menor rank) que lo produce
idx_de = {s: i for i, s in enumerate(TOKENS)}
partes = {}
for m in V["merges"]:
    a, b = m.split(" ", 1)
    t = idx_de.get(a + b)
    if t is not None and t not in partes and a in idx_de and b in idx_de:
        partes[t] = (idx_de[a], idx_de[b])


def inflacion_tabla(keep_set, ids_a_evaluar):
    """tokens que ocupa cada token original tras re-expresarlo (1 si se conserva)."""
    por_bytes = {bytes_de[i]: i for i in keep_set if bytes_de[i]}
    maxlen = max(len(b) for b in por_bytes)
    voraz = np.ones(N, dtype=np.int64); fusion = np.ones(N, dtype=np.int64)

    def n_fusion(t):
        if t in keep_set or t not in partes:
            return 1 if t in keep_set else None
        a, b = partes[t]
        na, nb = n_fusion(a), n_fusion(b)
        return None if na is None or nb is None else na + nb

    for t in ids_a_evaluar:
        if t in keep_set or bytes_de[t] is None:
            continue
        b, pos, n = bytes_de[t], 0, 0
        while pos < len(b):
            for L in range(min(maxlen, len(b) - pos), 0, -1):
                if b[pos:pos + L] in por_bytes:
                    pos += L; n += 1; break
        voraz[t] = n
        f = n_fusion(t)
        fusion[t] = f if f is not None else n   # si la cadena de fusiones no llega, cae al voraz
    return voraz, fusion


def evaluar(keep):
    ks = set(int(i) for i in keep)
    mask = np.zeros(N, dtype=bool); mask[list(ks)] = True
    visto = np.zeros(N, dtype=bool)
    for c in HOLD.values():
        visto |= c > 0
    voraz, fusion = inflacion_tabla(ks, np.nonzero(visto & ~mask)[0].tolist())
    out = {}
    for g, c in HOLD.items():
        tot = c.sum()
        out[g] = {"cobertura": round(100 * c[mask].sum() / tot, 3),
                  "infl_voraz": round(float((c * voraz).sum() / tot), 4),
                  "infl_fusion": round(float((c * fusion).sum() / tot), 4)}
    return out


# ── candidatos ────────────────────────────────────────────────────────────────
def keep_top(score, n):
    orden = [int(i) for i in np.argsort(-score, kind="stable") if validos[i] and int(i) not in obligatorios]
    return sorted(obligatorios | set(orden[:max(0, n - len(obligatorios))]))


def score_mezcla(alfa):                       # alfa = peso del conversacional (OPUS)
    pw = wiki_fit / wiki_fit.sum(); po = opus_fit / opus_fit.sum()
    return (1 - alfa) * pw + alfa * po


actual = json.load(open(os.path.join(AQUI, "..", "..", "vocab", "qwen2.5.es29k.json"), encoding="utf-8"))["keep"]
res = {"corpus": {"wiki_fit_Mtok": round(wiki_fit.sum() / 1e6, 1), "wiki_hold_Mtok": round(wiki_hold.sum() / 1e6, 1),
                  "opus_fit_Mtok": round(opus_fit.sum() / 1e6, 1), "opus_hold_Mtok": round(opus_hold.sum() / 1e6, 1)},
       "listas": {}}
res["listas"]["es29k_actual"] = {"n": len(actual), **evaluar(actual)}
for alfa in (0.5,):
    for n in (16000, 20000, 24000, 29668, 32000, 40000, 48000):
        k = keep_top(score_mezcla(alfa), n)
        res["listas"][f"mezcla{alfa}_top{n}"] = {"n": len(k), **evaluar(k)}
        os.makedirs(os.path.join(DATOS, "listas"), exist_ok=True)   # para probarlas con el modelo
        json.dump({"keep": k}, open(os.path.join(DATOS, "listas", f"mezcla_{n}.json"), "w"))
# solo Wikipedia / solo OPUS, mismo N que el actual: ¿cuánto pesa la mezcla?
for nombre, sc in (("solo_wiki", wiki_fit / wiki_fit.sum()), ("solo_opus", opus_fit / opus_fit.sum())):
    k = keep_top(sc, 29668)
    res["listas"][f"{nombre}_top29668"] = {"n": len(k), **evaluar(k)}

# ── diagnóstico de es29k ──────────────────────────────────────────────────────
act = np.zeros(N, dtype=bool); act[actual] = True
big = wiki_fit + opus_fit
tot = big.sum()
frec_act = big[act & ~np.isin(np.arange(N), list(obligatorios))]
res["diagnostico_es29k"] = {
    "no_obligatorios": int(len(frec_act)),
    "con_menos_de_100_apariciones_en_corpus_grande": int((frec_act < 100).sum()),
    "con_menos_de_1000": int((frec_act < 1000).sum()),
    "ppm_de_los_tokens_poco_frecuentes(<1000)": round(1e6 * frec_act[frec_act < 1000].sum() / tot, 2),
    "frecuentes_que_faltan(>=1e-7 de masa y no estan)": int(((big / tot >= 1e-7) & ~act & validos).sum()),
    "masa_ppm_de_los_que_faltan": round(1e6 * big[~act & validos & (big / tot >= 1e-7)].sum() / tot, 1),
}

# ── convergencia de la lista "todo lo visto" ──────────────────────────────────
conv, acum = [], np.zeros(N, dtype=np.int64)
for k, f in enumerate(wikis[:-1], 1):
    acum += np.load(f)
    conv.append({"shards": k, "Mtok": round(acum.sum() / 1e6, 1), "distintos_vistos": int((acum > 0).sum()),
                 "con_>=5": int((acum >= 5).sum()), "con_>=100": int((acum >= 100).sum())})
res["convergencia_wiki"] = conv

os.makedirs(RES, exist_ok=True)
json.dump(res, open(os.path.join(RES, "poda_analisis_corpus.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps(res["corpus"]))
print(f"{'lista':24s} {'n':>6s} | " + " | ".join(f"{g}: cob / voraz / fusion" for g in HOLD))
for nombre, r in res["listas"].items():
    print(f"{nombre:24s} {r['n']:6d} | " + " | ".join(
        f"{r[g]['cobertura']:7.3f} {r[g]['infl_voraz']:.4f} {r[g]['infl_fusion']:.4f}" for g in HOLD))
print(json.dumps(res["diagnostico_es29k"], indent=1))
for c in conv:
    print(c)
