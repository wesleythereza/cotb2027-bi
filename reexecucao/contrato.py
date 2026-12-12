"""
Comparador por contrato, usado igualmente na bateria de 14 casos e nas comparações sobre os dados reais.

Contrato de uma tabela agregada:
  - colunas exatamente iguais às declaradas (chaves + medidas), na mesma ordem;
  - chaves não nulas e únicas;
  - medidas numéricas finitas;
  - mesmo conjunto de chaves nos dois lados (a ordem das linhas não importa);
  - consultas escalares (chaves = []): cardinalidade obrigatória de exatamente 1 linha em cada lado;
  - tolerância por tipo de medida: 'monetaria' = R$ 0,005 absoluto; 'exata' = 1e-9 absoluto sobre
    valores já arredondados pela consulta (contagens, percentuais e notas). Tolerância relativa = 0.
"""
import numpy as np
import pandas as pd

TOL = {'monetaria': 0.005, 'exata': 1e-9}

# contratos das cinco consultas (chaves, {medida: tipo})
CONTRATOS = {
    'Q1': (['mes', 'regiao'], {'receita': 'monetaria'}),
    'Q2': (['categoria'], {'receita': 'monetaria', 'pedidos': 'exata', 'preco_medio': 'monetaria'}),
    'Q3': (['uf'], {'pedidos_entregues': 'exata', 'pct_atraso': 'exata', 'nota_media': 'exata'}),
    'Q4': (['faixa'], {'pedidos': 'exata', 'nota_media': 'exata', 'pct_notas_baixas': 'exata'}),
    'Q5': ([], {'clientes': 'exata', 'recompraram': 'exata', 'taxa_recompra': 'exata'}),
}


def compara(a, b, chaves, medidas):
    """Retorna dict com 'equivalente' (bool), 'motivo' e, quando aplicável, células divergentes."""
    cols = list(chaves) + list(medidas)
    for lado, df in (('A', a), ('B', b)):
        if list(df.columns) != cols:
            return {'equivalente': False, 'motivo': f'colunas fora do contrato em {lado}'}
        if chaves and df[chaves].isna().any().any():
            return {'equivalente': False, 'motivo': f'chave nula em {lado}'}
        if chaves and df.duplicated(chaves).any():
            return {'equivalente': False, 'motivo': f'chave duplicada em {lado}'}
        if not np.isfinite(df[list(medidas)].astype(float).values).all():
            return {'equivalente': False, 'motivo': f'medida não finita em {lado}'}
    a, b = a.copy(), b.copy()
    for df in (a, b):
        for k in chaves:
            df[k] = df[k].astype(str)
    if chaves:
        a = a.sort_values(chaves).reset_index(drop=True)
        b = b.sort_values(chaves).reset_index(drop=True)
        ka, kb = set(map(tuple, a[chaves].values)), set(map(tuple, b[chaves].values))
        if ka != kb:
            return {'equivalente': False, 'motivo': 'conjuntos de chaves diferentes',
                    'so_em_A': len(ka - kb), 'so_em_B': len(kb - ka)}
    elif len(a) != 1 or len(b) != 1:
        return {'equivalente': False, 'motivo': 'cardinalidade escalar inválida (esperada 1 linha)'}
    dif, max_dif = 0, {}
    for m, tipo in medidas.items():
        d = (a[m].astype(float) - b[m].astype(float)).abs()
        dif += int((d > TOL[tipo]).sum())
        max_dif[m] = float(d.max())
    return {'equivalente': dif == 0, 'motivo': 'ok' if dif == 0 else 'medidas divergentes',
            'linhas': len(a), 'celulas_diferentes': dif, 'max_dif': max_dif}
