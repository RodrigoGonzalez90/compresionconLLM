"""Lógica de la poda de vocabulario que no necesita modelo (selección y huellas)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from src.vocab_prune import (TT_CONTROL, TT_UNUSED, _U2B, huella, huella_tokens, seleccion_latina,
                             token_bytes)

B2U = {b: c for c, b in _U2B.items()}


def tok(texto: str) -> str:
    """Texto → string de token byte-level BPE (como en tokenizer.ggml.tokens)."""
    return "".join(B2U[b] for b in texto.encode("utf-8"))


def test_token_bytes_inverso():
    for s in ("hola", " mundo", "ñandú", "日本", "🙂"):
        assert token_bytes(tok(s)) == s.encode("utf-8")
    assert token_bytes("<|endoftext|>") is None or isinstance(token_bytes("<|endoftext|>"), bytes)


def test_seleccion_latina():
    tokens = [tok("hola"), tok(" ñandú"), tok("Привет"), tok("日本語"), tok("ción"), tok("🙂"),
              "<|im_start|>", "<unused>", B2U[0xE6], B2U[0x41]]
    tipos = [1, 1, 1, 1, 1, 1, TT_CONTROL, TT_UNUSED, 1, 1]
    keep = seleccion_latina(tokens, tipos)
    assert 0 in keep and 1 in keep and 4 in keep          # español: se conserva
    assert 2 not in keep and 3 not in keep and 5 not in keep  # cirílico, japonés, emoji: fuera
    assert 6 in keep and 7 not in keep                    # especial sí, sin uso no
    assert 8 in keep and 9 in keep                        # bytes sueltos siempre
    assert keep == sorted(keep)


def test_huellas_deterministas():
    tokens = ["a", "b", "c", "d"]
    assert huella([0, 2]) == huella([0, 2]) != huella([0, 3])
    assert huella_tokens(tokens, [0, 2]) == huella_tokens(tokens, [0, 2])
    assert huella_tokens(tokens, [0, 2]) != huella_tokens(["a", "x", "c", "d"], [0, 1])


def test_lista_versionada():
    import json
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vocab", "qwen2.5.es29k.json")
    d = json.load(open(ruta, encoding="utf-8"))
    assert d["n_tokens"] == len(d["keep"]) == 29668
    assert d["keep"] == sorted(set(d["keep"])) and d["keep"][-1] < d["n_orig"]
    assert d["huella"] == huella(d["keep"])


if __name__ == "__main__":
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print("ok", nombre)
