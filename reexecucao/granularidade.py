"""
Sensibilidade do efeito do endereço mais recente à granularidade territorial (UF, município, CEP)
e efeito da identidade do cliente sobre a recompra.

Uso (após reexecucao.py): python granularidade.py <saida_da_reexecucao>
Lê <saida>/work/dw_olist.duckdb e grava <saida>/granularidade.json.
Para isolar a política de endereço, município e CEP são comparados na forma bruta da origem
(o atributo da compra contra o do pedido mais recente da mesma pessoa), sem a limpeza de cidades.
"""
import json, os, sys
import duckdb

OUT = os.path.abspath(sys.argv[1])
con = duckdb.connect(os.path.join(OUT, 'work', 'dw_olist.duckdb'), read_only=True)
PER = "CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'"
VAL = f"o.order_status NOT IN ('canceled','unavailable') AND {PER}"
R = {}

# identidade: recompra por registro (customer_id) x por pessoa (customer_unique_id)
for k, col in (('por_customer_id', 'o.customer_id'), ('por_pessoa', 'c.customer_unique_id')):
    n, rep = con.execute(f"""SELECT count(*), sum(n>1) FROM (SELECT {col} k, count(DISTINCT o.order_id) n
        FROM stg.orders o JOIN stg.customers c USING (customer_id) WHERE {VAL} GROUP BY 1)""").fetchone()
    R.setdefault('recompra', {})[k] = {'clientes': int(n), 'recompraram': int(rep), 'taxa_pct': round(100 * rep / n, 2)}

# atributo de cada pedido: na compra x no pedido mais recente da pessoa (política tipo 1)
con.execute(f"""CREATE TEMP TABLE att AS
WITH ult AS (SELECT c.customer_unique_id u,
                    arg_max(upper(trim(c.customer_state)), o.order_purchase_timestamp) uf,
                    arg_max(c.customer_city, o.order_purchase_timestamp) cid,
                    arg_max(c.customer_zip_code_prefix, o.order_purchase_timestamp) cep
             FROM stg.customers c JOIN stg.orders o USING (customer_id) GROUP BY 1)
SELECT o.order_id, o.order_status, o.order_delivered_customer_date IS NOT NULL entregue, {PER} periodo,
       c.customer_unique_id u, upper(trim(c.customer_state)) uf_c, c.customer_city cid_c, c.customer_zip_code_prefix cep_c,
       ult.uf uf_a, ult.cid cid_a, ult.cep cep_a
FROM stg.orders o JOIN stg.customers c USING (customer_id) JOIN ult ON ult.u = c.customer_unique_id""")
G = {}
for nivel, a, b in (('UF', 'uf_c', 'uf_a'), ('municipio', 'cid_c', 'cid_a'), ('CEP', 'cep_c', 'cep_a')):
    rec = con.execute(f"""SELECT count(*), sum(nd>1) FROM (SELECT u, count(DISTINCT order_id) n, count(DISTINCT {a}) nd
        FROM att WHERE order_status NOT IN ('canceled','unavailable') AND periodo GROUP BY 1) WHERE n>1""").fetchone()
    ped, val, tot = con.execute(f"""SELECT count(DISTINCT CASE WHEN {a}<>{b} THEN order_id END),
        sum(CASE WHEN {a}<>{b} THEN i.price ELSE 0 END), sum(i.price)
        FROM att JOIN stg.order_items i USING (order_id) WHERE order_status NOT IN ('canceled','unavailable') AND periodo""").fetchone()
    un, und = con.execute(f"""WITH x AS (SELECT {a} k FROM att WHERE entregue AND periodo),
        y AS (SELECT {b} k FROM att WHERE entregue AND periodo),
        cx AS (SELECT k, count(*) n FROM x GROUP BY 1), cy AS (SELECT k, count(*) n FROM y GROUP BY 1)
        SELECT count(*), sum(coalesce(cx.n,0) <> coalesce(cy.n,0)) FROM cx FULL JOIN cy USING (k)""").fetchone()
    G[nivel] = {'recorrentes': int(rec[0]), 'recorrentes_com_mudanca': int(rec[1]),
                'pct_recorrentes_com_mudanca': round(100 * rec[1] / rec[0], 1),
                'pedidos_reatribuidos': int(ped), 'valor_reatribuido': round(float(val), 2),
                'pct_valor': round(100 * float(val) / float(tot), 3),
                'unidades': int(un), 'unidades_com_contagem_diferente': int(und)}
R['granularidade'] = G
json.dump(R, open(os.path.join(OUT, 'granularidade.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False, indent=1))
