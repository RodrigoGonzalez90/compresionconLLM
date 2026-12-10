"""
Prueba real de la cola de recepción con dos nodos en Docker (8101 emisor, 8102 receptor).

Mide: (1) un mensaje corto de punta a punta, (2) un mensaje de ~40.000 caracteres, más de lo que se descomprimía dentro
del tiempo de espera anterior (120 s), con la latencia de la API del receptor mientras descomprime.

Preparación (proyecto en la carpeta actual; volumen de caché con los modelos ya descargados; ver README del proyecto):
  docker build -t meshstatic:cola .
  for i in 1 2; do p=$((8100+i)); docker run -d --name cola-nodo-$i --add-host=host.docker.internal:host-gateway       -p $p:8000 -e NODE_ID=cola-$i -e OWN_URL=http://host.docker.internal:$p       -v <volumen_de_cache>:/app/.cache -v cola_data$i:/app/data meshstatic:cola; done
  python investigacion/scripts/prueba_cola_real.py
Al terminar: docker rm -f cola-nodo-1 cola-nodo-2; docker volume rm cola_data1 cola_data2
"""
import json
import os
import sys
import threading
import time
import urllib.request

A, B = "http://localhost:8101", "http://localhost:8102"


def http(metodo, url, cuerpo=None, timeout=600):
    req = urllib.request.Request(url, method=metodo, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "null")


def esperar_listo():
    t0 = time.time()
    for u in (A, B):
        while True:
            try:
                http("GET", u + "/api/estado", timeout=5)
                break
            except Exception:
                if time.time() - t0 > 240:
                    sys.exit(f"{u} no arrancó")
                time.sleep(2)
    print(f"nodos listos en {time.time() - t0:.0f} s", flush=True)


def msg_de(url, id):
    for m in http("GET", url + "/api/mensajes", timeout=30):
        if m["id"] == id:
            return m


def esperar_estado(url, id, finales, timeout):
    t0 = time.time()
    visto = []
    while time.time() - t0 < timeout:
        m = msg_de(url, id)
        if m and (not visto or visto[-1][1] != m["estado"]):
            visto.append((round(time.time() - t0, 1), m["estado"]))
        if m and m["estado"] in finales:
            return m, visto
        time.sleep(1)
    return msg_de(url, id), visto


esperar_listo()
canal = http("POST", A + "/api/canales", {"nombre": "receptor", "peer_url": "http://host.docker.internal:8102", "tipo": "http"})
print("canal creado:", canal["id"], flush=True)

# ── 1. mensaje corto ──────────────────────────────────────────────────────────
t = time.time()
r = http("POST", A + "/api/enviar", {"texto": "Hola, ¿cómo andan por ahí? Todo en orden por acá.", "canal_id": canal["id"]})
print(f"[corto] POST /api/enviar tardó {time.time() - t:.2f} s -> estado {r['estado']} ({r['encoding']}, {r['bytes_original']}B -> {r['bytes_tx']}B)", flush=True)
m, visto = esperar_estado(A, r["id"], ("confirmado", "error_tx", "error_rx"), 120)
print(f"[corto] emisor: {m['estado']}  transiciones {visto}", flush=True)
rx = msg_de(B, r["id"])
print(f"[corto] receptor: {rx['estado']}  texto igual: {rx['texto_reconstruido'] == m['texto_original']}", flush=True)

# ── 2. mensaje largo (más de lo que descomprimía el límite anterior de 120 s) ─
fuentes = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "notebooks", "corpus_wikipedia.json"), encoding="utf-8"))
largo = ""
for _, _, t_ in fuentes:
    if len(largo) + len(t_) + 1 > 40000:
        break
    largo += t_ + " "
largo = largo.strip()
print(f"[largo] {len(largo)} caracteres", flush=True)

lat, stop = [], threading.Event()


def sondear():
    while not stop.is_set():
        t0 = time.time()
        try:
            http("GET", B + "/api/estado", timeout=30)
            lat.append((time.time(), time.time() - t0))
        except Exception as e:
            lat.append((time.time(), 999.0))
        time.sleep(1)


threading.Thread(target=sondear, daemon=True).start()
t = time.time()
r = http("POST", A + "/api/enviar", {"texto": largo, "canal_id": canal["id"]}, timeout=900)
t_post = time.time() - t
t_aceptado = time.time()
print(f"[largo] POST /api/enviar tardó {t_post:.1f} s (comprimir) -> estado {r['estado']} ({r['bytes_original']}B -> {r['bytes_tx']}B, {r['n_tokens']} tok, encode {r['encode_ms'] / 1000:.1f} s)", flush=True)
m, visto = esperar_estado(A, r["id"], ("confirmado", "error_tx", "error_rx"), 900)
t_conf = time.time() - t_aceptado
stop.set()
rx = msg_de(B, r["id"])
print(f"[largo] emisor: {m['estado']} tras {t_conf:.1f} s de espera; transiciones {visto}", flush=True)
print(f"[largo] receptor: {rx['estado']}  decode {rx['decode_ms'] / 1000:.1f} s  texto idéntico: {rx['texto_reconstruido'] == largo}", flush=True)
durante = [d for ts, d in lat if t_aceptado <= ts <= t_aceptado + t_conf]
if durante:
    print(f"[largo] latencia de GET /api/estado en el receptor mientras descomprimía: {len(durante)} consultas, máx {max(durante) * 1000:.0f} ms, mediana {sorted(durante)[len(durante) // 2] * 1000:.0f} ms", flush=True)
print("¿más que el tiempo de espera anterior (120 s)?", rx["decode_ms"] / 1000 > 120, flush=True)
