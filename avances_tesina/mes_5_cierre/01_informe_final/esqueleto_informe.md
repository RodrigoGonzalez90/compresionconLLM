# Esqueleto del informe final

Cada sección dice **qué va**, **de dónde sale** y **estado** (☐ / ◐ borrador / ☑).

## Carátula, resumen, abstract, palabras clave
- Resumen (≤ 250 palabras): problema, método, hallazgo principal con número, límite principal. ☐
- Abstract (inglés). ☐

## 1. Introducción ☐
- 1.1 Contexto y problemática: `redaccion_continua/01_introduccion.md`
- 1.2 Pregunta y subpreguntas, 1.3 Hipótesis (tabla del protocolo), 1.4 Objetivos, 1.5 Alcance y limitaciones

## 2. Marco teórico ☐  (Mes 1 a 2)
`redaccion_continua/02_marco_teorico.md`. Fuente: revisión bibliográfica.

## 3. Comunicaciones de bajo ancho de banda ☐
LoRa, redes de malla, tiempo de aire (con la tabla de ToA). `redaccion_continua/03_comunicaciones.md`

## 4. Metodología ☐ (Mes 2)
`redaccion_continua/04_metodologia.md`. Fuente: protocolo, estratos, registro de entorno.

## 5. Desarrollo ☐ (Mes 2 a 3)
- 5.1 a 5.3: problema, datos, preparación (corpus, estratos, particiones, hoja de datos)
- 5.4 Modelado: selección de modelos (informe), Meshstatic (codificador aritmético, poda, memoria), líneas base
- 5.5 Evaluación: métricas, protocolo, integridad
- 5.6 Despliegue

## 6. Resultados y discusión ☐ (Mes 4 a 5)
- 6.1 H1 a H5: tabla de resultados confirmatorios (salida de `analisis_confirmatorio.py`)
- 6.2 Ablación (desarrollo)
- 6.3 Costo computacional y sensibilidad entre plataformas
- 6.4 Viabilidad en LoRa (H6)
- 6.5 Discusión: qué significa, qué no, comparación con la literatura
- 6.6 Amenazas a la validez (tabla del plan, actualizada con lo ocurrido)

## 7. Conclusiones y trabajo futuro ☐
Responder cada subpregunta con evidencia y su límite. No agregar afirmaciones que no estén en resultados.

## 8. Referencias ☐
Cotejar todas las marcadas † del plan.

## 9. Anexos ☐
A. Hoja de datos del corpus · B. Protocolo (versión fijada) y desvíos · C. Tablas completas · D. Formato de paquete y protocolo de épocas · E. Guía de reproducción · F. Registro de entorno

## Cifras del prototipo que NO se pueden citar como resultado
Las del prototipo (`investigacion/README.md`) se pueden mencionar como **antecedente exploratorio**. Los resultados de la tesis son solo los de la partición de prueba.

## Lista de control antes de entregar
- ☐ Cada número del texto tiene su archivo de origen en `resultados/`
- ☐ Todo desvío del protocolo está declarado
- ☐ Resultados negativos reportados
- ☐ Referencias verificadas
- ☐ Versión del sistema = tag citado
- ☐ Revisión cruzada de cada contraste
