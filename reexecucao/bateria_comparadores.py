"""
Bateria de 14 casos determinísticos para quatro comparadores de resultados:

1. Comparador legado (analise.py): mesmo formato tabular e numpy.allclose sobre as colunas numéricas,
   com tolerâncias padrão e equal_nan=True; não compara nomes de colunas, chaves textuais nem cardinalidade escalar.
2. pandas.testing.assert_frame_equal(check_like=True): prática corrente em Python com tolerância relativa padrão
   (rtol=1e-5, atol=1e-8); verifica esquema e rótulos, mas depende da ordem do índice, aceita NaN pareado,
   aceita erro monetário dentro de rtol e não impõe unicidade/cardinalidade escalar quando ambos os lados duplicam.
3. SQL EXCEPT ALL simétrico (DuckDB): comparação relacional de multiconjuntos (ignora ordem de linhas e verifica
   colunas), mas usa igualdade exata (sem tolerância monetária), trata NaN/NULL pareados como iguais no EXCEPT ALL
   e não impõe restrição de cardinalidade escalar (1 linha) quando ambos os lados têm linhas duplicadas.
4. Comparador por contrato (contrato.py): colunas esperadas, chaves únicas e não nulas (ou exatamente 1 linha em
   consultas escalares), medidas finitas, mesmo conjunto de chaves e correspondência após ordenação por chave, com
   tolerância absoluta de R$ 0,005 ('monetaria') ou 1e-9 ('exata') e tolerância relativa zero.

Uso: python bateria_comparadores.py <pasta_de_saida>
Grava bateria_comparadores.json e bateria_comparadores.csv.
"""
import json, os, sqlite3, sys
import numpy as np, pandas as pd
try:
    import duckdb
except ImportError:
    duckdb = None

OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.getcwd()
KEYS, MEAS = ['uf'], ['valor']
BASE = pd.DataFrame({'uf': ['GO', 'SP', 'DF'], 'valor': [150.00, 200.00, 1_000_000.00]})
SCALAR_DUP = pd.DataFrame({'clientes': [94707, 94707], 'recompraram': [2875, 2875], 'taxa_recompra': [3.04, 3.04]})

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contrato import compara


def original(a, b):
    """Expressão do comparador legado de analise.py."""
    return bool(a.shape == b.shape and np.allclose(a.select_dtypes('number').values.astype(float),
                                                  b.select_dtypes('number').values.astype(float), equal_nan=True))


def pandas_assert(a, b):
    """pandas.testing.assert_frame_equal(check_like=True) com parâmetros padrão."""
    try:
        pd.testing.assert_frame_equal(a, b, check_like=True)
        return True
    except AssertionError:
        return False


def sql_except_all(a, b):
    """Comparação relacional simétrica de multiconjuntos (SQL EXCEPT ALL; usa DuckDB ou fallback SQLite equivalente)."""
    if list(a.columns) != list(b.columns):
        return False
    if duckdb is not None:
        con = duckdb.connect(':memory:')
        con.register('ta', a)
        con.register('tb', b)
        q = """
        SELECT COUNT(*) FROM (
            (SELECT * FROM ta EXCEPT ALL SELECT * FROM tb)
            UNION ALL
            (SELECT * FROM tb EXCEPT ALL SELECT * FROM ta)
        )
        """
        n_diff = con.execute(q).fetchone()[0]
        con.close()
        return bool(n_diff == 0)
    # Fallback SQL padrão (SQLite 3): multiconjunto exato via ROW_NUMBER() OVER (PARTITION BY cols) + EXCEPT
    con = sqlite3.connect(':memory:')
    a.to_sql('ta', con, index=False, if_exists='replace')
    b.to_sql('tb', con, index=False, if_exists='replace')
    cols = ', '.join(f'"{col}"' for col in a.columns)
    q = f"""
    WITH ma AS (SELECT {cols}, ROW_NUMBER() OVER (PARTITION BY {cols}) AS _rn FROM ta),
         mb AS (SELECT {cols}, ROW_NUMBER() OVER (PARTITION BY {cols}) AS _rn FROM tb)
    SELECT COUNT(*) FROM (
        SELECT * FROM (SELECT * FROM ma EXCEPT SELECT * FROM mb)
        UNION ALL
        SELECT * FROM (SELECT * FROM mb EXCEPT SELECT * FROM ma)
    )
    """
    n_diff = con.execute(q).fetchone()[0]
    con.close()
    return bool(n_diff == 0)


def c(f):
    d = BASE.copy(); f(d); return d


casos = [
    ('C01', 'Tabelas idênticas', BASE.copy(), BASE.copy(), KEYS, {'valor': 'monetaria'}, True),
    ('C02', 'Linhas reordenadas', BASE.copy(), BASE.iloc[[2, 0, 1]].reset_index(drop=True), KEYS, {'valor': 'monetaria'}, True),
    ('C03', 'Diferença de R$ 0,001', BASE.copy(), c(lambda d: d.__setitem__('valor', d.valor + [0.001, 0, 0])), KEYS, {'valor': 'monetaria'}, True),
    ('C04', 'Rótulos GO/SP trocados', BASE.copy(), c(lambda d: d.__setitem__('uf', ['SP', 'GO', 'DF'])), KEYS, {'valor': 'monetaria'}, False),
    ('C05', 'Acréscimo de R$ 1 em R$ 150', BASE.copy(), c(lambda d: d.__setitem__('valor', d.valor + [1, 0, 0])), KEYS, {'valor': 'monetaria'}, False),
    ('C06', 'Redistribuição com total igual', BASE.copy(), c(lambda d: d.__setitem__('valor', [100.0, 250.0, 1_000_000.0])), KEYS, {'valor': 'monetaria'}, False),
    ('C07', 'Acréscimo de R$ 1 em R$ 1 milhão', BASE.copy(), c(lambda d: d.__setitem__('valor', d.valor + [0, 0, 1])), KEYS, {'valor': 'monetaria'}, False),
    ('C08', 'Chave duplicada', BASE.copy(), c(lambda d: d.__setitem__('uf', ['GO', 'SP', 'GO'])), KEYS, {'valor': 'monetaria'}, False),
    ('C09', 'Chave nula', BASE.copy(), c(lambda d: d.__setitem__('uf', ['GO', 'SP', None])), KEYS, {'valor': 'monetaria'}, False),
    ('C10', 'NaN correspondente nas medidas',
     c(lambda d: d.__setitem__('valor', [np.nan, 200.0, 1_000_000.0])),
     c(lambda d: d.__setitem__('valor', [np.nan, 200.0, 1_000_000.0])), KEYS, {'valor': 'monetaria'}, False),
    ('C11', 'Linha ausente', BASE.copy(), BASE.iloc[:2].copy(), KEYS, {'valor': 'monetaria'}, False),
    ('C12', 'Medida renomeada', BASE.copy(), BASE.rename(columns={'valor': 'receita'}), KEYS, {'valor': 'monetaria'}, False),
    ('C13', 'Fronteira monetária (+R$ 0,006 em R$ 1 milhão)',
     BASE.copy(), c(lambda d: d.__setitem__('valor', d.valor + [0, 0, 0.006])), KEYS, {'valor': 'monetaria'}, False),
    ('C14', 'Escalar (Q5) com 2 linhas duplicadas',
     SCALAR_DUP.copy(), SCALAR_DUP.copy(), [], {'clientes': 'exata', 'recompraram': 'exata', 'taxa_recompra': 'exata'}, False),
]

rows = []
for cid, desc, ref, cand, keys, meas, esperado in casos:
    o = original(ref, cand)
    p = pandas_assert(ref, cand)
    s = sql_except_all(ref, cand)
    k = compara(ref, cand, keys, meas)['equivalente']
    rows.append({
        'caso': cid,
        'transformacao': desc,
        'esperado': 'aceitar' if esperado else 'rejeitar',
        'original': 'aceitar' if o else 'rejeitar',
        'pandas_assert': 'aceitar' if p else 'rejeitar',
        'sql_except_all': 'aceitar' if s else 'rejeitar',
        'contrato': 'aceitar' if k else 'rejeitar',
        'original_correto': o == esperado,
        'pandas_assert_correto': p == esperado,
        'sql_except_all_correto': s == esperado,
        'contrato_correto': k == esperado,
    })

df = pd.DataFrame(rows)
res = {
    'casos': rows,
    'resumo': {
        'total_casos': int(len(df)),
        'violacoes': int((df.esperado == 'rejeitar').sum()),
        'controles_validos': int((df.esperado == 'aceitar').sum()),
        'acertos_original': int(df.original_correto.sum()),
        'violacoes_aceitas_pelo_original': int(((df.esperado == 'rejeitar') & (df.original == 'aceitar')).sum()),
        'validos_rejeitados_pelo_original': int(((df.esperado == 'aceitar') & (df.original == 'rejeitar')).sum()),
        'acertos_pandas_assert': int(df.pandas_assert_correto.sum()),
        'violacoes_aceitas_pelo_pandas_assert': int(((df.esperado == 'rejeitar') & (df.pandas_assert == 'aceitar')).sum()),
        'validos_rejeitados_pelo_pandas_assert': int(((df.esperado == 'aceitar') & (df.pandas_assert == 'rejeitar')).sum()),
        'acertos_sql_except_all': int(df.sql_except_all_correto.sum()),
        'violacoes_aceitas_pelo_sql_except_all': int(((df.esperado == 'rejeitar') & (df.sql_except_all == 'aceitar')).sum()),
        'validos_rejeitados_pelo_sql_except_all': int(((df.esperado == 'aceitar') & (df.sql_except_all == 'rejeitar')).sum()),
        'acertos_contrato': int(df.contrato_correto.sum()),
    }
}
df.to_csv(os.path.join(OUT, 'bateria_comparadores.csv'), index=False)
json.dump(res, open(os.path.join(OUT, 'bateria_comparadores.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(df[['caso', 'transformacao', 'esperado', 'original', 'pandas_assert', 'sql_except_all', 'contrato']].to_string(index=False))
print(res['resumo'])
