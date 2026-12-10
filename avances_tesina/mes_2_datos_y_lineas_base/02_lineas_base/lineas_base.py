"""Líneas base clásicas sobre un corpus por mensaje.

Todas comparten las reglas del protocolo:
  - encabezado mínimo de 1 byte (código del método)
  - respaldo a texto crudo si no gana: bytes = 1 + min(len(comprimido), len(original))
  - formatos sin cabecera propia (DEFLATE crudo, zstd sin número mágico, LZMA crudo)
  - zstd+dict, PPM de caracteres: diccionario o modelo entrenados SOLO con el corpus de desarrollo

Uso:
    python lineas_base.py corpus_desarrollo.csv corpus_a_evaluar.csv salida.csv
        (entrena con el primero; mide sobre el segundo; para desarrollo contra sí mismo se usa
         validación cruzada: pasar --cv 5 y el mismo archivo dos veces)

Salida (formato largo común a todos los métodos): id,estrato,autor,metodo,bytes_orig,bytes_comp,ms_comp,ms_desc,exacto
Métodos: deflate9, bzip2, lzma, zstd22, zstd_dict, brotli11, ngram{n}  (modelo de caracteres con aritmético ideal)
Pendiente de instalar y agregar: PPMd (pyppmd), Smaz/Shoco (ver README del mes 2).
"""
import argparse
import bz2
import csv
import lzma
import math
import time
import zlib
from collections import defaultdict

try:
    import zstandard as zstd
except ImportError:
    zstd = None
try:
    import brotli
except ImportError:
    brotli = None


# ---------------- compresores genéricos (devuelven bytes comprimidos y la función inversa) ----------------
def c_deflate(b):
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    return co.compress(b) + co.flush(), lambda x: zlib.decompress(x, -15)


def c_bzip2(b):
    return bz2.compress(b, 9), bz2.decompress


def c_lzma(b):
    filtros = [{'id': lzma.FILTER_LZMA2, 'preset': 9 | lzma.PRESET_EXTREME}]
    return (lzma.compress(b, format=lzma.FORMAT_RAW, filters=filtros),
            lambda x: lzma.decompress(x, format=lzma.FORMAT_RAW, filters=filtros))


def c_zstd22(b):
    p = zstd.ZstdCompressionParameters.from_level(22, format=zstd.FORMAT_ZSTD1_MAGICLESS,
                                                  write_checksum=False, write_content_size=False)
    c = zstd.ZstdCompressor(compression_params=p)
    d = zstd.ZstdDecompressor(format=zstd.FORMAT_ZSTD1_MAGICLESS)
    return c.compress(b), lambda x: d.decompressobj().decompress(x)


def c_brotli(b):
    return brotli.compress(b, quality=11), brotli.decompress


def hacer_zstd_dict(textos_entrenamiento, tam=16384):
    muestras = [t.encode('utf-8') for t in textos_entrenamiento]
    dic = zstd.train_dictionary(tam, muestras)
    p = zstd.ZstdCompressionParameters.from_level(19, format=zstd.FORMAT_ZSTD1_MAGICLESS,
                                                  write_checksum=False, write_content_size=False)
    c = zstd.ZstdCompressor(compression_params=p, dict_data=dic)
    d = zstd.ZstdDecompressor(format=zstd.FORMAT_ZSTD1_MAGICLESS, dict_data=dic)

    def f(b):
        return c.compress(b), lambda x: d.decompressobj().decompress(x)
    return f


# ---------------- modelo de caracteres preentrenado (control sin red neuronal) ----------------
class ModeloCaracteres:
    """Interpolación de órdenes 0..n sobre bytes UTF-8, con suavizado aditivo.
    Costo = suma de -log2 p, redondeado a bytes (+1 byte de cierre del aritmético).
    Es una estimación ideal de un codificador aritmético, no una implementación de bits."""

    def __init__(self, n=5, suav=0.05):
        self.n, self.suav = n, suav
        self.cnt = [defaultdict(lambda: defaultdict(int)) for _ in range(n + 1)]
        self.tot = [defaultdict(int) for _ in range(n + 1)]

    def entrenar(self, textos):
        for t in textos:
            b = t.encode('utf-8') + b'\x00'
            h = b'\x01' * self.n + b
            for i in range(self.n, len(h)):
                for o in range(self.n + 1):
                    ctx = h[i - o:i]
                    self.cnt[o][ctx][h[i]] += 1
                    self.tot[o][ctx] += 1

    def prob(self, ctx_total, sim):
        # mezcla recursiva: p_o = (c + k * p_{o-1}) / (T + k)
        p = 1.0 / 257
        for o in range(0, self.n + 1):
            ctx = ctx_total[len(ctx_total) - o:] if o else b''
            T = self.tot[o].get(ctx, 0)
            c = self.cnt[o].get(ctx, {}).get(sim, 0)
            k = 2.0
            p = (c + k * p) / (T + k)
        return p

    def bits(self, texto):
        b = texto.encode('utf-8') + b'\x00'
        h = b'\x01' * self.n + b
        total = 0.0
        for i in range(self.n, len(h)):
            total -= math.log2(self.prob(h[:i], h[i]))
        return total


def leer(ruta):
    return list(csv.DictReader(open(ruta, encoding='utf-8', newline='')))


def medir(nombre, comprimir, filas, escribir):
    for f in filas:
        b = f['texto'].encode('utf-8')
        t0 = time.perf_counter()
        comp, inv = comprimir(b)
        t1 = time.perf_counter()
        ok = inv(comp) == b
        t2 = time.perf_counter()
        escribir(f, nombre, len(b), 1 + min(len(comp), len(b)), 1000 * (t1 - t0), 1000 * (t2 - t1), ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('entrenamiento')
    ap.add_argument('evaluacion')
    ap.add_argument('salida')
    ap.add_argument('--cv', type=int, default=0, help='k particiones si entrenamiento == evaluacion')
    ap.add_argument('--ngram', type=int, nargs='*', default=[3, 5])
    ap.add_argument('--dict-bytes', type=int, default=16384)
    a = ap.parse_args()
    ent, ev = leer(a.entrenamiento), leer(a.evaluacion)

    with open(a.salida, 'w', encoding='utf-8', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['id', 'estrato', 'autor', 'metodo', 'bytes_orig', 'bytes_comp', 'ms_comp', 'ms_desc', 'exacto'])

        def esc(f, m, bo, bc, tc, td, ok):
            w.writerow([f['id'], f.get('estrato', ''), f.get('autor', ''), m, bo, bc, f'{tc:.3f}', f'{td:.3f}', int(ok)])

        generales = [('deflate9', c_deflate), ('bzip2', c_bzip2), ('lzma', c_lzma)]
        if zstd:
            generales.append(('zstd22', c_zstd22))
        if brotli:
            generales.append(('brotli11', c_brotli))
        for nom, fn in generales:
            medir(nom, fn, ev, esc)

        # métodos con entrenamiento: con validación cruzada o con partición dada
        if a.cv and a.entrenamiento == a.evaluacion:
            trozos = [ev[i::a.cv] for i in range(a.cv)]
            pares = [([x for j, t in enumerate(trozos) if j != i for x in t], trozos[i]) for i in range(a.cv)]
        else:
            pares = [(ent, ev)]
        for tr, te in pares:
            textos = [x['texto'] for x in tr]
            if zstd and len(textos) >= 20:
                try:
                    medir('zstd_dict', hacer_zstd_dict(textos, a.dict_bytes), te, esc)
                except Exception as e:  # corpus demasiado chico para entrenar el diccionario
                    print('zstd_dict omitido:', e)
            for n in a.ngram:
                m = ModeloCaracteres(n)
                m.entrenar(textos)
                for f in te:
                    bo = len(f['texto'].encode('utf-8'))
                    bc = 1 + min(math.ceil(m.bits(f['texto']) / 8) + 1, bo)
                    esc(f, f'ngram{n}', bo, bc, 0.0, 0.0, True)
    print('escrito', a.salida)


if __name__ == '__main__':
    main()
