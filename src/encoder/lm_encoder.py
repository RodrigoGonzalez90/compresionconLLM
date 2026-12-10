"""
Compresor lossless basado en rangos de modelo de lenguaje.

Cada token del texto se codifica por su posición (rango) en la distribución
de probabilidad del LM dado el contexto previo. El receptor, con el mismo LM
y el mismo contexto, reconstruye exactamente el token original.

Esquema de bits por rango:
  Rango 0       →  0                          (1 bit)
  Rango 1-3     →  10 rr                      (4 bits)
  Rango 4-15    →  110 rrrr                   (7 bits)
  Rango 16-63   →  1110 rrrrrr                (10 bits)
  OOV compacto  →  1111 1 [id: id_bits bits]  (5 + id_bits bits, ej. 23 para vocab ~152k)
  OOV UTF-8     →  1111 0 LLLLLLLL [L bytes]  (13 + 8L bits, fallback Ollama)

Header del paquete:
  0x4C + uint32(CRC32) + uint16(N) + bits  →  lossless (N = número de tokens)
  0x52 + utf8                               →  raw UTF-8 (fallback adaptativo)

El CRC32 permite al decoder verificar que la reconstrucción fue exacta.
"""

from __future__ import annotations

import logging
import math
import os
import struct
import time
import zlib
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from src.arith import HDR_ARIT, ArithEncoder, encode_token, varint_encode
from src.bloqueo import usar_modelo
from src.llm_backend import BLOCK_TOKENS, LLMBackend, TOP_K, normalize_token
from src.memoria import MemoriaAdaptativa, encode_token_mem, es_marcador_mem, marcador_mem

log = logging.getLogger(__name__)

HDR_LOSSLESS = b"\x4C"   # 'L'
HDR_RAW      = b"\x52"   # 'R'

# Umbral dinámico de gap: se escala linealmente con la entropía de Shannon del top-20.
# Baja entropía (modelo seguro) → umbral pequeño → más ranks, mejor compresión.
# Alta entropía (modelo inseguro) → umbral grande → más OOV, reconstrucción más segura.
GAP_MIN = 0.001          # umbral cuando el modelo es casi determinista
GAP_MAX = 0.1            # umbral cuando la distribución es plana
_H_MAX  = math.log(20)   # entropía máxima posible de una distribución uniforme sobre 20 tokens


def _dynamic_gap(top: List[Tuple[str, float]]) -> float:
    """Gap mínimo de logprob requerido, calculado a partir de la entropía del top-20."""
    probs = [math.exp(lp) for _, lp in top]
    s = sum(probs)
    if s <= 0:
        return GAP_MAX
    h = -sum((p / s) * math.log(p / s) for p in probs if p > 0)
    t = min(h / _H_MAX, 1.0)   # t ∈ [0, 1]
    return GAP_MIN + t * (GAP_MAX - GAP_MIN)


def rank_seguro(top: List[Tuple], rank: int, gap_min: Optional[float] = None) -> bool:
    """
    True si el token en `rank` puede codificarse por rank sin riesgo de que el receptor
    vea otro orden. gap_min=None → nodos idénticos (solo vecino inferior); con gap_min
    (par de otra arquitectura) también vecino superior y borde del top-K.
    """
    req = _dynamic_gap(top) if gap_min is None else max(_dynamic_gap(top), gap_min)
    lp = top[rank][1]
    if rank < len(top) - 1 and lp - top[rank + 1][1] < req:
        return False
    if gap_min is not None:
        if rank > 0 and top[rank - 1][1] - lp < req:
            return False
        if lp - top[-1][1] < req:
            return False
    return True


def bits_de_rank(rank: Optional[int], id_bits: int) -> int:
    """Costo en bits de un token: rank (None = OOV compacto)."""
    if rank is None:
        return 5 + id_bits
    if rank == 0:
        return 1
    if rank <= 3:
        return 4
    if rank <= 15:
        return 7
    return 10


@dataclass
class PaqueteLossless:
    datos: bytes
    texto_original: str
    rangos: List[int]
    bytes_originales: int
    bytes_transmitidos: int
    modo: str = "lossless"
    encode_ms: float = 0.0
    codec: str = "rank"   # "rank" (esquema por posición) | "arit" (codificador aritmético)
    tok_ids: List[int] = field(default_factory=list)  # ids de vocabulario de los tokens (para que la memoria aprenda)

    @property
    def n_tokens(self) -> int:
        return len(self.rangos)

    @property
    def tokens_count(self) -> int:
        return self.n_tokens

    @property
    def porcentaje_ahorro(self) -> float:
        if self.bytes_originales == 0:
            return 0.0
        return (1.0 - self.bytes_transmitidos / self.bytes_originales) * 100.0

    @property
    def esqueleto(self) -> str:
        extra = "·arit" if self.codec == "arit" and self.modo == "lossless" else ""
        if extra and self.datos and es_marcador_mem(self.datos[0]):
            extra += "·mem"   # paquete con memoria adaptativa
        return f"[lossless·{self.n_tokens}tok·{self.modo}{extra}]"

    @property
    def ids_tokens(self) -> List[int]:
        return self.rangos

    @property
    def rank_distribution(self) -> dict:
        """Porcentaje de tokens en cada bucket de rank (para diagnóstico)."""
        if not self.rangos:
            return {}
        n = len(self.rangos)
        counts = {"r0": 0, "r1_3": 0, "r4_15": 0, "r16_63": 0, "oov": 0}
        for r in self.rangos:
            if r == 0:
                counts["r0"] += 1
            elif r <= 3:
                counts["r1_3"] += 1
            elif r <= 15:
                counts["r4_15"] += 1
            elif r <= 63:
                counts["r16_63"] += 1
            else:
                counts["oov"] += 1
        return {k: round(100 * v / n, 1) for k, v in counts.items()}


# ─── Codificación de rangos ────────────────────────────────────────────────────

def _encode_rank_bits(rank: int) -> List[int]:
    if rank == 0:
        return [0]
    if 1 <= rank <= 3:
        r = rank - 1
        return [1, 0, (r >> 1) & 1, r & 1]
    if 4 <= rank <= 15:
        r = rank - 4
        return [1, 1, 0, (r >> 3) & 1, (r >> 2) & 1, (r >> 1) & 1, r & 1]
    # 16-63
    r = rank - 16
    return [1, 1, 1, 0,
            (r >> 5) & 1, (r >> 4) & 1, (r >> 3) & 1,
            (r >> 2) & 1, (r >> 1) & 1,  r       & 1]


def _encode_oov(tok_str: str, oov_id: int, id_bits: int) -> List[int]:
    """
    Codifica un token OOV.
    Compacto (1111 1 [id]):  cuando id_bits > 0 y el ID es válido.
    UTF-8   (1111 0 L [bytes]): fallback para Ollama o IDs no disponibles.
    """
    if id_bits > 0 and oov_id >= 0:
        bits: List[int] = [1, 1, 1, 1, 1]   # prefijo + discriminador=1
        for i in range(id_bits - 1, -1, -1):
            bits.append((oov_id >> i) & 1)
        return bits
    # UTF-8 fallback
    b = tok_str.encode("utf-8")
    L = len(b)
    bits = [1, 1, 1, 1, 0]                  # prefijo + discriminador=0
    for i in range(7, -1, -1):
        bits.append((L >> i) & 1)
    for byte in b:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    return bits


def _bits_to_bytes(bits: List[int]) -> bytes:
    while len(bits) % 8:
        bits.append(0)
    out = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i : i + 8]:
            byte = (byte << 1) | b
        out.append(byte)
    return bytes(out)


# ─── LMEncoder ────────────────────────────────────────────────────────────────

class LMEncoder:
    """
    Compresor lossless usando la distribución del LM para codificar rangos.
    Acepta cualquier LLMBackend (Ollama, LlamaCpp, etc.).
    """

    def __init__(self, backend: LLMBackend):
        self.backend = backend
        vs = backend.vocab_size
        self._id_bits = vs.bit_length() if vs > 0 else 0

    def _next_token_from_hf(self, text_remaining: str) -> str:
        return self.backend.next_token(text_remaining)

    def _comprimir_arit(self, texto: str, tok_pairs, bytes_orig: int, t0: float,
                        memoria: Optional[MemoriaAdaptativa] = None) -> PaqueteLossless:
        """Camino aritmético: mismas llamadas al backend que el decoder, un solo flujo.

        Con `memoria`, la tabla de frecuencias de cada token mezcla la del modelo con la estadística
        del emisor (ver src/memoria.py); el decodificador debe recibir una memoria idéntica.
        """
        enc = ArithEncoder()
        rangos: List[int] = []
        n = len(tok_pairs)
        top: List[Tuple[int, float]] = []
        ids = [i for _, i in tok_pairs]
        k_arit = getattr(self.backend, "top_k_arit", None)   # K de la tabla del aritmético (backend real)
        pk = (k_arit,) if k_arit else ()
        for k, (_tok, tok_id) in enumerate(tok_pairs):
            if k % BLOCK_TOKENS == 0:
                top = self.backend.start_block(*pk)
            if memoria is None:
                rangos.append(min(encode_token(enc, top, tok_id, self._id_bits), TOP_K))
            else:
                rangos.append(min(encode_token_mem(enc, top, tok_id, self._id_bits, memoria, ids[max(0, k - 2):k]), TOP_K))
            if (k + 1) % BLOCK_TOKENS and k + 1 < n:
                top = self.backend.advance(tok_id, *pk)

        raw_bytes = texto.encode("utf-8")
        crc8 = zlib.crc32(raw_bytes) & 0xFF
        if memoria is None:
            datos_lossless = bytes([HDR_ARIT]) + varint_encode(n) + bytes([crc8]) + enc.finish()
        else:
            datos_lossless = bytes([marcador_mem(memoria.epoca)]) + varint_encode(n) + bytes([crc8]) + enc.finish()
        datos_raw = HDR_RAW + raw_bytes
        if len(datos_raw) <= len(datos_lossless):
            datos, modo = datos_raw, "raw"
        else:
            datos, modo = datos_lossless, "lossless"
        return PaqueteLossless(
            datos=datos, texto_original=texto, rangos=rangos, bytes_originales=bytes_orig,
            bytes_transmitidos=len(datos), modo=modo, codec="arit",
            encode_ms=(time.perf_counter() - t0) * 1000, tok_ids=ids,
        )

    def comprimir(self, *args, **kwargs) -> PaqueteLossless:
        """Comprime un mensaje (ver `_comprimir`). Toma el candado del modelo: la API codifica y decodifica
        en hilos distintos y el contexto del modelo es uno solo."""
        with usar_modelo(self.backend):
            return self._comprimir(*args, **kwargs)

    def _comprimir(
        self,
        texto: str,
        gap_min: Optional[float] = None,
        force_raw: bool = False,
        arit: Optional[bool] = None,
        memoria: Optional[MemoriaAdaptativa] = None,
    ) -> PaqueteLossless:
        """
        gap_min: ventaja mínima (logprob) sobre ambos vecinos y sobre el fondo del top-K
                 para usar rank; se calcula en el handshake con un par de otra arquitectura.
                 None = nodos idénticos (chequeo estándar).
        force_raw: omite el LM y emite el paquete raw (par incompatible).
        arit: usa el codificador aritmético (requiere par con logprobs idénticos, verificado
              en el handshake). None → variable de entorno LM_ARIT (activo salvo LM_ARIT=0), que es
              lo que rige en canales sin handshake (radio). Ignorado si hay gap_min o el backend
              no expone IDs (Ollama).
        """
        t0 = time.perf_counter()
        bytes_orig = len(texto.encode("utf-8"))
        if force_raw:
            datos = HDR_RAW + texto.encode("utf-8")
            return PaqueteLossless(
                datos=datos, texto_original=texto, rangos=[], bytes_originales=bytes_orig,
                bytes_transmitidos=len(datos), modo="raw",
                encode_ms=(time.perf_counter() - t0) * 1000,
            )
        self.backend.reset()  # KV cache limpio → determinismo

        bits: List[int] = []
        rangos: List[int] = []
        oov_count = 0

        # Tokenizar con IDs → boundaries canónicos + IDs para OOV compacto
        if hasattr(self.backend, "tokenize_with_ids"):
            tok_pairs = self.backend.tokenize_with_ids(texto)
        elif hasattr(self.backend, "tokenize_text"):
            tok_pairs = [(t, -1) for t in self.backend.tokenize_text(texto)]
        else:
            tok_pairs = [(c, -1) for c in texto]
        tok_pairs = [(t, i) for t, i in tok_pairs if t]

        if arit is None:
            arit = os.getenv("LM_ARIT", "1") != "0"   # activo por defecto; LM_ARIT=0 lo apaga
        if (arit and gap_min is None and hasattr(self.backend, "start_block")
                and all(i >= 0 for _, i in tok_pairs)):
            return self._comprimir_arit(texto, tok_pairs, bytes_orig, t0, memoria)

        def emit(matched_rank: Optional[int], top, tok: str, tok_id: int) -> None:
            nonlocal oov_count
            # Si la ventaja sobre el vecino es demasiado pequeña, dos nodos podrían ver
            # rankings distintos por no-determinismo numérico → OOV.
            if matched_rank is not None and not rank_seguro(top, matched_rank, gap_min):
                matched_rank = None
            if matched_rank is not None:
                bits.extend(_encode_rank_bits(matched_rank))
                rangos.append(matched_rank)
            else:
                bits.extend(_encode_oov(tok, tok_id, self._id_bits))
                rangos.append(TOP_K)
                oov_count += 1

        if hasattr(self.backend, "start_block") and all(i >= 0 for _, i in tok_pairs):
            # Camino por IDs, idéntico al del decoder (mismas llamadas → mismos logits).
            # Bloques de BLOCK_TOKENS con contexto propio para no exceder n_ctx.
            # No se usa teacher forcing: evaluar por lotes da logits distintos (~0.5-1.0)
            # a los de token a token, y el decoder no puede replicarlos.
            n = len(tok_pairs)
            top: List[Tuple[int, float]] = []
            for k, (tok, tok_id) in enumerate(tok_pairs):
                if k % BLOCK_TOKENS == 0:
                    top = self.backend.start_block()
                matched = next(
                    (r for r, (tid, _) in enumerate(top) if tid == tok_id), None
                )
                emit(matched, top, tok, tok_id)
                if (k + 1) % BLOCK_TOKENS and k + 1 < n:
                    top = self.backend.advance(tok_id)
        else:
            # Camino por strings (Ollama): una consulta por token.
            context = ""
            for tok, tok_id in tok_pairs:
                top = self.backend.top_tokens(context)
                matched = next(
                    (r for r, (s, _) in enumerate(top) if normalize_token(s) == tok), None
                )
                emit(matched, top, tok, tok_id)
                context += tok

        if rangos:
            log.debug(
                "comprimir: %d tokens, %d OOV (%.0f%%)",
                len(rangos), oov_count, 100 * oov_count / len(rangos),
            )

        payload = _bits_to_bytes(list(bits))
        n_tok = len(rangos)
        crc32 = zlib.crc32(texto.encode("utf-8")) & 0xFFFFFFFF
        datos_lossless = HDR_LOSSLESS + struct.pack(">IH", crc32, n_tok) + payload

        datos_raw = HDR_RAW + texto.encode("utf-8")
        if len(datos_raw) <= len(datos_lossless):
            datos = datos_raw
            modo  = "raw"
        else:
            datos = datos_lossless
            modo  = "lossless"

        encode_ms = (time.perf_counter() - t0) * 1000
        return PaqueteLossless(
            datos=datos,
            texto_original=texto,
            rangos=rangos,
            bytes_originales=bytes_orig,
            bytes_transmitidos=len(datos),
            modo=modo,
            encode_ms=encode_ms,
        )
