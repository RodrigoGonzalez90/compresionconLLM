# Avances de la tesina

Carpeta de trabajo con los **borradores, plantillas y herramientas** de cada mes del plan de la tesina (Compresión sin pérdida de mensajes en español con modelos de lenguaje pequeños, para comunicaciones de bajo ancho de banda).

**Alcance (acordado el 10/12/2026):** los objetivos fijos son los cuatro del plan validado (`Plan Tesina Gonzalez-Guaimas.docx`). Lo que agrega `Plan Tesina Gonzalez-Guaimas_ampliado.docx` (H1 a H6 con márgenes, ablación, determinismo, memoria, LoRa, más líneas base) entra como **extras opcionales**. Las plantillas de esta carpeta siguen al ampliado: usarlas en la medida del núcleo.

**Plan con fechas, hitos y responsables:** [`plan_de_trabajo.html`](plan_de_trabajo.html). **Flujo de ramas:** [`../CONTRIBUTING.md`](../CONTRIBUTING.md).

Cada carpeta de mes tiene su `README.md` con el orden de trabajo y el criterio de salida.

## Dónde empezar (esta semana)
0. `plan_de_trabajo.html`: agenda del viernes 11/12 y ramas de la semana 1.
1. `00_antes_de_empezar/checklist_semana_0.md`: reparto, aprobación del plan (el commit y el tag del sistema ya están hechos).
2. `mes_1_protocolo_y_corpus/01_mensajes_reales/plan_consecucion.md`: **lanzar ya la búsqueda de mensajes reales** (es lo más lento).
3. `mes_1_protocolo_y_corpus/01_mensajes_reales/consulta_docente_etica.md`: enviar la consulta al docente.

## Estructura
```
avances_tesina/
├── 00_antes_de_empezar/            checklist, reparto, registro de entorno, registro de decisiones
├── mes_1_protocolo_y_corpus/
│   ├── 01_mensajes_reales/         plan de consecución, consentimiento, anonimización, convocatoria, consulta al docente, registro de fuentes
│   ├── 02_revision_bibliografica/  protocolo de revisión, matriz de síntesis
│   ├── 03_protocolo_preespecificado/ protocolo (H1 a H6, márgenes, análisis), cálculo de potencia
│   └── 04_diseno_corpus/           estratos, fuentes candidatas, hoja de datos
├── mes_2_datos_y_lineas_base/
│   ├── 01_construccion_corpus/     anonimizar.py, crear_particiones.py, notebook de exploración
│   ├── 02_lineas_base/             lineas_base.py, medir_meshstatic.py
│   ├── 03_seleccion_modelos/       fertilidad_perplejidad.py, informe de selección
│   └── 04_flujos_por_emisor/       requisitos para evaluar la memoria (H5)
├── mes_3_modelado_y_congelamiento/
│   ├── 01_ablacion/                16 configuraciones, análisis
│   ├── 02_determinismo/            matriz de plataformas
│   └── 03_congelamiento/           checklist y config_congelada.json
├── mes_4_evaluacion/
│   ├── 01_analisis_confirmatorio/  analisis_confirmatorio.py, datos de demostración, notebook de resultados
│   ├── 02_modelo_lora/             modelo_lora.py
│   └── 03_prueba_fisica_opcional/  guía
├── mes_5_cierre/                   esqueleto del informe, empaquetado, guion de defensa
└── redaccion_continua/             borradores de capítulos (introducción, marco teórico, comunicaciones, metodología, discusión)
```

## Qué está listo y qué falta
| Elemento | Estado |
|---|---|
| Documentos de ética, consentimiento, convocatoria, consulta al docente | Borrador listo para ajustar |
| Protocolo pre-especificado | Borrador con campos `[ ]` por completar (semillas, hashes, config) |
| Anonimizador, particionador, líneas base, cálculo de potencia | **Código probado con datos de prueba**; falta probarlo con datos reales |
| Análisis confirmatorio y modelo LoRa | **Código probado con datos inventados**; falta correr con datos reales |
| Medición de Meshstatic y selección de modelos | Código escrito sobre la API del proyecto; **no ejecutado** (necesita Docker y los modelos) |
| Líneas base PPMd y Smaz/Shoco | Pendiente (ver `mes_2.../README.md`) |
| Capítulos | Estructura y texto base; falta escribir con los resultados |

## Reglas que no se rompen
1. **La partición de prueba no se abre** hasta el congelamiento (Mes 3 → 4).
2. Los datos sensibles y los originales sin anonimizar **no entran al repositorio** (ver `.gitignore`).
3. Todo cambio al protocolo se anota en la sección de desvíos.
4. Cada resultado del informe sale de un archivo en `resultados/` y lo revisa quien no lo ejecutó.

## Cómo usar este material
- Los `.md` se editan directo; si necesitan un `.docx` para entregar, se pueden convertir.
- Marcar ☐ → ☑ en los checklists a medida que se avanza.
- Los scripts se corren desde la raíz de cada mes (ver el encabezado de cada uno).
