# Mes 4: evaluación sobre la partición de prueba

**Se abre la partición de prueba una sola vez**, con la configuración congelada.

## Orden de trabajo
1. Verificar que el SHA-256 de `corpus_prueba.csv` coincide con el del protocolo.
2. Correr todos los métodos sobre la prueba, mismo formato de salida:
   - Líneas base: `mes_2.../02_lineas_base/lineas_base.py` (entrenar con desarrollo, evaluar la prueba).
   - Meshstatic: `medir_meshstatic.py` con la configuración congelada (y la variante rank y la no podada para H3 y H4).
3. Tiempos de H4: medición alternada A/B/B/A con ≥ 5 repeticiones (no alcanzan los tiempos de la corrida de compresión).
4. Flujos por emisor (H5): con y sin memoria, mismo protocolo de épocas.
5. `01_analisis_confirmatorio/analisis_confirmatorio.py` (H1 a H5, Holm).
6. `02_modelo_lora/modelo_lora.py` (H6, exploratoria).
7. Análisis de sensibilidad: sin extremos, por tramos de longitud, con el comparador alternativo.
8. Figuras y tablas para el informe (notebook `01_analisis_confirmatorio/02_resultados.ipynb`).
9. Actualizar la revisión bibliográfica (repetir las búsquedas y anotar la fecha).

## Antes de analizar
- ☐ `exacto` = 100 % en todos los métodos (el script se detiene si no).
- ☐ Config congelada y su hash en el protocolo.
- ☐ Registro de entorno completo.

## Probar la tubería con datos falsos (sin tocar datos reales)
```powershell
python 01_analisis_confirmatorio/datos_sinteticos.py demo
python 01_analisis_confirmatorio/analisis_confirmatorio.py --resultados demo/prueba_demo.csv --config demo/config_demo.json --propuesto prop --rank rank --completo completo --flujos demo/flujos_demo.csv
python 02_modelo_lora/modelo_lora.py demo/prueba_demo.csv prop --sf 7 12
```
Los datos de `demo` son inventados: sirven solo para verificar que el código corre.

## Notas sobre el script de análisis
- H1 y H3 usan Wilcoxon contra el margen (se resta δ a la diferencia) y exigen además que el límite inferior del IC 95 % supere δ.
- H4 y H5 se deciden por **criterio de intervalo**; entran a la corrección de Holm con p = 0 (cumple) o p = 1 (no cumple) como marcador. Es conservador, y si lo prefieren, se separan de la familia (anotar en el protocolo **antes** de abrir la prueba).
- El remuestreo es por autor cuando hay `autor`; si no, por mensaje.
- Con muestras grandes cualquier diferencia mínima es significativa: la decisión se apoya en δ.

## Criterio de salida del mes
- ☐ Resultados y desvíos documentados
- ☐ Tablas y figuras para el informe
- ☐ Salidas JSON del análisis guardadas junto con los CSV crudos

## Carpetas
| Carpeta | Contenido |
|---|---|
| `01_analisis_confirmatorio` | Script, datos de demostración, notebook de resultados |
| `02_modelo_lora` | Modelo de tiempo de aire y amortización |
| `03_prueba_fisica_opcional` | Guía para una prueba con equipos reales |
