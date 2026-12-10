"""
Exporta tokens + merges del GGUF original y la tokenización de referencia de llama.cpp sobre
una muestra, para reconstruir el tokenizador fuera de llama.cpp (paquete `tokenizers`, mucho
más rápido) y verificar que da EXACTAMENTE los mismos IDs.
Uso (contenedor): python exportar_tokenizador.py ORIG.gguf SALIDA_DIR muestra_es.json
"""
import json, os, sys
from gguf import GGUFReader
from llama_cpp import Llama

orig, out, muestra = sys.argv[1:4]
r = GGUFReader(orig)
tokens = r.fields["tokenizer.ggml.tokens"].contents()
ttype = [int(x) for x in r.fields["tokenizer.ggml.token_type"].contents()]
merges = r.fields["tokenizer.ggml.merges"].contents()
json.dump({"tokens": tokens, "token_type": ttype, "merges": merges},
          open(os.path.join(out, "qwen25_vocab.json"), "w", encoding="utf-8"), ensure_ascii=False)
tok = Llama(model_path=orig, vocab_only=True, verbose=False)
m = json.load(open(muestra, encoding="utf-8"))
textos = m["wiki"][:150] + m["chat"][:300] + ["", "¡Hola! ¿Qué tal? 😀 ñandú 123 456", "a\n\n b  c\t\td"]
ref = [[int(i) for i in tok.tokenize(t.encode("utf-8"), add_bos=False, special=False)] for t in textos]
json.dump({"textos": textos, "ids": ref}, open(os.path.join(out, "qwen25_tok_ref.json"), "w", encoding="utf-8"), ensure_ascii=False)
print(len(tokens), "tokens,", len(merges), "merges,", len(textos), "textos de referencia")
