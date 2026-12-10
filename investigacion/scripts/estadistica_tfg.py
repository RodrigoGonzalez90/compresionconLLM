"""
Estadística del TFG recalculada con una comparación justa para zstd+dict.

Datos: la tabla por mensaje que el notebook notebooks/analisis_lossless_v2.ipynb guarda en su salida
(368 mensajes: ratio de ahorro de LM, gzip-9, LZMA-9, zstd-22 y zstd+dict) más la ratio de zstd+dict
con validación cruzada en los 150 mensajes de dominio (resultados/zstd_dict_cv.json). Para los 218
mensajes de Wikipedia el diccionario de dominio se usa fuera de dominio, como en el notebook.

Reproduce los 12 contrastes del notebook con la corrección de Holm-Bonferroni y calcula los
porcentajes, intervalos y conteos que cita el documento.

Uso: python investigacion/scripts/zstd_dict_cv.py && python investigacion/scripts/estadistica_tfg.py
"""
import json, os, re
import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
nb = json.load(open(os.path.join(HERE, "..", "..", "notebooks", "analisis_lossless_v2.ipynb"), encoding="utf-8"))
cv = json.load(open(os.path.join(HERE, "..", "resultados", "zstd_dict_cv.json")))["zd_cv_por_mensaje"]

pat = re.compile(r"^\s*(\d+)\s+(\w+)\s+(\w+)\s+(\d+)B\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+(\w+)")
filas = {}
for c in nb["cells"]:
    for o in c.get("outputs", []):
        if o.get("output_type") == "stream":
            for line in "".join(o["text"]).splitlines():
                m = pat.match(line)
                if m:
                    filas[int(m[1])] = m.groups()
assert len(filas) == 368
R = [filas[i] for i in range(1, 369)]
size = np.array([r[1] for r in R])
cat = np.array([r[2] for r in R])
b = np.array([int(r[3]) for r in R], float)
llm, gz, lz, zs, zd_nb = (np.array([float(r[k]) for r in R]) for k in range(4, 9))
# El notebook ya calcula zstd+dict con validación cruzada: se comprueba contra el cálculo independiente
# de zstd_dict_cv.py (que no redondea) y se usan los valores de la tabla, como el resto de columnas.
assert np.abs(zd_nb[:150] - np.array(cv)).max() < 0.06, 'el notebook no usa la validación cruzada'
zd = zd_nb.copy()
assert all(r[9] == "OK" for r in R)


def boot(a, seed=42, n=2000):
    rng = np.random.default_rng(seed)
    s = rng.choice(a, size=(n, len(a)), replace=True).mean(axis=1)
    return float(a.mean()), float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))


out = {"n": 368, "metodos": {}}
print("== Media e IC95% (bootstrap) sobre 368 mensajes ==")
for nombre, v in (("LM", llm), ("zstd-22", zs), ("gzip-9", gz), ("LZMA-9", lz),
                  ("zstd+dict (validación cruzada)", zd)):
    m, lo, hi = boot(v)
    out["metodos"][nombre] = [m, lo, hi]
    print(f"  {nombre:45s} {m:+6.1f}%  [{lo:+.1f}%, {hi:+.1f}%]")

# victorias por mensaje entre los 5 métodos (zstd+dict con validación cruzada)
M = np.vstack([llm, gz, lz, zs, zd]).T
best = M.max(axis=1)
nombres = ["LM", "gzip-9", "LZMA-9", "zstd-22", "zstd+dict"]
gan = {n: int(((M[:, j] == best) & ((M == best[:, None]).sum(axis=1) == 1)).sum()) for j, n in enumerate(nombres)}
out["victorias"] = gan
print("\n== Mayor ratio por mensaje ==", gan)
pierde = [(c, nombres[int(np.argmax(M[i]))]) for i, c in enumerate(cat) if M[i, 0] < best[i]]
from collections import Counter
print("  mensajes donde el LM no gana:", len(pierde), dict(Counter(pierde)))
out["lm_no_gana"] = {f"{c}|{n}": k for (c, n), k in Counter(pierde).items()}

# Contrastes (12) con Holm
tests = []
for n, v in (("LZMA-9", lz), ("gzip-9", gz), ("zstd-22", zs), ("zstd+dict", zd)):
    tests.append((f"Spearman bytes vs ratio: {n}", stats.spearmanr(b, v).pvalue))
for n, v in (("zstd-22", zs), ("zstd+dict", zd), ("gzip-9", gz), ("LZMA-9", lz)):
    tests.append((f"Wilcoxon pareado: LM vs {n}", stats.wilcoxon(llm, v).pvalue))
tests.append(("Spearman bytes vs ratio: LM", stats.spearmanr(b, llm).pvalue))
tests.append(("Kruskal-Wallis: LM por dominio", stats.kruskal(*[llm[cat == c] for c in np.unique(cat)]).pvalue))
tests.append(("Kruskal-Wallis: LM por tamaño", stats.kruskal(*[llm[size == c] for c in np.unique(size)]).pvalue))
pre, post = llm[cat != "narrativo_postcut"], llm[cat == "narrativo_postcut"]
# H1 de la memorización: los mensajes anteriores al corte comprimen MEJOR que los posteriores (unilateral)
tests.append(("Mann-Whitney unilateral: antes > después del corte", stats.mannwhitneyu(pre, post, alternative="greater").pvalue))
orden = np.argsort([p for _, p in tests])
holm = np.zeros(len(tests)); prev = 0.0
for rank, i in enumerate(orden):
    prev = max(prev, min(1.0, tests[i][1] * (len(tests) - rank)))
    holm[i] = prev
print("\n== 12 contrastes (Holm-Bonferroni) ==")
out["contrastes"] = []
for (n, p), h in zip(tests, holm):
    print(f"  {n:45s} p={p:.3g}  p_Holm={h:.3g}")
    out["contrastes"].append([n, float(p), float(h)])
out["pre_post_bilateral_p"] = float(stats.mannwhitneyu(pre, post).pvalue)
out["pre_post"] = {"pre_n": int(len(pre)), "pre_media": float(pre.mean()), "post_n": int(len(post)), "post_media": float(post.mean())}
print(f"\n  antes del corte n={len(pre)} media {pre.mean():+.1f}%  |  después n={len(post)} media {post.mean():+.1f}%")

# Solo mensajes de dominio: LM frente a zstd+dict con validación cruzada
d = slice(0, 150)
w = stats.wilcoxon(llm[d], zd[d])
out["dominio_vs_zstd_dict"] = {"lm": float(llm[d].mean()), "zstd_dict_cv": float(zd[d].mean()),
                              "lm_gana": int((llm[d] > zd[d]).sum()), "wilcoxon_p": float(w.pvalue)}
print(f"\n== Solo dominio (150): LM {llm[d].mean():+.1f}% vs zstd+dict (CV) {zd[d].mean():+.1f}%, LM gana {int((llm[d] > zd[d]).sum())}/150, Wilcoxon p={w.pvalue:.3g}")

print("\n== Por dominio ==")
out["dominios"] = {}
for c in ("narrativo", "narrativo_postcut", "operativo", "tecnico", "telemetria"):
    k = cat == c
    m, lo, hi = boot(llm[k])
    out["dominios"][c] = {"n": int(k.sum()), "media": m, "ic": [lo, hi],
                          "vs_gzip_pp": float(llm[k].mean() - gz[k].mean()),
                          "vs_zstd_pp": float(llm[k].mean() - zs[k].mean()),
                          "zstd_dict_media": float(zd[k].mean()),
                          "vs_zstd_dict_pp": float(llm[k].mean() - zd[k].mean()),
                          "lm_gana_vs_zstd_dict": int((llm[k] > zd[k]).sum())}
    o = out["dominios"][c]
    print(f"  {c:18s} N={o['n']:3d} LM {m:+5.1f}% [{lo:+.1f}, {hi:+.1f}]  vs gzip {o['vs_gzip_pp']:+.1f}pp  vs zstd+dict {o['vs_zstd_dict_pp']:+.1f}pp  (zstd+dict {o['zstd_dict_media']:+.1f}%, LM gana {o['lm_gana_vs_zstd_dict']}/{o['n']})")
json.dump(out, open(os.path.join(HERE, "..", "resultados", "estadistica_tfg.json"), "w"), indent=1)
