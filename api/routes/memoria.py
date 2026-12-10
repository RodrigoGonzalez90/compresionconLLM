"""
Memoria adaptativa por par:
  POST   /api/memoria/proponer   el par propone una época nueva (puntos de control, ver api/memoria_pares.py)
  GET    /api/memoria            estado por par (época, entradas, huella)
  DELETE /api/memoria            borra toda la memoria de este nodo (privacidad)
  DELETE /api/memoria/{par}      borra la memoria de un par
"""
from __future__ import annotations

import asyncio
import logging

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import List

from api.peers import H_INSTANCIA, cabeceras_propias

router = APIRouter(prefix="/api/memoria")
log = logging.getLogger(__name__)

_tareas: set = set()


class Propuesta(BaseModel):
    epoca: int
    base: int
    seqs: List[int]
    huella: str


@router.post("/proponer")
async def proponer_recibida(prop: Propuesta, request: Request):
    par = request.headers.get(H_INSTANCIA)
    if not par:
        raise HTTPException(status_code=400, detail="falta la identidad del emisor")
    return request.app.state.memoria.evaluar_propuesta(par, prop.model_dump())


@router.get("")
async def estado(request: Request):
    g = request.app.state.memoria
    return {"activa": g.activo, "cada": g.cada, "pares": g.estado()}


@router.delete("", status_code=204)
async def borrar_todo(request: Request):
    request.app.state.memoria.reiniciar()


@router.delete("/{par}", status_code=204)
async def borrar_par(par: str, request: Request):
    request.app.state.memoria.reiniciar(par)


async def proponer(st, peer_url: str, par: str) -> None:
    """Propone una época nueva al par si ya hay suficientes mensajes confirmados. Nunca lanza."""
    g = st.memoria
    async with g.lock(par):
        r = g.propuesta(par)
        if r is None:
            return
        prop, cand = r
        try:
            async with httpx.AsyncClient(timeout=30.0, headers=cabeceras_propias(st)) as client:
                resp = await client.post(f"{peer_url}/api/memoria/proponer", json=prop)
                resp.raise_for_status()
                res = resp.json()
        except Exception as exc:
            log.info("Propuesta de memoria a %s sin respuesta (%s); se reintenta con el próximo mensaje", par, exc)
            return
        if res.get("ok"):
            g.comprometer(par, prop, cand)
            log.info("Memoria con %s: época %s (%d entradas)", par, prop["epoca"], cand.tamano())
        else:
            log.warning("El par %s rechazó la época %s (%s): vuelve a empezar sin memoria", par, prop["epoca"], res.get("motivo"))
            g.descartar_tx(par)


def proponer_en_segundo_plano(st, peer_url: str, par: str) -> None:
    t = asyncio.create_task(proponer(st, peer_url, par))
    _tareas.add(t)
    t.add_done_callback(_tareas.discard)
