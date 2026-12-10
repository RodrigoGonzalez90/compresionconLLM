"""
Prueba de la memoria adaptativa con dos nodos reales en Docker (API HTTP completa).

Etapa 1 (referencia): dos nodos con la memoria apagada (LM_MEMORIA=0) envían los mensajes.
Etapa 2: dos nodos con la memoria encendida envían los mismos mensajes. A mitad de camino se prueban dos fallas:
  - reinicio del receptor (la memoria se recupera del disco)
  - el receptor pierde su memoria (el emisor debe reenviar sin memoria y rehacer la cadena)
Se comprueba que cada mensaje se reconstruye exacto, qué paquetes usaron memoria, los bytes totales y que las
memorias de emisor y receptor terminan con la misma huella.

Requiere Docker, la imagen meshstatic:nb y el volumen de modelos. Los contenedores y volúmenes de datos que
crea (meshstatic-nb-alfa/beta, nb_data_alfa/beta) se borran al terminar.

Uso (desde la raíz del proyecto):
  python investigacion/scripts/memoria_nodos.py [FLUJO] [N]      # FLUJO: operativo | telemetria | tecnico
"""
import contextlib, io, json, os, subprocess, sys, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
FLUJO = sys.argv[1] if len(sys.argv) > 1 else "operativo"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
IMAGEN = "meshstatic:nb"
VOL_MODELOS = "rodrigo-proyectomeshstatic_cache"
NODOS = {"alfa": 8001, "beta": 8002}

nb = json.load(open(os.path.join(HERE, "..", "..", "notebooks", "analisis_lossless_v2.ipynb"), encoding="utf-8"))
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    for i in (5, 9):
        exec("".join(nb["cells"][i]["source"]), ns)
TEXTOS = [t for _, c, t in ns["DOM_CORPUS"] if c == FLUJO][:N]


def docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def limpiar():
    for n in NODOS:
        docker("rm", "-f", f"meshstatic-nb-{n}", check=False)
        docker("volume", "rm", f"nb_data_{n}", check=False)


def arrancar(memoria: bool):
    for n, puerto in NODOS.items():
        docker("run", "-d", "--name", f"meshstatic-nb-{n}", "-p", f"{puerto}:8000",
               "-e", f"NODE_ID={n}", "-e", "PORT=8000", "-e", f"OWN_URL=http://host.docker.internal:{puerto}",
               "-e", "BACKEND=llamacpp", "-e", "MODELO=qwen2.5:0.5b", "-e", "VOCAB_PODA=es29k", "-e", "LM_ARIT=1",
               "-e", f"LM_MEMORIA={'1' if memoria else '0'}",
               "-v", f"{VOL_MODELOS}:/app/.cache", "-v", f"nb_data_{n}:/app/data", IMAGEN)
    esperar()


def esperar(timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if all(requests.get(f"http://localhost:{p}/api/estado", timeout=3).ok for p in NODOS.values()):
                return
        except requests.RequestException:
            pass
        time.sleep(3)
    raise RuntimeError("los nodos no arrancaron")


def configurar():
    url = {n: f"http://localhost:{p}" for n, p in NODOS.items()}
    canales = {}
    for origen, destino in (("alfa", "beta"), ("beta", "alfa")):
        peer = f"http://host.docker.internal:{NODOS[destino]}"
        existentes = requests.get(f"{url[origen]}/api/canales", timeout=5).json()
        c = next((c for c in existentes if c.get("peer_url", "").rstrip("/") == peer), None) or \
            requests.post(f"{url[origen]}/api/canales", json={"nombre": f"nodo-{destino}", "peer_url": peer}, timeout=10).json()
        canales[origen] = c["id"]
        print(f"  sync {origen}->{destino}:", requests.post(f"{url[origen]}/api/sync/canal/{c['id']}", timeout=120).json().get("modo"))
    return canales


def enviar(canal, texto):
    r = requests.post("http://localhost:8001/api/enviar", json={"texto": texto, "canal_id": canal, "contexto": ""}, timeout=300)
    r.raise_for_status()
    d = r.json()
    return {"exacto": d.get("texto_reconstruido") == texto, "bytes": d["bytes_tx"], "memoria": "·mem" in (d.get("esqueleto") or ""),
            "esqueleto": d.get("esqueleto")}


def estado_memoria(puerto):
    return requests.get(f"http://localhost:{puerto}/api/memoria", timeout=5).json()


def etapa(memoria: bool, fallas: bool):
    print(f"\n=== Etapa: memoria {'encendida' if memoria else 'apagada'} ({len(TEXTOS)} mensajes del flujo {FLUJO}) ===", flush=True)
    limpiar()
    arrancar(memoria)
    canales = configurar()
    res, eventos = [], []
    for i, t in enumerate(TEXTOS):
        if fallas and i == len(TEXTOS) // 2:
            print("  [falla 1] se reinicia el receptor", flush=True)
            docker("restart", "meshstatic-nb-beta")
            esperar()
            eventos.append((i, "reinicio del receptor"))
        if fallas and i == (len(TEXTOS) * 3) // 4:
            print("  [falla 2] el receptor pierde su memoria", flush=True)
            requests.delete("http://localhost:8002/api/memoria", timeout=5)
            eventos.append((i, "el receptor pierde su memoria"))
        res.append(enviar(canales["alfa"], t))
        time.sleep(0.4)   # deja terminar la propuesta de época que sale en segundo plano
    time.sleep(1.0)
    fin = {"emisor": estado_memoria(8001), "receptor": estado_memoria(8002)} if memoria else None
    return res, eventos, fin


def resumen(nombre, res):
    exactos = sum(r["exacto"] for r in res)
    usos = [i + 1 for i, r in enumerate(res) if r["memoria"]]
    print(f"{nombre}: {exactos}/{len(res)} exactos, {sum(r['bytes'] for r in res)} bytes en total, "
          f"{len(usos)} paquetes con memoria" + (f" (primero: mensaje {usos[0]})" if usos else ""))


try:
    base, _, _ = etapa(False, False)
    resumen("Sin memoria", base)
    con, eventos, fin = etapa(True, True)
    resumen("Con memoria", con)
    tb, tc = sum(r["bytes"] for r in base), sum(r["bytes"] for r in con)
    print(f"Bytes: {tb} → {tc} ({100 * (1 - tc / tb):+.1f}%)")
    print("Eventos:", eventos)
    print("Sin memoria tras la falla 2:", [i + 1 for i, r in enumerate(con) if i >= (len(TEXTOS) * 3) // 4 and not r["memoria"]][:8])
    print("Estado final del emisor:", json.dumps(fin["emisor"]["pares"], ensure_ascii=False))
    print("Estado final del receptor:", json.dumps(fin["receptor"]["pares"], ensure_ascii=False))
    salida = {"flujo": FLUJO, "n": len(TEXTOS), "sin_memoria": base, "con_memoria": con, "eventos": eventos, "estado_final": fin}
    json.dump(salida, open(os.path.join(HERE, "..", "resultados", f"memoria_nodos_{FLUJO}.json"), "w"), indent=1)
finally:
    limpiar()
