# Consecución de mensajes reales (empezar ya)

Es la tarea más lenta y la que menos controlamos. Sin mensajes reales, los estratos E1 y E2 y la hipótesis H5 (memoria adaptativa) quedan débiles. Hay que lanzarla el primer día del Mes 1.

## Qué necesitamos
| Necesidad | Cantidad mínima | Para qué |
|---|---|---|
| Mensajes conversacionales (E1) | 500 (200 desarrollo + 300 prueba) | H1, H2 |
| Mensajes operativos (E2) | 500 | H1, H2 |
| Flujos por emisor | ≥ 10 emisores × ≥ 100 mensajes consecutivos | H5 |
| Longitud | Mensajes de 1 a 237 bytes UTF-8 | H2 |

Los mensajes del mismo autor o conversación van siempre a la misma partición.

## Vías de obtención (de más a menos controlable)
1. **Voluntarios cercanos** (compañeros, familia, grupos de trabajo): donan mensajes propios, ya anonimizados por ellos o por nosotros con el procedimiento.
2. **Organizaciones con comunicación operativa** (brigadas, protección civil, cooperativas rurales, radioaficionados): plantear la tesis y pedir mensajes de coordinación. Requiere carta de presentación.
3. **Redacción guiada**: voluntarios escriben mensajes a partir de escenarios (alerta meteorológica, falta de insumos, coordinación de traslado). Se rotula como "redactado", no como "espontáneo".
4. **Corpus públicos en español** (redes sociales, subtítulos): se usan como complemento y se reportan por separado (ver `04_diseno_corpus/fuentes_candidatas.md`).
5. **Generación por plantillas**: último recurso, marcada siempre como tal y analizada aparte. Favorece a los compresores con diccionario y a la memoria.

## Cronograma de la consecución (Mes 1 a 2)
| Semana | Acción |
|---|---|
| 1 | Definir responsable, consultar al docente por ética (`consulta_docente_etica.md`), ajustar el consentimiento |
| 1 | Armar lista de 15 a 20 contactos posibles (vías 1 y 2) |
| 2 | Enviar la convocatoria (`mensaje_convocatoria.md`) |
| 2 a 4 | Recibir donaciones; correr la anonimización (`../../mes_2.../01_construccion_corpus/anonimizar.py`) |
| 4 | Balance: ¿alcanzamos los mínimos? Si no, activar vías 3 a 5 y registrar la decisión |
| 5 a 8 | Completar y cerrar el corpus (Mes 2) |

## Registro de seguimiento
Usar `registro_fuentes.csv`. Una fila por fuente o persona (sin datos que la identifiquen: usar un código).

## Plan B si no llegamos
- Reportar H5 solo como simulación sobre flujos sintéticos (cota optimista) y decirlo en el título de la sección.
- Rebajar las conclusiones sobre E1 y E2 a "evidencia preliminar".
- Todo se escribe en el informe como limitación, no se oculta.

## Qué NO hacer
- No recolectar mensajes sin consentimiento.
- No guardar nombres, teléfonos ni coordenadas en el repositorio.
- No mezclar mensajes reales con plantillas sin rotularlos.
