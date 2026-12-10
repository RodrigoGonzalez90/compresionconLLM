"""
Control justo para zstd con diccionario de dominio.

El notebook notebooks/analisis_lossless_v2.ipynb entrena el diccionario zstd con los 150 mensajes de
dominio y luego comprime esos mismos 150 mensajes: el diccionario ya vio los datos de prueba. Este
script repite la comparación con validación cruzada de 5 particiones: para cada partición el
diccionario se entrena con 120 mensajes y se evalúa con los 30 restantes.

Los mensajes de dominio se regeneran ejecutando la celda del notebook que los crea (semilla 42).
La ratio del esquema LM por mensaje se lee de la salida guardada del notebook (tabla de la celda de envío).

Uso (desde la raíz del proyecto, con zstandard, scipy y numpy instalados):
  python investigacion/scripts/zstd_dict_cv.py
"""
import json, os, random, re, statistics as st, sys
import numpy as np
import zstandard as zstd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.join(HERE, "..", "..", "notebooks", "analisis_lossless_v2.ipynb")
nb = json.load(open(NB, encoding="utf-8"))

# 1. corpus de dominio (misma semilla que el notebook)
ns = {}
for i in (5, 9):  # 5: mensajes y clasificador; 9: generación del corpus de dominio
    exec("".join(nb["cells"][i]["source"]), ns)
dom = [(c, t) for _, c, t in ns["DOM_CORPUS"]]
assert len(dom) == 150

# 2. ratio del esquema LM por mensaje (orden de envío: primero los 150 de dominio)
pat = re.compile(r"^\s*(\d+)\s+\w+\s+(\w+)\s+(\d+)B\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%\s+([+-][\d.]+)%")
filas = {}
for c in nb["cells"]:
    for o in c.get("outputs", []):
        if o.get("output_type") == "stream":
            for line in "".join(o["text"]).splitlines():
                m = pat.match(line)
                if m:
                    filas[int(m[1])] = dict(cat=m[2], b=int(m[3]), llm=float(m[4]), zs=float(m[7]), zd_misma=float(m[8]))
assert len(filas) == 368
lm = [filas[i + 1] for i in range(150)]
for (cat, t), f in zip(dom, lm):
    assert cat == f["cat"] and len(t.encode()) == f["b"], (cat, f)

# 3. diccionario con validación cruzada
rng = random.Random(42)
idx = list(range(150))
rng.shuffle(idx)
folds = [idx[k::5] for k in range(5)]
zd_cv = [None] * 150
for k, test in enumerate(folds):
    train = [dom[i][1].encode() for i in idx if i not in set(test)]
    d = zstd.train_dictionary(32 * 1024, train)
    cctx = zstd.ZstdCompressor(level=22, dict_data=d)
    for i in test:
        raw = dom[i][1].encode()
        zd_cv[i] = 100 * (1 - len(cctx.compress(raw)) / len(raw))

res = {"n": 150, "particiones": 5, "por_dominio": {}}
print(f"{'dominio':11s} {'N':>3s} {'LM':>7s} {'zstd':>7s} {'zstd+dict (mismos datos)':>25s} {'zstd+dict (validación cruzada)':>31s}  LM gana")
for cat in ("operativo", "telemetria", "tecnico"):
    ii = [i for i in range(150) if dom[i][0] == cat]
    a = [lm[i]["llm"] for i in ii]
    zs = [lm[i]["zs"] for i in ii]
    zm = [lm[i]["zd_misma"] for i in ii]
    zc = [zd_cv[i] for i in ii]
    gana = sum(x > y for x, y in zip(a, zc))
    res["por_dominio"][cat] = {"n": len(ii), "lm": st.mean(a), "zstd": st.mean(zs),
                               "zstd_dict_mismos_datos": st.mean(zm), "zstd_dict_cv": st.mean(zc), "lm_gana_vs_cv": gana}
    print(f"{cat:11s} {len(ii):3d} {st.mean(a):+7.1f} {st.mean(zs):+7.1f} {st.mean(zm):+25.1f} {st.mean(zc):+31.1f}  {gana}/{len(ii)}")
a = [lm[i]["llm"] for i in range(150)]
zc = zd_cv
w = stats.wilcoxon(a, zc)
res["global_dominio"] = {"lm": st.mean(a), "zstd_dict_cv": st.mean(zc), "lm_gana_vs_cv": sum(x > y for x, y in zip(a, zc)),
                         "wilcoxon_p": float(w.pvalue)}
print(f"{'dominio (150)':11s} {150:3d} {st.mean(a):+7.1f} {'':>7s} {'':>25s} {st.mean(zc):+31.1f}  {res['global_dominio']['lm_gana_vs_cv']}/150  (Wilcoxon p={w.pvalue:.2g})")
res["zd_cv_por_mensaje"] = zd_cv
json.dump(res, open(os.path.join(HERE, "..", "resultados", "zstd_dict_cv.json"), "w"), indent=1)
