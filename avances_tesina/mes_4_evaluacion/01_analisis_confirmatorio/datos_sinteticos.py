"""Genera datos FALSOS con el formato real para probar la tubería de análisis (no son resultados).

Uso: python datos_sinteticos.py salida_dir
Crea: salida_dir/prueba_demo.csv, flujos_demo.csv, config_demo.json
Luego:  python analisis_confirmatorio.py --resultados salida_dir/prueba_demo.csv --config salida_dir/config_demo.json \
          --propuesto prop --rank rank --completo completo --flujos salida_dir/flujos_demo.csv
"""
import csv
import json
import os
import sys

import numpy as np

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(1)
estratos = ['E1', 'E2', 'E3', 'E4']
metodos = {'prop': 0.66, 'rank': 0.45, 'completo': 0.64, 'zstd_dict': 0.55, 'ngram5': 0.58, 'brotli11': 0.30, 'deflate9': 0.10}
with open(os.path.join(out, 'prueba_demo.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['id', 'estrato', 'autor', 'metodo', 'bytes_orig', 'bytes_comp', 'ms_comp', 'ms_desc', 'exacto'])
    i = 0
    for est in estratos:
        for k in range(300):
            i += 1
            bo = int(rng.integers(8, 238))
            autor = f'P-{(i % 30):03d}'
            base = rng.normal(0, 0.05)
            for m, ah in metodos.items():
                lon = 0.1 * (bo / 237)   # el ahorro crece algo con la longitud
                bc = max(2, round(bo * (1 - np.clip(ah + lon + base + rng.normal(0, 0.04), -0.1, 0.9))))
                ms = bo * (0.45 if m == 'prop' else 0.62 if m == 'completo' else 0.45) if m in ('prop', 'rank', 'completo') else 0
                w.writerow([f'{est}-{k:04d}', est, autor, m, bo, bc, round(ms, 1), round(ms, 1), 1])
with open(os.path.join(out, 'flujos_demo.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['autor', 'orden', 'bytes_orig', 'bytes_sin', 'bytes_con', 'grupo'])
    for a in range(12):
        grupo = 'persistente' if a < 9 else 'sin_repeticion'
        for o in range(100):
            sin = int(rng.integers(15, 90))
            con = int(round(sin * (rng.uniform(0.6, 0.85) if grupo == 'persistente' else rng.uniform(0.99, 1.03))))
            w.writerow([f'F-{a:02d}', o, sin * 3, sin, con, grupo])
json.dump({'margenes': {'d1_pp': 5, 'd3_pct': 20, 'd4a_pct': 15, 'd4b_pp': 1, 'd5a_pct': 10, 'd5b_pct': 3},
           'comparador_por_estrato': {'E1': 'zstd_dict', 'E2': 'zstd_dict', 'E3': 'ngram5', 'E4': 'brotli11'},
           'semilla_bootstrap': 7, 'remuestreos_bootstrap': 500, 'alfa': 0.05},
          open(os.path.join(out, 'config_demo.json'), 'w'), indent=1)
print('datos de demostración en', out)
