# Flujos por emisor (para H5, memoria adaptativa)

## Qué se necesita
Al menos **10 emisores con 100 mensajes consecutivos o más**, en orden temporal. La memoria aprende de lo que cada persona repite; sin orden y sin autor no se puede evaluar.

## Campos obligatorios del corpus para esto
`autor` (código), `conversacion`, `orden` (posición dentro del flujo del autor), `fecha`.

## Cómo se evalúa (se hace en el Mes 4, sobre flujos de la partición de prueba)
1. Para cada autor, enviar sus mensajes en orden con y sin memoria.
2. Usar el mismo protocolo de épocas que en el sistema (punto de control cada 5 mensajes).
3. Medir bytes totales por flujo, con y sin memoria.
4. Bootstrap por clúster (autor). Con ~10 clústeres, reportar también cada emisor.

Herramientas existentes: `investigacion/scripts/memoria_dump.py` y `memoria_simular.py` (simulación) y `memoria_ida_y_vuelta.py` (modelo real).

## Si no se consiguen los flujos
- Dejar la sección como **simulación sobre flujos sintéticos** y titularla como cota optimista.
- No concluir sobre H5; declarar la hipótesis como "no evaluada con datos reales".
- Registrar la decisión en `registro_decisiones.md`.

## Control de calidad de cada flujo
| Autor | Mensajes | ¿Orden confiable? | ¿Mensajes borrados por anonimización? | Partición | Notas |
|---|---|---|---|---|---|
| | | | | | |
