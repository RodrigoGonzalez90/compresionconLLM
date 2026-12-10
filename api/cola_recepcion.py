"""
Cola de recepción.

Antes, POST /api/recibir descomprimía el paquete dentro de la misma petición y recién entonces le contestaba al
emisor, que esperaba como máximo 120 s. Con mensajes largos (unos 15 ms por token) eso fijaba un tope de tamaño
arbitrario y dejaba el servidor del receptor ocupado mientras tanto.

Ahora el receptor:
  1. acepta el paquete enseguida y contesta "aceptado" (el paquete es chico y llega rápido),
  2. lo deja en esta cola y lo descomprime en segundo plano, de a uno y en orden de llegada,
  3. guarda el resultado para que el emisor lo consulte (GET /api/recepcion/{id}) y avisa a la web.

El emisor consulta el resultado en lugar de recibir una llamada de vuelta: así no hace falta conocer su dirección de
retorno. Un solo trabajador descomprime por vez, lo cual también conserva el orden por emisor que necesita la memoria
adaptativa (cada mensaje usa lo aprendido de los anteriores).
"""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

log = logging.getLogger(__name__)

MAX_PENDIENTES = 50      # mensajes en espera de descomprimirse; más que eso se rechaza para proteger al nodo
MAX_RESULTADOS = 300     # resultados recordados para que el emisor los consulte


class ColaLlena(Exception):
    """No hay lugar en la cola de recepción."""


@dataclass
class Entrada:
    id: str
    datos: bytes
    par: Optional[str]       # identidad (instancia) del emisor
    con_memoria: bool
    seq: Optional[int]


async def _difundir_ws(evento: str, data: dict) -> None:
    from api.routes.ws import manager
    await manager.broadcast(evento, data)


class ColaRecepcion:
    def __init__(self, st, difundir: Optional[Callable[[str, dict], Awaitable[None]]] = None,
                 max_pendientes: int = MAX_PENDIENTES):
        self.st = st                       # app.state: store, memoria, lm_decoder
        self._difundir = difundir or _difundir_ws
        self._max = max_pendientes
        self._q: asyncio.Queue = asyncio.Queue()
        self._pend: "OrderedDict[str, Entrada]" = OrderedDict()
        self._res: "OrderedDict[str, dict]" = OrderedDict()
        self._tarea: Optional[asyncio.Task] = None

    # ── ciclo de vida ─────────────────────────────────────────────────────────

    def arrancar(self) -> None:
        if self._tarea is None or self._tarea.done():
            self._tarea = asyncio.create_task(self._trabajar())

    async def detener(self) -> None:
        if self._tarea is not None:
            self._tarea.cancel()
            try:
                await self._tarea
            except asyncio.CancelledError:
                pass
            self._tarea = None

    # ── API ───────────────────────────────────────────────────────────────────

    def hay_lugar(self) -> bool:
        return len(self._pend) < self._max

    def pendientes(self) -> int:
        return len(self._pend)

    def encolar(self, e: Entrada) -> int:
        """Pone un paquete en la cola. Devuelve cuántos hay antes (0 = el próximo)."""
        if not self.hay_lugar():
            raise ColaLlena()
        pos = len(self._pend)
        self._pend[e.id] = e
        self._guardar_res(e.id, {"estado": "en_cola"})
        self._q.put_nowait(e)
        return pos

    def estado(self, id: str) -> Optional[dict]:
        """Resultado para el emisor. None si este nodo no conoce el mensaje (por ejemplo, se reinició)."""
        r = self._res.get(id)
        if r is None:
            return None
        out = dict(r)
        if out["estado"] in ("en_cola", "decodificando") and id in self._pend:
            out["posicion"] = list(self._pend).index(id)
        return out

    # ── trabajo en segundo plano ──────────────────────────────────────────────

    def _guardar_res(self, id: str, r: dict) -> None:
        self._res[id] = r
        self._res.move_to_end(id)
        while len(self._res) > MAX_RESULTADOS:
            self._res.popitem(last=False)

    async def _emitir_estado(self, id: str) -> None:
        m = self.st.store.obtener(id)
        if m is not None:
            await self._difundir("estado_actualizado", m.dict_ui())

    async def _trabajar(self) -> None:
        while True:
            e = await self._q.get()
            try:
                await self._procesar(e)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # un mensaje defectuoso no debe parar la cola
                log.exception("Cola de recepción: falló %s", e.id)
                self._guardar_res(e.id, {"estado": "error", "motivo": str(exc), "crc_ok": False})
                await self.st.store.actualizar(e.id, estado="error_rx", detalle=f"Error al descomprimir: {exc}")
                await self._emitir_estado(e.id)
            finally:
                self._pend.pop(e.id, None)
                self._q.task_done()

    async def _procesar(self, e: Entrada) -> None:
        st = self.st
        self._guardar_res(e.id, {"estado": "decodificando"})
        await st.store.actualizar(e.id, detalle="Descomprimiendo…")
        await self._emitir_estado(e.id)

        # La memoria es la de ESTE emisor, y se elige al descomprimir (el marcador del paquete indica la época)
        memoria = st.memoria.memoria_para(e.par, e.datos[0]) if (e.con_memoria and e.par) else None
        decoded = await asyncio.to_thread(st.lm_decoder.decodificar, e.datos, memoria=memoria)

        if e.con_memoria and not decoded.crc_ok:
            # No tengo esa memoria (o no coincide): no guardo nada y el emisor reenvía sin memoria
            await st.store.eliminar(e.id)
            await self._difundir("mensaje_eliminado", {"id": e.id})
            self._guardar_res(e.id, {"estado": "memoria_error", "crc_ok": False, "decode_ms": decoded.decode_ms})
            return

        if e.par and e.seq is not None and decoded.crc_ok and decoded.tok_ids:
            st.memoria.registrar(e.par, e.seq, decoded.tok_ids)

        texto = decoded.texto_reconstruido
        bytes_orig = len(texto.encode("utf-8"))
        bytes_rx = len(e.datos)
        ratio = round((1 - bytes_rx / bytes_orig) * 100, 1) if bytes_orig else 0.0
        ok = decoded.crc_ok
        await st.store.actualizar(
            e.id,
            texto_original=texto, texto_reconstruido=texto, esqueleto=decoded.esqueleto,
            estado="recibido" if ok else "error_rx",
            bytes_original=bytes_orig, ratio_pct=ratio, n_tokens=len(decoded.ids_tokens),
            confianza_ml=decoded.confianza_modelo, encoding=f"lossless/{decoded.modo}",
            decode_ms=decoded.decode_ms,
            detalle="" if ok else "El CRC no coincide: el texto no se pudo verificar",
        )
        self._guardar_res(e.id, {
            "estado": "verificado" if ok else "error_crc", "crc_ok": ok,
            "texto_reconstruido": texto, "esqueleto": decoded.esqueleto,
            "confianza_ml": decoded.confianza_modelo, "decode_ms": decoded.decode_ms, "bytes_tx": bytes_rx,
        })
        await self._emitir_estado(e.id)
