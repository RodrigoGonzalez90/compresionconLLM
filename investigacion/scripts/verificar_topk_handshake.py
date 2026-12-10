"""
Verifica con el modelo real que la huella `fpa` del handshake depende de K (top_k_arit) y que la
calibración para el esquema por rank (`pos`, `fp`) no cambia con K.

Uso (en el contenedor): python investigacion/scripts/verificar_topk_handshake.py ORIG.gguf
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
os.environ.setdefault("LLM_THREADS", "4")
from src.llm_backend import TOP_K, TOP_K_ARIT, LlamaCppPodadoBackend  # noqa: E402
from src.sync import Sincronizador  # noqa: E402
from src.vocab_prune import asegurar_podado  # noqa: E402

pod = asegurar_podado(sys.argv[1], os.path.join(HERE, "..", "..", "vocab", "qwen2.5.es29k.json"), "/app/.cache/podado")
be = LlamaCppPodadoBackend(orig_path=sys.argv[1], podado_path=pod)
print(f"TOP_K={TOP_K} TOP_K_ARIT por defecto={TOP_K_ARIT} · atributo del backend={be.top_k_arit}")
res = {}
for k in (64, 256, 256, 1024):
    be.top_k_arit = k
    s = Sincronizador.__new__(Sincronizador)       # sin leer disco
    s.backend, s._cal, s._perfil, s.peers, s.verificados = be, None, None, {}, set()
    p, cal = s.perfil(), s.calibracion()
    res.setdefault(k, []).append((p["fpa"], p["fp"], len(json.dumps(cal["pos"]))))
    print(f"K={k:>4}  fpa={p['fpa']}  fp={p['fp']}  bytes de calibración={len(json.dumps(cal['pos']))}  top_k_arit={p['top_k_arit']}")
assert res[64][0][0] != res[256][0][0], "fpa no depende de K"
assert res[256][0] == res[256][1], "fpa no es determinista con el mismo K"
assert res[64][0][1] == res[256][0][1] and res[64][0][2] == res[256][0][2], "la calibración de rank cambió con K"
print("OK: fpa depende de K y es determinista; fp y tamaño de la calibración de rank no cambian")
