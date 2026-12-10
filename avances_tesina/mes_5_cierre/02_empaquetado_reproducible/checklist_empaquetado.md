# Empaquetado reproducible

Objetivo: que otra persona pueda repetir los resultados con un comando.

## Repositorio
- ☐ Tag final (`v1.0-tesina`) y referencia en el informe
- ☐ `README` de reproducción: requisitos, pasos y tiempos estimados
- ☐ `requirements.txt` con versiones fijadas
- ☐ Imagen Docker con su digest anotado
- ☐ Scripts de cada experimento y de cada figura
- ☐ Resultados crudos (CSV/JSON) en `resultados/`
- ☐ Tests pasando (`pytest tests -q`)
- ☐ Un script `reproducir.sh` / `reproducir.ps1` que corra: líneas base → Meshstatic → análisis → figuras

## Datos
- ☐ Publicable: solo lo que cada participante autorizó y está anonimizado
- ☐ No publicable: describir con estadísticas en la hoja de datos
- ☐ Hash SHA-256 de cada partición en el informe
- ☐ Originales sin anonimizar destruidos (registrar la fecha)

## Modelos
- ☐ Lista de modelos con enlace, licencia y SHA-256 (no se redistribuyen si la licencia no lo permite)
- ☐ Vocabulario podado (`vocab/*.json`) incluido

## Archivo con identificador persistente
- ☐ Crear el depósito (por ejemplo Zenodo), subir el tag y los datos publicables
- ☐ Anotar el DOI en el informe
- ☐ Pre-registro del protocolo (por ejemplo OSF) citado en el informe

## Prueba final
- ☐ Clonar en una máquina limpia y correr `reproducir` con datos de demostración
- ☐ Anotar los tiempos y las diferencias con los resultados originales
