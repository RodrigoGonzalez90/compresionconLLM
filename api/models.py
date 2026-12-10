from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, List
from pydantic import BaseModel, Field


def _uid() -> str:
    return str(uuid.uuid4())[:8].upper()


def _now() -> datetime:
    return datetime.now(timezone.utc)


ESTADOS = {
    "borrador":    "Borrador",
    "enviando":    "Enviando…",
    "transmitido": "Transmitido",
    "confirmado":  "Confirmado",
    "error_tx":    "Error de transmisión",
    "error_rx":    "Error de recepción (CRC)",
    "recibido":    "Recibido",
    # Cola de recepción: el receptor acepta el paquete enseguida y lo descomprime en segundo plano
    "verificando": "Enviado · verificando…",    # saliente: el par lo recibió, falta que lo descomprima y confirme
    "en_cola":     "En cola · descomprimiendo…",  # entrante: recibido, a la espera de descomprimirse
}


class Mensaje(BaseModel):
    id: str = Field(default_factory=_uid)
    texto_original: str
    esqueleto: Optional[str] = None
    bytes_hex: Optional[str] = None
    texto_reconstruido: Optional[str] = None
    estado: str = "borrador"
    bytes_original: int = 0
    bytes_tx: int = 0
    n_tokens: int = 0
    ratio_pct: float = 0.0
    confianza_ml: float = 0.0
    encoding: str = "lossless"
    timestamp: datetime = Field(default_factory=_now)
    timestamp_confirmacion: Optional[datetime] = None
    nodo_origen: str = ""
    nodo_destino: str = ""
    canal_id: str = ""
    direccion: str = "saliente"
    rank_dist: Optional[Dict[str, float]] = None
    rangos_seq: List[int] = Field(default_factory=list)
    encode_ms: float = 0.0
    decode_ms: float = 0.0
    detalle: str = ""          # texto breve de lo que está pasando (p. ej. "puesto 2 en la cola del destino")
    par_instancia: str = ""    # ID de instancia del nodo que lo envió (entrantes): permite ubicarlo en su conversación

    model_config = {"from_attributes": True}

    def dict_ui(self) -> dict:
        return {
            "id": self.id,
            "texto_original": self.texto_original,
            "esqueleto": self.esqueleto,
            "texto_reconstruido": self.texto_reconstruido,
            "estado": self.estado,
            "estado_label": ESTADOS.get(self.estado, self.estado),
            "bytes_original": self.bytes_original,
            "bytes_tx": self.bytes_tx,
            "n_tokens": self.n_tokens,
            "ratio_pct": round(self.ratio_pct, 1),
            "confianza_ml": round(self.confianza_ml * 100, 1),
            "encoding": self.encoding,
            "timestamp": self.timestamp.isoformat(),
            "timestamp_confirmacion": (
                self.timestamp_confirmacion.isoformat()
                if self.timestamp_confirmacion else None
            ),
            "nodo_origen": self.nodo_origen,
            "nodo_destino": self.nodo_destino,
            "canal_id": self.canal_id,
            "direccion": self.direccion,
            "rank_dist": self.rank_dist,
            "rangos_seq": self.rangos_seq,
            "encode_ms": round(self.encode_ms, 1),
            "decode_ms": round(self.decode_ms, 1),
            "detalle": self.detalle,
        }


# Tope de texto por mensaje (igual al contador de la web). Ya no lo fija el tiempo de espera del emisor:
# el receptor descomprime en una cola en segundo plano. Lo que acota es el cómputo (unos 15 ms por token).
MAX_CHARS_MENSAJE = 50_000


class EnviarRequest(BaseModel):
    texto: str = Field(..., min_length=1, max_length=MAX_CHARS_MENSAJE)
    nodo_destino: str = Field(default="")
    contexto: str = Field(default="")
    canal_id: str = Field(default="")


class RecibirRequest(BaseModel):
    bytes_hex: str
    id_mensaje: str
    nodo_origen: str = "desconocido"
    nodo_origen_url: Optional[str] = None   # URL del emisor para poder responder
    contexto: str = ""
    timestamp_envio: Optional[str] = None
    seq: Optional[int] = None               # número de mensaje de la memoria adaptativa del emisor
    async_ok: bool = False                  # el emisor acepta una respuesta "aceptado" y consulta el resultado después


class RecibirResponse(BaseModel):
    ok: bool = True
    memoria_error: bool = False             # el paquete usaba una memoria que este nodo no tiene: reenviar sin memoria
    id_mensaje: str
    texto_reconstruido: str
    esqueleto: str
    confianza_ml: float
    bytes_tx: int
    crc_ok: bool = True
    decode_ms: float = 0.0
    # Cola de recepción: aceptado=True significa "lo recibí y lo descomprimo en segundo plano". El texto y el CRC
    # se consultan después en GET /api/recepcion/{id_mensaje}. Sin este campo la respuesta es la de siempre
    # (descomprimido en la misma petición), que es lo que esperan los nodos anteriores.
    aceptado: bool = False
    estado: str = ""
    posicion: int = 0                       # cuántos mensajes hay antes en la cola (0 = el próximo)


class EstadoNodo(BaseModel):
    node_id: str
    peer_url: Optional[str]
    backend: str
    total_enviados: int
    total_recibidos: int
    compresion_media_pct: float
    online: bool = True
