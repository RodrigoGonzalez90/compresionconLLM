# Ablación en desarrollo

Factores: modelo (A, B) × vocabulario (completo, podado) × codificador (rank, aritmético) × memoria (off, on) = 16 configuraciones. **Solo sobre la partición de desarrollo.**

## Pasos
1. `python generar_configuraciones.py --modeloA ... --modeloB ...` produce `configuraciones.csv` y `comandos.sh`.
2. Correr cada configuración con `mes_2.../02_lineas_base/medir_meshstatic.py` (mismo formato de salida que las líneas base). Para **tiempos**, usar orden alternado (A/B/B/A) y mínimo 5 repeticiones, sin otras cargas en el equipo (ver `registro_entorno.md`).
3. Memoria: se evalúa por flujos con los scripts de `investigacion/scripts/memoria_*.py`.
4. Estimar efectos principales e interacciones de primer orden (`analisis_ablacion.py`).
5. Ajustar parámetros **solo aquí**: w_max, k de la memoria, K del truncado a top-K. Anotar cada prueba en la tabla de abajo.
   - **K del aritmético:** el sistema ya usa `LM_TOP_K_ARIT=256` por defecto (antes 64; ver `investigacion/README.md`). Para evaluarlo como factor, correr con `-e LM_TOP_K_ARIT=64|128|256|512` en Docker (ambos extremos con el mismo valor) y repetir el estudio de determinismo con el K elegido. Las pruebas de la investigación se hicieron con el corpus del proyecto, no con el de desarrollo de la tesina.

## Registro de ajustes (todos los intentos, también los descartados)
| Fecha | Parámetro | Valor probado | Resultado en desarrollo | Decisión |
|---|---|---|---|---|
| | | | | |

## Análisis
`analisis_ablacion.py resultados/*.csv` reúne los CSV, calcula el ahorro medio por configuración y el efecto de cada factor.

## Reglas
- No tocar la partición de prueba.
- Si una configuración no reconstruye al 100 %, se corrige antes de medir nada.
- Guardar los CSV crudos en `resultados/` y no editarlos a mano.
