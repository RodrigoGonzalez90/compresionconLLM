"""
Simula el uso a lo largo del tiempo de la memoria adaptativa (src/memoria.py) sobre flujos de mensajes.

Para cada flujo (un "usuario"), los mensajes se procesan en orden. La memoria arranca vacía; el mensaje i
se codifica con la memoria que existía antes de él y después se le enseña a la memoria. Se mide el tamaño
real de cada paquete (codificador aritmético con las tablas de frecuencia reales) con y sin memoria.

Los top-64 salen de memoria_dump.py (con el modelo real, calculados una sola vez porque la memoria no cambia
lo que predice el modelo, solo la tabla de frecuencias).

Políticas de actualización:
  - cada mensaje: la memoria incluye todos los mensajes anteriores (cota superior: el ACK llega de inmediato)
  - cada N: la memoria se congela en puntos de control cada N mensajes (lo que haría el protocolo real)

Tamaño de paquete: se cuentan dos cabeceras para la variante con memoria: 4 bytes (la implementación actual:
marcador + byte de época + varint + CRC) y 3 bytes (época empaquetada en el marcador, como el esquema sin memoria).
Todos los paquetes se comparan también con el modo crudo (el sistema usa el menor de los dos).

Uso: python investigacion/scripts/memoria_simular.py RUTA/memoria_tops.json
"""
import itertools, json, math, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.arith import ArithEncoder, TOTAL, encode_token
from src.memoria import MemoriaAdaptativa, encode_token_mem

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(sys.argv[1]))
ID_BITS = D["id_bits"]
FLUJOS = D["flujos"]
for f in FLUJOS.values():
    f["tops"] = [[[(i, lp) for i, lp in top] for top in msg] for msg in f["tops"]]


def varint_len(n):
    return 1 if n < 128 else 2 if n < 16384 else 3


def payload(ids, tops, mem):
    enc = ArithEncoder()
    for k, (t, top) in enumerate(zip(ids, tops)):
        if mem is None:
            encode_token(enc, top, t, ID_BITS)
        else:
            encode_token_mem(enc, top, t, ID_BITS, mem, ids[max(0, k - 2):k])
    return len(enc.finish())


def tam_paquete(ids, tops, texto, mem, hdr_extra):
    """min(paquete aritmético, paquete crudo). hdr_extra = bytes de cabecera además del marcador."""
    arit = 1 + hdr_extra + varint_len(len(ids)) + 1 + payload(ids, tops, mem)
    return min(arit, 1 + len(texto.encode("utf-8")))


def simular(flujo, politica, params, orden=None):
    """Devuelve los tamaños por mensaje: (sin memoria, con memoria cabecera 4, con memoria cabecera 3)."""
    f = FLUJOS[flujo] if isinstance(flujo, str) else flujo
    idx = orden if orden is not None else list(range(len(f["ids"])))
    mem = MemoriaAdaptativa(**params)
    congelada = mem.copiar()
    res = []
    for pos, i in enumerate(idx):
        ids, tops, texto = f["ids"][i], f["tops"][i], f["textos"][i]
        base = tam_paquete(ids, tops, texto, None, 0)
        con4 = tam_paquete(ids, tops, texto, congelada, 1)
        con3 = tam_paquete(ids, tops, texto, congelada, 0)
        res.append((base, con4, con3))
        mem.aprender(ids)
        if politica == 1 or (pos + 1) % politica == 0:
            congelada = mem.copiar()
    return res


def resumen(res):
    b = sum(r[0] for r in res)
    return b, sum(r[1] for r in res), sum(r[2] for r in res)


def fmt_res(nombre, res):
    b, c4, c3 = resumen(res)
    return f"{nombre:14s} {len(res):3d} mensajes  sin memoria {b:6d} B | con memoria: {c4:6d} B ({100 * (1 - c4 / b):+5.1f}%) cabecera 4, {c3:6d} B ({100 * (1 - c3 / b):+5.1f}%) cabecera 3"


USUARIOS = ("operativo", "telemetria", "tecnico", "chat")
CONTROLES = ("postcut", "wiki")
PARAMS0 = dict(w_max=0.5, k=4.0, extras_max=16, decaer_cada=0)
salida = {"id_bits": ID_BITS}

# 1. configuración por defecto
for politica, nombre in ((1, "cada mensaje"), (5, "cada 5 mensajes")):
    print(f"\n=== Política de actualización: {nombre}  (w_max={PARAMS0['w_max']}, k={PARAMS0['k']}) ===")
    salida[f"defecto_{politica}"] = {}
    for fl in USUARIOS + CONTROLES:
        r = simular(fl, politica, PARAMS0)
        print(fmt_res(fl, r))
        b, c4, c3 = resumen(r)
        salida[f"defecto_{politica}"][fl] = {"n": len(r), "sin": b, "con4": c4, "con3": c3}

# 2. dominio entero mezclado en un orden aleatorio (un usuario que escribe los tres tipos de mensaje)
dom = {"textos": [], "ids": [], "tops": []}
for fl in ("operativo", "telemetria", "tecnico"):
    for k in dom:
        dom[k] += FLUJOS[fl][k]
orden = list(range(len(dom["ids"])))
random.Random(42).shuffle(orden)
print("\n=== Dominio mezclado (150 mensajes en orden aleatorio) ===")
for politica in (1, 5):
    r = simular(dom, politica, PARAMS0, orden)
    print(fmt_res(f"mezcla/{politica}", r))
    salida[f"mezcla_{politica}"] = dict(zip(("sin", "con4", "con3"), resumen(r)))

# 3. curva de aprendizaje: ahorro por tramo de mensajes (política cada mensaje, cabecera 3)
print("\n=== Curva de aprendizaje (ahorro con cabecera 3, por tramo de mensajes) ===")
salida["curva"] = {}
for fl in USUARIOS:
    r = simular(fl, 1, PARAMS0)
    tramos = [(0, 5), (5, 15), (15, 30), (30, 50)]
    txt = []
    for a, bb in tramos:
        seg = r[a:bb]
        if seg:
            b, _, c3 = resumen(seg)
            txt.append(f"msj {a + 1}-{min(bb, len(r))}: {100 * (1 - c3 / b):+5.1f}%")
    print(f"{fl:11s} " + "   ".join(txt))
    salida["curva"][fl] = txt

# 4. barrido de parámetros: se elige con los tres flujos de dominio y se comprueba con chat y controles
print("\n=== Barrido de parámetros (política cada 5; ahorro con cabecera 3) ===")
print(f"{'w_max':>5s} {'k':>4s} {'olvido':>6s} | {'dominio(150)':>12s} {'chat':>7s} {'postcut':>8s} {'wiki':>7s}")
barrido = []
for w_max, k, dec in itertools.product((0.3, 0.5, 0.7, 0.9), (1.0, 2.0, 4.0, 8.0), (0, 100)):
    p = dict(w_max=w_max, k=k, extras_max=16, decaer_cada=dec)
    pct = {}
    tot_b = tot_c = 0
    for fl in ("operativo", "telemetria", "tecnico"):
        b, _, c3 = resumen(simular(fl, 5, p))
        tot_b += b; tot_c += c3
    pct["dominio"] = 100 * (1 - tot_c / tot_b)
    for fl in ("chat", "postcut", "wiki"):
        b, _, c3 = resumen(simular(fl, 5, p))
        pct[fl] = 100 * (1 - c3 / b)
    barrido.append((w_max, k, dec, pct))
    print(f"{w_max:5.1f} {k:4.1f} {dec:6d} | {pct['dominio']:+11.1f}% {pct['chat']:+6.1f}% {pct['postcut']:+7.1f}% {pct['wiki']:+6.1f}%")
salida["barrido"] = [{"w_max": a, "k": b, "decaer_cada": c, **d} for a, b, c, d in barrido]
mejor = max(barrido, key=lambda x: x[3]["dominio"])
print(f"\nMejor con los flujos de dominio: w_max={mejor[0]}, k={mejor[1]}, olvido={mejor[2]} → dominio {mejor[3]['dominio']:+.1f}%, chat {mejor[3]['chat']:+.1f}% (no usado para elegir)")
salida["mejor"] = {"w_max": mejor[0], "k": mejor[1], "decaer_cada": mejor[2], **mejor[3]}

# 5. dónde se ahorran los bits: costo medio por posición en el mensaje (configuración por defecto)
def bits_por_posicion(flujo, mem_politica, params):
    f = FLUJOS[flujo]
    mem = MemoriaAdaptativa(**params)
    acum = {"sin": [0.0] * 6, "con": [0.0] * 6}
    cnt = [0] * 6
    for ids, tops in zip(f["ids"], f["tops"]):
        for modo, m in (("sin", None), ("con", mem)):
            for k, (t, top) in enumerate(zip(ids, tops)):
                if k >= 6:
                    break
                if m is None:
                    from src.arith import freqs_from_top
                    fr, fe = freqs_from_top(top)
                    syms = [x for x, _ in top]
                else:
                    syms, fr, fe = m.tabla(top, ids[max(0, k - 2):k])
                    syms = list(syms)
                bits = (-math.log2(fe / TOTAL) + ID_BITS) if t not in syms else -math.log2(fr[syms.index(t)] / TOTAL)
                acum[modo][k] += bits
                if modo == "sin":
                    cnt[k] += 1
        mem.aprender(ids)
    return [round(acum["sin"][k] / cnt[k], 1) for k in range(6)], [round(acum["con"][k] / cnt[k], 1) for k in range(6)]

print("\n=== Bits medios de las 6 primeras posiciones (política cada mensaje) ===")
salida["posiciones"] = {}
for fl in USUARIOS:
    s, c = bits_por_posicion(fl, 1, PARAMS0)
    print(f"{fl:11s} sin memoria {s}   con memoria {c}")
    salida["posiciones"][fl] = {"sin": s, "con": c}

json.dump(salida, open(os.path.join(HERE, "..", "resultados", "memoria_simulacion.json"), "w"), indent=1)
