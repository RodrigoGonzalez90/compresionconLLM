# Cómo trabajamos en este repositorio

Plan completo con fechas, hitos y responsables: [`avances_tesina/plan_de_trabajo.html`](avances_tesina/plan_de_trabajo.html).

## Ramas

| Rama | Para qué | Quién escribe |
|---|---|---|
| `master` | Versión estable. Solo recibe merges desde `develop` en cada hito, con tag. | Nadie directo |
| `develop` | Integración. Todo entra por pull request. | Nadie directo |
| `área/tema` | Una rama por tarea del plan. Sale de `develop` y dura una o dos semanas. | Quien tiene la tarea |

Áreas: `corpus`, `biblio`, `modelos`, `baselines`, `sistema`, `eval`, `redaccion`, `docs`, `infra`, `ext` (extras opcionales).

Tags de versión citable: `v0.9-pre-protocolo` (ya existe), `v1.0-freeze` (congelamiento, H4), `v1.0-tesina` (entrega, H6).

## Día a día

```bash
git switch develop
git pull
git switch -c corpus/fuentes-publicas      # la rama de tu tarea
# trabajar, commitear
git push -u origin corpus/fuentes-publicas
# abrir el pull request hacia develop en GitHub; lo revisa el otro integrante
git switch develop
git pull
git branch -d corpus/fuentes-publicas      # después del merge
```

## Reglas

1. **Revisión cruzada:** cada pull request, resultado o contraste lo revisa quien no lo hizo.
2. **Prefijos de commit:** `feat:` código, `data:` corpus y particiones, `exp:` corridas y resultados, `docs:` texto, `fix:` correcciones.
3. **Nunca al repositorio:** mensajes sin anonimizar, la partición de prueba (`corpus_prueba.csv`), modelos GGUF, corpus descargados. Ya están en `.gitignore`. Ante la duda, no se sube.
4. **La partición de prueba no se abre** hasta el congelamiento (H4).
5. **Las decisiones y los desvíos se anotan** en `avances_tesina/00_antes_de_empezar/registro_decisiones.md`.
6. **Tests antes del pull request** si tocaste código: `python -m pytest tests -q`.

## Pasar un hito a master

```bash
git switch master
git pull
git merge --no-ff develop -m "Hito H4: configuración congelada"
git tag -a v1.0-freeze -m "Configuración congelada"
git push origin master v1.0-freeze
```

## Configuración en GitHub (una vez, desde la web)

1. Settings → Collaborators: invitar al compañero.
2. Settings → General → Default branch: `develop`.
3. Settings → Branches → Add rule para `master` y `develop`: exigir pull request y 1 aprobación.
4. Issues → Milestones: crear H1 a H7 con las fechas del plan y asignar cada tarea.
