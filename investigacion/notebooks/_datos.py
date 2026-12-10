"""Carga de resultados para los notebooks (todo sale de ../resultados, sin recalcular nada)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

RES = Path(__file__).resolve().parent.parent / "resultados"
FIG = Path(__file__).resolve().parent.parent / "figuras"
FIG.mkdir(exist_ok=True)

GRUPOS = ["wiki", "postcut", "chat"]
GRUPO_NOMBRE = {"wiki": "Wikipedia (192)", "postcut": "Posterior al corte (26)", "chat": "Chat mesh (35)"}

# Paleta fija: un color por configuración para que sea consistente entre notebooks
COLOR = {
    "rank": "#9aa0a6", "arit_est": "#c4b5fd", "arit": "#6d28d9", "ideal": "#10b981",
    "1.5B": "#2563eb", "0.5B": "#f59e0b", "llama": "#ef4444", "podado": "#059669",
}


def json_(nombre: str):
    return json.loads((RES / nombre).read_text(encoding="utf-8"))


def fase0() -> pd.DataFrame:
    """Fase 0: bytes estimados (rank, aritmético top-64, ideal) por modelo y grupo."""
    filas = []
    for archivo in ("fase0_qwen1.5b.json", "fase0_qwen0.5b_llama3.2-1b.json"):
        for m in json_(archivo):
            for g, v in m["grupos"].items():
                filas.append({
                    "modelo": m["modelo"], "grupo": g, "ms_token": m["ms_por_token"],
                    "rank_pct": 100 * v["ratio_rank"], "arit_est_pct": 100 * v["ratio_arit_top64"],
                    "ideal_pct": 100 * v["ratio_ideal"], "tokens": v["tokens"], "mensajes": v["mensajes"],
                })
    return pd.DataFrame(filas)


_E2E = {
    "Qwen 1.5B (completo)":               "e2e_arit_qwen1.5b.log",
    "Qwen 0.5B (completo)":               "e2e_arit_qwen0.5b.log",
    "Qwen 0.5B (poda latina, 99.572)":    "e2e_arit_qwen0.5b_poda_latina.log",
    "Qwen 0.5B (poda es29k, 29.668)":     "e2e_arit_qwen0.5b_poda_29k.log",
}


def e2e() -> pd.DataFrame:
    """Round-trip real (codifica a 4 hilos, decodifica a 1 hilo en otra instancia): bytes reales."""
    filas = []
    for nombre, archivo in _E2E.items():
        txt = (RES / archivo).read_text(encoding="utf-8")
        m = re.search(r"(\d+) mensajes, fallos=(\d+), (\d+)s", txt)
        total, fallos, seg = (int(x) for x in m.groups())
        for g, n, o, r, a, rp, ap, ah in re.findall(
                r"^(\w+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)%", txt, re.M):
            filas.append({
                "config": nombre, "grupo": g, "mensajes": int(n), "bytes_orig": int(o),
                "bytes_rank": int(r), "bytes_arit": int(a), "rank_pct": float(rp), "arit_pct": float(ap),
                "ahorro_pct": float(ah), "fallos_corrida": fallos, "segundos_corrida": seg,
                "mensajes_corrida": total,
            })
    return pd.DataFrame(filas)


def sweep() -> pd.DataFrame:
    d = json_("poda_frecuencia_sweep.json")
    filas = []
    for f in d["filas"]:
        fila = {"vocab": f["n"], "ms_forward": f["ms_tok"], "MB": f["mb"], "cobertura_muestra_pct": f["cobertura_muestra"]}
        for g, v in f["grupos"].items():
            fila[f"{g}_pct"] = v["ratio"]
            fila[f"{g}_tokens"] = v["tokens"]
        filas.append(fila)
    return pd.DataFrame(filas), d["ms_ref"]


def ab() -> dict:
    return json_("ab_tiempos.json")


def configs() -> pd.DataFrame:
    """Las cuatro configuraciones medidas con la misma metodología (evaluar_config.py)."""
    filas = []
    for p in sorted(RES.glob("config_*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        import statistics
        fila = {"config": c["nombre"], "modelo": c["modelo"], "podado": c["podado"], "vocab": c["vocab"],
                "ms_forward": c["ms_forward"], "ms_codificar": statistics.median(c["ms_codificar"]),
                "ms_decodificar": statistics.median(c["ms_decodificar"])}
        for g, v in c["grupos"].items():
            fila[f"{g}_pct"] = v["ratio_pct"]
        filas.append(fila)
    return pd.DataFrame(filas)


def manuales() -> dict:
    return json_("medidas_manuales.json")


def analisis_corpus() -> dict:
    """Análisis de listas de poda con el corpus grande (scripts/analizar_poda.py)."""
    return json_("poda_analisis_corpus.json")


def listas_modelo():
    """Listas de poda probadas con el modelo real (scripts/podado_listas.py): (tabla, ms_ref)."""
    d = json_("podado_listas.json")
    filas = []
    for f in d["filas"]:
        fila = {"lista": f["lista"], "vocab": f["n"], "ms_forward": f["ms_tok"], "MB": f["mb"]}
        for g, v in f["grupos"].items():
            fila[f"{g}_pct"] = v["ratio"]
            fila[f"{g}_bytes"] = v["bytes_tx"]
        filas.append(fila)
    return pd.DataFrame(filas), d["ms_ref"]
