"""
Reexecução integral sobre os CSVs públicos da Olist e verificações por chave.

Uso: python reexecucao.py <pasta_dos_8_csvs> <pasta_de_saida>
Etapas:
  1. Executa etl.py e analise.py originais (sem edição) em uma cópia de trabalho.
  2. Compara as saídas reexecutadas com as saídas originais preservadas (por chave).
  3. Compara origem x modelo dimensional por chave nas cinco consultas (base real).
  4. Quantifica o efeito do endereço mais recente (SCD tipo 1) e testa a correção
     por geografia da transação (UF registrada no pedido).
  5. Testes adicionais: chaves nulas, órfãos por NOT EXISTS, empates de avaliação, datas.
  6. Benchmark com ordem aleatória, 30 tempos individuais por consulta e IC bootstrap.
"""
import hashlib, json, os, random, shutil, statistics, subprocess, sys, time
import duckdb, numpy as np, pandas as pd

DATA, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, '..'))
os.makedirs(OUT, exist_ok=True)
R = {}

# ------------------------------------------------------------------ 0. proveniência dos dados
R['csv_sha256'] = {f: hashlib.sha256(open(os.path.join(DATA, f), 'rb').read()).hexdigest()
                   for f in sorted(os.listdir(DATA)) if f.endswith('.csv')}

# ------------------------------------------------------------------ 1. execução do código original
WORK = os.path.join(OUT, 'work'); shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK)
for f in ('etl.py', 'analise.py'):
    shutil.copy(os.path.join(PKG, 'codigo_original', f), WORK)
for f in ('etl.py', 'analise.py'):
    t = time.perf_counter()
    p = subprocess.run([sys.executable, os.path.join(WORK, f)] + ([DATA] if f == 'etl.py' else []),
                       cwd=WORK, capture_output=True, text=True)
    if p.returncode:
        print(p.stderr[-3000:]); sys.exit(1)
    R.setdefault('tempo_execucao_s', {})[f] = round(time.perf_counter() - t, 1)
etl = json.load(open(os.path.join(WORK, 'out', 'etl_resultados.json')))
an = json.load(open(os.path.join(WORK, 'out', 'analise_resultados.json')))
etl0 = json.load(open(os.path.join(PKG, 'resultados_originais', 'etl_resultados.json')))
an0 = json.load(open(os.path.join(PKG, 'resultados_originais', 'analise_resultados.json')))


def diff_dict(a, b, ignore=()):
    out = {}
    for k in set(a) | set(b):
        if k in ignore:
            continue
        if a.get(k) != b.get(k):
            out[k] = {'original': a.get(k), 'reexecutado': b.get(k)}
    return out


R['etl_staging_diff'] = diff_dict(etl0['staging'], etl['staging'])
R['etl_qualidade_antes_diff'] = diff_dict(etl0['qualidade_antes'], etl['qualidade_antes'])
R['etl_qualidade_depois_diff'] = diff_dict(etl0['qualidade_depois'], etl['qualidade_depois'])
R['analise_kpis_diff'] = diff_dict(an0['kpis'], an['kpis'])
R['analise_diagnostico_diff'] = diff_dict(an0['diagnostico'], an['diagnostico'])
R['analise_previsao_metricas_iguais'] = an0['previsao']['metricas'] == an['previsao']['metricas']
R['clientes_ingenuo'] = {'original': an0.get('clientes_por_customer_id_ingenuo'), 'reexecutado': an.get('clientes_por_customer_id_ingenuo')}
R['resultados_identicos_comparador_original'] = {k: v['resultados_identicos'] for k, v in an['benchmark'].items()}

sys.path.insert(0, HERE)
from contrato import CONTRATOS, compara           # mesmo comparador da bateria de 12 casos
KEYS = {q: c[0] for q, c in CONTRATOS.items()}


def keyed(a, b, keys, q):
    return compara(a, b, CONTRATOS[q][0], CONTRATOS[q][1])


# 2. reexecução x saídas originais preservadas (consultas do modelo dimensional e série)
R['saidas_reexec_vs_originais'] = {}
for q, k in KEYS.items():
    R['saidas_reexec_vs_originais'][q] = keyed(pd.read_csv(os.path.join(PKG, 'resultados_originais', f'{q}.csv')),
                                               pd.read_csv(os.path.join(WORK, 'out', f'{q}.csv')), k, q)
s0 = pd.read_csv(os.path.join(PKG, 'resultados_originais', 'serie_semanal.csv'))
s1 = pd.read_csv(os.path.join(WORK, 'out', 'serie_semanal.csv'))
R['serie_semanal_max_dif'] = float((s0.iloc[:, 1] - s1.iloc[:, 1]).abs().max())

# ------------------------------------------------------------------ 3. origem x destino por chave na base real
sys.path.insert(0, WORK)
con = duckdb.connect(os.path.join(WORK, 'dw_olist.duckdb'))
src = open(os.path.join(WORK, 'analise.py')).read()
ns = {}
exec(src[src.index('PER ='):src.index('def complexidade')], {'re': __import__('re')}, ns)
Q = ns['Q']
R['origem_vs_destino_por_chave'] = {q: keyed(con.execute(d['fonte']).df(), con.execute(d['estrela']).df(), KEYS[q], q)
                                    for q, d in Q.items()}

# ------------------------------------------------------------------ 4. efeito do endereço mais recente
g = con.execute("""
WITH m AS (SELECT c.customer_unique_id u, count(DISTINCT upper(trim(c.customer_state))) nuf,
                  count(DISTINCT c.customer_zip_code_prefix) ncep, count(*) npedidos
           FROM stg.customers c JOIN stg.orders o USING (customer_id) GROUP BY 1)
SELECT count(*) clientes, sum(npedidos>1) clientes_multiplos_pedidos,
       sum(nuf>1) clientes_mudaram_uf, sum(ncep>1) clientes_mudaram_cep,
       sum(CASE WHEN nuf>1 THEN npedidos END) pedidos_de_clientes_que_mudaram_uf FROM m""").df().iloc[0]
R['mudanca_endereco'] = {k: int(v) for k, v in g.items()}
# pedidos cujo UF da compra difere do UF atual da dimensão
R['pedidos_uf_compra_diferente_dim'] = int(con.execute("""
SELECT count(*) FROM stg.orders o JOIN stg.customers c USING (customer_id)
JOIN dw.map_cliente m USING (customer_id) JOIN dw.dim_cliente d USING (sk_cliente)
WHERE upper(trim(c.customer_state)) <> d.uf""").fetchone()[0])
# itens (valor) reatribuídos entre UFs e regiões no recorte comercial
VAL = "o.order_status NOT IN ('canceled','unavailable') AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'"
rea = con.execute(f"""
SELECT sum(i.price) total,
       sum(CASE WHEN upper(trim(c.customer_state)) <> d.uf THEN i.price ELSE 0 END) valor_uf_diferente,
       sum(CASE WHEN r.regiao <> d.regiao THEN i.price ELSE 0 END) valor_regiao_diferente
FROM stg.order_items i JOIN stg.orders o USING (order_id) JOIN stg.customers c USING (customer_id)
JOIN dw.map_cliente m USING (customer_id) JOIN dw.dim_cliente d USING (sk_cliente)
LEFT JOIN dw.ref_uf r ON r.uf = upper(trim(c.customer_state))
WHERE {VAL}""").df().iloc[0]
R['valor_reatribuido'] = {k: round(float(v), 2) for k, v in rea.items()}

# diferenças de Q1 e Q3 por célula
q1s, q1e = con.execute(Q['Q1']['fonte']).df(), con.execute(Q['Q1']['estrela']).df()
m1 = q1s.merge(q1e, on=['mes', 'regiao'], how='outer', suffixes=('_compra', '_atual')).fillna(0)
m1['dif'] = m1.receita_atual - m1.receita_compra
m1['dif_pct'] = 100 * m1.dif / m1.receita_compra.replace(0, np.nan)
R['Q1_celulas'] = {'n': len(m1), 'diferentes': int((m1.dif.abs() > 0.005).sum()), 'max_abs_R$': round(float(m1.dif.abs().max()), 2),
                   'max_abs_pct': round(float(m1.dif_pct.abs().max()), 3),
                   'soma_abs_R$': round(float(m1.dif.abs().sum()), 2), 'soma_liquida_R$': round(float(m1.dif.sum()), 2)}
m1.to_csv(os.path.join(OUT, 'Q1_compra_vs_atual.csv'), index=False)
q3s, q3e = con.execute(Q['Q3']['fonte']).df(), con.execute(Q['Q3']['estrela']).df()
m3 = q3s.merge(q3e, on='uf', suffixes=('_compra', '_atual'))
m3['dif_pedidos'] = m3.pedidos_entregues_atual - m3.pedidos_entregues_compra
m3['dif_atraso_pp'] = m3.pct_atraso_atual - m3.pct_atraso_compra
m3['dif_nota'] = m3.nota_media_atual - m3.nota_media_compra
m3.to_csv(os.path.join(OUT, 'Q3_compra_vs_atual.csv'), index=False)
R['Q3_ufs'] = {'n': len(m3), 'ufs_com_pedidos_diferentes': int((m3.dif_pedidos != 0).sum()),
               'max_abs_pedidos': int(m3.dif_pedidos.abs().max()), 'max_abs_atraso_pp': round(float(m3.dif_atraso_pp.abs().max()), 1),
               'max_abs_nota': round(float(m3.dif_nota.abs().max()), 2), 'soma_abs_pedidos': int(m3.dif_pedidos.abs().sum())}
R['Q3_GO_MT'] = m3[m3.uf.isin(['GO', 'MT', 'DF'])].to_dict('records')

# correção: geografia da transação (UF e região registradas no pedido via customer_id)
con.execute("""CREATE OR REPLACE TABLE dw.local_compra AS
SELECT o.order_id AS id_pedido, upper(trim(c.customer_state)) AS uf_compra, r.regiao AS regiao_compra
FROM stg.orders o JOIN stg.customers c USING (customer_id) LEFT JOIN dw.ref_uf r ON r.uf = upper(trim(c.customer_state))""")
Q1c = """SELECT date_trunc('month', t.data) AS mes, l.regiao_compra AS regiao, round(sum(f.valor_item), 2) AS receita
FROM dw.fato_vendas f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo JOIN dw.local_compra l ON l.id_pedido = f.id_pedido
WHERE f.status_pedido NOT IN ('canceled','unavailable') AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1, 2 ORDER BY 1, 2"""
Q3c = """SELECT l.uf_compra AS uf, count(*) AS pedidos_entregues,
       round(100.0 * avg(CASE WHEN f.com_atraso THEN 1 ELSE 0 END), 1) AS pct_atraso, round(avg(f.nota_avaliacao), 2) AS nota_media
FROM dw.fato_pedidos f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo JOIN dw.local_compra l ON l.id_pedido = f.id_pedido
WHERE f.entregue AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31' GROUP BY 1 ORDER BY pct_atraso DESC"""
R['correcao_geografia_transacao'] = {'Q1': keyed(q1s, con.execute(Q1c).df(), KEYS['Q1'], 'Q1'),
                                     'Q3': keyed(q3s, con.execute(Q3c).df(), KEYS['Q3'], 'Q3')}

# ------------------------------------------------------------------ 5. testes adicionais
qq = lambda s: con.execute(s).fetchone()[0]
R['testes_adicionais'] = {
    'chaves_nulas_fato_vendas': qq("SELECT count(*) FROM dw.fato_vendas WHERE sk_tempo IS NULL OR sk_cliente IS NULL OR sk_produto IS NULL OR sk_vendedor IS NULL"),
    'chaves_nulas_fato_pedidos': qq("SELECT count(*) FROM dw.fato_pedidos WHERE sk_tempo IS NULL OR sk_cliente IS NULL OR sk_pagamento IS NULL"),
    'orfaos_not_exists_vendas': qq("""SELECT count(*) FROM dw.fato_vendas f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_tempo d WHERE d.sk_tempo=f.sk_tempo) OR NOT EXISTS (SELECT 1 FROM dw.dim_cliente d WHERE d.sk_cliente=f.sk_cliente)
        OR NOT EXISTS (SELECT 1 FROM dw.dim_produto d WHERE d.sk_produto=f.sk_produto) OR NOT EXISTS (SELECT 1 FROM dw.dim_vendedor d WHERE d.sk_vendedor=f.sk_vendedor)"""),
    'orfaos_not_exists_pedidos': qq("""SELECT count(*) FROM dw.fato_pedidos f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_tempo d WHERE d.sk_tempo=f.sk_tempo) OR NOT EXISTS (SELECT 1 FROM dw.dim_cliente d WHERE d.sk_cliente=f.sk_cliente)
        OR NOT EXISTS (SELECT 1 FROM dw.dim_pagamento d WHERE d.sk_pagamento=f.sk_pagamento)"""),
    'chave_natural_duplicada_fato_vendas': qq("SELECT count(*) FROM (SELECT id_pedido, seq_item FROM dw.fato_vendas GROUP BY 1,2 HAVING count(*)>1)"),
    'chave_natural_duplicada_fato_pedidos': qq("SELECT count(*) FROM (SELECT id_pedido FROM dw.fato_pedidos GROUP BY 1 HAVING count(*)>1)"),
    'pedidos_com_empate_ultima_avaliacao': qq("""SELECT count(*) FROM (SELECT order_id FROM stg.reviews r
        WHERE review_answer_timestamp = (SELECT max(review_answer_timestamp) FROM stg.reviews r2 WHERE r2.order_id=r.order_id)
        GROUP BY 1 HAVING count(DISTINCT review_score) > 1)"""),
    'pedidos_multiplas_avaliacoes_notas_diferentes': qq("SELECT count(*) FROM (SELECT order_id FROM stg.reviews GROUP BY 1 HAVING count(DISTINCT review_score)>1)"),
    'aprovacao_antes_da_compra': qq("SELECT count(*) FROM stg.orders WHERE order_approved_at < order_purchase_timestamp"),
    'entrega_antes_da_coleta': qq("SELECT count(*) FROM stg.orders WHERE order_delivered_customer_date < order_delivered_carrier_date"),
    'entrega_antes_da_compra': qq("SELECT count(*) FROM stg.orders WHERE order_delivered_customer_date < order_purchase_timestamp"),
    # review_creation_date é a data de envio da pesquisa; a resposta é review_answer_timestamp
    'pesquisa_enviada_antes_da_entrega': qq("""SELECT count(DISTINCT r.order_id) FROM stg.reviews r JOIN stg.orders o USING (order_id)
        WHERE o.order_delivered_customer_date IS NOT NULL AND r.review_creation_date < CAST(o.order_delivered_customer_date AS DATE)"""),
    'diagnostico_avaliacao_respondida_antes_da_entrega': qq("""WITH rv AS (SELECT order_id, max(review_answer_timestamp) ans
            FROM stg.reviews GROUP BY 1)
        SELECT count(*) FROM stg.orders o JOIN rv USING (order_id)
        WHERE o.order_delivered_customer_date IS NOT NULL
          AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
          AND CAST(rv.ans AS DATE) < CAST(o.order_delivered_customer_date AS DATE)"""),
    'itens_sem_pedido_no_fato': qq("SELECT (SELECT count(*) FROM stg.order_items) - (SELECT count(*) FROM dw.fato_vendas)"),
    'pedidos_sem_itens': qq("SELECT count(*) FROM dw.fato_pedidos WHERE qtd_itens = 0"),
}

# ------------------------------------------------------------------ 6. benchmark com ordem aleatória e tempos individuais
random.seed(2026)
cases = [(q, v, sql) for q, d in Q.items() for v, sql in (('origem', d['fonte']), ('dw', d['estrela']))]
cases += [('Q1', 'dw_geo_compra', Q1c), ('Q3', 'dw_geo_compra', Q3c)]
for _, _, sql in cases:
    for _ in range(3):
        con.execute(sql).fetchall()
times = {(q, v): [] for q, v, _ in cases}
order = [c for c in cases for _ in range(30)]
random.shuffle(order)
for q, v, sql in order:
    a = time.perf_counter(); con.execute(sql).fetchall(); times[(q, v)].append((time.perf_counter() - a) * 1000)
rng = np.random.default_rng(2026)


def boot_ratio(x, y, n=5000):
    x, y = np.array(x), np.array(y)
    r = [np.median(rng.choice(x, len(x))) / np.median(rng.choice(y, len(y))) for _ in range(n)]
    return [round(float(np.percentile(r, 2.5)), 2), round(float(np.percentile(r, 97.5)), 2)]


B = {}
for q in Q:
    o, e = times[(q, 'origem')], times[(q, 'dw')]
    B[q] = {'origem_mediana_ms': round(statistics.median(o), 2), 'dw_mediana_ms': round(statistics.median(e), 2),
            'razao': round(statistics.median(o) / statistics.median(e), 2), 'ic95_razao': boot_ratio(o, e)}
    if (q, 'dw_geo_compra') in times:
        g_ = times[(q, 'dw_geo_compra')]
        B[q].update(dw_geo_compra_mediana_ms=round(statistics.median(g_), 2),
                    razao_geo_compra=round(statistics.median(o) / statistics.median(g_), 2), ic95_razao_geo_compra=boot_ratio(o, g_))
R['benchmark_aleatorio'] = B
pd.DataFrame([{'consulta': q, 'versao': v, 'rep': i, 'ms': t} for (q, v), ts in times.items() for i, t in enumerate(ts)]
             ).to_csv(os.path.join(OUT, 'benchmark_tempos_individuais.csv'), index=False)
import platform
R['ambiente'] = {'python': platform.python_version(), 'duckdb': duckdb.__version__, 'pandas': pd.__version__,
                 'numpy': np.__version__, 'sistema': platform.platform(), 'cpus': os.cpu_count()}
json.dump(R, open(os.path.join(OUT, 'reexecucao_resultados.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(R, ensure_ascii=False, indent=1, default=str))
