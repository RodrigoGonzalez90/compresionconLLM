"""Un par del que ya tengo un canal (por su ID de instancia) no debe figurar como «te escribió pero no sé cómo responderle»."""
import asyncio
from types import SimpleNamespace

import api.peers as peers
from api.peers import H_INSTANCIA, H_PUERTO, aprender_par


class GestorFalso:
    def __init__(self, vinculados=()):
        self.vinculados = set(vinculados)

    def por_instancia(self, iid):
        return object() if iid in self.vinculados else None


def llamada(iid, host="127.0.0.1", puerto="8002"):
    """Llamada sin dirección utilizable (origen enmascarado por Docker) y sin URL declarada, como el handshake."""
    return SimpleNamespace(headers={H_INSTANCIA: iid, H_PUERTO: puerto}, client=SimpleNamespace(host=host))


def estado(vinculados=()):
    return SimpleNamespace(pares_pendientes={}, gestor_canales=GestorFalso(vinculados),
                           store=SimpleNamespace(listar=lambda: []))


def test_par_desconocido_sin_direccion_queda_pendiente(monkeypatch):
    monkeypatch.setattr(peers, "instancia_id", lambda: "LOCAL")
    st = estado()
    asyncio.run(aprender_par(st, llamada("PAR1"), nombre="nodo-2"))
    assert st.pares_pendientes == {"PAR1": {"nombre": "nodo-2", "puerto": 8002}}


def test_par_con_canal_vinculado_no_queda_pendiente(monkeypatch):
    monkeypatch.setattr(peers, "instancia_id", lambda: "LOCAL")
    st = estado(vinculados={"PAR1"})
    asyncio.run(aprender_par(st, llamada("PAR1"), nombre="nodo-2"))
    assert st.pares_pendientes == {}


def test_un_aviso_viejo_se_retira_cuando_el_par_ya_tiene_canal(monkeypatch):
    monkeypatch.setattr(peers, "instancia_id", lambda: "LOCAL")
    st = estado(vinculados={"PAR1"})
    st.pares_pendientes["PAR1"] = {"nombre": "nodo-2", "puerto": 8002}
    asyncio.run(aprender_par(st, llamada("PAR1"), nombre="nodo-2"))
    assert st.pares_pendientes == {}


def test_la_lista_de_pendientes_descarta_los_que_ya_tienen_canal():
    import api.routes.pares as pares
    st = estado(vinculados={"PAR1"})
    st.pares_pendientes.update({"PAR1": {"nombre": "a", "puerto": 1}, "PAR2": {"nombre": "b", "puerto": 2}})
    request = SimpleNamespace(app=SimpleNamespace(state=st))
    r = asyncio.run(pares.pendientes(request))
    assert r == [{"instancia": "PAR2", "nombre": "b", "puerto": 2}]
    assert "PAR1" not in st.pares_pendientes
