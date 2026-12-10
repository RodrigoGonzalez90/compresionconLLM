# Investigación: efecto del modelo, del codificador y de la poda de vocabulario

Documentación de los experimentos hechos sobre Meshstatic para reducir el **costo de procesamiento por token** de la compresión guiada por modelo de lenguaje, **sin perder** (y en lo posible mejorando) la tasa de compresión. Todo lo que aparece aquí se puede reproducir con los scripts de esta carpeta.

## Preguntas de investigación

1. ¿Dónde se va realmente el tiempo de procesamiento por token?
2. ¿Cuánto cuesta (en tamaño del mensaje) usar un modelo más chico? ¿Y cuánto se gana en velocidad?
3. ¿Cuánto se puede mejorar la tasa de compresión cambiando **cómo se escriben los bits** (esquema por *rank* vs codificador aritmético) sin cambiar el modelo?
4. ¿Qué pasa si se **recorta el vocabulario** del modelo (151.936 → 29.668 tokens) a los que usa el español? ¿Ayuda a la velocidad? ¿Y a la compresión?
5. ¿La poda ayuda igual en un modelo grande (1,5B) que en uno chico (0,5B)?

## Resumen de resultados

| # | Resultado | Dónde |
|---|---|---|
| 1 | El forward de llama.cpp es **>95 %** del tiempo por token; el código numpy alrededor es 1–3 %. El tiempo es de ancho de banda de memoria: depende de los bytes de pesos leídos por token. Por eso *early exit*, modelo dual y optimizar numpy se descartaron. | notebook 02 |
| 2 | Qwen 0,5B es ~**1,8× más rápido** que Qwen 1,5B y cuesta ~3–4 puntos de tamaño final (≈ +17–19 % de bytes). Llama 3.2 1B no compensa (lento como el 1,5B y comprime igual o peor). | notebook 02 |
| 3 | El codificador aritmético reduce un **41–42 %** los bytes finales frente al esquema por rank, con el mismo modelo y el mismo tiempo. 258 mensajes reconstruidos exactos con otra instancia y otro número de hilos. | notebook 01 |
| 4 | Podar a 29.668 tokens hace el modelo ~**25–27 % más rápido** (A/B alternado) **y** comprime ~**7–8 % mejor** (hipótesis sin verificar: la probabilidad se concentra en los tokens útiles). | notebook 03 |
| 5 | La poda ayuda en ambos modelos, algo menos en el grande: **−27 % de tiempo y −7/−8 % de bytes en el 0,5B; −22 % y −6/−7 % en el 1,5B**. La mejor compresión medida es **1,5B podado** (chat 21,3 %), pero cuesta ~2,4× el tiempo del 0,5B podado. | notebook 04 |

### Comparación final (misma metodología: `scripts/evaluar_config.py`)

Bytes transmitidos / originales con aritmético real (menos es mejor) y tiempo por token codificando + decodificando (4 hilos; mediana de 3 repeticiones; texto verificado exacto):

| Configuración | Wikipedia | Posterior al corte | Chat (35 msgs míos) | ms/tok (cod. + decod.) | Velocidad vs original |
|---|---|---|---|---|---|
| Original: Qwen 1,5B + rank | 28,4 % | 34,8 % | 38,9 % | 54,5 + 55,4 | 1,0× |
| Qwen 1,5B completo + aritmético | 16,5 % | 20,2 % | 22,9 % | 54,5 + 55,4 | 1,0× |
| Qwen 1,5B podado + aritmético | **15,6 %** | **18,9 %** | **21,3 %** | 42,7 + 43,5 | 1,3× |
| Qwen 0,5B completo + aritmético | 19,6 % | 23,8 % | 26,9 % | 24,9 + 24,8 | 2,2× |
| Qwen 0,5B podado + aritmético, K=64 (defecto hasta 2026-11-23) | 18,3 % | 22,2 % | 24,7 % | 18,1 + 18,2 | 3,0× |
| **Qwen 0,5B podado + aritmético, K=256 (por defecto)** | **17,2 %** | **20,5 %** | **22,6 %** | 16,0 + 15,7 \* | — |

\* Medido en otra corrida (`resultados/config_qwen0.5b_podado_k256.json`); los ms/token no son comparables con las filas anteriores. El forward puro fue de 14,4 ms/token en esa corrida. Con K=256 la tabla del aritmético tiene 256 símbolos en vez de 64; ver el experimento de K más abajo.

El defecto (0,5B podado) es **3,0× más rápido** que el sistema original y comprime **36 % menos bytes** (chat). El 1,5B podado comprime aún mejor pero solo recorta ~22 % del tiempo. **Es un compromiso, no un óptimo único**: para un nodo con CPU de sobra y donde importa el tiempo en el aire, `MODELO=qwen2.5:1.5b` con `VOCAB_PODA=es29k` es la mejor compresión medida.

> **Advertencia sobre Wikipedia:** Qwen probablemente vio Wikipedia al entrenarse, así que esa columna es optimista. Las columnas confiables son *Posterior al corte* y *Chat*. El corpus de chat son 35 mensajes **escritos a mano** (no tráfico real de la red).

## Configuración por defecto del sistema

**Qwen2.5-0,5B Q4_K_M + vocabulario podado `es29k` + codificador aritmético.** Es el punto más rápido entre los medidos (3,0× el sistema original) con una compresión mucho mejor que la original; el 1,5B podado comprime más pero es 2,4× más lento (ver la comparación final). Se controla con variables de entorno (`.env`):

| Variable | Defecto | Para comparar |
|---|---|---|
| `MODELO` | `qwen2.5:0.5b` | `qwen2.5:1.5b` |
| `VOCAB_PODA` | `es29k` | `none` |
| `LM_ARIT` | `1` | `0` |
| `LM_TOP_K_ARIT` | `256` | `64` (valor anterior) u otro K; ambos nodos iguales |

Ambos nodos de un par deben usar la misma configuración. Los demás puntos del compromiso siguen disponibles cambiando esas variables, que es lo que permite repetir los experimentos con el sistema completo.

## Estructura de la carpeta

```
investigacion/
├── README.md                    ← este documento
├── notebooks/                   ← análisis y gráficos (ya ejecutados; solo leen resultados/)
│   ├── 01_rank_vs_aritmetico.ipynb
│   ├── 02_modelos_velocidad_vs_compresion.ipynb
│   ├── 03_poda_vocabulario.ipynb
│   ├── 04_comparacion_final_y_configuracion.ipynb
│   └── _datos.py                ← carga de resultados (común a los notebooks)
├── resultados/                  ← salidas crudas de cada experimento (JSON y logs)
├── scripts/                     ← código que genera los resultados (corre en Docker)
├── datos/                       ← corpus de chat (35 mensajes) y muestra de español (no versionada)
└── figuras/                     ← PNG generados por los notebooks
```

Código del sistema relacionado: `src/arith.py` (codificador), `src/vocab_prune.py` (poda del GGUF), `src/llm_backend.py` (`LlamaCppPodadoBackend`), `vocab/qwen2.5.es29k.json` (lista de tokens conservados), `tests/` (sin modelo).

### Qué hay en `resultados/`

| Archivo | Experimento |
|---|---|
| `fase0_*.json` / `.log` | **Fase 0**: bytes estimados (rank, aritmético top-64, cota ideal) y ms/token de Qwen 1,5B, Qwen 0,5B y Llama 3.2 1B sobre 253 mensajes |
| `e2e_arit_*.log` | **Round-trip real** (codifica a 4 hilos, decodifica a 1 hilo en otra instancia) con aritmético; 258 mensajes (253 + 5 casos borde) por configuración |
| `poda_frecuencia_sweep.json` / `.log` | Barrido de la poda por frecuencia (24k y 29.668 tokens) |
| `ab_tiempos.json` | **A/B alternado** de tiempos: Qwen 0,5B completo vs podado |
| `config_*.json` | Las cuatro configuraciones (1,5B/0,5B × completo/podado) medidas con la **misma metodología** (`evaluar_config.py`) |
| `medidas_manuales.json` | Valores que solo salieron por consola (microbenchmarks iniciales, inspección del GGUF, estadísticas del filtro latino); transcritos a mano, con aviso |

## Metodología

- **Corpus de evaluación** (253 textos, fijos, no usados para elegir nada): 192 frases de Wikipedia (`notebooks/corpus_wikipedia.json`), 26 posteriores al corte de entrenamiento del modelo (`corpus_postcutoff.json`) y 35 mensajes de chat estilo mesh (`datos/corpus_chat.json`). El *round-trip* agrega 5 casos borde (vacío, 1 carácter, unicode, texto repetido, más de un bloque).
- **Muestra para elegir el vocabulario** (distinta del corpus de evaluación; *hold-out*): 2.300 artículos de `wikimedia/wikipedia` (es) y 1.800 frases de `Helsinki-NLP/opus-100` (en-es, columna es), descargadas con `scripts/descargar_muestra.py`. Los tokens se cuentan con el tokenizador original; la parte conversacional pesa ×20 por ser chica.
- **Métrica de compresión**: bytes transmitidos / bytes originales en UTF-8, header incluido. Con el esquema por rank el paquete cae a raw si no gana.
- **Métrica de velocidad**: ms por token en una PC de escritorio con Docker, 4 hilos. Se usan tres definiciones, siempre dentro del mismo experimento: forward puro (`llm.eval` de un token, mejor de 4 bucles), punta a punta (codificar y decodificar, mediana de 3 repeticiones **alternando** configuraciones) y promedio sobre el corpus (Fase 0).
- **Determinismo**: el decodificador siempre corre en una *instancia distinta* del modelo y con distinto número de hilos que el codificador. El aritmético exige logprobs idénticos bit a bit; el handshake lo verifica con un hash de las tablas de frecuencias (`fpa`).

## Cómo reproducir

Requisitos: Docker, la imagen del proyecto, y el volumen de caché con los GGUF (se descargan solos al primer arranque). Los scripts asumen el proyecto montado en `/proj` y el volumen en `/app/.cache`. Reemplazar `<volumen>` por el nombre del volumen de caché (p. ej. `rodrigo-proyectomeshstatic_cache`).

Construir la imagen con otra etiqueta (no pisa la que usa el sistema):

```bash
docker build -t meshstatic:verif .
```

Muestra de español (necesita internet; ~9 MB):

```bash
python investigacion/scripts/descargar_muestra.py
```

Evaluar una configuración con la metodología unificada (se repite por cada fila de la tabla; ver `scripts/evaluar_config.py`):

```bash
docker run --rm -v <volumen>:/app/.cache -v "$(pwd)":/proj meshstatic:verif sh -c 'cd /proj && O=$(ls /app/.cache/huggingface/models--Qwen--Qwen2.5-0.5B-Instruct-GGUF/snapshots/*/qwen2.5-0.5b-instruct-q4_k_m.gguf) && python investigacion/scripts/evaluar_config.py qwen0.5b_podado qwen2.5:0.5b $O podado'
```

Round-trip con decodificación sobre todo el corpus (~25–45 min; `PODADO=ruta` para un GGUF podado):

```bash
docker run --rm -v <volumen>:/app/.cache -v "$(pwd)":/proj:ro meshstatic:verif sh -c 'cd /proj && python investigacion/scripts/e2e_arit.py <ruta_gguf_original>'
```

Barrido de la poda por frecuencia (usa la muestra de español y necesita `gguf`; la imagen del proyecto ya lo incluye):

```bash
docker run --rm -v <volumen>:/app/.cache -v "$(pwd)":/proj:ro -v <carpeta_con_muestra_es.json>:/es meshstatic:verif sh -c 'cd /proj && python investigacion/scripts/podado_sweep.py <ruta_gguf_original> 24000 32000 48000'
```

Notebooks (no necesitan Docker ni modelos; leen `resultados/`):

```bash
cd investigacion/notebooks && jupyter nbconvert --to notebook --execute --inplace 0*.ipynb
```

### Scripts

| Script | Qué hace |
|---|---|
| `fase0.py` | Fase 0: bytes estimados y ms/token por modelo |
| `e2e_arit.py` | Round-trip real con otra instancia y otro número de hilos |
| `podado_sweep.py` | Elige los N tokens más frecuentes, genera el GGUF podado y mide velocidad y compresión |
| `evaluar_config.py` | Una configuración con la metodología unificada → `resultados/config_*.json` |
| `ab_tiempos.py` | A/B alternado de tiempos completo vs podado |
| `exportar_vocab.py` | Exporta la lista de tokens conservados a `vocab/` (para versionarla) |
| `podar_cli.py`, `gguf_inspect.py`, `gguf_vocab_stats.py` | Poda con filtro latino; inspección de tensores y vocabulario del GGUF |
| `sync_fpa.py` | Verifica que el handshake habilita el aritmético entre dos instancias |
| `descargar_muestra.py` | Descarga la muestra de español |

## Limitaciones

1. **Hardware**: una PC de escritorio con Docker compartida con otras cargas (ruido de ±2–3 ms/token entre corridas separadas; por eso las comparaciones definitivas alternan configuraciones). **No se midió en el hardware de borde real.**
2. **Corpus**: 218 textos de Wikipedia (posible contaminación con el entrenamiento) y 35 mensajes de chat escritos a mano. Falta evaluar con tráfico real.
3. **Determinismo entre nodos**: probado entre instancias en la misma máquina con distinto número de hilos. **No** probado entre x86 y ARM (donde los logits difieren y el aritmético se desactiva solo) ni entre dos máquinas físicas.
4. **Canales sin handshake (radio)** usan `LM_ARIT` sin verificar al par; el CRC8 detecta la divergencia pero no hay retransmisión.
5. **La lista de vocabulario** sale de Wikipedia-es y subtítulos; jerga, inglés, emoji o nombres raros caen fuera y se codifican con más tokens.
6. **Flujo HTTP completo y enlace LoRa físico** no probados de punta a punta (solo encoder, decoder y handshake por separado).
7. **Los tiempos totales de las corridas largas** (`e2e_arit_*.log`, columna `segundos`) no son comparables entre sí: se hicieron en momentos distintos.

## Preguntas abiertas

- ¿Por qué mejora la compresión al podar? Medir cuánta masa de probabilidad del modelo completo cae sobre los tokens podados, por contexto.
- ¿Converge la lista de vocabulario a ~30k tokens con una muestra mayor de español? ¿Cuánto cambia con texto de chat real?
- ¿Se puede recortar más cuantizando `output.weight` (Q8_0 → Q4/Q5) o con otras cuantizaciones del modelo? No medido.
- ¿Cuánto del 4–6 % de brecha contra la cota ideal sale del truncado a top-64, del redondeo a 16 bits o del header?
- Medición en hardware de borde real y entre arquitecturas distintas.

## Origen de las ideas descartadas

Una propuesta externa planteaba tres mejoras: *early exit* sincronizado, modelo dual 0,5B+1,5B y poda estática de la matriz de proyección. Se evaluó cada una (ver notebook 02): las dos primeras no son viables (sin cabezas de salida intermedias en Qwen y KV incompleto; 1 bit extra por token, ranks peores y KV del modelo grande a mantener); la tercera era viable y es lo que se implementó, con el matiz de que se pudo hacer sin tocar el grafo de llama.cpp recortando el vocabulario completo del GGUF y re-expresando los tokens podados con los conservados.

## Sensibilidad entre builds de llama.cpp (2026-11-06)

Mismo modelo (0,5B podado), mismo código y mismas 59 entradas (2.198 tokens); solo cambia el binario
de llama.cpp. Scripts: `scripts/sensibilidad_build.py` y `scripts/sensibilidad_comparar.py`;
resultados en `resultados/sensibilidad_*.json`.

| Comparación | Paquetes idénticos | Posiciones con alguna frecuencia distinta | Decodificación cruzada |
|---|---|---|---|
| nativo 4 hilos frente a nativo 1 hilo | 59 de 59 | 0 de 2.198 | 0 fallos de 59 |
| nativo (wheel, SIMD) frente a genérico (C escalar, `LLAMA_BUILD=generic`) | 0 de 59 | 2.197 de 2.198 | 59 fallos de 59 en ambos sentidos |

- Entre nativo y genérico los logprobs no difieren en el último decimal: la diferencia mediana es de
  ~0,05 nats (máx. 1,16) y el orden del top-64 cambia en todas las posiciones; el token más probable
  coincide en 2.120 de 2.198.
- El CRC8 detectó 117 de los 118 mensajes corruptos; uno pasó sin detectarse.
- Redondear los logprobs a una rejilla antes de armar las frecuencias no ayuda: ni con un paso de
  0,25 nats dejan de diferir las tablas.
- Esto compara dos builds en la misma CPU x86. No se midió x86 frente a ARM, ni los dos builds
  genéricos entre sí, que es lo que `LLAMA_BUILD=generic` busca que coincida.

## Prueba de extremo a extremo con dos nodos (2026-11-09)

`notebooks/analisis_lossless_v2.ipynb` (el notebook original del proyecto) se adaptó a la configuración
actual y se ejecutó contra dos nodos reales en Docker (puertos 8001 y 8002, canal HTTP entre ellos,
handshake `rapido` con aritmético, mismo build y misma arquitectura).

- 368 mensajes, 0 errores de transmisión, 368 de 368 reconstruidos exactos; todos los paquetes con el aritmético.
- Ahorro medio por mensaje: +67,5 % (IC 95 % 65,9 a 69,0), frente a +46,4 % de la corrida guardada de agosto. gzip-9: −5,1 %, zstd-22: +8,8 %.
- Procesamiento: 13 ms por token al codificar y 13 al decodificar. La corrida de agosto guardaba 292 y 256 ms por token, con otra configuración.
- El «ahorro medio» es el promedio de los porcentajes de cada mensaje, no el cociente de bytes totales que usan los notebooks 01 a 04, así que las cifras no son comparables entre sí.
- El notebook original anterior se conservó fuera del repositorio; el actual reemplazó sus salidas y sus figuras.

## Corrección del control zstd+dict y actualización del TFG (2026-11-09)

- El notebook `notebooks/analisis_lossless_v2.ipynb` comparaba contra zstd genérico sin saberlo: la comprobación
  `'zstd_dict_size' in dir()` dentro de una función nunca se cumplía, así que la columna zstd+dict era idéntica a zstd-22.
  Corregido con `globals()`.
- El diccionario se entrenaba con los 150 mensajes de dominio y se evaluaba con esos mismos mensajes. El notebook ahora lo
  evalúa con validación cruzada de 5 particiones (`scripts/zstd_dict_cv.py` hace el mismo cálculo de forma independiente).
- Resultado con la comparación justa (368 mensajes): esquema +67,5 %, zstd+dict +26,6 %, zstd-22 +8,8 %, gzip-9 −5,1 %.
  En los 150 mensajes de dominio el esquema y zstd+dict quedan a la par (+57,5 % frente a +54,2 %, Wilcoxon p = 0,12);
  zstd+dict gana en los mensajes técnicos (+66,1 % frente a +58,6 %). El corpus de dominio se generó con plantillas, lo que favorece a los diccionarios.
- `scripts/estadistica_tfg.py` recalcula los 12 contrastes con Holm-Bonferroni a partir de la salida del notebook.
- `TFG_Gonzalez_Compresion_LLM.docx` se actualizó al sistema final (0,5B podado + aritmético) conservando el esquema por rank como línea base.

## Memoria adaptativa por emisor (2026-11-18)

Objetivo: reducir el costo de arranque en frío y de lo que el usuario repite (nombres, códigos, frases de apertura), que el
modelo de lenguaje no puede predecir. Código: `src/memoria.py`; integración opcional en `LMEncoder.comprimir(..., memoria=)` y
`LMDecoder.decodificar(..., memoria=)`; paquete nuevo `0x42` (+ byte de época). Sin memoria nada cambia.

**Método.** Contadores de qué token sigue a los dos tokens anteriores (con respaldo a uno) y de con qué token empieza cada mensaje.
La tabla de frecuencias del aritmético mezcla la del modelo con la de la memoria: `p = (1−w)·p_modelo + w·p_memoria`, con
`w = w_max · n/(n+k)` (n = veces que vio ese contexto; `w_max=0,5`, `k=4`). Con contexto desconocido `w=0` y la tabla es la del modelo.
Peor caso: −log2(1−w_max) = 1 bit de más por token. Los tokens que solo conoce la memoria (hasta 16) entran como símbolos extra.
Es determinista (contadores enteros y aritmética básica), así que emisor y receptor obtienen la misma tabla si tienen la misma memoria.

**Simulación** (`scripts/memoria_dump.py` + `memoria_simular.py`): cada flujo es un "usuario" que envía sus mensajes en orden; la memoria
empieza vacía y aprende de cada mensaje entregado; se congela en puntos de control cada 5 mensajes. Tamaño real de paquete, comparado con el crudo.

| Flujo (mensajes) | Ahorro sin memoria | Ahorro con memoria (cabecera 4 B) | Variación de bytes totales |
|---|---|---|---|
| operativo (50) | +66,0 % | +77,5 % | −35,0 % |
| telemetría (50) | +48,0 % | +64,4 % | −32,1 % |
| técnico (50) | +58,6 % | +76,9 % | −44,0 % |
| chat escrito a mano (35) | +66,6 % | +64,9 % | +3,3 % (cabecera 3 B: +0,2 %) |
| post-corte, Wikipedia (26) | +76,7 % | +77,6 % | −6,9 % |
| Wikipedia, control (60) | +78,1 % | +77,8 % | +1,5 % (cabecera 3 B: −2,1 %) |

- Curva de aprendizaje (operativo): +8 % en los mensajes 1 a 5, +34 % del 6 al 15, +43 % del 16 al 30, +48 % del 31 al 50.
- Los dos primeros tokens bajan de 14 a 16 bits a entre 5 y 9 bits en los flujos de dominio; en el chat no cambian.
- Contra zstd con diccionario (validación cruzada) en los 150 mensajes de dominio: memoria +72,9 %, zstd+dict +54,2 %; la memoria gana en 138 de 150 (Wilcoxon p < 1e-23). Los protocolos difieren (memoria en línea frente a diccionario con 5 particiones).
- Parámetros: subir `w_max` mejora el dominio y empeora el chat y Wikipedia (con `w_max=0,9`, `k=1`: dominio +44,5 %, chat −7,2 %). Se dejó `w_max=0,5`, `k=4`.
- El olvido (`decaer_cada`) no se pudo evaluar: los flujos tienen menos de 100 mensajes.

**Ida y vuelta con el modelo real** (`scripts/memoria_ida_y_vuelta.py`, emisor y receptor con memorias propias, punto de control cada 5):
operativo y técnico, 100 de 100 mensajes exactos y huellas de memoria iguales en los 20 puntos de control. Un receptor con otra época rechaza el paquete
(6 de 6) y uno con la misma época pero sin haber aprendido un mensaje falla el CRC (6 de 6). Los tamaños reales coinciden con la simulación salvo
un mensaje de 100 (1 byte; no se investigó la causa). `tests/test_memoria.py`: 9 pruebas sin modelo.

**Límites.** Los flujos de dominio salen de plantillas, así que son repetitivos por construcción: el ahorro de +35 % a +48 % es una cota optimista.
El chat (35 mensajes escritos a mano, variados a propósito) no mejora. Un usuario real estaría entre los dos.

### Integración en los nodos (2026-11-18)

Código: `api/memoria_pares.py` (estado, puntos de control, persistencia), `api/routes/memoria.py` (propuesta de época, estado, borrado),
cambios en `api/routes/mensajes.py` (envío con memoria y reenvío sin memoria; recepción que elige la memoria del emisor por su identidad)
y en `src/sync.py` (capacidad `memoria` en el perfil). `LM_MEMORIA=0` la apaga.

- **Una memoria por emisor.** Cada nodo guarda, por cada par, `tx` (lo que le envía) y `rx` (lo que recibe). Un solo autor por memoria
  da un orden claro de mensajes; el receptor identifica al emisor por la cabecera de instancia que ya envían los nodos.
- **Puntos de control.** El emisor numera sus mensajes. Cuando el receptor confirma uno (CRC correcto), los dos lo anotan. Cada 5, el emisor propone una época
  con la **lista explícita** de mensajes que incluye, y el receptor arma la misma memoria con su registro y compara la huella. Solo si coincide, los dos
  pasan a la época nueva. Si un ACK se perdió, el receptor tiene un mensaje de más, pero como la lista es explícita no hay divergencia.
- **Respaldo.** Si falta un mensaje, la base o la huella, el emisor vuelve a "sin memoria" y empieza una cadena nueva. Si un paquete llega con una época que
  el receptor no tiene, este lo rechaza sin guardarlo y el emisor lo reenvía sin memoria. Las épocas no se reutilizan; el receptor conserva las 3 últimas.
- **Época en el marcador.** El primer byte es `0x80 | época % 64` (rango que no puede abrir un texto UTF-8 válido), así que la cabecera sigue siendo de 3 bytes.
- **Tamaño.** Tope de 40.000 entradas por memoria, con olvido (los contadores se dividen a la mitad) al superarlo.

**Pruebas.** `tests/test_memoria_pares.py` (11 pruebas, modelo de mentira con el codificador y decodificador reales): camino feliz con ahorro, mensaje perdido,
ACK perdido, propuesta perdida, respuesta de la propuesta perdida, receptor que pierde su estado, persistencia en reinicios, más de 64 épocas (vuelta del contador del marcador),
borrado de la memoria del emisor y propuestas con huella falsa o con mensajes que faltan. Con `tests/test_memoria.py` y `tests/test_arith.py` son 28 pruebas.

**Dos nodos reales** (`scripts/memoria_nodos.py`, imagen Docker, API HTTP completa, 40 mensajes operativos, mismos mensajes con y sin memoria):

| | Sin memoria | Con memoria |
|---|---|---|
| Mensajes reconstruidos exactos | 40 de 40 | 40 de 40 |
| Bytes transmitidos | 1.611 | 1.189 (−26,2 %) |
| Paquetes con memoria | 0 | 30 (el primero, el mensaje 6) |

En la segunda etapa se reinició el receptor en el mensaje 21 (la memoria se recuperó del disco y siguió sin interrupción) y se borró su memoria en el 31 (el emisor
reenvió sin memoria durante 5 mensajes, hasta que se acordó una época nueva). Al final las dos memorias tenían la misma huella (época 8, 564 entradas). El ahorro es menor que el de la simulación
(−35 %) porque la memoria empieza vacía, hay 5 mensajes de espera por época y la falla 2 descartó lo aprendido hasta el mensaje 30.

**No cubierto.** Canales de radio (sin handshake ni identidad verificada: no usan memoria), difusión a varios receptores (cada par tiene su propia cadena, pero un mensaje
a varios no está contemplado), medición con mensajes reales de usuarios, evaluación del olvido (los flujos tienen menos de 100 mensajes) y una pantalla en la interfaz web para ver o borrar la memoria
(por ahora solo la API).

## Experimento: recorte de la tabla a los K tokens más probables (ejecutado el 2026-11-23)

Pregunta: el aritmético no necesita el top-64 (es herencia del esquema por rank). ¿Cuánto cuesta ese recorte y cuánto se ganaría con otro K?

- **Script:** `scripts/experimento_topk.py`. Con los logits reales calcula, para cada token y cada K, los bits exactos del aritmético (con `src.arith.freqs_from_top`: tabla de 65.536, escape más id uniforme) y los compara con la cota ideal (softmax completo). No codifica ni decodifica.
- **Prueba sin modelo:** `tests/test_topk_costos.py` (3 pruebas) verifica que el costo analítico coincide con el tamaño que produce el codificador real (diferencia < 16 bits en 60 tokens) y que la cota ideal es cota inferior en media.
- **Qué mide por K** (16, 32, 64, 128, 256, 512, 1024): bits por token, exceso sobre la cota ideal, fracción de tokens fuera del top-K, parte del costo que se va en escapes y cobertura media de probabilidad del top-K.
- **Ejecución** (igual que `evaluar_config.py`; para la tesina, con `--csv` apuntando solo a la partición de desarrollo):

```bash
docker run --rm -v <volumen>:/app/.cache -v "$(pwd)":/proj meshstatic:verif sh -c 'cd /proj && O=$(ls /app/.cache/huggingface/models--Qwen--Qwen2.5-0.5B-Instruct-GGUF/snapshots/*/qwen2.5-0.5b-instruct-q4_k_m.gguf) && python investigacion/scripts/experimento_topk.py qwen0.5b_podado qwen2.5:0.5b $O podado'
```

- **Salida:** `resultados/topk_<nombre>.json` y una tabla por pantalla.
- **Qué mirar:** (1) si el exceso sobre la cota ideal baja de forma apreciable al pasar de 64 a 128 o 256; (2) qué fracción de los tokens paga escape; (3) en qué grupo (Wikipedia, chat) importa más. Si la ganancia es menor a ~0,5 %, no vale el riesgo de determinismo que trae una tabla más grande (cada símbolo extra es otro punto donde una diferencia mínima de coma flotante entre nodos cambiaría una frecuencia entera).
- **Antes de interpretar, dos límites del costo analítico:** (a) cada símbolo de la tabla tiene piso de 1 sobre 65.536, así que ninguna probabilidad por debajo de 2⁻¹⁶ se representa mejor; (b) el sobrante del redondeo de las frecuencias se suma al rank 0 (hasta K unidades), lo que puede dejar un token puntual por debajo de su −log₂ p. Ninguno de los dos está medido todavía.
- **Para la ablación del Mes 3:** añadir K como factor (`avances_tesina/mes_3_modelado_y_congelamiento/01_ablacion`), solo sobre la partición de desarrollo.

### Resultado (Qwen 0,5B podado, 253 textos del corpus del proyecto, 14.947 tokens)

Salida cruda: `resultados/topk_qwen0.5b_podado.json` y `.log`. Costo analítico validado contra el codificador real en 6 mensajes (diferencia ≤ 1 byte).

| K | bits/token | exceso sobre la cota ideal | tokens fuera del top-K | bits que se van en escapes | cobertura media |
|---|---|---|---|---|---|
| 16 | 5,545 | 27,5 % | 23,3 % | 69,7 % | 80,5 % |
| 32 | 5,218 | 20,0 % | 19,0 % | 61,2 % | 84,7 % |
| **64 (actual)** | **4,970** | **14,3 %** | **15,2 %** | **52,4 %** | **88,3 %** |
| 128 | 4,779 | 9,9 % | 11,8 % | 43,3 % | 91,5 % |
| 256 | 4,620 | 6,2 % | 8,6 % | 33,5 % | 94,2 % |
| 512 | 4,515 | 3,8 % | 6,1 % | 24,8 % | 96,3 % |
| 1024 | 4,436 | 2,0 % | 3,8 % | 16,3 % | 97,9 % |

Cota ideal: 4,349 bits/token (todos). Por grupo, el exceso con K=64 es 13,8 % en Wikipedia, 14,5 % en el texto posterior al corte y 17,7 % en el chat.

- **El recorte a 64 no es barato:** el 15 % de los tokens cae fuera y paga escape más 15 bits de id, y eso es más de la mitad del costo total.
- **Pasar de 64 a 256 baja el costo de 4,970 a 4,620 bits/token (−7,0 %); a 1024, a 4,436 (−10,7 %).** En el chat la baja es mayor (−9,5 % y −13,6 %). Medido sobre el paquete completo (cabecera de 3 bytes incluida) sería del orden de 6 a 9 %, calculado de forma aproximada.
- **Con K=1024 el exceso restante (2 %)** ya es en buena parte el piso de 1/65.536 por símbolo y el redondeo a 16 bits de la tabla; subir más K no ayudaría sin agrandar `TOTAL_BITS`.
- **Conciliación con la nota anterior:** la «brecha de 4 a 6 %» de las preguntas abiertas son **puntos porcentuales de ratio** (en `fase0` el ratio aritmético con top-64 es 22,4 % y la cota 18,8 %: unos 3,6 puntos, 19 % en términos relativos con el vocabulario completo). No es una brecha relativa.
- **No medido:** la compresión real con K mayor (hay que implementarlo), el efecto sobre el determinismo entre builds (más símbolos en la tabla son más puntos donde una diferencia de coma flotante cambia una frecuencia), la memoria adaptativa con otro K y el corpus de la tesina (estos corpus no son los de desarrollo del plan). Cambiar K implica cambiar `TOP_K` en ambos nodos y en el handshake.

### Prueba real de K en el codificador (2026-11-23)

Script: `scripts/probar_topk_real.py` (cambia `TOP_K` en memoria sin tocar `src/`; solo el camino aritmético sin memoria). 91 textos (30 de Wikipedia, 26 posteriores al corte y 35 de chat), Qwen 0,5B podado. Se codifica de verdad con 4 hilos y se decodifica en **otra instancia con 1 hilo**. Salida: `resultados/topk_real_qwen0.5b_podado.json` y `.log`.

| K | Bytes transmitidos | Ratio | Frente a K=64 | Exactos | ms/token cod. + decod. |
|---|---|---|---|---|---|
| 64 (actual) | 2.524 | 25,02 % | — | 91/91 | 14,0 + 26,7 |
| 128 | 2.431 | 24,10 % | −3,7 % | 91/91 | 13,9 + 26,5 |
| **256** | **2.342** | **23,22 %** | **−7,2 %** | 91/91 | 14,1 + 27,1 |
| 512 | 2.302 | 22,82 % | −8,8 % | 91/91 | 14,4 + 27,2 |
| 1024 | 2.272 | 22,52 % | −10,0 % | 91/91 | 14,8 + 27,2 |

- Por grupo, con K=256 frente a 64: chat 24,69 → 22,60 % (−8,5 % de bytes), posterior al corte 22,17 → 20,49 % (−7,6 %), Wikipedia (primeros 30 textos) 36,95 → 35,76 % (−3,2 %).
- El costo de tiempo es despreciable (el forward domina). Los 91 mensajes se reconstruyen exactos con todos los K.

**Sensibilidad numérica** (1.048 posiciones de 20 textos; cada logit se perturba con un ruido relativo gaussiano): % de posiciones donde cambia la tabla de frecuencias.

| K | 1e-7 | 1e-6 | 1e-5 | 1e-4 |
|---|---|---|---|---|
| 64 | 3,1 | 26,4 | 83,1 | 98,3 |
| 128 | 3,3 | 27,5 | 86,3 | 99,8 |
| 256 | 3,7 | 32,8 | 91,9 | 100 |
| 512 | 6,9 | 46,3 | 99,5 | 100 |
| 1024 | 13,3 | 73,3 | 100 | 100 |

- K=256 es algo más sensible que 64 para ruido muy chico (+19 % relativo con 1e-7); K=1024 lo es mucho más (4 veces). Con ruido de 1e-5 o más todos los K ya fallan, que es lo que se vio entre el build nativo y el genérico (0 de 59 paquetes idénticos): entre builds distintos el aritmético ya no funciona con ningún K.
- **Límites:** el ruido es sintético, no la diferencia real entre builds; no se probó el handshake (`fpa` incluye `top_k`, así que nodos con K distinto no habilitarían el aritmético); no se probó entre builds reales ni con la memoria adaptativa; 91 textos y un solo equipo. Antes de adoptarlo faltaba separar una constante propia del aritmético, actualizar el handshake y correr los tests (hecho, ver abajo); sigue pendiente repetir `e2e_arit.py` y el estudio de sensibilidad entre builds reales.

### Cola de recepción (2026-11-23)

El receptor acepta el paquete enseguida y lo descomprime en segundo plano; el emisor consulta el resultado (detalle en el README del proyecto, sección «Cola de recepción»). Motivo: el emisor esperaba la descompresión dentro de la misma petición, con 120 s de tiempo de espera, lo que fijaba un tope de tamaño y dejaba ocupado el servidor del receptor.

- **Tests sin modelo:** `tests/test_cola_recepcion.py` (11 pruebas): cola sola (orden, posición, cola llena, memoria perdida, mensaje defectuoso, el bucle de eventos no se bloquea) y envío completo entre dos servidores reales con un modelo de mentira (acepta enseguida y confirma después, receptor anterior sin cola, memoria perdida con reenvío, cola llena, receptor que pierde el mensaje). Total del proyecto: 49 pruebas.
- **Prueba real** (`scripts/prueba_cola_real.py`, `resultados/cola_recepcion_prueba_real.log`; dos contenedores con Qwen 0,5B podado, K=256, aritmético):

| | Mensaje corto | Mensaje largo |
|---|---|---|
| Tamaño | 53 B → 16 B | 39.645 caracteres: 40.364 B → 6.286 B (11.277 tokens, ratio 15,6 %) |
| `POST /api/enviar` | 2,5 s → `verificando` | 172,9 s (comprimir) → `verificando` |
| Descompresión en el receptor | menos de 1 s | **170,0 s**, más que los 120 s de antes |
| Confirmación del emisor | 1,0 s después | 171,7 s después |
| Texto idéntico | sí | sí |

  Mientras el receptor descomprimía el mensaje largo, `GET /api/estado` respondió en una mediana de 14 ms (máximo 46 ms, 169 consultas): el servidor ya no se bloquea. Antes, el mismo mensaje habría fallado por tiempo de espera en el emisor y habría dejado al receptor sin responder durante esos 170 s.
- **Qué falta medir:** varios mensajes largos en cola a la vez, un receptor que se reinicia con mensajes pendientes en un nodo real (cubierto en los tests con un modelo de mentira), y la memoria adaptativa con mensajes en vuelo simultáneos (los tests cubren el reenvío sin memoria, no el orden de varios mensajes con memoria en un nodo real).
- **Límite de texto:** `EnviarRequest` pasó de 5.000 a 50.000 caracteres (el contador de la web). Con el modelo en CPU, 50.000 caracteres son unos 14.000 tokens: ~215 s para comprimir y otro tanto para descomprimir. La espera de verificación del emisor es de 600 s más 0,2 s por token.

### K=256 implementado como valor por defecto (2026-11-23)

- **Código:** `TOP_K_ARIT` en `src/llm_backend.py` (variable `LM_TOP_K_ARIT`, por defecto 256), separada de `TOP_K=64`, que sigue rigiendo el esquema por rank y los backends sin IDs. `start_block`, `advance` y `_row_top` aceptan un `k` opcional; el encoder, el decoder y la calibración del handshake lo toman de `backend.top_k_arit`. La lista de K menor es prefijo de la de K mayor.
- **Handshake:** la huella `fpa` se calcula con las tablas de K=`top_k_arit`, así que dos nodos con K distinto no habilitan el aritmético (caen a rank o a crudo). La calibración para el esquema por rank (`pos`, `fp`) sigue con los primeros `TOP_K` y no cambia de tamaño (64.842 bytes). Verificado con el modelo real (`scripts/verificar_topk_handshake.py`): `fpa` distinto para K=64, 256 y 1024; igual al repetir K=256; `fp` idéntico.
- **Tests:** `tests/test_top_k_arit.py` (7 pruebas: variable de entorno, prefijo, el K que piden encoder y decoder, backends sin el atributo, round-trip con K de 16 a 1024, K distinto no decodifica y huella del handshake) y `tests/test_topk_costos.py`. Total: 38 pruebas.
- **Con el modelo real** (`resultados/topk_k256_verificacion.log`): 91 de 91 mensajes exactos con decodificación en otra instancia y 1 hilo; 2.524 bytes con K=64 frente a 2.342 con K=256 (igual que en la prueba anterior, ahora por el camino de producción). Con la configuración por defecto sobre los 253 textos: Wikipedia 17,2 % (antes 18,3), posterior al corte 20,5 % (22,2) y chat 22,6 % (24,7).
- **Compatibilidad:** un nodo con la imagen anterior (K=64) y otro con la nueva (K=256) no habilitan el aritmético entre sí. Hay que reconstruir y reiniciar los dos nodos (`./run_docker.sh build`), o fijar `LM_TOP_K_ARIT=64` en ambos para reproducir los resultados anteriores.
- **Lo que quedó medido con K=64 y no se rehízo:** las cifras del TFG, del notebook `analisis_lossless_v2.ipynb`, de los notebooks 01 a 04, de la memoria adaptativa y la descripción «top-64» del artefacto explicativo.

## Revisión de la poda con un corpus grande (2026-11-24)

Los datos de entrenamiento de Qwen2.5 no son públicos; se usó un sustituto: Wikipedia es completa (`wikimedia/wikipedia` 20231101.es, 1.574 M de tokens para elegir, shard 12 reservado) y OPUS-100 en-es (16,8 M de tokens, 1 de cada 10 frases reservada). Scripts: `descargar_corpus_es.py`, `contar_tokens.py` (tokenizador reconstruido desde el GGUF, 0 diferencias contra llama.cpp en 453 textos), `analizar_poda.py`, `podado_listas.py`. Resultados: `resultados/poda_analisis_corpus.json`, `podado_listas.json/.log`.

- **es29k no converge:** era "todo token visto" en una muestra de 3,3 M; con 1.574 M los tokens distintos vistos pasan de 83.545 a 106.445 sin estabilizarse. Tiene 1.244 tokens con <100 apariciones y le faltan 12.821 más frecuentes.
- **Cobertura (textos reservados), mismo N=29.668:** es29k 99,35 / 99,50 / 99,23 % (Wikipedia, OPUS, posterior al corte) frente a 99,63 / 99,82 / 99,85 % con la lista por frecuencia (mezcla 50/50). La inflación de tokens baja a la mitad.
- **Con el modelo real (bytes transmitidos, 253 textos):** las diferencias son ≤1 %, del orden del ruido. Wikipedia/posterior/chat: es29k 7.623/903/1.017 B; frecuencia 29.668: 7.580/899/1.020; frecuencia 24.000: 7.651/904/1.020; frecuencia 40.000: 7.672/914/1.030.
- **Conclusión:** mejorar la cobertura no se traduce en una mejora medible de compresión. Más tokens no ayuda (40.000 es peor que 29.668 en los tres grupos). Los ms/token (15,0–17,5) no distinguen las listas: el ruido entre corridas es ±2 ms.
- **Límites:** corpus sustituto; OPUS (subtítulos) es el único proxy de chat; un solo modelo (0,5B) y una sola corrida por lista.
