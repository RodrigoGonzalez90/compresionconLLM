"""Tamaño de muestra para contrastes pareados con Wilcoxon (aproximación por t pareada y ARE).

Uso:
    python calcular_potencia.py                 # valores del plan (d=0.3, potencia 0.90, 4 comparaciones)
    python calcular_potencia.py --d 0.25 --potencia 0.8 --comparaciones 5
"""
import argparse
import math
from scipy.stats import norm

ARE_WILCOXON = 3 / math.pi  # ~0,955 respecto de la t pareada con datos normales


def pares_necesarios(d, potencia, alfa, comparaciones, unilateral=True):
    a = alfa / comparaciones                       # Bonferroni como cota; Holm es menos estricto
    za = norm.ppf(1 - a) if unilateral else norm.ppf(1 - a / 2)
    zb = norm.ppf(potencia)
    n_t = ((za + zb) / d) ** 2
    return math.ceil(n_t / ARE_WILCOXON)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--d', type=float, default=0.3, help='efecto pareado estandarizado')
    ap.add_argument('--potencia', type=float, default=0.90)
    ap.add_argument('--alfa', type=float, default=0.05)
    ap.add_argument('--comparaciones', type=int, default=4)
    a = ap.parse_args()
    n = pares_necesarios(a.d, a.potencia, a.alfa, a.comparaciones)
    print(f'd={a.d} potencia={a.potencia} alfa={a.alfa}/{a.comparaciones}: {n} pares por estrato')
    print('Tabla de sensibilidad (pares por estrato):')
    for d in (0.2, 0.25, 0.3, 0.4, 0.5):
        print(f'  d={d}: ' + '  '.join(f'pot {p}: {pares_necesarios(d, p, a.alfa, a.comparaciones)}' for p in (0.8, 0.9)))
