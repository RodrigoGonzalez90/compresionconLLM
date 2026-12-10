"""
Sincronización numérica entre nodos (handshake de canal).

Dos nodos con el mismo modelo pueden producir logits levemente distintos si
corren en arquitecturas o builds distintos (x86 vs ARM). El encoder codifica
por rank, así que una diferencia puede hacer que el receptor reconstruya mal.

Handshake:
  1. Cada nodo publica su perfil: modelo, formato, bloque, arch, versión y una
     huella (hash de la distribución top-K sobre un texto de calibración fijo).
  2. Huellas iguales   → modo "rapido": se comprime como siempre.
  3. Huellas distintas → se intercambian los vectores de calibración, ambos
     nodos calculan la misma discrepancia δ y un gap mínimo = SAFETY * 2 * δ.
     El encoder manda como OOV los tokens cuya ventaja sobre un vecino sea menor.
  4. Perfil incompatible (otro modelo/formato) → "incompatible": solo modo raw.
El resultado se persiste por par en data/peers.json.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from src.bloqueo import usar_modelo
from src.llm_backend import BLOCK_TOKENS, TOP_K

log = logging.getLogger(__name__)

FORMAT_VERSION = 1
SAFETY = 2.0            # margen sobre la discrepancia medida
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PEERS_FILE = DATA_DIR / "peers.json"

# Texto fijo: mezcla de prosa, números y puntuación para cubrir distintas entropías.
CALIB_TEXT = (
    "Hola, veo que el cielo es azul y las nubes son blancas. Mañana, a las 10:30, "
    "probaremos la comunicación por radio entre los dos nodos del proyecto. "
    "El mensaje 42 llegó sin errores: ¿qué opinas del resultado? Todo listo para continuar."
)


_INSTANCIA: Optional[str] = None


def instancia_id() -> str:
    """ID único y persistente de este nodo (identifica al par aunque cambie su IP)."""
    global _INSTANCIA
    if _INSTANCIA:
        return _INSTANCIA
    f = DATA_DIR / "instance_id"
    try:
        if f.exists():
            _INSTANCIA = f.read_text(encoding="utf-8").strip()
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            _INSTANCIA = uuid.uuid4().hex[:16]
            f.write_text(_INSTANCIA, encoding="utf-8")
    except Exception:
        _INSTANCIA = _INSTANCIA or uuid.uuid4().hex[:16]
    return _INSTANCIA


def discrepancia(a: dict, b: dict) -> float:
    """Máxima diferencia de logprob entre dos calibraciones (simétrica)."""
    n = min(len(a["pos"]), len(b["pos"]))
    delta = 0.0
    for k in range(n):
        A = dict(zip(a["pos"][k]["i"], a["pos"][k]["l"]))
        B = dict(zip(b["pos"][k]["i"], b["pos"][k]["l"]))
        min_a, min_b = min(A.values()), min(B.values())
        for tid, la in A.items():
            # ausente en el otro top-K: su logprob real es <= al mínimo de esa lista
            delta = max(delta, abs(la - B.get(tid, min_b)))
        for tid, lb in B.items():
            if tid not in A:
                delta = max(delta, abs(lb - min_a))
    return delta


class Sincronizador:
    def __init__(self, backend):
        self.backend = backend
        self._cal: Optional[dict] = None
        self._perfil: Optional[dict] = None
        self.peers: Dict[str, dict] = {}
        self.verificados: set = set()   # pares confirmados en esta sesión
        self._load()

    # ── Perfil y calibración locales ──────────────────────────────────────────

    def calibracion(self) -> dict:
        if self._cal is not None:
            return self._cal
        with usar_modelo(self.backend):   # usa el modelo: no puede cruzarse con una decodificación en curso
            return self._calibrar()

    def _calibrar(self) -> dict:
        if self._cal is None:
            be = self.backend
            ids = [i for _, i in be.tokenize_with_ids(CALIB_TEXT)]
            from src.arith import freqs_from_top
            # La huella `fpa` se calcula con el mismo K que usa el aritmético (top_k_arit): si dos nodos
            # tienen un K distinto, sus tablas y su huella difieren y el par no habilita el aritmético.
            k_arit = getattr(be, "top_k_arit", None)
            pk = (k_arit,) if k_arit else ()
            top = be.start_block(*pk)
            pos = []
            h = hashlib.sha256()
            for k, tid in enumerate(ids):
                # La calibración para el esquema por rank y para el handshake de otra arquitectura sigue
                # usando los TOP_K primeros (el top-K_arit empieza con ellos): mismo tamaño y mismo `fp`.
                pos.append({"i": [i for i, _ in top[:TOP_K]], "l": [round(lp, 4) for _, lp in top[:TOP_K]]})
                # Tablas de frecuencias enteras exactas (sin redondear los logprobs): si coinciden
                # en ambos nodos, el codificador aritmético es seguro entre ellos.
                f, fe = freqs_from_top(top)
                h.update(repr((f, fe)).encode())
                if k + 1 < len(ids):
                    top = be.advance(tid, *pk)
            self._cal = {"ids_texto": ids, "pos": pos, "fpa": h.hexdigest()[:16]}
        return self._cal

    def _instancia(self) -> str:
        return instancia_id()

    def perfil(self) -> dict:
        if self._perfil is None:
            cal = self.calibracion()
            orden = json.dumps([p["i"] for p in cal["pos"]], separators=(",", ":"))
            try:
                import llama_cpp
                llama_ver = llama_cpp.__version__
            except Exception:
                llama_ver = "?"
            self._perfil = {
                "fmt":    FORMAT_VERSION,
                "modelo": self.backend.model_id,
                "block":  BLOCK_TOKENS,
                "top_k":  TOP_K,
                "top_k_arit": getattr(self.backend, "top_k_arit", TOP_K),   # informativo; la huella fpa ya lo refleja
                "arch":   platform.machine(),
                "llama":  llama_ver,
                "fp":     hashlib.sha256(orden.encode()).hexdigest()[:16],
                "fpa":    cal["fpa"],
                "instancia": self._instancia(),
                # Soporta la memoria adaptativa por par (src/memoria.py). LM_MEMORIA=0 la apaga.
                "memoria": 0 if os.getenv("LM_MEMORIA", "1") == "0" else 1,
            }
        return self._perfil

    # ── Evaluación de un par ──────────────────────────────────────────────────

    def compatible(self, remoto: dict) -> bool:
        local = self.perfil()
        return all(local[k] == remoto.get(k) for k in ("fmt", "modelo", "block", "top_k"))

    def evaluar_con_calibracion(self, remoto: dict, cal_remota: dict) -> dict:
        from src.encoder.lm_encoder import GAP_MIN
        if cal_remota.get("ids_texto") != self.calibracion()["ids_texto"]:
            return {"modo": "incompatible", "motivo": "tokenizador distinto"}
        delta = discrepancia(self.calibracion(), cal_remota)
        gap_min = max(GAP_MIN, SAFETY * 2 * delta)
        if os.getenv("SYNC_COMPENSAR") != "1":
            # Medido entre x86 y ARM: δ≈0.9 aun con kernels genéricos, y la compensación no está
            # validada en hardware real. Por defecto no se comprime con pares de otro tipo.
            local, rem = self.perfil().get("arch"), remoto.get("arch")
            motivo = (f"arquitectura distinta ({local} / {rem})" if local != rem
                      else "los cálculos numéricos difieren entre ambos nodos")
            return {"modo": "incompatible", "motivo": motivo, "delta": round(delta, 5), "arquitectura": True}
        return {"modo": "compensado", "delta": round(delta, 5), "gap_min": round(gap_min, 4),
                **self.estimar_costo(gap_min)}

    def estimar_costo(self, gap_min: float) -> dict:
        """Costo relativo en bits de usar gap_min, medido sobre el texto de calibración."""
        from src.encoder.lm_encoder import bits_de_rank, rank_seguro
        cal = self.calibracion()
        id_bits = self.backend.vocab_size.bit_length()
        base = comp = 0
        for tid, p in zip(cal["ids_texto"], cal["pos"]):
            top = list(zip(p["i"], p["l"]))
            rank = next((r for r, (i, _) in enumerate(top) if i == tid), None)
            r_base = rank if rank is not None and rank_seguro(top, rank, None) else None
            r_comp = rank if rank is not None and rank_seguro(top, rank, gap_min) else None
            base += bits_de_rank(r_base, id_bits)
            comp += bits_de_rank(r_comp, id_bits)
        return {
            "costo_pct": round(100 * (comp - base) / base, 1) if base else 0.0,
            "muestra_tokens": len(cal["ids_texto"]),
        }

    def evaluar_rapido(self, remoto: dict) -> Optional[dict]:
        """Resultado sin intercambio de calibración, o None si hace falta."""
        if remoto.get("instancia") and remoto["instancia"] == self.perfil()["instancia"]:
            return {"modo": "mismo_nodo", "motivo": "el canal apunta a este mismo nodo"}
        if not self.compatible(remoto):
            return {"modo": "incompatible", "motivo": "modelo/formato distinto"}
        if remoto.get("fp") == self.perfil()["fp"]:
            # arit: ambos nodos generan las mismas tablas de frecuencias enteras
            arit = remoto.get("fpa") is not None and remoto["fpa"] == self.perfil()["fpa"]
            # memoria: ambos la soportan y hay aritmético verificado (la memoria exige tablas idénticas)
            memoria = arit and remoto.get("memoria") == 1 and self.perfil().get("memoria") == 1
            return {"modo": "rapido", "delta": 0.0, "gap_min": None, "arit": arit, "memoria": bool(memoria)}
        return None

    # ── Registro persistente por par ──────────────────────────────────────────

    def registrar(self, clave: str, remoto: dict, resultado: dict) -> dict:
        rec = {
            **resultado,
            "fp_local":  self.perfil()["fp"],
            "fp_remoto": remoto.get("fp"),
            "arch_remota": remoto.get("arch"),
            "remoto":    remoto,
            "ts": time.time(),
        }
        self.peers[clave] = rec
        self.verificados.add(clave)
        self._save()
        return rec

    def migrar(self, viejo: str, nuevo: str) -> None:
        """El par cambió de dirección: conserva su registro de sync bajo la nueva clave."""
        if viejo in self.peers:
            self.peers[nuevo] = self.peers.pop(viejo)
            if viejo in self.verificados:
                self.verificados.discard(viejo)
                self.verificados.add(nuevo)
            self._save()

    def vigente(self, clave: str, remoto: dict) -> Optional[dict]:
        """Registro guardado si sigue valiendo para los perfiles actuales."""
        rec = self.peers.get(clave)
        if rec and rec.get("fp_local") == self.perfil()["fp"] and rec.get("fp_remoto") == remoto.get("fp"):
            self.verificados.add(clave)
            return rec
        return None

    def _load(self) -> None:
        try:
            if PEERS_FILE.exists():
                self.peers = json.loads(PEERS_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            log.warning("Sync: no se pudo cargar %s: %s", PEERS_FILE, exc)

    def _save(self) -> None:
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            PEERS_FILE.write_text(json.dumps(self.peers, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            log.warning("Sync: no se pudo guardar: %s", exc)
