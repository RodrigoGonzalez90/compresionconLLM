# Semana 0: antes de empezar (hacer ya)

Estado: ☐ pendiente · ☑ hecho. Marcá a mano.

## 1. Congelar el sistema como versión citable
El commit citado en el plan (5830ca7) es anterior al codificador aritmético, la poda de vocabulario y la memoria adaptativa. Quien lo clone **no reproduce** los resultados.

- ☑ Revisar `git status` y decidir qué entra (`src/arith.py`, `src/vocab_prune.py`, `src/memoria.py`, `api/memoria_pares.py`, `api/routes/memoria.py`, `vocab/`, `tests/`, `investigacion/`). (2026-12-10; `data/` queda fuera del repo)
- ☑ Correr los tests: `pytest tests -q`. (2026-12-10: 57 pasan)
- ☑ Commit (o varios, por tema): codificador aritmético, poda, memoria, investigación. (efdcfd6, 0b4543c, d34b264)
- ☑ Etiquetar: `git tag -a v0.9-pre-protocolo -m "Sistema antes del protocolo de la tesina"`. (apunta a d34b264)
- ☑ Subir el tag al repositorio remoto. (2026-12-10)
- ☐ Actualizar la referencia de Meshstatic en el plan: citar el tag, no el commit 5830ca7.
- ☐ Anotar el digest de la imagen Docker (`docker images --digests`) en `registro_entorno.md`.
- ☐ Calcular y anotar el SHA-256 de cada GGUF usado (ver `registro_entorno.md`).

## 2. Reparto entre los integrantes
Propuesta inicial, a ajustar entre los dos (ver `reparto_de_tareas.md`).

## 3. Aprobación del plan
- ☐ Confirmar con el docente la fecha de aprobación. Los 5 meses cuentan desde ahí.
- ☐ Enviar el plan ampliado (`Plan Tesina Gonzalez-Guaimas_ampliado.docx`).
- ☐ Preguntar si hace falta pasar el protocolo por un comité de ética (ver `mes_1.../01_mensajes_reales/consulta_docente_etica.md`).

## 4. Organización
- ☐ Decidir dónde viven los datos sensibles (disco cifrado, **fuera** del repositorio).
- ☐ Acordar una reunión semanal fija (30 min) y un registro de decisiones (`registro_decisiones.md`).
