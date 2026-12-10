"""Cada canal muestra solo sus mensajes: el mensaje entrante guarda su canal, se ubican los viejos y 'Limpiar' es por canal."""
import asyncio
from types import SimpleNamespace

import pytest

import api.peers as peers
from api.models import Mensaje
from api.peers import H_INSTANCIA, H_PUERTO, aprender_par, asignar_huerfanos
from api.store import MensajeStore
from src.channels.manager import Canal, GestorCanales


@pytest.fixture(autouse=True)
def sin_disco(monkeypatch):
    monkeypatch.setattr(MensajeStore, "_load", lambda self: None)
    monkeypatch.setattr(MensajeStore, "_save", lambda self: None)
    monkeypatch.setattr(peers, "instancia_id", lambda: "LOCAL")


def msg(id, canal="", par="", direccion="entrante"):
    return Mensaje(id=id, texto_original="x", canal_id=canal, par_instancia=par, direccion=direccion)


def test_limpiar_borra_solo_los_canales_pedidos():
    async def prueba():
        s = MensajeStore()
        for m in (msg("1", "A"), msg("2", "B"), msg("3", ""), msg("4", "A")):
            await s.guardar(m)
        assert await s.limpiar({"A", ""}) == 3
        assert [m.id for m in s.listar()] == ["2"]
        assert await s.limpiar() == 1                 # sin filtro borra todo, como antes
        assert s.listar() == []
    asyncio.run(prueba())


def test_los_mensajes_sin_canal_pasan_a_su_conversacion_cuando_aparece_el_canal():
    async def prueba():
        st = SimpleNamespace(store=MensajeStore())
        for m in (msg("1", "", "PAR1"), msg("2", "", "PAR2"), msg("3", "OTRO", "PAR1")):
            await st.store.guardar(m)
        await asignar_huerfanos(st, SimpleNamespace(id="CANAL1"), "PAR1")
        assert {m.id: m.canal_id for m in st.store.listar()} == {"1": "CANAL1", "2": "", "3": "OTRO"}
        await asignar_huerfanos(st, None, "PAR2")      # sin canal no hace nada
        await asignar_huerfanos(st, SimpleNamespace(id="X"), None)
        assert st.store.obtener("2").canal_id == ""
    asyncio.run(prueba())


class Gestor:
    def __init__(self, por_iid=None):
        self.por_iid = por_iid or {}

    def por_instancia(self, iid):
        return self.por_iid.get(iid)


def llamada(iid):
    return SimpleNamespace(headers={H_INSTANCIA: iid, H_PUERTO: "8002"}, client=SimpleNamespace(host="127.0.0.1"))


def test_aprender_par_devuelve_el_canal_aunque_no_pueda_deducir_la_direccion():
    async def prueba():
        canal = SimpleNamespace(id="C1")
        st = SimpleNamespace(pares_pendientes={}, gestor_canales=Gestor({"PAR1": canal}), store=MensajeStore())
        await st.store.guardar(msg("1", "", "PAR1"))
        assert await aprender_par(st, llamada("PAR1"), nombre="nodo-2") is canal
        assert st.store.obtener("1").canal_id == "C1"
        st2 = SimpleNamespace(pares_pendientes={}, gestor_canales=Gestor(), store=MensajeStore())
        assert await aprender_par(st2, llamada("PAR9"), nombre="x") is None        # par sin canal ni dirección
        assert "PAR9" in st2.pares_pendientes
    asyncio.run(prueba())


def test_canal_de_radio_por_direccion_y_medio():
    g = GestorCanales.__new__(GestorCanales)
    lora2 = Canal(nombre="lora-2", peer_url="2", tipo="lora", medio_id="lora")
    rf3 = Canal(nombre="rf-3", peer_url="3", tipo="radio", medio_id="rf")
    web = Canal(nombre="web", peer_url="http://x:8002", tipo="http")
    g._canales = {c.id: c for c in (lora2, rf3, web)}
    assert g.por_direccion_radio("lora", 2) is lora2
    assert g.por_direccion_radio("rf", "3") is rf3
    assert g.por_direccion_radio("lora", 3) is None         # misma dirección en otro medio no cuenta
    assert g.por_direccion_radio("lora", "http://x:8002") is None
