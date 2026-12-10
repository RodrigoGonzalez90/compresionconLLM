from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.channels.manager import GestorCanales
from src.encoder.lm_encoder import LMEncoder
from src.decoder.lm_decoder import LMDecoder
from src.llm_backend import build_backend
from src.sync import DATA_DIR, Sincronizador
from api.memoria_pares import GestorMemoria
from src.medios import MedioManager
from src.lora.config import LoRaConfig
from src.lora.transport import LoRaTransport
from api.store import MensajeStore
from api.cola_recepcion import ColaRecepcion
from api.models import Mensaje
from api.routes import mensajes as mensajes_router
from api.routes import ws as ws_router
from api.routes import canales as canales_router
from api.routes import lora as lora_router
from api.routes import firmware as firmware_router
from api.routes import spellcheck as spellcheck_router
from api.routes import archivo as archivo_router
from api.routes import sync as sync_router
from api.routes import medios as medios_router
from api.routes import nodo as nodo_router
from api.routes import pares as pares_router
from api.routes import memoria as memoria_router
from src import nodo as nodo_store
from api.routes.ws import manager as ws_manager

WEB_PATH = ROOT / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    nombre_guardado = nodo_store.cargar()
    node_id     = nombre_guardado or os.getenv("NODE_ID", "nodo-1")
    peer_url    = os.getenv("PEER_URL",    "").strip() or None
    own_url     = os.getenv("OWN_URL",     "").strip() or None
    backend     = os.getenv("BACKEND",     "llamacpp")
    modelo      = os.getenv("MODELO",      "qwen2.5:0.5b").strip()
    ollama_host = os.getenv("OLLAMA_HOST", "http://ollama:11434").strip()

    print(f"[meshstatic] Nodo: {node_id}  |  Backend: {backend}  |  Modelo: {modelo}")

    llm_backend = build_backend(backend=backend, modelo=modelo, ollama_host=ollama_host)

    gestor_canales = GestorCanales()
    gestor_canales.inicializar_desde_env(peer_url, node_id)

    lm_encoder = LMEncoder(backend=llm_backend)
    lm_decoder = LMDecoder(backend=llm_backend)
    store      = MensajeStore()
    sync       = Sincronizador(llm_backend) if hasattr(llm_backend, "start_block") else None
    # Memoria adaptativa por par (solo con aritmético verificado; LM_MEMORIA=0 la apaga)
    memoria    = GestorMemoria(DATA_DIR / "memoria",
                               activo=sync is not None and os.getenv("LM_MEMORIA", "1") != "0")

    # ── LoRa transport ────────────────────────────────────────────────────────
    lora_cfg       = LoRaConfig.load()
    lora_transport = LoRaTransport(lora_cfg)

    # Cada medio (LoRa, RF, Bluetooth...) usa los mismos callbacks de recepción y ACK
    def _wire(medio) -> None:
        tr = medio.transporte

        def _on_recv(payload: bytes, src_addr: int, lora_msg_id: int) -> None:
            asyncio.create_task(_handle_lora_recv(payload, src_addr, lora_msg_id,
                                                  lm_decoder, store, app.state.node_id, tr, medio, gestor_canales))

        def _on_ack(db_msg_id: str, crc_ok: bool) -> None:
            asyncio.create_task(_handle_lora_ack(db_msg_id, crc_ok, store))

        tr.on_receive(_on_recv)
        tr.on_ack(_on_ack)

    medios = MedioManager(lora_transport, on_new=_wire)
    _wire(medios.obtener("lora"))
    await medios.conectar_habilitados()

    app.state.node_id        = node_id
    app.state.nodo_configurado = nombre_guardado is not None
    app.state.pares_pendientes = {}
    app.state.own_url        = own_url
    app.state.backend        = backend
    app.state.lm_encoder     = lm_encoder
    app.state.lm_decoder     = lm_decoder
    app.state.gestor_canales = gestor_canales
    app.state.store          = store
    app.state.sync           = sync
    app.state.memoria        = memoria
    app.state.medios         = medios
    app.state.lora_transport = lora_transport

    # Cola de recepción: el paquete se acepta enseguida y se descomprime en segundo plano (api/cola_recepcion.py)
    cola_rx = ColaRecepcion(app.state)
    app.state.cola_rx = cola_rx
    cola_rx.arrancar()
    # Mensajes guardados antes de que cada uno registrara su canal: se ubican en la conversación que les corresponde
    # (entrantes: el canal que se llama como el nodo emisor; salientes: el canal con la URL de destino).
    for m in store.listar():
        if m.canal_id:
            continue
        if m.direccion == "entrante":
            c = next((x for x in gestor_canales.listar() if x.tipo == "http" and x.nombre == m.nodo_origen), None)
        else:
            c = gestor_canales.por_url(m.nodo_destino) if m.nodo_destino.startswith("http") else None
        if c is not None:
            await store.actualizar(m.id, canal_id=c.id, par_instancia=m.par_instancia or c.peer_instancia)

    # Lo que quedó a medias antes de un reinicio no se puede retomar: se marca para que no quede "en cola" para siempre
    for m in store.listar():
        if m.estado == "en_cola":
            await store.actualizar(m.id, estado="error_rx", detalle="El nodo se reinició antes de descomprimirlo")
        elif m.estado == "verificando":
            await store.actualizar(m.id, estado="transmitido",
                                   detalle="Este nodo se reinició antes de recibir la confirmación del destino")

    print(f"[meshstatic] API lista — http://0.0.0.0:{os.getenv('PORT', 8000)}")
    yield

    await cola_rx.detener()
    await medios.desconectar_todos()


async def _handle_lora_recv(
    payload: bytes,
    src_addr: int,
    lora_msg_id: int,
    decoder,
    store: MensajeStore,
    node_id: str,
    lora_transport,
    medio=None,
    gestor_canales=None,
) -> None:
    """Procesa un mensaje recibido por LoRa: decodifica, persiste y envía ACK."""
    decoded = await asyncio.to_thread(decoder.decodificar, payload)   # en un hilo: no frena al servidor
    bytes_orig = len(decoded.texto_reconstruido.encode())
    # El canal de radio hacia ese nodo (si existe) es la conversación a la que pertenece el mensaje
    canal = (gestor_canales.por_direccion_radio(getattr(medio, "id", "lora"), src_addr)
             if gestor_canales is not None and medio is not None else None)
    msg = Mensaje(
        canal_id=canal.id if canal else "",
        texto_original=decoded.texto_reconstruido,
        texto_reconstruido=decoded.texto_reconstruido,
        esqueleto=decoded.esqueleto,
        estado="recibido",
        bytes_tx=len(payload),
        bytes_original=bytes_orig,
        ratio_pct=round((1 - len(payload) / max(bytes_orig, 1)) * 100, 1),
        n_tokens=len(decoded.ids_tokens),
        confianza_ml=decoded.confianza_modelo,
        encoding=f"{medio.tipo if medio else 'lora'}/{decoded.modo}",
        nodo_origen=f"{medio.nombre if medio else 'lora'}:{src_addr}",
        nodo_destino=node_id,
        direccion="entrante",
        timestamp=datetime.now(timezone.utc),
    )
    await store.guardar(msg)
    await ws_manager.broadcast("nuevo_mensaje", msg.dict_ui())

    # Enviar ACK de vuelta al nodo emisor
    try:
        await lora_transport.send_ack(lora_msg_id, decoded.crc_ok, src_addr)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("LoRa ACK TX fallido: %s", exc)


async def _handle_lora_ack(db_msg_id: str, crc_ok: bool, store: MensajeStore) -> None:
    """Cuando llega un ACK: actualiza el estado del mensaje saliente."""
    estado = "confirmado" if crc_ok else "error_rx"
    await store.actualizar(db_msg_id, estado=estado,
                           timestamp_confirmacion=datetime.now(timezone.utc))
    msg = store.obtener(db_msg_id)
    if msg:
        await ws_manager.broadcast("estado_actualizado", msg.dict_ui())


app = FastAPI(
    title="Meshstatic",
    description="Compresión lossless LM sobre LoRa",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(mensajes_router.router)
app.include_router(ws_router.router)
app.include_router(canales_router.router)
app.include_router(lora_router.router)
app.include_router(firmware_router.router)
app.include_router(spellcheck_router.router)
app.include_router(archivo_router.router)
app.include_router(sync_router.router)
app.include_router(medios_router.router)
app.include_router(nodo_router.router)
app.include_router(pares_router.router)
app.include_router(memoria_router.router)

if WEB_PATH.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_PATH)), name="static")


@app.get("/", include_in_schema=False)
async def ui():
    index = WEB_PATH / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"mensaje": "Meshstatic API", "docs": "/docs"}
