"""Criterios (iv) y (v) de la selección de modelos, sobre el corpus de DESARROLLO.

  - fertilidad = tokens por carácter  (menos es mejor: menos símbolos que predecir)
  - bits por carácter (bpc) = -sum log2 p(token | contexto) / n_caracteres  (entropía del modelo = cota de compresión ideal)
  - ms por token (forward) como indicador de costo

Uso (en el contenedor, con el GGUF montado):
    python fertilidad_perplejidad.py corpus_desarrollo.csv MODELO.gguf NOMBRE [salida.csv] [--max 300]

Escribe una fila por estrato con las tres medidas. No usa la partición de prueba.
"""
import csv
import math
import sys
import time
from collections import defaultdict

import numpy as np
from llama_cpp import Llama

corpus, gguf, nombre = sys.argv[1:4]
salida = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith('--') else f'seleccion_{nombre}.csv'
maximo = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 300

llm = Llama(model_path=gguf, n_ctx=512, logits_all=True, n_threads=4, verbose=False)
bos = llm.token_bos()
filas = list(csv.DictReader(open(corpus, encoding='utf-8', newline='')))

acum = defaultdict(lambda: {'bits': 0.0, 'chars': 0, 'toks': 0, 'ms': 0.0, 'n': 0})
for f in filas:
    est = f.get('estrato', 'todos')
    if acum[est]['n'] >= maximo:
        continue
    t = f['texto']
    ids = llm.tokenize(t.encode('utf-8'), add_bos=False, special=False)
    if not ids:
        continue
    llm.reset()
    t0 = time.perf_counter()
    llm.eval([bos] + ids)
    ms = 1000 * (time.perf_counter() - t0)
    logits = np.array(llm.scores[:len(ids)], dtype=np.float64)       # distribución previa a cada token
    logits -= logits.max(axis=1, keepdims=True)
    logp = logits - np.log(np.exp(logits).sum(axis=1, keepdims=True))
    bits = -sum(logp[i, ids[i]] for i in range(len(ids))) / math.log(2)
    a = acum[est]
    a['bits'] += bits
    a['chars'] += len(t)
    a['toks'] += len(ids)
    a['ms'] += ms
    a['n'] += 1

with open(salida, 'w', encoding='utf-8', newline='') as fo:
    w = csv.writer(fo)
    w.writerow(['modelo', 'estrato', 'mensajes', 'fertilidad_tok_por_char', 'bpc', 'ms_por_token_forward'])
    for est, a in sorted(acum.items()):
        w.writerow([nombre, est, a['n'], f"{a['toks'] / a['chars']:.4f}", f"{a['bits'] / a['chars']:.4f}",
                    f"{a['ms'] / a['toks']:.2f}"])
        print(nombre, est, a['n'], f"fert {a['toks'] / a['chars']:.3f}", f"bpc {a['bits'] / a['chars']:.3f}",
              f"{a['ms'] / a['toks']:.1f} ms/tok")
print('escrito', salida)
