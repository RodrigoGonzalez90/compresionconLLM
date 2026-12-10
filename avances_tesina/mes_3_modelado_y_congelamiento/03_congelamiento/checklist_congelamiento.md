# Checklist de congelamiento

El congelamiento es el punto sin retorno antes de abrir la partición de prueba. Después **no se ajusta nada**.

## Antes de congelar
- ☐ Ablación completa en desarrollo, con todos los intentos registrados
- ☐ Estudio de determinismo con su tabla
- ☐ Mejor línea base clásica por estrato, **según desarrollo**
- ☐ Márgenes δ revisados con los resultados de desarrollo (si se cambian, anotar en el protocolo)
- ☐ Tests del repositorio pasando (`pytest tests -q`)
- ☐ 100 % de reconstrucción exacta en todas las configuraciones y líneas base
- ☐ Registro de entorno completo (`registro_entorno.md`)

## Congelar
1. Completar `config_congelada.json` (plantilla en esta carpeta).
2. Etiquetar el código: `git tag -a v1.0-freeze -m "Configuración congelada"`.
3. Calcular el SHA-256 de `config_congelada.json` y anotarlo en `protocolo.md` (sección 9).
4. Subir el tag y el protocolo fechado.
5. Registrar el congelamiento en `registro_decisiones.md`.
6. Avisar al docente (correo breve con la fecha y el hash).

## Después de congelar
- ☐ Abrir la partición de prueba **una sola vez**, comprobando que su SHA-256 coincide con el del protocolo.
- ☐ Todo cambio o error posterior se registra como **desvío** (sección 10 del protocolo), nunca se corrige en silencio.
