"""
Prova de conceito - camada analítica: consultas OLAP, comparação de modelos,
indicadores (KPIs), análise diagnóstica e preditiva.
"""
import duckdb, json, os, time, statistics, re
import numpy as np, pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'out'); os.makedirs(OUT, exist_ok=True)
con = duckdb.connect(os.path.join(BASE, 'dw_olist.duckdb'), read_only=True)
res = {}

PER = "BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'"
VALIDOS = "('canceled','unavailable')"
CASE_REGIAO = """CASE WHEN {c} IN ('AC','AP','AM','PA','RO','RR','TO') THEN 'Norte'
      WHEN {c} IN ('AL','BA','CE','MA','PB','PE','PI','RN','SE') THEN 'Nordeste'
      WHEN {c} IN ('DF','GO','MT','MS') THEN 'Centro-Oeste'
      WHEN {c} IN ('ES','MG','RJ','SP') THEN 'Sudeste' ELSE 'Sul' END"""

# ------------------------------------------------------------ consultas (fonte normalizada x esquema estrela)
Q = {}
Q['Q1'] = dict(
 titulo='Receita mensal por região do cliente',
 fonte=f"""
SELECT date_trunc('month', o.order_purchase_timestamp) AS mes,
       {CASE_REGIAO.format(c='upper(trim(c.customer_state))')} AS regiao,
       round(sum(i.price), 2) AS receita
FROM stg.order_items i
JOIN stg.orders o ON o.order_id = i.order_id
JOIN stg.customers c ON c.customer_id = o.customer_id
WHERE o.order_status NOT IN {VALIDOS}
  AND CAST(o.order_purchase_timestamp AS DATE) {PER}
GROUP BY 1, 2 ORDER BY 1, 2""",
 estrela=f"""
SELECT date_trunc('month', t.data) AS mes, c.regiao, round(sum(f.valor_item), 2) AS receita
FROM dw.fato_vendas f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_cliente c ON c.sk_cliente = f.sk_cliente
WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER}
GROUP BY 1, 2 ORDER BY 1, 2""")

Q['Q2'] = dict(
 titulo='Dez categorias de maior receita',
 fonte=f"""
SELECT coalesce(p.product_category_name, 'sem_categoria') AS categoria,
       round(sum(i.price), 2) AS receita, count(DISTINCT i.order_id) AS pedidos,
       round(avg(i.price), 2) AS preco_medio
FROM stg.order_items i
JOIN stg.orders o ON o.order_id = i.order_id
JOIN stg.products p ON p.product_id = i.product_id
WHERE o.order_status NOT IN {VALIDOS}
  AND CAST(o.order_purchase_timestamp AS DATE) {PER}
GROUP BY 1 ORDER BY receita DESC LIMIT 10""",
 estrela=f"""
SELECT p.categoria, round(sum(f.valor_item), 2) AS receita,
       count(DISTINCT f.id_pedido) AS pedidos, round(avg(f.valor_item), 2) AS preco_medio
FROM dw.fato_vendas f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_produto p ON p.sk_produto = f.sk_produto
WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER}
GROUP BY 1 ORDER BY receita DESC LIMIT 10""")

Q['Q3'] = dict(
 titulo='Atraso e satisfação por UF do cliente',
 fonte=f"""
WITH rv AS (SELECT order_id, arg_max(review_score, review_answer_timestamp) AS nota
            FROM stg.reviews GROUP BY order_id)
SELECT upper(trim(c.customer_state)) AS uf, count(*) AS pedidos_entregues,
       round(100.0 * avg(CASE WHEN CAST(o.order_delivered_customer_date AS DATE)
                               > CAST(o.order_estimated_delivery_date AS DATE) THEN 1 ELSE 0 END), 1) AS pct_atraso,
       round(avg(rv.nota), 2) AS nota_media
FROM stg.orders o
JOIN stg.customers c ON c.customer_id = o.customer_id
LEFT JOIN rv ON rv.order_id = o.order_id
WHERE o.order_delivered_customer_date IS NOT NULL
  AND CAST(o.order_purchase_timestamp AS DATE) {PER}
GROUP BY 1 ORDER BY pct_atraso DESC""",
 estrela=f"""
SELECT c.uf, count(*) AS pedidos_entregues,
       round(100.0 * avg(CASE WHEN f.com_atraso THEN 1 ELSE 0 END), 1) AS pct_atraso,
       round(avg(f.nota_avaliacao), 2) AS nota_media
FROM dw.fato_pedidos f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_cliente c ON c.sk_cliente = f.sk_cliente
WHERE f.entregue AND t.data {PER}
GROUP BY 1 ORDER BY pct_atraso DESC""")

FAIXA = """CASE WHEN {a} <= 0 THEN '1. no prazo' WHEN {a} <= 3 THEN '2. 1 a 3 dias'
     WHEN {a} <= 7 THEN '3. 4 a 7 dias' WHEN {a} <= 14 THEN '4. 8 a 14 dias' ELSE '5. mais de 14 dias' END"""
Q['Q4'] = dict(
 titulo='Satisfação por faixa de atraso na entrega',
 fonte=f"""
WITH rv AS (SELECT order_id, arg_max(review_score, review_answer_timestamp) AS nota
            FROM stg.reviews GROUP BY order_id),
b AS (SELECT o.order_id,
             date_diff('day', CAST(o.order_estimated_delivery_date AS DATE),
                              CAST(o.order_delivered_customer_date AS DATE)) AS atraso
      FROM stg.orders o
      WHERE o.order_delivered_customer_date IS NOT NULL
        AND CAST(o.order_purchase_timestamp AS DATE) {PER})
SELECT {FAIXA.format(a='b.atraso')} AS faixa, count(*) AS pedidos,
       round(avg(rv.nota), 2) AS nota_media,
       round(100.0 * avg(CASE WHEN rv.nota <= 2 THEN 1 ELSE 0 END), 1) AS pct_notas_baixas
FROM b JOIN rv ON rv.order_id = b.order_id
GROUP BY 1 ORDER BY 1""",
 estrela=f"""
SELECT {FAIXA.format(a='f.atraso_dias')} AS faixa, count(*) AS pedidos,
       round(avg(f.nota_avaliacao), 2) AS nota_media,
       round(100.0 * avg(CASE WHEN f.nota_avaliacao <= 2 THEN 1 ELSE 0 END), 1) AS pct_notas_baixas
FROM dw.fato_pedidos f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
WHERE f.entregue AND f.nota_avaliacao IS NOT NULL AND t.data {PER}
GROUP BY 1 ORDER BY 1""")

Q['Q5'] = dict(
 titulo='Taxa de recompra de clientes',
 fonte=f"""
WITH p AS (SELECT c.customer_unique_id, count(DISTINCT o.order_id) AS n
           FROM stg.orders o JOIN stg.customers c ON c.customer_id = o.customer_id
           WHERE o.order_status NOT IN {VALIDOS}
             AND CAST(o.order_purchase_timestamp AS DATE) {PER}
           GROUP BY 1)
SELECT count(*) AS clientes, sum(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS recompraram,
       round(100.0 * avg(CASE WHEN n > 1 THEN 1 ELSE 0 END), 2) AS taxa_recompra
FROM p""",
 estrela=f"""
WITH p AS (SELECT f.sk_cliente, count(*) AS n
           FROM dw.fato_pedidos f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
           WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER}
           GROUP BY 1)
SELECT count(*) AS clientes, sum(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS recompraram,
       round(100.0 * avg(CASE WHEN n > 1 THEN 1 ELSE 0 END), 2) AS taxa_recompra
FROM p""")

def complexidade(sql):
    s = sql.strip()
    return dict(linhas=len([l for l in s.splitlines() if l.strip()]),
                juncoes=len(re.findall(r'\bJOIN\b', s, re.I)),
                ctes=len(re.findall(r'\bAS\s*\(', s, re.I)),
                case_when=len(re.findall(r'\bWHEN\b', s, re.I)),
                caracteres=len(re.sub(r'\s+', ' ', s)))

def cronometra(sql, n=30):
    for _ in range(3): con.execute(sql).fetchall()
    ts = []
    for _ in range(n):
        a = time.perf_counter(); con.execute(sql).fetchall(); ts.append((time.perf_counter() - a) * 1000)
    return round(statistics.median(ts), 2), round(np.percentile(ts, 90), 2)

# Ingênua: contar clientes pelo customer_id (erro clássico de grão)
res['clientes_por_customer_id_ingenuo'] = con.execute(f"""
  SELECT count(DISTINCT o.customer_id) FROM stg.orders o
  WHERE o.order_status NOT IN {VALIDOS} AND CAST(o.order_purchase_timestamp AS DATE) {PER}""").fetchone()[0]

bench = {}
for k, d in Q.items():
    rf = con.execute(d['fonte']).df(); re_ = con.execute(d['estrela']).df()
    iguais = rf.shape == re_.shape and np.allclose(rf.select_dtypes('number').values.astype(float),
                                                   re_.select_dtypes('number').values.astype(float), equal_nan=True)
    tf = cronometra(d['fonte']); te = cronometra(d['estrela'])
    bench[k] = dict(titulo=d['titulo'], resultados_identicos=bool(iguais),
                    fonte=dict(**complexidade(d['fonte']), mediana_ms=tf[0], p90_ms=tf[1]),
                    estrela=dict(**complexidade(d['estrela']), mediana_ms=te[0], p90_ms=te[1]))
    re_.to_csv(os.path.join(OUT, f'{k}.csv'), index=False)
    with open(os.path.join(OUT, f'{k}_fonte.sql'), 'w') as fh: fh.write(d['fonte'].strip() + ';\n')
    with open(os.path.join(OUT, f'{k}_estrela.sql'), 'w') as fh: fh.write(d['estrela'].strip() + ';\n')
res['benchmark'] = bench

# ------------------------------------------------------------ operações OLAP (roll-up, drill-down, slice, dice)
olap = {}
olap['rollup_ano'] = con.execute(f"""SELECT t.ano, round(sum(f.valor_item),2) receita FROM dw.fato_vendas f
  JOIN dw.dim_tempo t USING (sk_tempo) WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER} GROUP BY 1 ORDER BY 1""").fetchall()
olap['drill_trimestre_2018'] = con.execute(f"""SELECT t.ano, t.trimestre, round(sum(f.valor_item),2) FROM dw.fato_vendas f
  JOIN dw.dim_tempo t USING (sk_tempo) WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER} GROUP BY 1,2 ORDER BY 1,2""").fetchall()
olap['slice_centro_oeste_uf'] = con.execute(f"""SELECT c.uf, round(sum(f.valor_item),2), count(DISTINCT f.id_pedido) FROM dw.fato_vendas f
  JOIN dw.dim_tempo t USING (sk_tempo) JOIN dw.dim_cliente c USING (sk_cliente)
  WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER} AND c.regiao='Centro-Oeste' GROUP BY 1 ORDER BY 2 DESC""").fetchall()
olap['dice_mt_2018_pagamento'] = con.execute(f"""SELECT pg.descricao, count(*) pedidos, round(sum(f.valor_itens),2) FROM dw.fato_pedidos f
  JOIN dw.dim_tempo t USING (sk_tempo) JOIN dw.dim_cliente c USING (sk_cliente) JOIN dw.dim_pagamento pg USING (sk_pagamento)
  WHERE f.status_pedido NOT IN {VALIDOS} AND t.ano=2018 AND t.data {PER} AND c.uf='MT' GROUP BY 1 ORDER BY 2 DESC""").fetchall()
olap['receita_regiao'] = con.execute(f"""SELECT c.regiao, round(sum(f.valor_item),2) r, count(DISTINCT f.id_pedido) FROM dw.fato_vendas f
  JOIN dw.dim_tempo t USING (sk_tempo) JOIN dw.dim_cliente c USING (sk_cliente)
  WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER} GROUP BY 1 ORDER BY 2 DESC""").fetchall()
res['olap'] = olap

# ------------------------------------------------------------ KPIs do período
k = con.execute(f"""
WITH p AS (SELECT f.* FROM dw.fato_pedidos f JOIN dw.dim_tempo t USING (sk_tempo)
           WHERE f.status_pedido NOT IN {VALIDOS} AND t.data {PER})
SELECT round(sum(valor_itens),2) receita, count(*) pedidos, count(DISTINCT sk_cliente) clientes,
       round(sum(valor_itens)/count(*),2) ticket_medio,
       round(100.0*sum(valor_frete)/sum(valor_itens),1) pct_frete,
       round(avg(CASE WHEN entregue THEN prazo_real_dias END),1) prazo_medio,
       round(avg(CASE WHEN entregue THEN prazo_estimado_dias END),1) prazo_estimado_medio,
       round(100.0*avg(CASE WHEN entregue THEN CAST(com_atraso AS INT) END),1) pct_atraso,
       round(avg(nota_avaliacao),2) nota_media,
       round(100.0*avg(CASE WHEN nota_avaliacao IS NOT NULL THEN CAST(nota_avaliacao<=2 AS INT) END),1) pct_notas_baixas
FROM p""").df().iloc[0].to_dict()
res['kpis'] = {a: (float(b) if b is not None else None) for a, b in k.items()}

# crescimento: jan-ago 2018 vs jan-ago 2017
g = con.execute(f"""SELECT t.ano, round(sum(f.valor_item),2) FROM dw.fato_vendas f JOIN dw.dim_tempo t USING (sk_tempo)
   WHERE f.status_pedido NOT IN {VALIDOS} AND t.mes <= 8 AND t.ano IN (2017,2018) GROUP BY 1 ORDER BY 1""").fetchall()
res['crescimento_jan_ago'] = dict(r2017=g[0][1], r2018=g[1][1], var_pct=round(100*(g[1][1]/g[0][1]-1),1))

# ------------------------------------------------------------ análise diagnóstica: atraso x nota
d = con.execute(f"""SELECT f.com_atraso, f.nota_avaliacao FROM dw.fato_pedidos f JOIN dw.dim_tempo t USING (sk_tempo)
   WHERE f.entregue AND f.nota_avaliacao IS NOT NULL AND t.data {PER}""").df()
from scipy import stats
a = d[d.com_atraso == True].nota_avaliacao; b = d[d.com_atraso == False].nota_avaliacao
u, p = stats.mannwhitneyu(a, b, alternative='two-sided')
rbc = 1 - 2 * u / (len(a) * len(b))  # correlação rank-biserial (efeito)
rho, prho = stats.spearmanr(con.execute(f"""SELECT f.atraso_dias FROM dw.fato_pedidos f JOIN dw.dim_tempo t USING (sk_tempo)
   WHERE f.entregue AND f.nota_avaliacao IS NOT NULL AND t.data {PER}""").df().atraso_dias, d.nota_avaliacao)
res['diagnostico'] = dict(n_atraso=int(len(a)), n_prazo=int(len(b)), nota_media_atraso=round(a.mean(), 2),
                          nota_media_prazo=round(b.mean(), 2), mediana_atraso=float(a.median()), mediana_prazo=float(b.median()),
                          mann_whitney_U=float(u), p_valor=float(p), rank_biserial=round(float(rbc), 3),
                          spearman_rho=round(float(rho), 3), spearman_p=float(prho))

# ------------------------------------------------------------ análise preditiva: receita semanal
w = con.execute(f"""SELECT date_trunc('week', t.data) semana, sum(f.valor_item) receita
   FROM dw.fato_vendas f JOIN dw.dim_tempo t USING (sk_tempo)
   WHERE f.status_pedido NOT IN {VALIDOS} AND t.data BETWEEN DATE '2017-01-02' AND DATE '2018-08-26'
   GROUP BY 1 ORDER BY 1""").df().set_index('semana')['receita']
w.index = pd.DatetimeIndex(w.index).to_period('W-SUN').to_timestamp()
w = w.asfreq('W-MON')
H = 12
tr, te = w.iloc[:-H], w.iloc[-H:]
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.arima.model import ARIMA
def met(y, yh):
    y, yh = np.asarray(y), np.asarray(yh)
    return dict(MAE=round(float(np.mean(np.abs(y - yh))), 0), RMSE=round(float(np.sqrt(np.mean((y - yh) ** 2))), 0),
                MAPE=round(float(100 * np.mean(np.abs((y - yh) / y))), 1))
prev = {}
prev['Ingênuo (último valor)'] = np.repeat(tr.iloc[-1], H)
prev['Média móvel (4 semanas)'] = np.repeat(tr.iloc[-4:].mean(), H)
hw = ExponentialSmoothing(tr, trend='add', damped_trend=True, seasonal=None).fit(optimized=True)
prev['Holt amortecido'] = hw.forecast(H).values
ses = ExponentialSmoothing(tr, trend=None, seasonal=None).fit(optimized=True)
prev['Suavização exponencial simples'] = ses.forecast(H).values
ar = ARIMA(tr, order=(1, 1, 1)).fit()
prev['ARIMA(1,1,1)'] = ar.forecast(H).values
res['previsao'] = dict(n_treino=int(len(tr)), n_teste=H, inicio_teste=str(te.index[0].date()), fim_teste=str(te.index[-1].date()),
                       metricas={m: met(te.values, v) for m, v in prev.items()})
pd.DataFrame({'real': w}).to_csv(os.path.join(OUT, 'serie_semanal.csv'))
pd.DataFrame({m: v for m, v in prev.items()}, index=te.index).to_csv(os.path.join(OUT, 'previsoes.csv'))
# intervalo de previsão de 90% do ARIMA
ci = ar.get_forecast(H).conf_int(alpha=0.10)
lo, hi = ci.iloc[:, 0].values, ci.iloc[:, 1].values
pd.DataFrame({'p05': lo, 'p95': hi}, index=te.index).to_csv(os.path.join(OUT, 'previsao_intervalo.csv'))
cover = float(np.mean((te.values >= lo) & (te.values <= hi)))
res['previsao']['arima_aic'] = round(float(ar.aic), 1)
res['previsao']['arima_params'] = {k_: round(float(v_), 3) for k_, v_ in ar.params.items()}
res['previsao']['cobertura_intervalo_90'] = round(cover * 100, 1)

json.dump(res, open(os.path.join(OUT, 'analise_resultados.json'), 'w'), ensure_ascii=False, indent=2, default=str)
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
