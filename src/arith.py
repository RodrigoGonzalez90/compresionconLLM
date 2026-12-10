"""
Codificador aritmético entero para compresión guiada por LM.

Cada token se codifica con su probabilidad real (no con su posición): un token con
p=0.99 cuesta ~0.015 bits en lugar de 1. Símbolos por posición: ranks 0..K-1 del top-K
más un ESCAPE (token fuera del top-K) seguido de su vocab ID con distribución uniforme.

Determinismo: todo es aritmética entera salvo la derivación de frecuencias a partir de
los logprobs (math.exp + floor sobre float64). Los nodos deben generar logprobs idénticos
bit a bit; el handshake lo verifica con `fpa` (hash de las tablas de frecuencias sobre el
texto de calibración). Un solo bit distinto desincroniza el resto del bloque (el CRC lo
detecta, no lo repara), por eso este formato solo se usa con pares verificados.

Formato del paquete:
  0x41 + varint(n_tokens) + crc8(texto) + payload   (payload sin ceros finales)
"""

from __future__ import annotations

import math
from typing import List, Tuple

HDR_ARIT = 0x41  # 'A'

TOTAL_BITS = 16
TOTAL = 1 << TOTAL_BITS

_TOP = (1 << 32) - 1
_HALF = 1 << 31
_QUARTER = 1 << 30


# ─── Frecuencias ───────────────────────────────────────────────────────────────

def freqs_from_top(top: List[Tuple[int, float]]) -> Tuple[List[int], int]:
    """
    (id, logprob) del top-K → (freq por rank, freq del escape), con suma exacta = TOTAL.
    Cada símbolo recibe al menos 1; el resto se reparte proporcional a su probabilidad y
    el sobrante de redondeo va al rank 0. logprob normalizado sobre el vocabulario completo,
    así que 1 - Σp es la masa fuera del top-K.
    """
    n = len(top)
    ps = [math.exp(lp) for _, lp in top]
    p_esc = max(0.0, 1.0 - sum(ps))
    budget = TOTAL - (n + 1)
    f = [1 + int(p * budget) for p in ps]
    fe = 1 + int(p_esc * budget)
    f[0] += TOTAL - sum(f) - fe
    return f, fe


# ─── Codificador / decodificador ───────────────────────────────────────────────

class ArithEncoder:
    def __init__(self) -> None:
        self.low = 0
        self.high = _TOP
        self.pending = 0
        self.bits: List[int] = []

    def _emit(self, bit: int) -> None:
        self.bits.append(bit)
        if self.pending:
            self.bits.extend([1 - bit] * self.pending)
            self.pending = 0

    def encode(self, cum: int, freq: int, total: int) -> None:
        rng = self.high - self.low + 1
        self.high = self.low + rng * (cum + freq) // total - 1
        self.low = self.low + rng * cum // total
        while True:
            if self.high < _HALF:
                self._emit(0)
            elif self.low >= _HALF:
                self._emit(1)
                self.low -= _HALF
                self.high -= _HALF
            elif self.low >= _QUARTER and self.high < _HALF + _QUARTER:
                self.pending += 1
                self.low -= _QUARTER
                self.high -= _QUARTER
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1

    def encode_uniform(self, value: int, nbits: int) -> None:
        """Valor de nbits bits con distribución uniforme (en trozos de ≤16 bits)."""
        while nbits > 0:
            k = min(TOTAL_BITS, nbits)
            nbits -= k
            self.encode((value >> nbits) & ((1 << k) - 1), 1, 1 << k)

    def finish(self) -> bytes:
        self.pending += 1
        self._emit(0 if self.low < _QUARTER else 1)
        bits = self.bits
        while len(bits) % 8:
            bits.append(0)
        out = bytearray()
        for i in range(0, len(bits), 8):
            b = 0
            for x in bits[i:i + 8]:
                b = (b << 1) | x
            out.append(b)
        # El decoder lee ceros más allá del final → los ceros finales no hace falta enviarlos
        return bytes(out).rstrip(b"\x00")


class ArithDecoder:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.low = 0
        self.high = _TOP
        self.code = 0
        for _ in range(32):
            self.code = (self.code << 1) | self._bit()

    def _bit(self) -> int:
        i = self.pos >> 3
        b = (self.data[i] >> (7 - (self.pos & 7))) & 1 if i < len(self.data) else 0
        self.pos += 1
        return b

    def target(self, total: int) -> int:
        rng = self.high - self.low + 1
        return ((self.code - self.low + 1) * total - 1) // rng

    def consume(self, cum: int, freq: int, total: int) -> None:
        rng = self.high - self.low + 1
        self.high = self.low + rng * (cum + freq) // total - 1
        self.low = self.low + rng * cum // total
        while True:
            if self.high < _HALF:
                pass
            elif self.low >= _HALF:
                self.low -= _HALF
                self.high -= _HALF
                self.code -= _HALF
            elif self.low >= _QUARTER and self.high < _HALF + _QUARTER:
                self.low -= _QUARTER
                self.high -= _QUARTER
                self.code -= _QUARTER
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1
            self.code = (self.code << 1) | self._bit()

    def decode_uniform(self, nbits: int) -> int:
        val = 0
        while nbits > 0:
            k = min(TOTAL_BITS, nbits)
            nbits -= k
            total = 1 << k
            chunk = self.target(total)
            self.consume(chunk, 1, total)
            val = (val << k) | chunk
        return val


# ─── Un token: lógica común de encoder y decoder ──────────────────────────────

def encode_token(enc: ArithEncoder, top: List[Tuple[int, float]], tok_id: int, id_bits: int) -> int:
    """Codifica tok_id dado el top-K. Retorna su rank, o len(top) si fue escape."""
    f, fe = freqs_from_top(top)
    rank = next((r for r, (tid, _) in enumerate(top) if tid == tok_id), None)
    if rank is None:
        enc.encode(TOTAL - fe, fe, TOTAL)
        enc.encode_uniform(tok_id, id_bits)
        return len(top)
    enc.encode(sum(f[:rank]), f[rank], TOTAL)
    return rank


def decode_token(dec: ArithDecoder, top: List[Tuple[int, float]], id_bits: int) -> Tuple[int, int]:
    """Decodifica un token. Retorna (rank o len(top) si escape, vocab id)."""
    f, fe = freqs_from_top(top)
    t = dec.target(TOTAL)
    acc = 0
    for r, fr in enumerate(f):
        if t < acc + fr:
            dec.consume(acc, fr, TOTAL)
            return r, top[r][0]
        acc += fr
    dec.consume(acc, fe, TOTAL)
    return len(top), dec.decode_uniform(id_bits)


# ─── Varint (contador de tokens) ──────────────────────────────────────────────

def varint_encode(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def varint_decode(data: bytes, pos: int) -> Tuple[int, int]:
    n = shift = 0
    while True:
        b = data[pos]
        pos += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, pos
        shift += 7
