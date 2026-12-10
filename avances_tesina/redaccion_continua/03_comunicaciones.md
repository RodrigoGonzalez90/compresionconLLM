# 3. Comunicaciones de bajo ancho de banda (borrador)

## 3.1 Características y limitaciones
Qué es una red de bajo ancho de banda: tasa de bits, latencia, ciclo de trabajo, cobertura. Casos de uso: zonas rurales, emergencias, telemetría.

## 3.2 Tecnología LoRa y redes de malla
- Modulación por espectro ensanchado (chirp), factor de dispersión (SF 7 a 12), ancho de banda, tasa de codificación.
- Trade-off alcance/tasa: más SF = más alcance y menos velocidad.
- Redes de malla sobre LoRa (por ejemplo Meshtastic): tamaño de carga útil (~237 bytes, **verificar con la versión usada**), cabecera, reenvío.
**Leer:** Semtech AN1200.13; Augustin et al. (2016); documentación de Meshtastic.
**Normativa:** investigar la banda y el ciclo de trabajo vigentes en Argentina (ENACOM). Anotar la fuente.

## 3.3 Relación entre compresión y tiempo de transmisión
- Fórmula de tiempo de aire (ver `mes_4.../02_modelo_lora/modelo_lora.py`).
- Tabla de ToA por SF y tamaño (ya calculada en el plan).
- Condición de amortización: `ΔT_aire > T_comp + T_desc`.
- Beneficios no modelados: menos colisiones, menos energía de transmisión, más capacidad del canal.

## Para completar
- ☐ Datos de energía de transmisión (Dias et al., 2026; hoja del chip)
- ☐ Parámetros LoRa usados en el modelo, justificados
