# Registro de entorno (completar antes de cualquier medición)

Sin este registro los tiempos y los hashes no son reproducibles.

## Hardware de referencia
| Dato | Valor |
|---|---|
| Procesador (modelo) | |
| Núcleos / hilos | |
| RAM | |
| Sistema operativo | |
| Plan de energía (debe ser "alto rendimiento") | |
| Hilos usados por los experimentos | 4 |

## Software
| Dato | Valor |
|---|---|
| Versión de Docker | |
| Imagen y digest | |
| Versión de Python | |
| llama-cpp-python | |
| Build de llama.cpp (nativo / genérico) | |
| Tag de Meshstatic | v0.9-pre-protocolo |

## Modelos (SHA-256 del archivo)
Comando (PowerShell): `Get-FileHash <archivo.gguf> -Algorithm SHA256`

| Modelo | Archivo | SHA-256 |
|---|---|---|
| Qwen2.5 0,5B Q4_K_M | | |
| Qwen2.5 1,5B Q4_K_M | | |
| Vocabulario podado es29k (`vocab/qwen2.5.es29k.json`) | | |

## Hardware de borde (opcional)
| Dato | Valor |
|---|---|
| Raspberry Pi (modelo, RAM) | |
| Módulos LoRa disponibles | |
