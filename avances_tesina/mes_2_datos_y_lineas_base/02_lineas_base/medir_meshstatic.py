"""Mide el método propuesto (Meshstatic) sobre un corpus por mensaje, en el MISMO formato de salida
que lineas_base.py, para poder analizarlos juntos.

Se ejecuta dentro del contenedor del proyecto (necesita llama-cpp-python y el modelo), con el proyecto en /proj:

  docker run --rm -v <volumen>:/app/.cache -v "$(pwd)":/proj meshstatic:verif sh -c \
    'cd /proj && python avances_tesina/mes_2_datos_y_lineas_base/02_lineas_base/medir_meshstatic.py \
       corpus.csv salida.csv NOMBRE_CONFIG qwen2.5:0.5b RUTA_GGUF_ORIGINAL podado arit'

Argumentos: corpus salida nombre modelo gguf [podado|completo] [arit|rank]
El nombre de la configuración queda en la columna `metodo` (por ejemplo q05_podado_arit).
Cada mensaje se decodifica en otra instancia (o con el mismo backend) y se verifica la reconstrucción exacta.
No usa memoria adaptativa (se evalúa aparte por flujos, ver 04_flujos_por_emisor).
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
import llama_cpp  # noqa: E402

from src.decoder.lm_decoder import LMDecoder  # noqa: E402
from src.encoder.lm_encoder import LMEncoder  # noqa: E402
from src.llm_backend import LlamaCppBackend, LlamaCppPodadoBackend  # noqa: E402

corpus, salida, nombre, modelo, gguf = sys.argv[1:6]
opciones = sys.argv[6:]
podado = 'podado' in opciones
arit = 'rank' not in opciones
os.environ['LLM_THREADS'] = os.environ.get('LLM_THREADS', '4')
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')

if podado:
    from src.vocab_prune import asegurar_podado
    pod = asegurar_podado(gguf, os.path.join(RAIZ, 'vocab', 'qwen2.5.es29k.json'), '/app/.cache/podado')
    be = LlamaCppPodadoBackend(orig_path=gguf, podado_path=pod)
else:
    llama_cpp.Llama.from_pretrained = classmethod(
        lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=gguf, **kw))
    be = LlamaCppBackend(modelo)

enc, dec = LMEncoder(be), LMDecoder(be)
filas = list(csv.DictReader(open(corpus, encoding='utf-8', newline='')))
with open(salida, 'w', encoding='utf-8', newline='') as fo:
    w = csv.writer(fo)
    w.writerow(['id', 'estrato', 'autor', 'metodo', 'bytes_orig', 'bytes_comp', 'ms_comp', 'ms_desc', 'exacto'])
    for i, f in enumerate(filas, 1):
        p = enc.comprimir(f['texto'], arit=arit)
        d = dec.decodificar(p.datos)
        ok = d.texto_reconstruido == f['texto'] and d.crc_ok
        w.writerow([f['id'], f.get('estrato', ''), f.get('autor', ''), nombre, p.bytes_originales,
                    p.bytes_transmitidos, f'{p.encode_ms:.3f}', f'{d.decode_ms:.3f}', int(ok)])
        if i % 25 == 0:
            print(f'{i}/{len(filas)}', flush=True)
print('escrito', salida)
