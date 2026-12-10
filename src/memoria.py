"""
Memoria adaptativa por emisor.

El modelo de lenguaje no conoce el estilo de quien escribe: los primeros tokens de cada mensaje
(cuando no hay contexto) y los nombres, códigos y frases que el usuario repite le salen caros.
Esta memoria cuenta qué token suele seguir a cada contexto y mezcla esa estadística con la tabla
de frecuencias del modelo antes de codificar:

    p_final = (1 - w) * p_modelo + w * p_memoria,    w = w_max * n / (n + k)

donde n es la cantidad de veces que la memoria vio ese contexto. Con contexto desconocido (n = 0)
w vale 0 y la tabla es exactamente la del modelo, así que la memoria nunca cambia nada que no
haya visto. En el peor caso (la memoria se equivoca) cada token cuesta como máximo
-log2(1 - w_max) bits de más.

Es determinista: son contadores enteros y operaciones básicas de punto flotante IEEE. Las dos partes
obtienen la misma tabla si tienen la misma memoria, por lo que la memoria debe ser idéntica en el
emisor y el receptor (ver `huella()` y `epoca`).

El contexto es el token anterior y los dos anteriores (orden 2, con respaldo al orden 1). El inicio
del mensaje usa el contexto especial START.
"""
from __future__ import annotations

import copy
import hashlib
import math
from typing import Dict, List, Optional, Sequence, Tuple

from src.arith import ArithDecoder, ArithEncoder, TOTAL

START = -1  # contexto de "inicio de mensaje"

# Paquete aritmético con memoria: el marcador lleva la época (6 bits) y no agrega bytes a la cabecera:
#   [0x80 | época & 0x3F] + varint(n) + crc8 + payload
# El rango 0x80-0xBF no puede ser el primer byte de un texto UTF-8 válido, así que no choca con los
# otros marcadores (0x41 aritmético, 0x4C rank, 0x52 crudo) ni con texto plano de nodos antiguos.
MEM_MARCADOR_BASE = 0x80
MEM_EPOCAS = 64


def marcador_mem(epoca: int) -> int:
    return MEM_MARCADOR_BASE | (epoca % MEM_EPOCAS)


def es_marcador_mem(byte: int) -> bool:
    return 0x80 <= byte <= 0xBF


def epoca_de_marcador(byte: int) -> int:
    return byte & 0x3F


class MemoriaAdaptativa:
    def __init__(self, w_max: float = 0.5, k: float = 4.0, extras_max: int = 16,
                 decaer_cada: int = 0) -> None:
        self.w_max = w_max
        self.k = k
        self.extras_max = extras_max
        self.decaer_cada = decaer_cada   # 0 = sin olvido; N = divide los contadores a la mitad cada N mensajes
        self.o1: Dict[int, Dict[int, int]] = {}
        self.o2: Dict[Tuple[int, int], Dict[int, int]] = {}
        self.n_msgs = 0
        self.epoca = 0

    # ── aprendizaje ───────────────────────────────────────────────────────────
    def aprender(self, ids: Sequence[int]) -> None:
        """Agrega un mensaje (lista de ids de token) a los contadores."""
        p1 = p2 = START
        for t in ids:
            self.o1.setdefault(p1, {})
            self.o1[p1][t] = self.o1[p1].get(t, 0) + 1
            c2 = (p2, p1)
            self.o2.setdefault(c2, {})
            self.o2[c2][t] = self.o2[c2].get(t, 0) + 1
            p2, p1 = p1, t
        self.n_msgs += 1
        if self.decaer_cada and self.n_msgs % self.decaer_cada == 0:
            self.decaer()

    def decaer(self) -> None:
        """Olvido: divide los contadores a la mitad (los que llegan a 0 se descartan)."""
        for tabla in (self.o1, self.o2):
            for ctx in list(tabla):
                d = {t: c // 2 for t, c in tabla[ctx].items() if c // 2 > 0}
                if d:
                    tabla[ctx] = d
                else:
                    del tabla[ctx]

    # ── consulta ──────────────────────────────────────────────────────────────
    def _dist(self, prev: Sequence[int]) -> Optional[Dict[int, int]]:
        """Distribución del contexto más largo conocido. `prev` = ids anteriores del mensaje."""
        p1 = prev[-1] if len(prev) >= 1 else START
        p2 = prev[-2] if len(prev) >= 2 else START
        return self.o2.get((p2, p1)) or self.o1.get(p1)

    def tabla(self, top: List[Tuple[int, float]], prev: Sequence[int]) -> Tuple[List[int], List[int], int]:
        """
        Tabla de frecuencias enteras (suma = TOTAL) para el siguiente token.
        Devuelve (símbolos, frecuencias, frecuencia del escape). Los símbolos son los ids del top del
        modelo, en su orden, seguidos de hasta `extras_max` ids que solo conoce la memoria.
        """
        dist = self._dist(prev)
        ids_top = [t for t, _ in top]
        p_lm = [math.exp(lp) for _, lp in top]
        p_esc_lm = max(0.0, 1.0 - sum(p_lm))
        if not dist:
            syms, p, p_esc = ids_top, p_lm, p_esc_lm
        else:
            n = sum(dist.values())
            w = self.w_max * n / (n + self.k)
            en_top = set(ids_top)
            extras = sorted(((c, t) for t, c in dist.items() if t not in en_top),
                            key=lambda x: (-x[0], x[1]))[: self.extras_max]
            syms = ids_top + [t for _, t in extras]
            masa = sum(dist.get(t, 0) for t in syms)
            pm = [dist.get(t, 0) / masa for t in syms] if masa else [0.0] * len(syms)
            plm = p_lm + [0.0] * len(extras)
            p = [(1.0 - w) * a + w * b for a, b in zip(plm, pm)]
            p_esc = (1.0 - w) * p_esc_lm
        total = sum(p) + p_esc
        if total > 1.0:  # el top del modelo puede sumar un poco más de 1 por redondeo
            p = [x / total for x in p]
            p_esc = p_esc / total
        budget = TOTAL - (len(syms) + 1)
        f = [1 + int(x * budget) for x in p]
        fe = 1 + int(p_esc * budget)
        f[0] += TOTAL - sum(f) - fe
        return syms, f, fe

    # ── copia, identidad, persistencia ────────────────────────────────────────
    def copiar(self) -> "MemoriaAdaptativa":
        return copy.deepcopy(self)

    def huella(self) -> str:
        """Hash del estado: dos memorias con la misma huella producen las mismas tablas."""
        h = hashlib.sha256()
        h.update(f"{self.w_max}|{self.k}|{self.extras_max}|{self.epoca}".encode())
        for ctx in sorted(self.o1):
            h.update(repr((ctx, sorted(self.o1[ctx].items()))).encode())
        for ctx in sorted(self.o2):
            h.update(repr((ctx, sorted(self.o2[ctx].items()))).encode())
        return h.hexdigest()[:16]

    def a_dict(self) -> dict:
        return {"w_max": self.w_max, "k": self.k, "extras_max": self.extras_max,
                "decaer_cada": self.decaer_cada, "n_msgs": self.n_msgs, "epoca": self.epoca,
                "o1": [[c, sorted(d.items())] for c, d in self.o1.items()],
                "o2": [[list(c), sorted(d.items())] for c, d in self.o2.items()]}

    @classmethod
    def desde_dict(cls, d: dict) -> "MemoriaAdaptativa":
        m = cls(d["w_max"], d["k"], d["extras_max"], d["decaer_cada"])
        m.n_msgs, m.epoca = d["n_msgs"], d["epoca"]
        m.o1 = {c: {t: n for t, n in items} for c, items in d["o1"]}
        m.o2 = {tuple(c): {t: n for t, n in items} for c, items in d["o2"]}
        return m

    def limitar(self, max_entradas: int) -> None:
        """Acota el tamaño con olvido: divide los contadores a la mitad hasta que entre en el límite."""
        while self.tamano() > max_entradas and (self.o1 or self.o2):
            self.decaer()

    def tamano(self) -> int:
        """Cantidad de entradas (contexto, token) guardadas."""
        return sum(len(d) for d in self.o1.values()) + sum(len(d) for d in self.o2.values())


# ─── un token con memoria: lógica común de encoder y decoder ─────────────────

def encode_token_mem(enc: ArithEncoder, top: List[Tuple[int, float]], tok_id: int, id_bits: int,
                     mem: MemoriaAdaptativa, prev: Sequence[int]) -> int:
    """Codifica tok_id con la tabla mezclada. Retorna su índice en la tabla, o len(símbolos) si fue escape."""
    syms, f, fe = mem.tabla(top, prev)
    try:
        idx = syms.index(tok_id)
    except ValueError:
        enc.encode(TOTAL - fe, fe, TOTAL)
        enc.encode_uniform(tok_id, id_bits)
        return len(syms)
    enc.encode(sum(f[:idx]), f[idx], TOTAL)
    return idx


def decode_token_mem(dec: ArithDecoder, top: List[Tuple[int, float]], id_bits: int,
                     mem: MemoriaAdaptativa, prev: Sequence[int]) -> Tuple[int, int]:
    """Decodifica un token. Retorna (índice o len(símbolos) si escape, vocab id)."""
    syms, f, fe = mem.tabla(top, prev)
    t = dec.target(TOTAL)
    acc = 0
    for r, fr in enumerate(f):
        if t < acc + fr:
            dec.consume(acc, fr, TOTAL)
            return r, syms[r]
        acc += fr
    dec.consume(acc, fe, TOTAL)
    return len(syms), dec.decode_uniform(id_bits)
