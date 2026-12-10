"""Anonimización de mensajes: reemplaza identificadores conservando la forma del texto.

Uso:
    python anonimizar.py entrada.txt salida.txt [--informe informe.json] [--semilla 42] [--nombres nombres_reemplazo.txt]

`entrada.txt`: un mensaje por línea (o .jsonl con campo "texto").
Reglas automáticas: teléfonos, correos, URL, DNI/CUIL, coordenadas, nombres de una lista.
Lo que no detecta (direcciones, apodos, datos de terceros) requiere REVISIÓN MANUAL
(ver procedimiento_anonimizacion.md). Este script es una ayuda, no una garantía.
"""
import argparse
import json
import random
import re
import sys

RE_URL = re.compile(r'https?://[^\s]+|www\.[^\s]+', re.I)
RE_MAIL = re.compile(r'[\w.+-]+@[\w-]+(\.[\w-]+)+')
RE_CUIL = re.compile(r'\b\d{2}-\d{8}-\d\b')
RE_COORD = re.compile(r'-?\d{1,3}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}')
RE_TEL = re.compile(r'(?<!\d)(\+?\d[\d\s().-]{7,}\d)(?!\d)')
RE_DNI = re.compile(r'\b\d{1,2}\.\d{3}\.\d{3}\b|\b\d{7,8}\b')


def _digitos_como(patron_txt, rnd):
    """Reemplaza cada dígito por otro aleatorio, conservando separadores y longitud."""
    return ''.join(str(rnd.randint(0, 9)) if c.isdigit() else c for c in patron_txt)


def cargar_nombres(ruta):
    if not ruta:
        return {}
    por_largo = {}
    for linea in open(ruta, encoding='utf-8'):
        n = linea.strip()
        if n:
            por_largo.setdefault(len(n), []).append(n)
    return por_largo


def anonimizar(texto, rnd, nombres_a_cambiar=(), por_largo=None, cont=None):
    cont = cont if cont is not None else {}
    guardado = []   # los reemplazos se protegen con marcas para que otra regla no los vuelva a tocar

    def sust(patron, f, clave):
        nonlocal texto

        def _r(m):
            cont[clave] = cont.get(clave, 0) + 1
            guardado.append(f(m.group(0)))
            return f'\x00{len(guardado) - 1}\x00'
        texto = patron.sub(_r, texto)

    sust(RE_URL, lambda s: 'https://ejemplo.org/' + 'x' * max(0, len(s) - 20), 'url')
    sust(RE_MAIL, lambda s: 'usuario@ejemplo.org', 'correo')
    sust(RE_COORD, lambda s: _digitos_como(s, rnd), 'coordenadas')
    sust(RE_CUIL, lambda s: _digitos_como(s, rnd), 'cuil')
    sust(RE_TEL, lambda s: _digitos_como(s, rnd), 'telefono')
    sust(RE_DNI, lambda s: _digitos_como(s, rnd), 'dni')
    # nombres: lista que aportan los responsables (por participante), reemplazo del mismo largo
    for nom in nombres_a_cambiar:
        if not nom:
            continue
        patron = re.compile(r'\b' + re.escape(nom) + r'\b', re.I)
        opciones = (por_largo or {}).get(len(nom)) or [nom[0] + 'x' * (len(nom) - 1)]

        def _n(m, opciones=opciones):
            cont['nombre'] = cont.get('nombre', 0) + 1
            r = rnd.choice(opciones)
            return r.upper() if m.group(0).isupper() else r
        texto = patron.sub(_n, texto)
    return re.sub(r'\x00(\d+)\x00', lambda m: guardado[int(m.group(1))], texto)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('entrada')
    ap.add_argument('salida')
    ap.add_argument('--informe')
    ap.add_argument('--semilla', type=int, default=42)
    ap.add_argument('--nombres', help='archivo con nombres de reemplazo (uno por línea)')
    ap.add_argument('--a-cambiar', help='archivo con nombres reales a reemplazar (uno por línea; NO subir al repositorio)')
    a = ap.parse_args()
    rnd = random.Random(a.semilla)
    por_largo = cargar_nombres(a.nombres)
    cambiar = [l.strip() for l in open(a.a_cambiar, encoding='utf-8')] if a.a_cambiar else []
    cont, n = {}, 0
    with open(a.entrada, encoding='utf-8') as fin, open(a.salida, 'w', encoding='utf-8') as fout:
        for linea in fin:
            linea = linea.rstrip('\n')
            if not linea:
                continue
            if a.entrada.endswith('.jsonl'):
                d = json.loads(linea)
                d['texto'] = anonimizar(d['texto'], rnd, cambiar, por_largo, cont)
                fout.write(json.dumps(d, ensure_ascii=False) + '\n')
            else:
                fout.write(anonimizar(linea, rnd, cambiar, por_largo, cont) + '\n')
            n += 1
    inf = {'mensajes': n, 'sustituciones': cont, 'semilla': a.semilla}
    if a.informe:
        json.dump(inf, open(a.informe, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print(json.dumps(inf, ensure_ascii=False), file=sys.stderr)


if __name__ == '__main__':
    main()
