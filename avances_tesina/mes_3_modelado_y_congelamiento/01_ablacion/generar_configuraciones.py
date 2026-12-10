"""Genera las 16 configuraciones de la ablación (2x2x2x2) y los comandos para correrlas sobre DESARROLLO.

Factores: modelo {A,B}  x  vocabulario {completo, podado}  x  codificador {rank, arit}  x  memoria {off, on}

Uso:
    python generar_configuraciones.py --modeloA qwen2.5:0.5b:RUTA_A.gguf --modeloB qwen2.5:1.5b:RUTA_B.gguf
Escribe configuraciones.csv y comandos.sh (una línea por configuración sin memoria).
La memoria se evalúa por flujos (ver mes_2/04_flujos_por_emisor); aquí la columna queda marcada.
"""
import argparse
import csv
import itertools

ap = argparse.ArgumentParser()
ap.add_argument('--modeloA', required=True, help='clave:modelo:ruta_gguf  p. ej. q05:qwen2.5:0.5b:/app/.cache/...gguf')
ap.add_argument('--modeloB', required=True)
ap.add_argument('--corpus', default='particiones/corpus_desarrollo.csv')
a = ap.parse_args()


def parsear(s):
    clave, resto = s.split(':', 1)
    modelo, ruta = resto.rsplit(':', 1)
    return clave, modelo, ruta


modelos = {'A': parsear(a.modeloA), 'B': parsear(a.modeloB)}
filas, cmds = [], []
for (m, voc, cod, mem) in itertools.product('AB', ('completo', 'podado'), ('rank', 'arit'), ('off', 'on')):
    clave, modelo, ruta = modelos[m]
    nombre = f'{clave}_{voc}_{cod}_mem{mem}'
    filas.append([nombre, m, modelo, voc, cod, mem])
    if mem == 'off':
        cmds.append(f'python avances_tesina/mes_2_datos_y_lineas_base/02_lineas_base/medir_meshstatic.py '
                    f'{a.corpus} resultados/ablacion_{nombre}.csv {nombre} {modelo} {ruta} {voc} {cod}')
with open('configuraciones.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['nombre', 'modelo_slot', 'modelo', 'vocabulario', 'codificador', 'memoria'])
    w.writerows(filas)
with open('comandos.sh', 'w', encoding='utf-8') as f:
    f.write('#!/bin/sh\nmkdir -p resultados\n' + '\n'.join(cmds) + '\n')
print(len(filas), 'configuraciones;', len(cmds), 'comandos sin memoria -> configuraciones.csv, comandos.sh')
