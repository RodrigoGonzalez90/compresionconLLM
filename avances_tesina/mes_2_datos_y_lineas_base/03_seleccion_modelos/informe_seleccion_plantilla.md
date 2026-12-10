# Informe de selección de modelos (plantilla)

Se completa en el Mes 2 con la partición de **desarrollo**. Se congela antes de evaluar la partición de prueba.

## 1. Candidatos
| Modelo | Parámetros | Licencia | Evidencia documentada de español | GGUF disponible | Enlace de la tarjeta del modelo |
|---|---|---|---|---|---|
| Qwen2.5 0,5B | 0,5 mil millones | | informe técnico: soporte multilingüe | sí | |
| Qwen2.5 1,5B | 1,5 mil millones | | ídem | sí | |
| Llama 3.2 1B | 1 mil millones | | español entre los idiomas soportados | sí | |
| Candidato ibérico (p. ej. Salamandra 2B, a verificar) | | | | | |

## 2. Criterios y umbrales (fijados antes de medir)
| Criterio | Umbral o regla |
|---|---|
| (i) Tamaño | < 2 mil millones de parámetros; ejecuta en CPU cuantizado |
| (ii) Español | Evidencia **documentada** (informe técnico o tarjeta) |
| (iii) Licencia | Permite uso académico |
| (iv) Fertilidad | Menor tokens por carácter es mejor |
| (v) bpc | Menor es mejor, por estrato |
| (vi) Costo | ms por token en el hardware de referencia |
| Regla de decisión | [Completar: p. ej., elegir el de menor bpc entre los que cumplan (i) a (iii) y no superen X ms/token; y el segundo por mejor relación costo/bpc] |

## 3. Resultados en desarrollo
Pegar la salida de `fertilidad_perplejidad.py`.

| Modelo | Estrato | Fertilidad | bpc | ms/token |
|---|---|---|---|---|

## 4. Compresión real (aritmético) en desarrollo
Pegar la salida de `medir_meshstatic.py` agregada.

## 5. Decisión
- Modelo A: ______ Motivo: ______
- Modelo B: ______ Motivo: ______
- Fecha de congelamiento: ______ Firmado por: ______

## 6. Preliminares del prototipo (no confirmatorios)
Qwen 0,5B podado: 3,0× más rápido que el sistema original y −36 % de bytes en chat. Qwen 1,5B podado comprime mejor pero ~2,4× más lento. Llama 3.2 1B no compensó. Ver `investigacion/README.md`.
