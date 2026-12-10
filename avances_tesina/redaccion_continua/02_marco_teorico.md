# 2. Marco teórico (borrador por secciones)

> Cada sección tiene lo que debe explicar, las referencias a leer y preguntas guía. Escribir en el Mes 1 y 2 mientras se hace la revisión.

## 2.1 Teoría de la información y compresión sin pérdida
**Debe explicar:** entropía, límite de Shannon, redundancia del lenguaje, compresión sin pérdida frente a con pérdida, por qué los mensajes cortos comprimen peor (costo de cabecera, falta de contexto).
**Leer:** Shannon (1948; 1951), Cover y Thomas (2006), cap. 2 y 5.
**Preguntas guía:** ¿cuál es la entropía estimada del español escrito? ¿qué significa bits por carácter?

## 2.2 Codificación aritmética y modelos predictivos
**Debe explicar:** cómo un codificador aritmético convierte probabilidades en bits (−log₂ p), por qué la precisión entera importa, relación entre perplejidad y longitud del código.
**Leer:** Witten, Neal y Cleary (1987); Cleary y Witten (1984, PPM).
**Material propio:** `src/arith.py` (rango de 32 bits, tablas enteras que suman 65.536); animación del artefacto explicativo (`meshstatic_explicado`).

## 2.3 Métodos tradicionales de compresión
**Debe explicar:** DEFLATE (LZ77 + Huffman), bzip2, LZMA, Zstandard, Brotli (con diccionario estático), diccionarios entrenados, PPM. Por qué los diccionarios ayudan en mensajes cortos.
**Leer:** Ziv y Lempel (1977); RFC 1951, 7932, 8878.

## 2.4 Procesamiento del Lenguaje Natural, tokenización y modelos pequeños
**Debe explicar:** modelos de lenguaje autorregresivos, tokenización por pares de bytes (BPE), fertilidad, cuantización (Q4_K_M), por qué un vocabulario grande encarece cada paso del modelo (cálculo de la capa de salida) y qué es la poda del vocabulario.
**Leer:** Sennrich et al. (2016); informe técnico de Qwen2.5; documentación de llama.cpp/GGUF.
**Material propio:** `investigacion/README.md` (poda 151.936 → 29.668 tokens).

## 2.5 Compresión basada en modelos de lenguaje: estado del arte
**Debe explicar:** DeepZip, LLMZip, FineZip, trabajos multilingües, trabajos en el borde; qué miden y qué no (tamaño del paquete, costo, línea base equivalente).
**Salida de la revisión:** matriz de síntesis (`mes_1.../02_revision_bibliografica/matriz_sintesis.csv`) y la brecha confirmada.

## 2.6 Memoria adaptativa y compresión por contexto del emisor
**Debe explicar:** compresión adaptativa (PPM), mezcla de probabilidades `p=(1−w)·p_modelo+w·p_memoria`, cota de 1 bit por token, sincronización de estado entre emisor y receptor.
**Material propio:** `src/memoria.py`, `api/memoria_pares.py`, `investigacion/README.md` (sección memoria).

## Para cada sección, antes de darla por cerrada
- ☐ Todas las afirmaciones tienen cita
- ☐ Las citas † del plan están cotejadas
- ☐ Revisada por la otra persona
