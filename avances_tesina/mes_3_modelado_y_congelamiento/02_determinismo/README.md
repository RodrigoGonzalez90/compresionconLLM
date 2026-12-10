# Estudio de determinismo entre plataformas (SP4)

Pregunta: ¿en qué condiciones un paquete comprimido con aritmético lo decodifica bien otro nodo?

## Matriz de condiciones
| Emisor | Receptor | Hilos | Estado | Observación |
|---|---|---|---|---|
| nativo x86 | nativo x86 | 4 vs 1 | **medido** (prototipo): 59 de 59 idénticos | |
| nativo x86 | genérico x86 | 4 | **medido**: 0 de 59 idénticos | diferencias de ~0,05 nats |
| genérico x86 | genérico x86 | 4 vs 1 | por medir | `LLAMA_BUILD=generic` |
| genérico x86 | genérico ARM (Raspberry Pi) | | por medir (necesita hardware) | |
| nativo x86 | nativo ARM | | por medir (esperado: difiere) | |

## Qué medir en cada celda
- Proporción de paquetes idénticos entre emisor y receptor para los mismos mensajes.
- Proporción de decodificaciones exactas.
- Proporción de fallos detectados por el CRC de 8 bits (en el prototipo el CRC no detectó 1 de 118 alterados, coherente con 2⁻⁸).
- Si el handshake con huella (`fpa`) habilita o deshabilita correctamente el aritmético.

## Herramientas existentes
`investigacion/scripts/sensibilidad_build.py` y `sensibilidad_comparar.py` (resultados en `investigacion/resultados/sensibilidad_*.json`), `sync_fpa.py`.

## Muestra
Usar mensajes de la partición de **desarrollo** (≥ 200 mensajes y al menos ~5 000 tokens) para tener mejor precisión que los 59 mensajes del prototipo.

## Resultado esperado
Una tabla con la tasa de éxito por par de plataformas y una recomendación operativa: cuándo se puede usar aritmético, cuándo conviene el esquema por rank (menos sensible) o texto crudo.

## Decisión de diseño pendiente
Considerar un CRC más largo (por ejemplo 16 bits) si el costo de 1 byte extra se justifica por la tasa de colisión. Evaluarlo con los datos y anotarlo en `registro_decisiones.md`.

## Registro de corridas
| Fecha | Emisor | Receptor | Mensajes | Idénticos | Exactos | Archivo de resultados |
|---|---|---|---|---|---|---|
| | | | | | | |
