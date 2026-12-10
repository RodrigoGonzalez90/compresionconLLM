"""
Exporta la lista de tokens conservados (vocab/<familia>.<nombre>.json) para versionarla en el repo.
Uso: python exportar_vocab.py ORIG.gguf KEEP.json(generado por podado_sweep) SALIDA.json NOMBRE
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from gguf import GGUFReader
from src.vocab_prune import huella, huella_tokens

orig, keepjson, salida, nombre = sys.argv[1:5]
meta = json.load(open(keepjson, encoding="utf-8"))
keep = sorted(meta["keep"])
tokens = GGUFReader(orig).fields["tokenizer.ggml.tokens"].contents()
assert len(tokens) == meta["n_orig"]
out = {
    "nombre": nombre,
    "descripcion": ("Tokens más usados en español (Wikipedia es + frases conversacionales OPUS-100) "
                    "+ 256 bytes + especiales. Ver investigacion/README.md."),
    "familia_vocab": "qwen2.5",
    "n_orig": meta["n_orig"],
    "n_tokens": len(keep),
    "huella": huella(keep),
    "tokens_huella": huella_tokens(tokens, keep),
    "keep": keep,
}
os.makedirs(os.path.dirname(salida), exist_ok=True)
json.dump(out, open(salida, "w", encoding="utf-8"), separators=(",", ":"))
print("escrito", salida, out["n_tokens"], "tokens, huella", out["huella"], os.path.getsize(salida) // 1024, "KB")
