"""Tokenizador Qwen2.5 con `tokenizers` (Rust), reconstruido desde el GGUF (qwen25_vocab.json).
Verificado contra llama.cpp con `python tokenizador_rapido.py` (debe dar 0 diferencias)."""
import json, os
from tokenizers import Tokenizer, Regex, models, pre_tokenizers, decoders

DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "datos", "corpus_es")
PAT = (r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}"
       r"| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+")


def construir():
    v = json.load(open(os.path.join(DATOS, "qwen25_vocab.json"), encoding="utf-8"))
    vocab = {t: i for i, t in enumerate(v["tokens"])}
    merges = [tuple(m.split(" ", 1)) for m in v["merges"]]
    t = Tokenizer(models.BPE(vocab=vocab, merges=merges, fuse_unk=False))
    t.pre_tokenizer = pre_tokenizers.Sequence([
        pre_tokenizers.Split(Regex(PAT), behavior="isolated", invert=False),
        pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False)])
    t.decoder = decoders.ByteLevel()
    return t, v


if __name__ == "__main__":
    t, _ = construir()
    ref = json.load(open(os.path.join(DATOS, "qwen25_tok_ref.json"), encoding="utf-8"))
    mal = 0
    for txt, ids in zip(ref["textos"], ref["ids"]):
        got = t.encode(txt, add_special_tokens=False).ids
        if got != ids:
            mal += 1
            if mal <= 3:
                print("DIFIERE:", repr(txt[:80]), got[:12], ids[:12])
    print(f"{len(ref['textos'])} textos, {mal} diferencias")
