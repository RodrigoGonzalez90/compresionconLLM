"""
Compara dos volcados de sensibilidad_build.py (dos nodos que ejecutan el mismo modelo).

Mide, sobre las mismas posiciones de texto:
  - cuántos paquetes salen idénticos
  - cuántos top-64 difieren (ids u orden) y cuánto difieren los logprobs
  - en cuántas posiciones difiere alguna frecuencia entera del aritmético (lo que descuadra el rango)
  - qué pasaría si se redondearan los logprobs a una rejilla antes de armar las frecuencias
    (experimento exploratorio: costo en bits frente a posiciones que dejan de coincidir)

Uso (en el anfitrión, sin llama.cpp):
  python investigacion/scripts/sensibilidad_comparar.py A.json B.json [SALIDA.json]
"""
import json, math, os, statistics, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.arith import TOTAL, freqs_from_top

A = json.load(open(sys.argv[1]))
B = json.load(open(sys.argv[2]))
salida = sys.argv[3] if len(sys.argv) > 3 else None
assert A["textos"] == B["textos"]
id_bits = A["id_bits"]


def freqs_q(top, q):
    """Como freqs_from_top pero con logprobs redondeados a múltiplos de q (q=0: sin redondear)."""
    if q == 0:
        return freqs_from_top(top)
    lps = [round(lp / q) * q for _, lp in top]
    ps = [math.exp(lp) for lp in lps]
    s = sum(ps)
    if s > 1.0:
        ps = [p / s for p in ps]
    n = len(ps)
    p_esc = max(0.0, 1.0 - sum(ps))
    budget = TOTAL - (n + 1)
    f = [1 + int(p * budget) for p in ps]
    fe = 1 + int(p_esc * budget)
    f[0] += TOTAL - sum(f) - fe
    return f, fe


def costo(top, tok, f, fe):
    r = next((i for i, (t, _) in enumerate(top) if t == tok), None)
    if r is None:
        return -math.log2(fe / TOTAL) + id_bits
    return -math.log2(f[r] / TOTAL)


pa_iguales = sum(a == b for a, b in zip(A["paquetes"], B["paquetes"]))
bytes_a = sum(len(h) // 2 for h in A["paquetes"])
bytes_b = sum(len(h) // 2 for h in B["paquetes"])

tokens = top_distinto = tabla_distinta = 0
dlp = []
dfreq_max = []
mensajes_con_tabla_distinta = 0
por_q = {q: {"tabla_distinta": 0, "bits": 0.0} for q in (0, 1 / 1024, 1 / 256, 1 / 64, 1 / 16, 1 / 4)}
for m, (ta, tb, ids) in enumerate(zip(A["tops"], B["tops"], A["ids"])):
    hubo = False
    for pa, pb, tid in zip(ta, tb, ids):
        tokens += 1
        pa = [tuple(x) for x in pa]
        pb = [tuple(x) for x in pb]
        if [i for i, _ in pa] != [i for i, _ in pb]:
            top_distinto += 1
        else:
            dlp.extend(abs(x[1] - y[1]) for x, y in zip(pa, pb))
        fa, ea = freqs_from_top(pa)
        fb, eb = freqs_from_top(pb)
        if (fa, ea) != (fb, eb):
            tabla_distinta += 1
            hubo = True
            if len(fa) == len(fb):
                dfreq_max.append(max(max(abs(x - y) for x, y in zip(fa, fb)), abs(ea - eb)))
        for q, d in por_q.items():
            qa = freqs_q(pa, q)
            qb = freqs_q(pb, q)
            if qa != qb:
                d["tabla_distinta"] += 1
            d["bits"] += costo(pa, tid, *qa)
    mensajes_con_tabla_distinta += hubo

dlp.sort()
pct = lambda v, p: v[min(len(v) - 1, int(p * len(v)))] if v else 0.0
res = {
    "A": A["etiqueta"], "B": B["etiqueta"], "llama_cpp": [A["llama_cpp"], B["llama_cpp"]],
    "mensajes": len(A["textos"]), "tokens": tokens,
    "paquetes_identicos": pa_iguales, "bytes_A": bytes_a, "bytes_B": bytes_b,
    "top64_distinto": top_distinto,
    "tablas_distintas": tabla_distinta,
    "mensajes_con_tabla_distinta": mensajes_con_tabla_distinta,
    "dlogprob_mediana": pct(dlp, .5), "dlogprob_p99": pct(dlp, .99), "dlogprob_max": dlp[-1] if dlp else 0.0,
    "dfreq_max_en_tablas_distintas": max(dfreq_max) if dfreq_max else 0,
    "redondeo": [{"paso_nats": q, "tablas_distintas": d["tabla_distinta"],
                  "bits_totales_A": d["bits"],
                  "costo_extra_pct": 100 * (d["bits"] / por_q[0]["bits"] - 1)} for q, d in por_q.items()],
}
print(f"{res['A']} frente a {res['B']}  (llama-cpp-python {res['llama_cpp']})")
print(f"  {tokens} tokens en {res['mensajes']} mensajes")
print(f"  paquetes idénticos: {pa_iguales}/{res['mensajes']}  ({bytes_a} B frente a {bytes_b} B)")
print(f"  top-64 con ids u orden distintos: {top_distinto}")
print(f"  diferencia de logprob (ids iguales): mediana {res['dlogprob_mediana']:.2e}  p99 {res['dlogprob_p99']:.2e}  máx {res['dlogprob_max']:.2e}")
print(f"  posiciones con alguna frecuencia entera distinta: {tabla_distinta} de {tokens} ({100 * tabla_distinta / tokens:.2f} %), en {mensajes_con_tabla_distinta} mensajes")
print("  redondeo de logprobs (exploratorio):")
for r in res["redondeo"]:
    print(f"    paso {r['paso_nats']:.5f} nats: {r['tablas_distintas']:5d} posiciones distintas, costo {r['costo_extra_pct']:+.2f} %")
if salida:
    json.dump(res, open(salida, "w"), indent=1)
