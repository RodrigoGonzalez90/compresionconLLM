# Procedimiento de anonimización

Se aplica a todo mensaje real **antes** de incorporarlo al corpus. Herramienta: `avances_tesina/mes_2_datos_y_lineas_base/01_construccion_corpus/anonimizar.py`.

## Principio
Conservar la **estructura estadística** del texto (longitud, forma de las palabras, signos) y eliminar la identificación. Un nombre propio se reemplaza por otro de longitud similar de una lista, no por una etiqueta, para no alterar la compresibilidad de forma artificial.

## Qué se reemplaza
| Tipo | Ejemplo | Reemplazo | Automático |
|---|---|---|---|
| Teléfono | +54 9 341 555-1234 | número ficticio del mismo formato | Sí |
| Correo | ana@mail.com | usuario@ejemplo.org | Sí |
| URL | https://sitio.com/x | https://ejemplo.org/x | Sí |
| DNI / CUIL | 12.345.678 | dígitos aleatorios del mismo formato | Sí |
| Coordenadas | -32.9468, -60.6393 | coordenadas desplazadas aleatoriamente | Sí |
| Nombres propios y apodos | "Marcela" | nombre de la lista con longitud similar | Parcial (lista + revisión manual) |
| Direcciones | "San Martín 1234" | calle ficticia | Revisión manual |
| Patentes, CBU, claves | | eliminar el mensaje | Revisión manual |

## Pasos
1. El participante entrega el archivo; se le asigna un código `P-001`. El archivo original va a la carpeta cifrada (nunca al repositorio).
2. Correr `anonimizar.py` y generar el archivo anonimizado y un informe de cuántas sustituciones hubo por tipo.
3. **Revisión manual** por una segunda persona (distinta de quien corrió el script) de una muestra de al menos 20 % de los mensajes, buscando identificadores que se escaparon.
4. Eliminar mensajes con datos sensibles que no se puedan anonimizar (salud, finanzas, terceros identificables).
5. Registrar en `registro_fuentes.csv`: código, cantidad de mensajes, cantidad eliminados, revisor, fecha.
6. Solo entonces el archivo anonimizado entra al corpus.

## Qué NO es la anonimización
- No cifra: no protege el contenido frente a terceros.
- No garantiza anonimato completo; por eso no se publican mensajes en bruto, solo estadísticas y ejemplos aprobados.

## Lista de nombres de reemplazo
Crear `nombres_reemplazo.txt` con 200 nombres comunes en español, agrupados por longitud. Mantenerla fuera del repositorio si incluye nombres reales de los participantes.
