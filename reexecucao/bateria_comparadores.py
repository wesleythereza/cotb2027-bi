"""
Bateria de 14 casos determinísticos para os dois comparadores de resultados.

- Comparador original (analise.py): mesmo formato tabular e numpy.allclose sobre as colunas numéricas,
  com tolerâncias padrão e equal_nan=True; não compara nomes de colunas, chaves textuais nem cardinalidade escalar.
- Comparador por contrato: colunas esperadas, chaves únicas e não nulas (ou exatamente 1 linha em consultas escalares),
  medidas finitas, mesmo conjunto de chaves e correspondência após ordenação por chave, com tolerância absoluta
  de R$ 0,005 ('monetaria') ou 1e-9 ('exata') e tolerância relativa zero.

Uso: python bateria_comparadores.py <pasta_de_saida>
Grava bateria_comparadores.json e bateria_comparadores.csv.
"""
import json, os, sys
import numpy as np, pandas as pd

OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.getcwd()
KEYS, MEAS = ['uf'], ['valor']
BASE = pd.DataFrame({'uf': ['GO', 'SP', 'DF'], 'valor': [150.00, 200.00, 1_000_000.00]})
SCALAR_DUP = pd.DataFrame({'clientes': [94707, 94707], 'recompraram': [2875, 2875], 'taxa_recompra': [3.04, 3.04]})

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contrato import compara


def original(a, b):
    """Expressão do comparador original de analise.py."""
    return bool(a.shape == b.shape and np.allclose(a.select_dtypes('number').values.astype(float),
                                                  b.select_dtypes('number').values.astype(float), equal_nan=True))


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
    k = compara(ref, cand, keys, meas)['equivalente']
    rows.append({'caso': cid, 'transformacao': desc, 'esperado': 'aceitar' if esperado else 'rejeitar',
                 'original': 'aceitar' if o else 'rejeitar', 'contrato': 'aceitar' if k else 'rejeitar',
                 'original_correto': o == esperado, 'contrato_correto': k == esperado})
df = pd.DataFrame(rows)
res = {'casos': rows,
       'resumo': {'total_casos': int(len(df)),
                  'violacoes': int((df.esperado == 'rejeitar').sum()),
                  'controles_validos': int((df.esperado == 'aceitar').sum()),
                  'acertos_original': int(df.original_correto.sum()),
                  'violacoes_aceitas_pelo_original': int(((df.esperado == 'rejeitar') & (df.original == 'aceitar')).sum()),
                  'validos_rejeitados_pelo_original': int(((df.esperado == 'aceitar') & (df.original == 'rejeitar')).sum()),
                  'acertos_contrato': int(df.contrato_correto.sum())}}
df.to_csv(os.path.join(OUT, 'bateria_comparadores.csv'), index=False)
json.dump(res, open(os.path.join(OUT, 'bateria_comparadores.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(df[['caso', 'transformacao', 'esperado', 'original', 'contrato']].to_string(index=False))
print(res['resumo'])
