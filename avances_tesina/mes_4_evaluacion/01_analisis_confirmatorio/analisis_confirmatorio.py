"""Análisis confirmatorio pre-especificado (H1 a H5). Implementa el protocolo; no decide nada por su cuenta.

Entradas (CSV en formato largo; el de lineas_base.py y medir_meshstatic.py):
    id,estrato,autor,metodo,bytes_orig,bytes_comp,ms_comp,ms_desc,exacto
Configuración: config_congelada.json (comparador por estrato, márgenes, semilla, remuestreos).

Uso:
    python analisis_confirmatorio.py --resultados prueba_*.csv --config config_congelada.json \
        --propuesto q05_podado_arit --rank q05_podado_rank --completo q05_completo_arit \
        [--flujos flujos.csv] [--salida analisis.json]

    --propuesto : método propuesto (H1, H2)           --rank : mismo modelo con esquema rank (H3)
    --completo  : mismo método sin podar (H4)          --flujos: CSV autor,orden,bytes_orig,bytes_sin,bytes_con[,grupo] (H5)
        grupo = 'persistente' (repite) o 'sin_repeticion'; si falta, todos se tratan como persistentes.

Decisión: se rechaza H0 si p ajustado (Holm) < alfa Y el límite inferior del IC 95 % supera el margen.
Remuestreo por clúster (autor, o el propio mensaje si no hay autor).
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd
from scipy import stats


def hodges_lehmann(x):
    x = np.asarray(x, dtype=float)
    i, j = np.triu_indices(len(x))
    return float(np.median((x[i] + x[j]) / 2))


def boot_cluster(df, valor, estadistico, B, rng, clave='autor'):
    """IC 95 % percentil remuestreando clústeres. `valor`: función(df)->array."""
    grupos = [g for _, g in df.groupby(clave)] if clave in df and df[clave].notna().any() and (df[clave] != '').any() \
        else [df.iloc[[i]] for i in range(len(df))]
    n = len(grupos)
    est = np.empty(B)
    for b in range(B):
        idx = rng.integers(0, n, n)
        est[b] = estadistico(np.concatenate([valor(grupos[k]) for k in idx]))
    return float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))


def holm(pvals, alfa):
    """Devuelve {clave: (p_ajustado, rechaza)} con el procedimiento de Holm (1979)."""
    orden = sorted(pvals, key=lambda k: pvals[k])
    m = len(orden)
    aj, maxp = {}, 0.0
    for r, k in enumerate(orden):
        maxp = max(maxp, min(1.0, (m - r) * pvals[k]))
        aj[k] = maxp
    return {k: (aj[k], aj[k] < alfa) for k in pvals}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--resultados', nargs='+', required=True)
    ap.add_argument('--config', required=True)
    ap.add_argument('--propuesto', required=True)
    ap.add_argument('--rank')
    ap.add_argument('--completo')
    ap.add_argument('--flujos')
    ap.add_argument('--salida', default='analisis.json')
    ap.add_argument('--remuestreos', type=int)
    a = ap.parse_args()

    cfg = json.load(open(a.config, encoding='utf-8'))
    B = a.remuestreos or cfg.get('remuestreos_bootstrap', 10000)
    alfa = cfg.get('alfa', 0.05)
    rng = np.random.default_rng(cfg.get('semilla_bootstrap') or 12345)
    mg = cfg['margenes']
    df = pd.concat([pd.read_csv(f) for f in a.resultados], ignore_index=True)
    df['autor'] = df['autor'].fillna('').astype(str)
    df['ahorro'] = 1 - df['bytes_comp'] / df['bytes_orig']
    if df['exacto'].mean() < 1:
        sys.exit(f"ATENCIÓN: reconstrucción exacta {df['exacto'].mean():.4%}. Corregir antes de analizar (restricción del protocolo).")

    P, ficha = {}, {}

    def ancho(met):
        return df[df.metodo == met].set_index('id')

    prop = ancho(a.propuesto)

    # ---------- H1: contra el comparador de cada estrato ----------
    for est, comp in cfg['comparador_por_estrato'].items():
        if comp is None:
            continue
        c = ancho(comp)
        ids = prop.index[(prop.estrato == est)].intersection(c.index)
        if len(ids) < 10:
            continue
        sub = pd.DataFrame({'d': 100 * (prop.loc[ids, 'ahorro'] - c.loc[ids, 'ahorro']),
                            'autor': prop.loc[ids, 'autor']})
        delta = mg['d1_pp']
        p = stats.wilcoxon(sub['d'] - delta, alternative='greater', zero_method='wilcox').pvalue
        lo, hi = boot_cluster(sub, lambda g: g['d'].values, hodges_lehmann, B, rng)
        clave = f'H1_{est}'
        P[clave] = p
        ficha[clave] = {'n': len(ids), 'comparador': comp, 'HL_pp': hodges_lehmann(sub['d']), 'IC95': [lo, hi],
                        'margen': delta, 'ahorro_prop_%': 100 * prop.loc[ids, 'ahorro'].mean(),
                        'ahorro_comp_%': 100 * c.loc[ids, 'ahorro'].mean(), 'criterio_IC': lo > delta}

    # ---------- H2: longitud ----------
    rho, p2 = stats.spearmanr(prop['bytes_orig'], prop['ahorro'], alternative='greater')
    P['H2'] = p2
    ficha['H2'] = {'n': len(prop), 'rho': float(rho), 'criterio_IC': rho > 0}

    # ---------- H3: aritmético frente a rank ----------
    if a.rank:
        r = ancho(a.rank)
        ids = prop.index.intersection(r.index)
        sub = pd.DataFrame({'d': 100 * (1 - prop.loc[ids, 'bytes_comp'] / r.loc[ids, 'bytes_comp']),
                            'autor': prop.loc[ids, 'autor']})
        p = stats.wilcoxon(sub['d'] - mg['d3_pct'], alternative='greater', zero_method='wilcox').pvalue
        lo, hi = boot_cluster(sub, lambda g: g['d'].values, hodges_lehmann, B, rng)
        P['H3'] = p
        ficha['H3'] = {'n': len(ids), 'HL_reduccion_%': hodges_lehmann(sub['d']), 'IC95': [lo, hi],
                       'margen': mg['d3_pct'], 'criterio_IC': lo > mg['d3_pct']}

    # ---------- H4: poda, no inferioridad (se evalúa aquí con tiempos por mensaje) ----------
    if a.completo:
        c = ancho(a.completo)
        ids = prop.index.intersection(c.index)
        t = pd.DataFrame({'t': 100 * (1 - (prop.loc[ids, 'ms_comp'] + prop.loc[ids, 'ms_desc']) /
                                      (c.loc[ids, 'ms_comp'] + c.loc[ids, 'ms_desc'])),
                          'r': 100 * (c.loc[ids, 'ahorro'] - prop.loc[ids, 'ahorro']),   # >0: la poda comprime peor
                          'autor': prop.loc[ids, 'autor']})
        lo_t, hi_t = boot_cluster(t, lambda g: g['t'].values, np.median, B, rng)
        lo_r, hi_r = boot_cluster(t, lambda g: g['r'].values, np.mean, B, rng)
        ok = (lo_t >= mg['d4a_pct']) and (hi_r <= mg['d4b_pp'])
        P['H4'] = 0.0 if ok else 1.0   # prueba por intervalo: decide el criterio, no un p de Wilcoxon
        ficha['H4'] = {'n': len(ids), 'reduccion_tiempo_mediana_%': float(np.median(t['t'])), 'IC95_tiempo': [lo_t, hi_t],
                       'dif_ratio_pp': float(t['r'].mean()), 'IC95_ratio': [lo_r, hi_r],
                       'margenes': [mg['d4a_pct'], mg['d4b_pp']], 'criterio_IC': ok,
                       'nota': 'Los tiempos por mensaje de esta corrida no reemplazan la medición alternada A/B del protocolo.'}

    # ---------- H5: memoria por flujos ----------
    if a.flujos:
        fl = pd.read_csv(a.flujos)
        fl['grupo'] = fl['grupo'].fillna('persistente') if 'grupo' in fl else 'persistente'
        res5 = {}
        for g, sub in fl.groupby('grupo'):
            por_autor = sub.groupby('autor')[['bytes_sin', 'bytes_con']].sum()
            red = 100 * (1 - por_autor['bytes_con'] / por_autor['bytes_sin'])
            tmp = por_autor.reset_index()

            def pooled(arr_idx, tmp=tmp):
                return 0.0
            # remuestreo por autor del cociente agregado
            n = len(tmp)
            est = np.empty(B)
            for b in range(B):
                i = rng.integers(0, n, n)
                est[b] = 100 * (1 - tmp['bytes_con'].values[i].sum() / tmp['bytes_sin'].values[i].sum())
            lo, hi = float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))
            res5[g] = {'autores': n, 'reduccion_agregada_%': float(100 * (1 - tmp['bytes_con'].sum() / tmp['bytes_sin'].sum())),
                       'IC95': [lo, hi], 'por_autor_%': {k: round(float(v), 2) for k, v in red.items()}}
        ok = True
        if 'persistente' in res5:
            ok &= res5['persistente']['IC95'][0] >= mg['d5a_pct']
        if 'sin_repeticion' in res5:
            ok &= (-res5['sin_repeticion']['IC95'][0]) <= mg['d5b_pct']   # aumento = -reducción
        P['H5'] = 0.0 if ok else 1.0
        ficha['H5'] = {'grupos': res5, 'margenes': [mg['d5a_pct'], mg['d5b_pct']], 'criterio_IC': bool(ok),
                       'nota': 'Pocos clústeres: leer también los resultados por autor.'}

    # ---------- Holm y decisión ----------
    aj = holm(P, alfa)
    resumen = []
    for k in sorted(P):
        pa, rech = aj[k]
        ficha[k]['p_ajustado_Holm'] = pa
        ficha[k]['decision'] = 'RECHAZA H0' if (rech and ficha[k]['criterio_IC']) else 'NO rechaza H0'
        resumen.append([k, ficha[k]['n'] if 'n' in ficha[k] else '', f'{P[k]:.2e}', f'{pa:.2e}', ficha[k]['decision']])
    print('\nResultados confirmatorios (Holm sobre %d contrastes, alfa=%.2f)\n' % (len(P), alfa))
    print(pd.DataFrame(resumen, columns=['contraste', 'n', 'p', 'p_Holm', 'decisión']).to_string(index=False))
    print('\nDetalle:')
    print(json.dumps(ficha, indent=1, ensure_ascii=False, default=float))
    json.dump({'config': cfg, 'resultados': ficha}, open(a.salida, 'w', encoding='utf-8'), indent=1,
              ensure_ascii=False, default=float)
    print('\nescrito', a.salida)


if __name__ == '__main__':
    main()
