# Prueba física con LoRa (opcional)

Solo si hay equipos. **No es necesaria** para cumplir los objetivos; sirve para validar el modelo analítico de tiempo de aire y medir la latencia en hardware de borde.

## Qué se quiere medir
1. **Latencia de compresión y descompresión** en la Raspberry Pi (o el equipo de borde) para el método congelado.
2. **Tiempo de aire real** de paquetes de distintos tamaños, para validar la fórmula de Semtech.
3. **Determinismo entre arquitecturas** (x86 ↔ ARM), que completa el estudio del Mes 3.
4. (Opcional) Tasa de entrega con y sin compresión en un enlace de prueba.

## Materiales (marcar lo que hay)
- ☐ Raspberry Pi (modelo/RAM: ____)
- ☐ 2 módulos LoRa (modelo: ____) con firmware Meshtastic u otro
- ☐ Fuente de alimentación y, si es posible, medidor de corriente (para energía)
- ☐ Analizador de espectro o segundo receptor para medir duración de paquetes (opcional)

## Protocolo mínimo
1. Fijar parámetros LoRa (SF, BW 125 kHz, CR 4/5, preámbulo 8) y la región/frecuencia permitida. **Verificar la normativa vigente en Argentina** antes de transmitir.
2. Cargar 30 mensajes de la partición de **desarrollo** (nunca de prueba), de longitudes distintas.
3. Para cada mensaje: enviar sin comprimir y comprimido; registrar bytes, tiempo de aire (medido o de los metadatos de radio) y la latencia de cómputo.
4. Repetir 5 veces cada uno, en horario y condiciones similares.
5. Comparar el tiempo de aire medido con el modelo (`modelo_lora.py`); anotar el error relativo.

## Qué se reporta
| Medida | Modelo | Real | Error relativo |
|---|---|---|---|
| Tiempo de aire, 50 B, SF10 | | | |
| Tiempo de aire, 150 B, SF10 | | | |
| Latencia de compresión (Pi), por mensaje | n/a | | |

## Riesgos
- Normativa de radiofrecuencia y ciclo de trabajo.
- Interferencia: repetir y reportar dispersión.
- Si se pierde un paquete comprimido con aritmético se pierde el mensaje entero: registrarlo, no ocultarlo.
