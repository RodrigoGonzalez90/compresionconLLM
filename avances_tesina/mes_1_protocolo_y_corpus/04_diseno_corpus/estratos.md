# Diseño del corpus

## Estratos

| Estrato | Qué es | Fuente principal | Fuente de respaldo | Desarrollo | Prueba |
|---|---|---|---|---|---|
| E1 Conversacional | Mensajes informales, abreviaturas, errores, emoji | Voluntarios | Corpus público de redes sociales en español | 200 | 300 |
| E2 Operativo | Coordinación, alertas, logística, emergencias | Organizaciones y voluntarios | Redacción guiada por escenarios | 200 | 300 |
| E3 Estructurado | Telemetría, coordenadas, estados, códigos | Registros de sensores propios | Generación determinista documentada | 200 | 300 |
| E4 Formal | Texto informativo breve | Noticias con fecha posterior al corte de los modelos | Wikipedia (control, etiquetada) | 200 | 300 |

## Reglas
1. Cada mensaje lleva `estrato`, `origen` (espontáneo, redactado, plantilla, público), `autor` (código) y `conversacion` (código).
2. Un autor o conversación va entero a desarrollo **o** a prueba.
3. Longitud entre 1 y 237 bytes en UTF-8. Los más largos se descartan (se anota cuántos).
4. Dentro de la partición de prueba se busca al menos ~100 mensajes por celda de longitud (≤ 64, 65 a 128, 129 a 237 bytes). Si el estrato no la alcanza, se reporta.
5. Los mensajes de origen `plantilla` y `público` se reportan **aparte** de los espontáneos.

## Esquema del archivo del corpus (`corpus.csv` o `.jsonl`)
| Campo | Tipo | Descripción |
|---|---|---|
| id | texto | Identificador único (`E1-P001-0007`) |
| texto | texto | Mensaje anonimizado |
| estrato | E1/E2/E3/E4 | |
| origen | espontáneo / redactado / plantilla / público | |
| autor | texto | Código del participante (`P-001`) |
| conversacion | texto | Código de hilo |
| orden | entero | Posición dentro del flujo del autor (para H5) |
| fecha | fecha | Si se conoce (para el control de contaminación) |
| bytes | entero | Longitud UTF-8 (se calcula) |
| particion | desarrollo / prueba | Se asigna con `crear_particiones.py` |

## Control de contaminación
- Usar textos posteriores al corte de entrenamiento de cada modelo (anotar el corte documentado por el proveedor).
- Para una muestra de E4 y E1 de fuentes públicas, comparar perplejidad del texto original frente a una versión barajada o parafraseada: una brecha enorme sugiere memorización.
- Reportar E4/Wikipedia siempre aparte.

## Tareas
- ☐ Confirmar fuentes públicas y sus licencias (`fuentes_candidatas.md`).
- ☐ Fijar la semilla del particionado y anotarla en el protocolo.
- ☐ Completar la hoja de datos (`hoja_de_datos_plantilla.md`) a medida que se construye cada estrato.
