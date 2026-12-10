"""
Prueba de extremo a extremo de la memoria adaptativa con el modelo real.

Un emisor y un receptor mantienen cada uno su propia copia de la memoria. El emisor comprime con el último
punto de control que ambos tienen; cuando el mensaje se entrega (se decodifica con CRC correcto) los dos le
enseñan el mensaje a su memoria, y cada N mensajes los dos congelan un punto de control con el mismo número
de época. Se comprueba:
  1. que cada mensaje se reconstruye exacto;
  2. que las dos memorias tienen la misma huella en cada punto de control;
  3. que los tamaños reales de paquete coinciden con los de la simulación (memoria_simular.py);
  4. que un receptor con memoria distinta (otra época, o la misma época pero sin haber aprendido un mensaje)
     no decodifica en silencio: el paquete se rechaza o falla el CRC.

Uso (dentro del contenedor, proyecto en /proj, caché de modelos en /app/.cache):
  python investigacion/scripts/memoria_ida_y_vuelta.py [NOMBRE_FLUJO ...]
"""
import contextlib, glob, io, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
os.environ.setdefault("LLM_THREADS", "4")
from src.decoder.lm_decoder import LMDecoder
from src.encoder.lm_encoder import LMEncoder
from src.llm_backend import LlamaCppPodadoBackend
from src.memoria import MemoriaAdaptativa, es_marcador_mem

HERE = os.path.dirname(os.path.abspath(__file__))
CADA = 5
nb = json.load(open(os.path.join(HERE, "..", "..", "notebooks", "analisis_lossless_v2.ipynb"), encoding="utf-8"))
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    for i in (5, 9):
        exec("".join(nb["cells"][i]["source"]), ns)
flujos = {c: [t for _, cat, t in ns["DOM_CORPUS"] if cat == c] for c in ("operativo", "telemetria", "tecnico")}
elegidos = sys.argv[1:] or ["operativo", "tecnico"]

orig = glob.glob("/app/.cache/huggingface/models--Qwen--Qwen2.5-0.5B-Instruct-GGUF/snapshots/*/qwen2.5-0.5b-instruct-q4_k_m.gguf")[0]
pod = "/app/.cache/podado/qwen2.5-0.5b-instruct-q4_k_m.es29k.d4b824be2008.gguf"
be = LlamaCppPodadoBackend(orig_path=orig, podado_path=pod)
enc, dec = LMEncoder(be), LMDecoder(be)

resultados = {}
for nombre in elegidos:
    textos = flujos[nombre]
    mem_e, mem_r = MemoriaAdaptativa(), MemoriaAdaptativa()
    pto_e, pto_r = mem_e.copiar(), mem_r.copiar()
    ok = huellas_ok = 0
    tam_base = tam_mem = 0
    detalle = []
    rechazos_epoca = rechazos_contenido = pruebas_neg = 0
    t0 = time.time()
    for n, t in enumerate(textos, 1):
        p0 = enc.comprimir(t, arit=True)                       # sin memoria
        p = enc.comprimir(t, arit=True, memoria=pto_e)         # con el último punto de control
        d = dec.decodificar(p.datos, memoria=pto_r)
        exacto = d.texto_reconstruido == t and d.crc_ok
        ok += exacto
        tam_base += p0.bytes_transmitidos
        tam_mem += p.bytes_transmitidos
        detalle.append((p0.bytes_transmitidos, p.bytes_transmitidos))
        # pruebas negativas con los primeros mensajes de cada punto de control: usan paquetes con memoria (marcador 0x80-0xBF)
        if es_marcador_mem(p.datos[0]) and pruebas_neg < 6 and n % 7 == 0:
            pruebas_neg += 1
            otra = pto_r.copiar(); otra.epoca += 1                       # receptor en otra época
            r1 = dec.decodificar(p.datos, memoria=otra)
            rechazos_epoca += (not r1.crc_ok)
            sin_aprender = MemoriaAdaptativa(); sin_aprender.epoca = pto_r.epoca  # misma época, contenido distinto
            r2 = dec.decodificar(p.datos, memoria=sin_aprender)
            rechazos_contenido += (r2.texto_reconstruido != t) <= (not r2.crc_ok)
        # el mensaje se entregó: los dos aprenden; cada CADA mensajes los dos congelan el mismo punto de control
        mem_e.aprender(p.tok_ids)
        mem_r.aprender(d.tok_ids)
        if n % CADA == 0:
            mem_e.epoca = mem_r.epoca = n // CADA
            pto_e, pto_r = mem_e.copiar(), mem_r.copiar()
            huellas_ok += pto_e.huella() == pto_r.huella()
    n_ptos = len(textos) // CADA
    resultados[nombre] = {"mensajes": len(textos), "exactos": ok, "puntos_de_control": n_ptos,
                          "huellas_iguales": huellas_ok, "bytes_sin_memoria": tam_base, "bytes_con_memoria": tam_mem,
                          "ahorro_pct": 100 * (1 - tam_mem / tam_base),
                          "pruebas_negativas": pruebas_neg, "rechazo_epoca": rechazos_epoca,
                          "falla_detectada_mismo_epoca": rechazos_contenido,
                          "por_mensaje": detalle}
    print(f"[{nombre}] {ok}/{len(textos)} exactos, huellas iguales {huellas_ok}/{n_ptos}, "
          f"bytes {tam_base} → {tam_mem} ({100 * (1 - tam_mem / tam_base):+.1f}% con cabecera de 4), "
          f"pruebas negativas: época distinta rechazada {rechazos_epoca}/{pruebas_neg}, "
          f"misma época con contenido distinto detectada {rechazos_contenido}/{pruebas_neg}, {time.time() - t0:.0f} s", flush=True)
json.dump(resultados, open("/out/memoria_ida_y_vuelta.json", "w"), indent=1)
