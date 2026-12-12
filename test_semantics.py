from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parent
if (ROOT/'deps').exists():sys.path.insert(0,str(ROOT/'deps'))
import duckdb,pandas as pd,numpy as np
OUT=ROOT/'validation';OUT.mkdir(exist_ok=True)
con=duckdb.connect(':memory:')
con.execute("CREATE TABLE orders(pedido VARCHAR, cliente VARCHAR, data DATE, uf VARCHAR, valor DECIMAL(10,2)); INSERT INTO orders VALUES ('p1','c1','2017-01-01','GO',100),('p2','c1','2017-02-01','SP',200),('p3','c2','2017-01-02','GO',50)")
historical=con.sql('SELECT uf,sum(valor) valor FROM orders GROUP BY uf ORDER BY uf').df()
current=con.sql('WITH latest AS (SELECT cliente,uf,row_number() OVER(PARTITION BY cliente ORDER BY data DESC) rn FROM orders) SELECT l.uf,sum(o.valor) valor FROM orders o JOIN latest l ON l.cliente=o.cliente AND l.rn=1 GROUP BY l.uf ORDER BY l.uf').df()
def numeric_only(a,b):return a.shape==b.shape and np.allclose(a.select_dtypes('number').values.astype(float),b.select_dtypes('number').values.astype(float),equal_nan=True)
def keyed_equal(a,b,keys,numeric,atol=0.005):
    if a.duplicated(keys).any() or b.duplicated(keys).any():return False
    a=a.sort_values(keys).reset_index(drop=True);b=b.sort_values(keys).reset_index(drop=True)
    if a.shape!=b.shape or not a[keys].equals(b[keys]):return False
    return bool(np.allclose(a[numeric].to_numpy(float),b[numeric].to_numpy(float),rtol=0,atol=atol,equal_nan=True))
swapped=historical.copy();swapped['uf']=['SP','GO']
changed=historical.copy();changed.loc[0,'valor']+=0.001
assert historical.valor.sum()==current.valor.sum()==350
assert not keyed_equal(historical,current,['uf'],['valor'])
assert numeric_only(historical,swapped) and not keyed_equal(historical,swapped,['uf'],['valor'])
assert keyed_equal(historical,historical.iloc[::-1],['uf'],['valor'])
assert keyed_equal(historical,changed,['uf'],['valor'])
result={'fixture_is_synthetic':True,'duckdb_version':duckdb.__version__,'historical':historical.to_dict('records'),'latest':current.to_dict('records'),
 'tests':{'total_preserved':True,'geographic_semantics_differ':True,'numeric_only_misses_label_swap':True,'keyed_comparison_rejects_swap':True,'keyed_comparison_accepts_row_reorder':True,'absolute_half_cent_tolerance':True}}
(OUT/'semantic_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
