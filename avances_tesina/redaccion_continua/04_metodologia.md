# 4. Metodología (borrador)

> Se escribe en el Mes 2, cuando el corpus y el protocolo ya están fijados. Todo lo que figura aquí debe coincidir con `protocolo.md`.

## 4.1 Enfoque, diseño y protocolo pre-especificado
Cuantitativo, aplicado, experimental comparativo con medidas pareadas. Protocolo fechado y con hash antes de abrir la partición de prueba. Referir a CRISP-DM (Chapman et al., 2000) y a la tabla de fases del plan.

## 4.2 Unidad de análisis y población
El mensaje de texto de hasta 237 bytes UTF-8.

## 4.3 Corpus
Estratos, fuentes, tamaños, partición sellada, anonimización, contaminación, hoja de datos. (Pegar tablas del Mes 2.)

## 4.4 Modelos y sistema
Criterios de selección, modelos elegidos, descripción técnica de Meshstatic (formato de paquete, aritmético, poda, memoria, handshake).

## 4.5 Líneas base
Tabla con configuración y justificación. Reglas de equidad (encabezado de 1 byte, respaldo a crudo, formatos sin cabecera).

## 4.6 Variables y métricas
Definición de ahorro por mensaje, ratio, bpc, latencia, tiempo de aire, amortización.

## 4.7 Diseño de ablación y protocolo experimental
2×2×2×2, medición alternada, repeticiones, entorno registrado.

## 4.8 Análisis estadístico
Pruebas, tamaños del efecto, bootstrap por clúster, Holm, sensibilidad.

## 4.9 Validez, reproducibilidad y ética
Tabla de amenazas, artefactos, consentimiento y anonimización.

## Registro de desvíos
(Resumen de la sección 10 del protocolo: qué cambió y por qué.)
