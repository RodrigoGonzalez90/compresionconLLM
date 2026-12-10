# Guion de defensa (borrador)

Duración orientativa: 20 a 25 minutos + preguntas. Ajustar a lo que pida la facultad.

## Estructura de la presentación
| # | Diapositiva | Mensaje | Tiempo |
|---|---|---|---|
| 1 | Título y autores | | 0:30 |
| 2 | Problema: bytes = tiempo de aire (tabla de ToA) | Por qué importa | 2:00 |
| 3 | Idea: predicción = compresión (ejemplo con un mensaje) | Cómo funciona | 2:30 |
| 4 | Pregunta e hipótesis | Qué se midió | 1:30 |
| 5 | Diseño: corpus, partición sellada, líneas base | Por qué es una comparación justa | 2:30 |
| 6 | Sistema: aritmético, poda, memoria | Qué se construyó | 2:30 |
| 7 | Resultados H1 | | 2:00 |
| 8 | Resultados por longitud y estrato (H2) | | 1:30 |
| 9 | Aritmético y poda (H3, H4) | | 1:30 |
| 10 | Memoria (H5) | | 1:30 |
| 11 | Determinismo entre plataformas | Riesgo principal | 1:30 |
| 12 | Viabilidad en LoRa (H6) | Cuándo conviene y cuándo no | 2:00 |
| 13 | Límites y amenazas | Honestidad | 1:30 |
| 14 | Conclusiones y trabajo futuro | | 1:30 |

## Preguntas que probablemente hagan (preparar respuestas)
1. ¿Por qué no usar simplemente zstd con diccionario? → resultados H1 por estrato y qué diccionario se usó.
2. ¿Qué pasa si el emisor y el receptor tienen hardware distinto? → estudio de determinismo, respaldo y handshake.
3. ¿Por qué estos modelos y no otros? → informe de selección, criterios fijados antes.
4. ¿El corpus es representativo? → estratos, origen, plantillas, límites.
5. ¿Cómo evitaron ajustar contra los datos de prueba? → partición sellada, congelamiento, protocolo con hash.
6. ¿Y si el mensaje es de 20 bytes? → H2, longitud de equilibrio.
7. ¿Qué pasa con el costo de cómputo en un dispositivo de borde? → latencia, Raspberry Pi si se hizo, H6.
8. ¿Qué no pudieron probar? → LoRa físico (si no se hizo), ARM, usuarios reales, difusión a varios receptores.
9. ¿La compresión sirve si se pierde un paquete? → el mensaje se pierde entero; reintentos; qué se hace en el sistema.
10. ¿Qué aporta que no esté en LLMZip/FineZip? → mensajes cortos, líneas base con info equivalente, determinismo, viabilidad LoRa.

## Demostración (opcional)
Dos nodos Meshstatic con docker compose enviando un mensaje, mostrando el paquete y la reconstrucción. Probarla con anticipación y llevar un video de respaldo.

## Antes de la fecha
- ☐ Ensayo completo cronometrado (2 veces)
- ☐ Revisión cruzada: cada uno prepara preguntas para el otro
- ☐ Copia de la presentación y el informe en un pendrive y en la nube
