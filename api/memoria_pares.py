"""
Memoria adaptativa por par: estado, puntos de control acordados con el receptor y persistencia.

Cada nodo guarda dos memorias por cada par con el que habla, una por dirección, porque lo que se aprende es el
estilo de quien escribe:
  - "tx": lo que ESTE nodo le envía al par. Un solo autor (este nodo), así que los mensajes tienen un orden claro.
  - "rx": lo que el par le envía a este nodo. Es una copia de la memoria "tx" del par.

Las dos copias tienen que ser idénticas. Para lograrlo la memoria no cambia en cada mensaje sino en puntos de control
numerados (épocas) que el emisor propone y el receptor verifica:

  1. El emisor numera cada mensaje (seq). Cuando el receptor confirma que lo decodificó bien, el emisor lo anota
     en su registro (seq → ids de token) y el receptor hace lo mismo con los mensajes que decodificó bien.
  2. Cada `cada` mensajes confirmados, el emisor propone una época nueva: {época, época base (0 = memoria vacía),
     lista exacta de seq que incluye, huella}. La lista es explícita, así que un mensaje recibido pero no confirmado
     (ACK perdido) no puede hacer que los dos construyan memorias distintas.
  3. El receptor arma la misma memoria con su propio registro, compara la huella y responde. Solo si coincide, los
     dos pasan a la época nueva. Si falta un mensaje, falta la base o la huella no coincide, el emisor vuelve a
     "sin memoria" (los paquetes usan el aritmético simple) y empieza una cadena nueva.
  4. Cada paquete con memoria lleva la época en el byte marcador. Si el receptor no la tiene, rechaza el paquete
     y el emisor lo reenvía sin memoria.

El estado se guarda en disco, así que reiniciar un nodo no pierde lo aprendido.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.memoria import MEM_EPOCAS, MemoriaAdaptativa, epoca_de_marcador

log = logging.getLogger(__name__)

MAX_ENTRADAS = 40000   # tope de entradas por memoria; al superarlo se aplica olvido
CADA = 5               # mensajes confirmados entre un punto de control y el siguiente
MAX_LOG_RX = 200       # mensajes recibidos que se recuerdan hasta que entren en una época
PUNTOS_RX = 3          # épocas recientes que el receptor conserva


def construir_candidato(base: Optional[MemoriaAdaptativa], listas_de_ids: List[List[int]], epoca: int) -> MemoriaAdaptativa:
    """Memoria de la época `epoca`: la base más los mensajes indicados, en orden. Idéntico en emisor y receptor."""
    m = base.copiar() if base is not None else MemoriaAdaptativa()
    for ids in listas_de_ids:
        m.aprender(ids)
    m.limitar(MAX_ENTRADAS)
    m.epoca = epoca
    return m


class EstadoTx:
    def __init__(self) -> None:
        self.punto: Optional[MemoriaAdaptativa] = None   # época comprometida (None = sin memoria)
        self.epoca = 0
        self.ultima_epoca = 0        # las épocas no se reutilizan
        self.seq = 0
        self.log: Dict[int, List[int]] = {}               # seq → ids, confirmados y aún fuera de una época


class EstadoRx:
    def __init__(self) -> None:
        self.puntos: Dict[int, MemoriaAdaptativa] = {}   # época → memoria
        self.log: Dict[int, List[int]] = {}              # seq → ids, recibidos bien y aún fuera de una época


def _seguro(par: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", par)[:64]


class GestorMemoria:
    def __init__(self, directorio: Optional[Path] = None, activo: bool = True, cada: int = CADA) -> None:
        self.dir = Path(directorio) if directorio else None
        self.activo = activo
        self.cada = cada
        self._tx: Dict[str, EstadoTx] = {}
        self._rx: Dict[str, EstadoRx] = {}
        self._locks: Dict[str, asyncio.Lock] = {}
        if self.dir:
            self._cargar()

    def lock(self, par: str) -> asyncio.Lock:
        return self._locks.setdefault(par, asyncio.Lock())

    # ── emisor ────────────────────────────────────────────────────────────────
    def _t(self, par: str) -> EstadoTx:
        return self._tx.setdefault(par, EstadoTx())

    def punto_para_enviar(self, par: str) -> Optional[MemoriaAdaptativa]:
        if not self.activo:
            return None
        return self._t(par).punto

    def nuevo_seq(self, par: str) -> int:
        t = self._t(par)
        t.seq += 1
        self._guardar("tx", par)
        return t.seq

    def confirmar(self, par: str, seq: int, ids: List[int]) -> None:
        """El receptor decodificó el mensaje `seq` correctamente."""
        if self.activo and ids:
            self._t(par).log[seq] = list(ids)
            self._guardar("tx", par)

    def propuesta(self, par: str) -> Optional[Tuple[dict, MemoriaAdaptativa]]:
        """Época nueva a proponer, o None si todavía no hay suficientes mensajes confirmados."""
        t = self._t(par)
        if not self.activo or len(t.log) < self.cada:
            return None
        seqs = sorted(t.log)
        epoca = t.ultima_epoca + 1
        cand = construir_candidato(t.punto, [t.log[s] for s in seqs], epoca)
        return {"epoca": epoca, "base": t.epoca, "seqs": seqs, "huella": cand.huella()}, cand

    def comprometer(self, par: str, prop: dict, cand: MemoriaAdaptativa) -> None:
        t = self._t(par)
        t.punto, t.epoca, t.ultima_epoca = cand, prop["epoca"], prop["epoca"]
        for s in prop["seqs"]:
            t.log.pop(s, None)
        self._guardar("tx", par, con_puntos=True)

    def descartar_tx(self, par: str) -> None:
        """Vuelve a 'sin memoria' y empieza una cadena nueva (el receptor no tiene lo que el emisor creía)."""
        t = self._t(par)
        t.punto, t.epoca = None, 0
        t.log.clear()
        self._guardar("tx", par, con_puntos=True)

    # ── receptor ──────────────────────────────────────────────────────────────
    def _r(self, par: str) -> EstadoRx:
        return self._rx.setdefault(par, EstadoRx())

    def registrar(self, par: str, seq: int, ids: List[int]) -> None:
        """Este nodo decodificó bien el mensaje `seq` del par."""
        if not self.activo or not ids:
            return
        r = self._r(par)
        r.log[seq] = list(ids)
        while len(r.log) > MAX_LOG_RX:
            del r.log[min(r.log)]
        self._guardar("rx", par)

    def memoria_para(self, par: str, marcador: int) -> Optional[MemoriaAdaptativa]:
        """Memoria que corresponde al marcador de un paquete (la época más reciente que coincide)."""
        if not self.activo:
            return None
        e6 = epoca_de_marcador(marcador)
        cands = [e for e in self._r(par).puntos if e % MEM_EPOCAS == e6]
        return self._r(par).puntos[max(cands)] if cands else None

    def evaluar_propuesta(self, par: str, prop: dict) -> dict:
        """Arma la misma memoria con el registro propio y la acepta solo si la huella coincide."""
        if not self.activo:
            return {"ok": False, "motivo": "memoria desactivada"}
        r = self._r(par)
        base = None
        if prop["base"] != 0:
            base = r.puntos.get(prop["base"])
            if base is None:
                return {"ok": False, "motivo": "base"}
        faltan = [s for s in prop["seqs"] if s not in r.log]
        if faltan:
            return {"ok": False, "motivo": "faltan", "faltan": faltan}
        cand = construir_candidato(base, [r.log[s] for s in prop["seqs"]], prop["epoca"])
        if cand.huella() != prop["huella"]:
            return {"ok": False, "motivo": "huella"}
        r.puntos[prop["epoca"]] = cand
        for viejo in sorted(r.puntos)[:-PUNTOS_RX]:
            del r.puntos[viejo]
        for s in prop["seqs"]:
            r.log.pop(s, None)
        self._guardar("rx", par, con_puntos=True)
        return {"ok": True, "huella": cand.huella()}

    # ── administración ────────────────────────────────────────────────────────
    def reiniciar(self, par: Optional[str] = None) -> int:
        """Borra la memoria (ambas direcciones) de un par o de todos. Devuelve cuántos pares se borraron."""
        pares = [par] if par else sorted(set(self._tx) | set(self._rx))
        for p in pares:
            self._tx.pop(p, None)
            self._rx.pop(p, None)
            if self.dir:
                for f in self.dir.glob(f"*_{_seguro(p)}*.json"):
                    f.unlink(missing_ok=True)
        return len(pares)

    def estado(self) -> List[dict]:
        out = []
        for par in sorted(set(self._tx) | set(self._rx)):
            t, r = self._tx.get(par), self._rx.get(par)
            out.append({
                "par": par,
                "tx": None if t is None else {
                    "epoca": t.epoca, "mensajes_enviados": t.seq, "pendientes": len(t.log),
                    "entradas": t.punto.tamano() if t.punto else 0, "huella": t.punto.huella() if t.punto else None},
                "rx": None if r is None else {
                    "epocas": sorted(r.puntos), "pendientes": len(r.log),
                    "entradas": r.puntos[max(r.puntos)].tamano() if r.puntos else 0,
                    "huella": r.puntos[max(r.puntos)].huella() if r.puntos else None},
            })
        return out

    # ── persistencia ──────────────────────────────────────────────────────────
    def _ruta(self, dire: str, par: str, parte: str) -> Path:
        return self.dir / f"{dire}_{_seguro(par)}_{parte}.json"

    @staticmethod
    def _escribir(ruta: Path, obj) -> None:
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj), encoding="utf-8")
        os.replace(tmp, ruta)

    def _guardar(self, dire: str, par: str, con_puntos: bool = False) -> None:
        if not self.dir:
            return
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            if dire == "tx":
                t = self._t(par)
                self._escribir(self._ruta("tx", par, "meta"), {
                    "par": par, "epoca": t.epoca, "ultima_epoca": t.ultima_epoca, "seq": t.seq,
                    "log": {str(k): v for k, v in t.log.items()}})
                if con_puntos:
                    self._escribir(self._ruta("tx", par, "puntos"), {"punto": t.punto.a_dict() if t.punto else None})
            else:
                r = self._r(par)
                self._escribir(self._ruta("rx", par, "meta"), {"par": par, "log": {str(k): v for k, v in r.log.items()}})
                if con_puntos:
                    self._escribir(self._ruta("rx", par, "puntos"), {"puntos": {str(e): m.a_dict() for e, m in r.puntos.items()}})
        except OSError as exc:
            log.warning("No se pudo guardar la memoria de %s: %s", par, exc)

    def _cargar(self) -> None:
        if not self.dir or not self.dir.exists():
            return
        for f in self.dir.glob("tx_*_meta.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                t = EstadoTx()
                t.epoca, t.ultima_epoca, t.seq = d["epoca"], d["ultima_epoca"], d["seq"]
                t.log = {int(k): v for k, v in d["log"].items()}
                pf = f.with_name(f.name.replace("_meta", "_puntos"))
                if pf.exists():
                    p = json.loads(pf.read_text(encoding="utf-8")).get("punto")
                    t.punto = MemoriaAdaptativa.desde_dict(p) if p else None
                if t.epoca and t.punto is None:      # estado incoherente: empezar de nuevo
                    t.epoca = 0
                    t.log.clear()
                self._tx[d["par"]] = t
            except (OSError, ValueError, KeyError) as exc:
                log.warning("Memoria tx ilegible (%s): %s", f.name, exc)
        for f in self.dir.glob("rx_*_meta.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                r = EstadoRx()
                r.log = {int(k): v for k, v in d["log"].items()}
                pf = f.with_name(f.name.replace("_meta", "_puntos"))
                if pf.exists():
                    r.puntos = {int(e): MemoriaAdaptativa.desde_dict(m)
                                for e, m in json.loads(pf.read_text(encoding="utf-8")).get("puntos", {}).items()}
                self._rx[d["par"]] = r
            except (OSError, ValueError, KeyError) as exc:
                log.warning("Memoria rx ilegible (%s): %s", f.name, exc)
