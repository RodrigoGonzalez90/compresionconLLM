"""Reúne los CSV de la ablación y estima el efecto de cada factor sobre el ahorro por mensaje.

Uso: python analisis_ablacion.py resultados/ablacion_*.csv
Los nombres de configuración deben ser  <modelo>_<vocabulario>_<codificador>_mem<off|on>.
"""
import sys

import numpy as np
import pandas as pd

archivos = sys.argv[1:]
df = pd.concat([pd.read_csv(f) for f in archivos], ignore_index=True)
df['ahorro'] = 1 - df['bytes_comp'] / df['bytes_orig']
partes = df['metodo'].str.split('_', expand=True)
df['modelo'], df['vocab'], df['cod'], df['mem'] = partes[0], partes[1], partes[2], partes[3]

print('Reconstrucción exacta:', f"{df['exacto'].mean():.4%}")
print('\nAhorro medio por mensaje y configuración (%):')
print((100 * df.groupby('metodo')['ahorro'].mean()).round(2).to_string())
print('\nAhorro medio por estrato y configuración (%):')
print((100 * df.pivot_table(index='metodo', columns='estrato', values='ahorro', aggfunc='mean')).round(2).to_string())

print('\nEfectos principales (diferencia de ahorro medio en puntos porcentuales):')
for fac in ('modelo', 'vocab', 'cod', 'mem'):
    m = df.groupby(fac)['ahorro'].mean()
    if len(m) == 2:
        a, b = m.index
        print(f'  {fac}: {b} - {a} = {100 * (m[b] - m[a]):+.2f} pp')

print('\nTiempo por mensaje (ms, mediana) codificar / decodificar:')
print(df.groupby('metodo')[['ms_comp', 'ms_desc']].median().round(1).to_string())
