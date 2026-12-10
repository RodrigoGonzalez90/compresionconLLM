# Protocolo pre-especificado

> Este documento se **fecha, se firma con hash y se deposita antes de abrir la partición de prueba.** Los campos entre `[ ]` se completan en el Mes 1 o 3. Cualquier cambio posterior se registra en la sección "Desvíos".

- Versión: 0.1 (borrador)
- Fecha de fijación: [ ]
- Hash SHA-256 del documento al fijarlo: [ ]
- Autores: R. González, C. G. Guaimás Rosado

## 1. Pregunta y alcance
(Copiar de la sección 2 del plan ampliado.)

## 2. Hipótesis confirmatorias
Contrastes sobre la **partición de prueba sellada**. Unidad de análisis: el mensaje. Familia de Holm: H1 a H5.

| ID | Alternativa | Variable | Prueba | Margen |
|---|---|---|---|---|
| H1 | Método propuesto supera a la mejor línea base clásica de cada estrato | ahorro por mensaje, pareado | Wilcoxon signed-rank, unilateral | δ₁ = 5 pp |
| H2 | El ahorro crece con la longitud | ahorro, longitud (bytes) | Spearman unilateral | ρ > 0 |
| H3 | Aritmético reduce bytes frente a rank | reducción relativa por mensaje | Wilcoxon unilateral | δ₃ = 20 % |
| H4 | Poda reduce tiempo sin empeorar compresión | tiempo/token y ratio | No inferioridad (IC bootstrap) | δ₄ₐ = 15 %, δ₄ᵦ = 1 pp |
| H5 | Memoria reduce bytes en flujos de un emisor; sin repetición no aumenta | bytes totales por flujo | Bootstrap por clúster | δ₅ₐ = 10 %, δ₅ᵦ = 3 % |
| H6 | (Exploratoria) Región de amortización en LoRa | proporción que amortiza | Descriptiva | — |

**Justificación de los márgenes.** Se fijaron a partir del prototipo (no confirmatorio). Si tras seleccionar los modelos hay razón documentada para cambiarlos, se cambian **antes** de abrir la partición de prueba y se registra aquí.

| Margen | Valor | Justificación | Fecha de última revisión |
|---|---|---|---|
| δ₁ | 5 pp | Diferencia mínima que supera la variabilidad entre líneas base de buena calidad | |
| δ₃ | 20 % | El prototipo mostró 41 a 42 %; 20 % es un umbral conservador | |
| δ₄ₐ | 15 % | El prototipo mostró 25 a 27 % | |
| δ₄ᵦ | 1 pp | Pérdida de compresión inaceptable para el beneficio | |
| δ₅ₐ | 10 % | | |
| δ₅ᵦ | 3 % | Cota teórica de 1 bit por token; en el prototipo ~3 % con chat | |

## 3. Datos
- Estratos: E1 conversacional, E2 operativo, E3 estructurado, E4 formal (ver `04_diseno_corpus/estratos.md`).
- Tamaño de la partición de prueba: ≥ 300 por estrato (potencia en `calcular_potencia.py`).
- Partición: semilla [ ], hash SHA-256 de la partición de prueba [ ].
- Regla de agrupación: un autor o conversación nunca se reparte entre desarrollo y prueba.
- Criterios de exclusión de mensajes: > 237 bytes UTF-8; contenido binario; duplicados exactos; mensajes vacíos.

## 4. Métodos comparados
- Método propuesto: configuración [se fija en el congelamiento, Mes 3].
- Líneas base: B1 a B9 y cota (ver plan, tabla 7). Todas con el mismo encabezado mínimo de 1 byte y respaldo a crudo.
- Comparador de cada estrato: la mejor línea base clásica según **la partición de desarrollo**.

## 5. Métricas
- Primaria: ahorro por mensaje = 1 − B_comp / B_orig (con cabecera, CRC y respaldo).
- Secundarias: ratio de bytes totales, bits por carácter, latencia, memoria, tiempo de aire, amortización, exactitud (debe ser 100 %).

## 6. Análisis
- Pruebas no paramétricas pareadas; estimador de Hodges y Lehmann con IC 95 % por bootstrap percentil (10.000 remuestreos, semilla [ ]).
- Bootstrap por clúster (emisor o conversación).
- Corrección de Holm sobre H1 a H5; α = 0,05 por familia.
- Sensibilidad: sin extremos, por tramos de longitud (≤ 64, 65 a 128, 129 a 237 bytes), con el comparador alternativo de cada estrato.
- Implementación: `mes_4_evaluacion/01_analisis_confirmatorio/analisis_confirmatorio.py`.

## 7. Reglas de decisión
- H1, H3: se rechaza H₀ si p ajustado < 0,05 **y** el límite inferior del IC 95 % supera δ.
- H4: se acepta si ambas condiciones de no inferioridad se cumplen.
- H5: se reporta por emisor, dado el bajo número de clústeres.

## 8. Qué se considera un resultado válido
Cualquiera: positivo, nulo o negativo. Se reportan todos los contrastes.

## 9. Congelamiento (se completa en el Mes 3)
- Tag del código: [ ]
- Modelos y SHA-256: [ ]
- Vocabulario: [ ]
- Parámetros de la memoria (w_max, k, K): [ ]
- Comparador por estrato: [ ]

## 10. Desvíos del protocolo
| Fecha | Qué se cambió | Por qué | Efecto sobre el análisis |
|---|---|---|---|
| | | | |
