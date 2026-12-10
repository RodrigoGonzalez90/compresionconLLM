"""Modelo de tiempo de aire LoRa y de amortización de la compresión (H6, exploratoria).

Para cada mensaje: ahorro de aire = ToA(orig + overhead) - ToA(comp + overhead);
amortiza si ese ahorro supera la latencia de comprimir y descomprimir (ms_comp + ms_desc).

Uso:
    python modelo_lora.py resultados.csv METODO [--overhead 16] [--sf 7 9 10 12] [--bw 125000] [--cr 1]
                          [--solo-emisor] [--grafico salida.png] [--remuestreos 2000]
El CSV es el formato largo común (id,estrato,autor,metodo,bytes_orig,bytes_comp,ms_comp,ms_desc,exacto).
`--overhead`: bytes de cabecera de la red por paquete (Meshtastic ~16, verificar con el firmware usado).
`--solo-emisor`: cuenta solo la latencia de compresión (si se asume que descomprimir ocurre en paralelo).
Fórmula: Semtech AN1200.13.  Límite: no modela colisiones ni ciclo de trabajo (el beneficio de red queda fuera).
"""
import argparse
import math

import numpy as np
import pandas as pd


def toa_ms(pl, sf, bw=125000, cr=1, npre=8, ih=0, crc=1):
    ts = 2 ** sf / bw
    de = 1 if (sf >= 11 and bw == 125000) else 0
    n = 8 * pl - 4 * sf + 28 + 16 * crc - 20 * ih
    npay = 8 + max(math.ceil(n / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return 1000 * (npre + 4.25 + npay) * ts


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('resultados')
    ap.add_argument('metodo')
    ap.add_argument('--overhead', type=int, default=16)
    ap.add_argument('--sf', type=int, nargs='*', default=[7, 9, 10, 12])
    ap.add_argument('--bw', type=int, default=125000)
    ap.add_argument('--cr', type=int, default=1)
    ap.add_argument('--solo-emisor', action='store_true')
    ap.add_argument('--grafico')
    ap.add_argument('--remuestreos', type=int, default=2000)
    a = ap.parse_args()

    df = pd.read_csv(a.resultados)
    df = df[df.metodo == a.metodo].copy()
    lat = df['ms_comp'] + (0 if a.solo_emisor else df['ms_desc'])
    rng = np.random.default_rng(0)
    filas = []
    for sf in a.sf:
        ahorro_ms = np.array([toa_ms(bo + a.overhead, sf, a.bw, a.cr) - toa_ms(bc + a.overhead, sf, a.bw, a.cr)
                              for bo, bc in zip(df['bytes_orig'], df['bytes_comp'])])
        df[f'amortiza_sf{sf}'] = ahorro_ms > lat.values
        df[f'ahorro_ms_sf{sf}'] = ahorro_ms
        for est, g in [('todos', df)] + list(df.groupby('estrato')):
            x = g[f'amortiza_sf{sf}'].values
            boots = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(a.remuestreos)]
            filas.append([sf, est, len(x), 100 * x.mean(), 100 * np.percentile(boots, 2.5), 100 * np.percentile(boots, 97.5),
                          float(np.median(g[f'ahorro_ms_sf{sf}'])), float(np.median(lat[g.index]))])
    tabla = pd.DataFrame(filas, columns=['SF', 'estrato', 'n', 'amortiza_%', 'IC95_inf', 'IC95_sup',
                                         'ahorro_aire_mediano_ms', 'latencia_mediana_ms'])
    print(tabla.round(1).to_string(index=False))

    if a.grafico:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6, 4))
        for sf in a.sf:
            ax.scatter(df['bytes_orig'], df[f'ahorro_ms_sf{sf}'], s=6, alpha=.35, label=f'SF{sf}')
        ax.scatter(df['bytes_orig'], lat, s=6, color='k', alpha=.35, label='latencia de cómputo')
        ax.set_yscale('symlog')
        ax.set_xlabel('Bytes originales')
        ax.set_ylabel('ms')
        ax.set_title(f'Ahorro de tiempo de aire y latencia ({a.metodo})')
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(a.grafico, dpi=150)
        print('gráfico', a.grafico)
