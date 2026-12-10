"""Agrega la sección 5 (revisión con corpus grande) al notebook 03. Se corre una sola vez."""
import os, uuid
import nbformat

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "notebooks", "03_poda_vocabulario.ipynb")
nb = nbformat.read(P, as_version=4)
if any("5.1 ¿Converge" in c.source for c in nb.cells):
    raise SystemExit("la sección ya existe")
c13 = nb.cells[13]
corte = c13.source.index("## 5. Preguntas abiertas")
resto = c13.source[corte:]
c13.source = c13.source[:corte].rstrip() + "\n"
md, code = nbformat.v4.new_markdown_cell, nbformat.v4.new_code_cell

nuevas = [
md("""## 5. Revisión con un corpus grande (2026-11-24)

La lista `es29k` salió de una muestra chica (3,3 M de tokens). Se rehizo el análisis con **Wikipedia en español completa** (13 shards de `wikimedia/wikipedia` 20231101.es; 1.574 M de tokens para elegir, el último shard reservado) y **OPUS-100 en-es** (16,8 M de tokens; 1 de cada 10 frases reservada). Los datos con que se entrenó Qwen2.5 no son públicos: este corpus es un **sustituto**. Los tokens se cuentan con el tokenizador original reconstruido desde el GGUF (0 diferencias contra llama.cpp en 453 textos). Scripts: `contar_tokens.py`, `analizar_poda.py`, `podado_listas.py`.

### 5.1 ¿Converge la lista «todo lo visto»?"""),
code("""ac = analisis_corpus()
cv = pd.DataFrame(ac["convergencia_wiki"])
display(cv.rename(columns={"Mtok": "M tokens", "distintos_vistos": "tokens distintos vistos", "con_>=5": "con ≥5 apariciones", "con_>=100": "con ≥100 apariciones"}))
fig, ax = plt.subplots(figsize=(6.5, 3.8))
for col, lab in (("distintos_vistos", "vistos al menos una vez"), ("con_>=5", "≥5 apariciones"), ("con_>=100", "≥100 apariciones")):
    ax.plot(cv.Mtok, cv[col], "o-", label=lab)
ax.axhline(29549, color="k", ls="--", lw=1); ax.text(cv.Mtok.max(), 29549 * 1.03, "lista original (3,3 M de tokens)", ha="right", fontsize=8)
ax.set_xlabel("M de tokens de Wikipedia leídos"); ax.set_ylabel("tokens de Qwen en la lista"); ax.set_xscale("log"); ax.legend(frameon=False); ax.grid(alpha=.25)
ax.set_title("La lista «todo lo visto» no converge")
plt.savefig(FIG / "03_convergencia_lista.png", dpi=150, bbox_inches="tight"); plt.show()"""),
md("""**Lectura.** No converge: con 1.574 M de tokens se ven 106.445 tokens distintos y la cifra sigue subiendo. Los ~29,5k de `es29k` eran un artefacto del tamaño de la muestra, no una propiedad del español. Elegir por **frecuencia** (los N más usados, con la mezcla 50 % Wikipedia / 50 % OPUS normalizada por fuente) deja el tamaño como decisión explícita.

### 5.2 Cobertura e inflación en textos reservados"""),
code("""print("Diagnóstico de es29k frente al corpus grande:")
for k, v in ac["diagnostico_es29k"].items():
    print(f"  {k}: {v}")
HO = ["wiki_hold", "opus_hold", "eval_wiki", "eval_postcut", "eval_chat"]
filas = []
for nombre, r in ac["listas"].items():
    f = {"lista": nombre, "vocab": r["n"]}
    for g in HO:
        f[f"{g} cob %"] = r[g]["cobertura"]
        f[f"{g} infl"] = r[g]["infl_voraz"]
    filas.append(f)
cob = pd.DataFrame(filas).set_index("lista")
display(cob[["vocab"] + [c for c in cob.columns if "cob" in c]].round(3))
display(cob[[c for c in cob.columns if "infl" in c]].round(4))
fig, axs = plt.subplots(1, 2, figsize=(11, 3.8))
m = cob[cob.index.str.startswith("mezcla")].sort_values("vocab")
act = cob.loc["es29k_actual"]
for g, lab in (("opus_hold", "OPUS reservado"), ("wiki_hold", "Wikipedia reservada"), ("eval_postcut", "posterior al corte")):
    l, = axs[0].plot(m.vocab, 100 - m[f"{g} cob %"], "o-", label=lab)
    axs[0].plot([act.vocab], [100 - act[f"{g} cob %"]], "x", color=l.get_color(), markersize=10)
axs[0].set_xlabel("tokens en el vocabulario"); axs[0].set_ylabel("tokens fuera de la lista (%)"); axs[0].set_yscale("log")
axs[0].set_title("Por frecuencia (líneas) vs es29k (x)"); axs[0].legend(frameon=False); axs[0].grid(alpha=.25)
for g, lab, c in (("wiki_hold", "Wikipedia reservada", "C0"), ("opus_hold", "OPUS reservado", "C1")):
    axs[1].plot(m.vocab, m[f"{g} infl"] - 1, "o-", color=c, label=lab)
    axs[1].plot([act.vocab], [act[f"{g} infl"] - 1], "x", color=c, markersize=10)
axs[1].set_xlabel("tokens en el vocabulario"); axs[1].set_ylabel("tokens extra al re-expresar los podados"); axs[1].set_yscale("log")
axs[1].set_title("Inflación de tokens"); axs[1].legend(frameon=False); axs[1].grid(alpha=.25)
plt.savefig(FIG / "03_listas_cobertura.png", dpi=150, bbox_inches="tight"); plt.show()"""),
md("""**Lectura.** A igual tamaño (29.668) la lista por frecuencia cubre más: p. ej. 99,85 % frente a 99,23 % en el texto posterior al corte, y la inflación de tokens baja a la mitad. Con 24.000 tokens la cobertura ya iguala a `es29k`. La regla de re-expresión (prefijo conservado más largo) no mejora deshaciendo las fusiones BPE (columnas `infl_fusion` en `poda_analisis_corpus.json`), así que se mantiene.

### 5.3 Con el modelo real: bytes transmitidos y ms/token

Qwen 0,5B, los 253 textos del proyecto, aritmético, una corrida por lista."""),
code("""lm, ms_ref_lm = listas_modelo()
base = lm.set_index("lista").loc["es29k"]
t = lm.set_index("lista")[["vocab", "MB", "ms_forward", "wiki_bytes", "postcut_bytes", "chat_bytes", "wiki_pct", "postcut_pct", "chat_pct"]].copy()
for g in GRUPOS:
    t[f"{g} Δ bytes vs es29k (%)"] = 100 * (t[f"{g}_bytes"] / base[f"{g}_bytes"] - 1)
display(t.round(2))
print(f"referencia (modelo completo, mismo bucle): {ms_ref_lm:.1f} ms/token")
fig, ax = plt.subplots(figsize=(7, 3.6)); w = .2
for j, g in enumerate(GRUPOS):
    ax.bar(np.arange(len(t)) + (j - 1) * w, t[f"{g} Δ bytes vs es29k (%)"], w, label=GRUPO_NOMBRE[g].split(" (")[0])
ax.axhline(0, color="k", lw=.8)
ax.set_xticks(range(len(t)), [f"{i}\\n{int(v):,}".replace(",", ".") for i, v in zip(t.index, t.vocab)], fontsize=8)
ax.set_ylabel("Δ bytes transmitidos vs es29k (%)"); ax.legend(frameon=False); ax.grid(alpha=.25, axis="y")
ax.set_title("Cambio de compresión por lista (menos es mejor)")
plt.savefig(FIG / "03_listas_modelo.png", dpi=150, bbox_inches="tight"); plt.show()"""),
md("""**Lectura.** Las diferencias son de ±1 % o menos, del orden del ruido (en chat son 3 bytes sobre 1.017). **Mejorar la cobertura no se traduce en una mejora medible de compresión**, y más tokens no ayuda: 40.000 es peor que 29.668 en los tres grupos. Los `ms_forward` (15,0–17,5) no distinguen las listas: el ruido entre corridas es de ±2 ms (`es29k` y la lista por frecuencia de 29.668, del mismo tamaño, salieron a 15,1 y 17,5 ms). **Decisión: se deja `es29k` como lista por defecto**; cambiarla cambia la huella y rompe el handshake con nodos viejos sin ganancia medible.

**Límites:** corpus sustituto; OPUS (subtítulos) es el único proxy de chat; un solo modelo y una sola corrida por lista; la cobertura se midió en tokens y no en bytes."""),
md(resto.replace("## 5. Preguntas abiertas", "## 6. Preguntas abiertas").replace(
    "- ¿Cuántos tokens realmente hacen falta? Con una muestra mayor de español, ¿converge la lista a ~30k?",
    "- ¿Cuántos tokens realmente hacen falta? Respondida en 5.1 y 5.3: «todo lo visto» no converge (106k con 1.574 M de tokens) y entre 24.000 y 29.668 comprimen igual; 40.000 es peor. Falta probar con mensajes reales de la red.")),
]
for c in nuevas:
    c["id"] = uuid.uuid4().hex[:8]
nb.cells = nb.cells[:14] + nuevas
nbformat.write(nb, P)
print("celdas:", len(nb.cells))
