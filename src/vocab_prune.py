"""
Poda de vocabulario de un GGUF (byte-level BPE tipo Qwen2).

Recorta las filas de `token_embd.weight` y `output.weight` y las listas `tokenizer.ggml.*`
a un subconjunto de tokens. Los IDs nuevos conservan el orden relativo de los originales.
El tokenizador original se sigue usando (vocab_only) y los tokens podados se re-expresan
con tokens conservados (ver LlamaCppBackend en modo podado), así que el texto sigue
siendo 100% representable: los 256 tokens de un byte siempre se conservan.

Requiere el paquete `gguf` (solo para generar el archivo podado, no para usarlo).
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Dict, List, Optional, Sequence

log = logging.getLogger(__name__)

TT_UNUSED, TT_CONTROL, TT_USER = 5, 3, 4
_SKIP_KEYS = {"GGUF.version", "GGUF.tensor_count", "GGUF.kv_count", "general.architecture"}
_VOCAB_KEYS = {
    "tokenizer.ggml.tokens", "tokenizer.ggml.token_type", "tokenizer.ggml.merges",
    "tokenizer.ggml.scores",
}
_ID_KEYS = (
    "tokenizer.ggml.bos_token_id", "tokenizer.ggml.eos_token_id",
    "tokenizer.ggml.padding_token_id", "tokenizer.ggml.unknown_token_id",
)
_ROW_TENSORS = ("token_embd.weight", "output.weight")


def _bytes_to_unicode() -> Dict[str, int]:
    """Inverso de la tabla GPT-2: carácter visible → byte."""
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs)}


_U2B = _bytes_to_unicode()


def token_bytes(tok: str) -> Optional[bytes]:
    try:
        return bytes(_U2B[c] for c in tok)
    except KeyError:
        return None


def _permitido(ch: str) -> bool:
    cp = ord(ch)
    return (cp < 0x250 or 0x2000 <= cp <= 0x206F or 0x20A0 <= cp <= 0x20CF
            or cp in (0x2022, 0x2122, 0x2190, 0x2192))


def seleccion_latina(tokens: Sequence[str], token_type: Sequence[int]) -> List[int]:
    """Conserva: especiales, los 256 bytes sueltos y tokens UTF-8 completos de escritura latina."""
    keep: List[int] = []
    for i, s in enumerate(tokens):
        tt = token_type[i]
        if tt == TT_UNUSED:
            continue
        if tt in (TT_CONTROL, TT_USER):
            keep.append(i)
            continue
        b = token_bytes(s)
        if b is None:
            continue
        if len(b) == 1:
            keep.append(i)
            continue
        try:
            u = b.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if all(_permitido(c) for c in u):
            keep.append(i)
    return keep


def huella(keep: Sequence[int]) -> str:
    return hashlib.sha256(",".join(map(str, keep)).encode()).hexdigest()[:12]


def huella_tokens(tokens: Sequence[str], keep: Sequence[int]) -> str:
    """Huella de los STRINGS de los tokens conservados: verifica que la lista de IDs se aplica
    al mismo vocabulario (p. ej. la familia Qwen2.5 comparte vocabulario entre tamaños)."""
    h = hashlib.sha256()
    for i in keep:
        h.update(tokens[i].encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()[:16]


def asegurar_podado(orig_path: str, lista_json: str, cache_dir: str) -> str:
    """
    Devuelve la ruta del GGUF podado según `lista_json` (versionada en vocab/), generándolo si no
    existe en `cache_dir`. Determinista: mismo original + misma lista → mismo archivo, así que
    dos nodos que parten del mismo GGUF obtienen modelos idénticos.
    """
    import os
    lista = json.load(open(lista_json, encoding="utf-8"))
    keep = lista["keep"]
    nombre = f"{os.path.basename(orig_path)[:-5]}.{lista['nombre']}.{lista['huella']}.gguf"
    dst = os.path.join(cache_dir, nombre)
    if os.path.exists(dst) and os.path.exists(dst + ".keep.json"):
        return dst
    try:
        from gguf import GGUFReader
    except ImportError as exc:
        raise RuntimeError(
            "Falta el paquete 'gguf' para generar el vocabulario podado "
            "(pip install gguf), o desactivá la poda con VOCAB_PODA=none"
        ) from exc
    r = GGUFReader(orig_path)
    tokens = r.fields["tokenizer.ggml.tokens"].contents()
    if len(tokens) != lista["n_orig"] or huella_tokens(tokens, keep) != lista["tokens_huella"]:
        raise ValueError(
            f"La lista {os.path.basename(lista_json)} no corresponde al vocabulario de "
            f"{os.path.basename(orig_path)}: usá VOCAB_PODA=none o generá otra lista"
        )
    os.makedirs(cache_dir, exist_ok=True)
    tmp = dst + ".tmp"
    log.info("Generando GGUF podado %s (%d tokens)...", nombre, len(keep))
    podar_gguf(orig_path, tmp, keep)
    os.replace(tmp + ".keep.json", dst + ".keep.json")
    os.replace(tmp, dst)
    return dst


def podar_gguf(src: str, dst: str, keep: Sequence[int]) -> int:
    """Escribe en dst el GGUF podado a `keep` (IDs originales, ascendentes). Retorna #tokens."""
    import numpy as np
    from gguf import GGUFReader, GGUFWriter, GGUFValueType

    keep = sorted(set(int(i) for i in keep))
    new_of = {old: new for new, old in enumerate(keep)}
    reader = GGUFReader(src)
    arch = reader.fields["general.architecture"].contents()
    writer = GGUFWriter(dst, arch)

    tokens = reader.fields["tokenizer.ggml.tokens"].contents()
    ttype = reader.fields["tokenizer.ggml.token_type"].contents()
    n_orig = len(tokens)
    if keep[-1] >= n_orig:
        raise ValueError("keep contiene IDs fuera del vocabulario")
    kept_tokens = [tokens[i] for i in keep]
    kept_set = set(kept_tokens)

    for key, field in reader.fields.items():
        if key in _SKIP_KEYS or key in _VOCAB_KEYS:
            continue
        val = field.contents()
        if key in _ID_KEYS:
            if int(val) not in new_of:
                raise ValueError(f"{key}={val} no está en los tokens conservados")
            val = new_of[int(val)]
        vtype = field.types[0]
        sub = field.types[-1] if vtype == GGUFValueType.ARRAY else None
        writer.add_key_value(key, val, vtype, sub_type=sub)

    writer.add_key_value("tokenizer.ggml.tokens", kept_tokens, GGUFValueType.ARRAY,
                         sub_type=GGUFValueType.STRING)
    writer.add_key_value("tokenizer.ggml.token_type", [int(ttype[i]) for i in keep],
                         GGUFValueType.ARRAY, sub_type=GGUFValueType.INT32)
    if "tokenizer.ggml.merges" in reader.fields:
        merges = reader.fields["tokenizer.ggml.merges"].contents()
        ok = []
        for m in merges:
            a, _, b = m.partition(" ")
            if a in kept_set and b in kept_set and (a + b) in kept_set:
                ok.append(m)
        writer.add_key_value("tokenizer.ggml.merges", ok, GGUFValueType.ARRAY,
                             sub_type=GGUFValueType.STRING)
        log.info("merges: %d → %d", len(merges), len(ok))

    idx = np.asarray(keep, dtype=np.int64)
    datos = []
    for t in reader.tensors:
        d = t.data
        if t.name in _ROW_TENSORS:
            if d.shape[0] != n_orig:
                raise ValueError(f"{t.name}: filas {d.shape[0]} ≠ vocab {n_orig}")
            d = np.ascontiguousarray(d[idx])
        datos.append(d)
        writer.add_tensor_info(t.name, d.shape, d.dtype, d.nbytes, t.tensor_type)

    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for d in datos:
        writer.write_tensor_data(d)
    writer.close()
    # IDs originales conservados: el backend los usa para mapear original ↔ podado en runtime
    with open(dst + ".keep.json", "w", encoding="utf-8") as f:
        json.dump({"keep": keep, "n_orig": n_orig, "huella": huella(keep)}, f)
    return len(keep)
