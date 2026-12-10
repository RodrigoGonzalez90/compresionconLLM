"""Crea las particiones desarrollo/prueba del corpus, agrupando por autor o conversación.

Uso:
    python crear_particiones.py corpus.csv salida_dir --semilla 20261118 [--prop-prueba 0.6]

Entrada (CSV UTF-8): id,texto,estrato,origen,autor,conversacion,orden,fecha
Salida: salida_dir/corpus_desarrollo.csv, corpus_prueba.csv, particion_resumen.json
        (con el SHA-256 de cada archivo).  El hash de la PRUEBA se anota en el protocolo.

Reglas:
 - mensajes de más de 237 bytes UTF-8, vacíos o duplicados exactos se excluyen y se cuentan
 - un grupo (autor + conversación) nunca se divide entre particiones
 - la asignación se hace por estrato, hasta alcanzar la proporción pedida de mensajes en prueba
"""
import argparse
import csv
import hashlib
import json
import os
import random
from collections import defaultdict

MAX_BYTES = 237


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('corpus')
    ap.add_argument('salida')
    ap.add_argument('--semilla', type=int, required=True)
    ap.add_argument('--prop-prueba', type=float, default=0.6, help='fracción de mensajes por estrato para prueba (300/500 = 0,6)')
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    rnd = random.Random(a.semilla)

    filas = list(csv.DictReader(open(a.corpus, encoding='utf-8', newline='')))
    campos = list(filas[0].keys()) if filas else []
    excl = {'vacio': 0, 'largo': 0, 'duplicado': 0}
    vistos, buenas = set(), []
    for f in filas:
        t = (f.get('texto') or '').strip()
        if not t:
            excl['vacio'] += 1
            continue
        if len(t.encode('utf-8')) > MAX_BYTES:
            excl['largo'] += 1
            continue
        if t in vistos:
            excl['duplicado'] += 1
            continue
        vistos.add(t)
        f['texto'] = t
        f['bytes'] = len(t.encode('utf-8'))
        buenas.append(f)
    if 'bytes' not in campos:
        campos.append('bytes')
    if 'particion' not in campos:
        campos.append('particion')

    por_estrato = defaultdict(lambda: defaultdict(list))
    for f in buenas:
        por_estrato[f['estrato']][(f.get('autor', ''), f.get('conversacion', ''))].append(f)

    resumen = {'semilla': a.semilla, 'excluidos': excl, 'estratos': {}}
    for est, grupos in por_estrato.items():
        claves = sorted(grupos)
        rnd.shuffle(claves)
        total = sum(len(grupos[k]) for k in claves)
        meta = a.prop_prueba * total
        n_prueba = 0
        for k in claves:
            destino = 'prueba' if n_prueba < meta else 'desarrollo'
            if destino == 'prueba':
                n_prueba += len(grupos[k])
            for f in grupos[k]:
                f['particion'] = destino
        resumen['estratos'][est] = {'total': total, 'prueba': n_prueba, 'desarrollo': total - n_prueba,
                                    'grupos': len(claves)}

    for nombre in ('desarrollo', 'prueba'):
        ruta = os.path.join(a.salida, f'corpus_{nombre}.csv')
        with open(ruta, 'w', encoding='utf-8', newline='') as fo:
            w = csv.DictWriter(fo, fieldnames=campos, extrasaction='ignore')
            w.writeheader()
            for f in buenas:
                if f['particion'] == nombre:
                    w.writerow(f)
        resumen[f'sha256_{nombre}'] = sha256(ruta)
    json.dump(resumen, open(os.path.join(a.salida, 'particion_resumen.json'), 'w', encoding='utf-8'),
              indent=1, ensure_ascii=False)
    print(json.dumps(resumen, indent=1, ensure_ascii=False))
    print('\nANOTAR en protocolo.md: semilla y sha256_prueba. Mover corpus_prueba.csv a un lugar sellado.')


if __name__ == '__main__':
    main()
