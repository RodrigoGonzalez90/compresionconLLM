# Mes 2: datos y líneas base

Objetivo: corpus cerrado y particionado (prueba sellada), líneas base implementadas y verificadas, modelos elegidos con criterios medibles.

## Orden de trabajo
1. **Anonimizar** lo recibido: `01_construccion_corpus/anonimizar.py`, con revisión manual de una muestra.
2. Armar `corpus.csv` con el esquema de `mes_1.../04_diseno_corpus/estratos.md`.
3. **Particionar**: `crear_particiones.py corpus.csv particiones/ --semilla N`. Anotar semilla y SHA-256 de la prueba en el protocolo. Mover `corpus_prueba.csv` a un lugar aparte y **no abrirlo**.
4. Explorar **solo desarrollo** con el notebook `01_construccion_corpus/01_explorar_corpus.ipynb`.
5. Correr las líneas base sobre desarrollo (`02_lineas_base/lineas_base.py`) y fijar el mejor comparador clásico por estrato.
6. Medir Meshstatic sobre desarrollo (`medir_meshstatic.py`).
7. Elegir los dos modelos (`03_seleccion_modelos`).
8. Evaluar la disponibilidad de flujos por emisor (`04_flujos_por_emisor`).

## Pendiente de agregar a las líneas base
| Método | Qué hacer |
|---|---|
| PPMd | `pip install pyppmd` (no está instalado) o 7-Zip por línea de comandos; orden 6 a 8, con y sin precarga |
| Smaz / Shoco | Buscar bindings de Python o compilar las librerías C; son para cadenas cortas |
| bzip2/xz con encabezado | Ya usan formato crudo donde se puede; verificar que no sumen bytes de formato |

## Verificación obligatoria
Todas las líneas base deben reconstruir el 100 % de los mensajes (columna `exacto`). Cualquier fallo se corrige antes de seguir.

## Criterio de salida del mes
- ☐ Corpus v1 con hoja de datos
- ☐ SHA-256 de la partición de prueba registrado en el protocolo
- ☐ Líneas base verificadas (100 % exactas)
- ☐ Informe de selección de modelos firmado
