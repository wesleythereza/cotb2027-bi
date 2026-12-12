"""
Prova de conceito - Data Warehouse dimensional e camada analítica
Fonte: Brazilian E-Commerce Public Dataset by Olist (CC BY-NC-SA 4.0)
Etapas: (1) staging; (2) perfilamento de qualidade; (3) transformação;
(4) carga do esquema estrela; (5) verificações pós-carga.
"""
import duckdb, json, os, sys, time, unicodedata, re

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, '..', 'data')
DB = os.path.join(BASE, 'dw_olist.duckdb')
OUT = os.path.join(BASE, 'out'); os.makedirs(OUT, exist_ok=True)
if os.path.exists(DB):
    os.remove(DB)
con = duckdb.connect(DB)
res = {}
t0 = time.perf_counter()

# ---------------------------------------------------------------- 1. STAGING
con.execute("CREATE SCHEMA stg; CREATE SCHEMA dw;")
fontes = {
    'orders': 'olist_orders_dataset.csv',
    'order_items': 'olist_order_items_dataset.csv',
    'customers': 'olist_customers_dataset.csv',
    'products': 'olist_products_dataset.csv',
    'sellers': 'olist_sellers_dataset.csv',
    'payments': 'olist_order_payments_dataset.csv',
    'reviews': 'olist_order_reviews_dataset.csv',
    'cat_translation': 'product_category_name_translation.csv',
}
res['staging'] = {}
for t, f in fontes.items():
    con.execute(f"CREATE TABLE stg.{t} AS SELECT * FROM read_csv_auto('{os.path.join(DATA, f)}', header=true)")
    res['staging'][t] = con.execute(f"SELECT count(*) FROM stg.{t}").fetchone()[0]
t_stg = time.perf_counter()

# ---------------------------------------------------------------- 2. PERFILAMENTO (ANTES)
q = lambda s: con.execute(s).fetchone()[0]
antes = {
    'produtos_total': q("SELECT count(*) FROM stg.products"),
    'produtos_sem_categoria': q("SELECT count(*) FROM stg.products WHERE product_category_name IS NULL"),
    'categorias_sem_traducao': q("""SELECT count(DISTINCT product_category_name) FROM stg.products
                                    WHERE product_category_name IS NOT NULL AND product_category_name NOT IN
                                    (SELECT product_category_name FROM stg.cat_translation)"""),
    'produtos_sem_peso': q("SELECT count(*) FROM stg.products WHERE product_weight_g IS NULL OR product_weight_g = 0"),
    'customer_id_distintos': q("SELECT count(DISTINCT customer_id) FROM stg.customers"),
    'clientes_unicos_reais': q("SELECT count(DISTINCT customer_unique_id) FROM stg.customers"),
    'cidades_vendedor_distintas': q("SELECT count(DISTINCT seller_city) FROM stg.sellers"),
    'cidades_vendedor_formato_invalido': q(r"""SELECT count(*) FROM stg.sellers WHERE regexp_matches(seller_city, '[/\\,0-9@]')"""),
    'pedidos_total': q("SELECT count(*) FROM stg.orders"),
    'pedidos_mais_de_uma_avaliacao': q("SELECT count(*) FROM (SELECT order_id FROM stg.reviews GROUP BY 1 HAVING count(*) > 1)"),
    'entregues_sem_data_entrega': q("SELECT count(*) FROM stg.orders WHERE order_status='delivered' AND order_delivered_customer_date IS NULL"),
    'pedidos_sem_aprovacao': q("SELECT count(*) FROM stg.orders WHERE order_approved_at IS NULL"),
    'coleta_antes_da_compra': q("SELECT count(*) FROM stg.orders WHERE order_delivered_carrier_date < order_purchase_timestamp"),
    'pedidos_sem_itens': q("SELECT count(*) FROM stg.orders o WHERE NOT EXISTS (SELECT 1 FROM stg.order_items i WHERE i.order_id=o.order_id)"),
    'pagamentos_tipo_indefinido': q("SELECT count(*) FROM stg.payments WHERE payment_type='not_defined'"),
    'pedidos_divergencia_pagamento': q("""SELECT count(*) FROM (
            SELECT o.order_id,
              (SELECT sum(price+freight_value) FROM stg.order_items i WHERE i.order_id=o.order_id) a,
              (SELECT sum(payment_value) FROM stg.payments p WHERE p.order_id=o.order_id) b
            FROM stg.orders o) WHERE abs(a-b) > 0.01"""),
}
res['qualidade_antes'] = antes

# ---------------------------------------------------------------- 3/4. TRANSFORMAÇÃO E CARGA
# Funções de limpeza registradas como UDF
ABREV = {'sbc': 'sao bernardo do campo', 'sp': 'sao paulo', 'rj': 'rio de janeiro',
         'bh': 'belo horizonte', 'sao paulo sp': 'sao paulo'}
def limpa_cidade(c):
    if c is None:
        return 'nao informado'
    s = unicodedata.normalize('NFKD', c).encode('ascii', 'ignore').decode().lower().strip()
    s = re.split(r'[/\\,]', s)[0].strip()          # remove sufixos "/sp", ", brasil" etc.
    s = re.sub(r'\s+', ' ', s).replace("'", ' ').strip()
    if s == '' or re.fullmatch(r'[0-9\-\. ]+', s) or '@' in s:
        return 'nao informado'
    return ABREV.get(s, s)
con.create_function('limpa_cidade', limpa_cidade, ['VARCHAR'], 'VARCHAR')

con.execute("""
CREATE TABLE dw.ref_uf AS SELECT * FROM (VALUES
 ('AC','Norte'),('AP','Norte'),('AM','Norte'),('PA','Norte'),('RO','Norte'),('RR','Norte'),('TO','Norte'),
 ('AL','Nordeste'),('BA','Nordeste'),('CE','Nordeste'),('MA','Nordeste'),('PB','Nordeste'),('PE','Nordeste'),
 ('PI','Nordeste'),('RN','Nordeste'),('SE','Nordeste'),
 ('DF','Centro-Oeste'),('GO','Centro-Oeste'),('MT','Centro-Oeste'),('MS','Centro-Oeste'),
 ('ES','Sudeste'),('MG','Sudeste'),('RJ','Sudeste'),('SP','Sudeste'),
 ('PR','Sul'),('RS','Sul'),('SC','Sul')) t(uf, regiao);
""")

# dim_tempo: calendário contínuo
con.execute("""
CREATE TABLE dw.dim_tempo AS
SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS sk_tempo,
       CAST(d AS DATE) AS data,
       year(d) AS ano, CASE WHEN month(d) <= 6 THEN 1 ELSE 2 END AS semestre,
       quarter(d) AS trimestre, month(d) AS mes,
       ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'][month(d)] AS nome_mes,
       weekofyear(d) AS semana_ano, isodow(d) AS dia_semana,
       ['seg','ter','qua','qui','sex','sab','dom'][isodow(d)] AS nome_dia,
       isodow(d) >= 6 AS fim_de_semana
FROM range(DATE '2016-01-01', DATE '2018-12-31' + INTERVAL 1 DAY, INTERVAL 1 DAY) r(d);
""")

# dim_cliente: grão = pessoa (customer_unique_id), SCD tipo 1 (endereço do pedido mais recente)
con.execute("""
CREATE TABLE dw.dim_cliente AS
WITH ult AS (
  SELECT c.customer_unique_id, c.customer_city, c.customer_state, c.customer_zip_code_prefix,
         row_number() OVER (PARTITION BY c.customer_unique_id ORDER BY o.order_purchase_timestamp DESC) rn
  FROM stg.customers c JOIN stg.orders o USING (customer_id))
SELECT row_number() OVER (ORDER BY customer_unique_id) AS sk_cliente,
       customer_unique_id AS id_cliente_natural,
       limpa_cidade(customer_city) AS cidade, upper(trim(customer_state)) AS uf, r.regiao,
       customer_zip_code_prefix AS cep_prefixo
FROM ult LEFT JOIN dw.ref_uf r ON r.uf = upper(trim(ult.customer_state))
WHERE rn = 1;
""")
con.execute("CREATE TABLE dw.map_cliente AS SELECT c.customer_id, d.sk_cliente FROM stg.customers c JOIN dw.dim_cliente d ON d.id_cliente_natural=c.customer_unique_id")

# dim_produto: membro 'sem_categoria' explícito; tradução completada; faixas de peso
con.execute("""
CREATE TABLE dw.dim_produto AS
SELECT row_number() OVER (ORDER BY p.product_id) AS sk_produto,
       p.product_id AS id_produto_natural,
       coalesce(p.product_category_name, 'sem_categoria') AS categoria,
       coalesce(t.product_category_name_english,
                CASE p.product_category_name WHEN 'pc_gamer' THEN 'pc_gamer'
                     WHEN 'portateis_cozinha_e_preparadores_de_alimentos' THEN 'kitchen_portables_and_food_preparers'
                     ELSE 'uncategorized' END) AS categoria_en,
       nullif(p.product_weight_g, 0) AS peso_g,
       p.product_length_cm * p.product_height_cm * p.product_width_cm AS volume_cm3,
       CASE WHEN p.product_weight_g IS NULL OR p.product_weight_g = 0 THEN 'nao informado'
            WHEN p.product_weight_g <= 500 THEN 'ate 0,5 kg'
            WHEN p.product_weight_g <= 2000 THEN '0,5 a 2 kg'
            WHEN p.product_weight_g <= 10000 THEN '2 a 10 kg' ELSE 'acima de 10 kg' END AS faixa_peso,
       coalesce(p.product_photos_qty, 0) AS qtd_fotos
FROM stg.products p LEFT JOIN stg.cat_translation t USING (product_category_name);
""")

con.execute("""
CREATE TABLE dw.dim_vendedor AS
SELECT row_number() OVER (ORDER BY s.seller_id) AS sk_vendedor, s.seller_id AS id_vendedor_natural,
       limpa_cidade(s.seller_city) AS cidade, upper(trim(s.seller_state)) AS uf, r.regiao
FROM stg.sellers s LEFT JOIN dw.ref_uf r ON r.uf = upper(trim(s.seller_state));
""")

con.execute("""
CREATE TABLE dw.dim_pagamento AS SELECT * FROM (VALUES
 (1,'credit_card','Cartão de crédito'),(2,'boleto','Boleto bancário'),(3,'voucher','Voucher'),
 (4,'debit_card','Cartão de débito'),(0,'not_defined','Não definido')) t(sk_pagamento, codigo, descricao);
""")

# fato_vendas: grão = item de pedido
con.execute("""
CREATE TABLE dw.fato_vendas AS
SELECT CAST(strftime(o.order_purchase_timestamp, '%Y%m%d') AS INTEGER) AS sk_tempo,
       mc.sk_cliente, dp.sk_produto, dv.sk_vendedor,
       i.order_id AS id_pedido, i.order_item_id AS seq_item, o.order_status AS status_pedido,
       i.price AS valor_item, i.freight_value AS valor_frete, 1 AS quantidade
FROM stg.order_items i
JOIN stg.orders o USING (order_id)
JOIN dw.map_cliente mc ON mc.customer_id = o.customer_id
JOIN dw.dim_produto dp ON dp.id_produto_natural = i.product_id
JOIN dw.dim_vendedor dv ON dv.id_vendedor_natural = i.seller_id;
""")

# fato_pedidos: grão = pedido (fato acumulativo de ciclo de entrega)
con.execute("""
CREATE TABLE dw.fato_pedidos AS
WITH it AS (SELECT order_id, count(*) n, sum(price) v, sum(freight_value) f FROM stg.order_items GROUP BY 1),
pg AS (SELECT order_id, sum(payment_value) pago,
              arg_max(payment_type, payment_value) tipo_principal FROM stg.payments GROUP BY 1),
rv AS (SELECT order_id, arg_max(review_score, review_answer_timestamp) nota FROM stg.reviews GROUP BY 1)
SELECT CAST(strftime(o.order_purchase_timestamp, '%Y%m%d') AS INTEGER) AS sk_tempo,
       mc.sk_cliente, coalesce(dpg.sk_pagamento, 0) AS sk_pagamento,
       o.order_id AS id_pedido, o.order_status AS status_pedido,
       coalesce(it.n, 0) AS qtd_itens, coalesce(it.v, 0) AS valor_itens, coalesce(it.f, 0) AS valor_frete,
       coalesce(pg.pago, 0) AS valor_pago,
       date_diff('day', o.order_purchase_timestamp, o.order_delivered_customer_date) AS prazo_real_dias,
       date_diff('day', o.order_purchase_timestamp, o.order_estimated_delivery_date) AS prazo_estimado_dias,
       date_diff('day', CAST(o.order_estimated_delivery_date AS DATE), CAST(o.order_delivered_customer_date AS DATE)) AS atraso_dias,
       o.order_delivered_customer_date IS NOT NULL AS entregue,
       CAST(o.order_delivered_customer_date AS DATE) > CAST(o.order_estimated_delivery_date AS DATE) AS com_atraso,
       rv.nota AS nota_avaliacao,
       (o.order_delivered_carrier_date < o.order_purchase_timestamp)
         OR (o.order_status = 'delivered' AND o.order_delivered_customer_date IS NULL) AS flag_inconsistencia
FROM stg.orders o
JOIN dw.map_cliente mc ON mc.customer_id = o.customer_id
LEFT JOIN it USING (order_id) LEFT JOIN pg USING (order_id) LEFT JOIN rv USING (order_id)
LEFT JOIN dw.dim_pagamento dpg ON dpg.codigo = pg.tipo_principal;
""")
t_load = time.perf_counter()

# ---------------------------------------------------------------- 5. VERIFICAÇÕES PÓS-CARGA
depois = {
    'produtos_sem_categoria': q("SELECT count(*) FROM dw.dim_produto WHERE categoria IS NULL"),
    'produtos_membro_sem_categoria': q("SELECT count(*) FROM dw.dim_produto WHERE categoria='sem_categoria'"),
    'categorias_sem_traducao': q("SELECT count(*) FROM dw.dim_produto WHERE categoria_en IS NULL"),
    'linhas_dim_cliente': q("SELECT count(*) FROM dw.dim_cliente"),
    'cidades_vendedor_distintas': q("SELECT count(DISTINCT cidade) FROM dw.dim_vendedor"),
    'cidades_vendedor_formato_invalido': q(r"SELECT count(*) FROM dw.dim_vendedor WHERE regexp_matches(cidade, '[/\\,0-9@]')"),
    'pedidos_mais_de_uma_avaliacao': q("SELECT count(*) FROM (SELECT id_pedido FROM dw.fato_pedidos GROUP BY 1 HAVING count(*)>1)"),
    'pedidos_sinalizados_inconsistencia': q("SELECT count(*) FROM dw.fato_pedidos WHERE flag_inconsistencia"),
    'orfaos_fato_vendas': q("""SELECT count(*) FROM dw.fato_vendas f
        WHERE f.sk_tempo NOT IN (SELECT sk_tempo FROM dw.dim_tempo)
           OR f.sk_cliente NOT IN (SELECT sk_cliente FROM dw.dim_cliente)
           OR f.sk_produto NOT IN (SELECT sk_produto FROM dw.dim_produto)
           OR f.sk_vendedor NOT IN (SELECT sk_vendedor FROM dw.dim_vendedor)"""),
    'orfaos_fato_pedidos': q("""SELECT count(*) FROM dw.fato_pedidos f
        WHERE f.sk_tempo NOT IN (SELECT sk_tempo FROM dw.dim_tempo)
           OR f.sk_cliente NOT IN (SELECT sk_cliente FROM dw.dim_cliente)
           OR f.sk_pagamento NOT IN (SELECT sk_pagamento FROM dw.dim_pagamento)"""),
    'linhas_fato_vendas': q("SELECT count(*) FROM dw.fato_vendas"),
    'linhas_fato_pedidos': q("SELECT count(*) FROM dw.fato_pedidos"),
    'linhas_dim_produto': q("SELECT count(*) FROM dw.dim_produto"),
    'linhas_dim_vendedor': q("SELECT count(*) FROM dw.dim_vendedor"),
    'linhas_dim_tempo': q("SELECT count(*) FROM dw.dim_tempo"),
    # reconciliação de totais entre staging e DW (controle de carga)
    'soma_valor_item_stg': q("SELECT round(sum(price),2) FROM stg.order_items"),
    'soma_valor_item_dw': q("SELECT round(sum(valor_item),2) FROM dw.fato_vendas"),
    'soma_frete_stg': q("SELECT round(sum(freight_value),2) FROM stg.order_items"),
    'soma_frete_dw': q("SELECT round(sum(valor_frete),2) FROM dw.fato_vendas"),
}
res['qualidade_depois'] = depois
res['tempos_etl_s'] = {'staging': round(t_stg - t0, 2), 'transformacao_carga': round(t_load - t_stg, 2),
                       'total': round(time.perf_counter() - t0, 2)}
res['amostra_limpeza_cidades'] = con.execute(r"""
  SELECT DISTINCT seller_city AS original, limpa_cidade(seller_city) AS tratada FROM stg.sellers
  WHERE regexp_matches(seller_city, '[/\\,0-9@]') OR seller_city IN ('sbc') ORDER BY 1 LIMIT 12""").fetchall()

json.dump(res, open(os.path.join(OUT, 'etl_resultados.json'), 'w'), ensure_ascii=False, indent=2, default=str)
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
con.close()
