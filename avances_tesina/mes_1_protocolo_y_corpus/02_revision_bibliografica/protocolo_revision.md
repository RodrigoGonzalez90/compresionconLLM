# Protocolo de revisión bibliográfica sistemática (simplificada)

Objetivo: delimitar el estado del arte y **confirmar o refutar la brecha** declarada en el plan: evaluación de compresión con modelos de lenguaje pequeños sobre mensajes cortos en español, con líneas base de información previa equivalente, contando bytes totales, costo de cómputo, determinismo y viabilidad en LoRa.

## Preguntas de la revisión
- PR1: ¿Qué trabajos comprimen texto sin pérdida con modelos de lenguaje o redes neuronales y qué resultados reportan?
- PR2: ¿Cuáles evalúan mensajes cortos (< 300 bytes) y cuáles incluyen el tamaño real del paquete con cabecera?
- PR3: ¿Con qué líneas base comparan, y tienen información previa equivalente (diccionarios, modelos preentrenados)?
- PR4: ¿Cuáles tratan el español u otros idiomas distintos del inglés?
- PR5: ¿Cuáles abordan el determinismo numérico entre plataformas en codificación aritmética con redes?
- PR6: ¿Cuáles estudian compresión sobre LoRa, tiempo de aire y energía?

## Fuentes
Google Scholar, arXiv (cs.CL, cs.IT, cs.LG), ACL Anthology, IEEE Xplore, ACM Digital Library, MDPI (Sensors), Semantic Scholar. Registrar fecha de cada búsqueda.

## Cadenas de búsqueda (inglés)
1. `("lossless compression" OR "text compression") AND ("language model" OR "LLM" OR "neural") AND "arithmetic coding"`
2. `"short text" OR "short message" compression language model`
3. `LLM text compression Spanish OR multilingual`
4. `compression LoRa "time on air" OR "energy" payload`
5. `neural compression determinism floating point arithmetic coding cross-platform`
6. `lossless compression small language model edge device`

## Cadenas (español)
1. `compresión sin pérdida texto "modelos de lenguaje"`
2. `compresión de mensajes LoRa ancho de banda limitado`
3. `codificación aritmética predicción redes neuronales texto español`

## Criterios de inclusión
- Desde 2017 (excepto clásicos teóricos), idioma inglés o español.
- Compresión sin pérdida de texto o datos con modelos neuronales, o compresión en LoRa.
- Trabajos con resultados cuantitativos reproducibles o metodología descrita.

## Criterios de exclusión
- Compresión con pérdida (resúmenes, cuantización de embeddings).
- Compresión de imágenes, audio o video sin relación metodológica.
- Resúmenes sin metodología ni resultados.

## Proceso
1. Buscar con cada cadena; guardar los primeros 50 resultados por cadena (título, año, enlace) en `resultados_busqueda.csv`.
2. Eliminar duplicados.
3. **Cribado por título y resumen** (dos revisores independientes; discrepancias se discuten). Anotar motivo de exclusión.
4. **Lectura completa** de los incluidos y llenado de `matriz_sintesis.csv`.
5. Seguir citas hacia adelante y hacia atrás de los 5 trabajos más relevantes (bola de nieve).
6. Registrar el diagrama de flujo (cuántos encontrados, duplicados, excluidos, incluidos).

## Salidas
- `matriz_sintesis.csv` completa.
- Diagrama de flujo del proceso.
- Texto de la sección 2 (marco teórico) y 5.5 del plan (brecha) actualizado.
- Si se descubre un trabajo que ya cubre la brecha, **ajustar el posicionamiento** y registrarlo en `registro_decisiones.md`.

## Actualización
Repetir las búsquedas en el Mes 4 por si apareció algo nuevo, y anotar la fecha.

## Trabajos ya identificados (punto de partida, a leer completos)
Delétang et al. 2024; Valmeekam et al. 2023 (LLMZip); Goyal et al. 2018 (DeepZip); Mittu et al. 2024 (FineZip); Haddadi y Teahan 2026; Isbarov 2024; Shan y Fang 2022 (DRAC); Dias et al. 2026; Sun et al. 2025; Bellard 2019 (NNCP). Las referencias marcadas con † del plan ampliado deben verificarse.
