"""Genera un GGUF podado con el filtro latino. Uso: podar_cli.py origen.gguf destino.gguf"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from gguf import GGUFReader
from src.vocab_prune import podar_gguf, seleccion_latina, huella
src, dst = sys.argv[1], sys.argv[2]
r = GGUFReader(src)
toks = r.fields["tokenizer.ggml.tokens"].contents(); tt = r.fields["tokenizer.ggml.token_type"].contents()
keep = seleccion_latina(toks, tt)
t = time.time(); n = podar_gguf(src, dst, keep)
print("conservados", n, "huella", huella(keep), f"{time.time()-t:.0f}s", os.path.getsize(src)//2**20, "MB →", os.path.getsize(dst)//2**20, "MB")
