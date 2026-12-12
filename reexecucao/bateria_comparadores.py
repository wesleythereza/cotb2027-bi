"""
Bateria de 14 casos determinísticos para seis comparadores de resultados:

1. original (analise.py): numpy.allclose sobre colunas numéricas (sem chaves).
2. pandas_padrao: pandas.testing.assert_frame_equal(check_like=True) com parâmetros padrão (rtol=1e-5, atol=1e-8).
3. sql_padrao: SQL EXCEPT ALL simétrico (igualdade exata, sem tolerância monetária).
4. pandas_configurado: ordenação por chave + reset_index(drop=True) +
   assert_frame_equal(check_exact=False, rtol=0.0, atol=0.005).
5. sql_configurado: arredondamento monetário (ROUND(col, 2)) antes do SQL EXCEPT ALL simétrico.
6. contrato (contrato.py): colunas esperadas, chaves únicas e não nulas (ou exatamente 1 linha em
   consultas escalares), medidas finitas, mesmo conjunto de chaves e tolerância absoluta (R$ 0,005 ou 1e-9).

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


def pandas_padrao(a, b):
    """pandas.testing.assert_frame_equal(check_like=True) com parâmetros padrão."""
    try:
        pd.testing.assert_frame_equal(a, b, check_like=True)
        return True
    except AssertionError:
        return False


def pandas_configurado(a, b, keys):
    """pandas.testing.assert_frame_equal ordenado por chave com rtol=0 e atol=0.005."""
    try:
        if list(a.columns) != list(b.columns):
            return False
        a2, b2 = a.copy(), b.copy()
        if keys:
            a2 = a2.sort_values(keys, na_position='last').reset_index(drop=True)
            b2 = b2.sort_values(keys, na_position='last').reset_index(drop=True)
        else:
            a2 = a2.reset_index(drop=True)
            b2 = b2.reset_index(drop=True)
        pd.testing.assert_frame_equal(a2, b2, check_exact=False, rtol=0.0, atol=0.005)
        return True
    except (AssertionError, KeyError, TypeError):
        return False


def _exec_except_all(a, b):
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


def sql_padrao(a, b):
    """SQL EXCEPT ALL simétrico sem arredondamento."""
    return _exec_except_all(a, b)


def sql_configurado(a, b, meas):
    """SQL EXCEPT ALL simétrico com ROUND(col, 2) nas medidas monetárias."""
    if list(a.columns) != list(b.columns):
        return False
    a2, b2 = a.copy(), b.copy()
    for col, tipo in meas.items():
        if tipo == 'monetaria' and col in a2.columns and col in b2.columns:
            a2[col] = a2[col].round(2)
            b2[col] = b2[col].round(2)
    return _exec_except_all(a2, b2)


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
    pp = pandas_padrao(ref, cand)
    sp = sql_padrao(ref, cand)
    pc = pandas_configurado(ref, cand, keys)
    sc = sql_configurado(ref, cand, meas)
    k = compara(ref, cand, keys, meas)['equivalente']
    rows.append({
        'caso': cid,
        'transformacao': desc,
        'esperado': 'aceitar' if esperado else 'rejeitar',
        'original': 'aceitar' if o else 'rejeitar',
        'pandas_padrao': 'aceitar' if pp else 'rejeitar',
        'sql_padrao': 'aceitar' if sp else 'rejeitar',
        'pandas_configurado': 'aceitar' if pc else 'rejeitar',
        'sql_configurado': 'aceitar' if sc else 'rejeitar',
        'contrato': 'aceitar' if k else 'rejeitar',
        'original_correto': o == esperado,
        'pandas_padrao_correto': pp == esperado,
        'sql_padrao_correto': sp == esperado,
        'pandas_configurado_correto': pc == esperado,
        'sql_configurado_correto': sc == esperado,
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
        'acertos_pandas_padrao': int(df.pandas_padrao_correto.sum()),
        'acertos_sql_padrao': int(df.sql_padrao_correto.sum()),
        'acertos_pandas_configurado': int(df.pandas_configurado_correto.sum()),
        'acertos_sql_configurado': int(df.sql_configurado_correto.sum()),
        'acertos_contrato': int(df.contrato_correto.sum()),
    }
}
df.to_csv(os.path.join(OUT, 'bateria_comparadores.csv'), index=False)
json.dump(res, open(os.path.join(OUT, 'bateria_comparadores.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(df[['caso', 'esperado', 'original', 'pandas_padrao', 'sql_padrao', 'pandas_configurado', 'sql_configurado', 'contrato']].to_string(index=False))
print(res['resumo'])
