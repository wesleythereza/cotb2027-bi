"""
Análise de sensibilidade real de Q4 (nota média por atraso e teste de Mann-Whitney)
sobre os CSVs públicos da Olist, comparando:
  (A) População disponível (todos os pedidos entregues e avaliados, 1/1/2017 a 31/8/2018);
  (B) Excluindo respostas em dia civil anterior à entrega (critério do diagnóstico real: 4.236 pedidos);
  (C) Excluindo respostas com timestamp estritamente anterior à entrega (review_answer_timestamp < delivered_customer_date).

Também verifica os hashes SHA-256 dos CSVs usados frente a reexecucao_resultados.json.
Uso: python sensibilidade_q4.py <pasta_csvs_olist> <pasta_de_saida>
"""
import hashlib, json, os, sys
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

CSV_DIR = os.path.abspath(sys.argv[1])
OUT_DIR = os.path.abspath(sys.argv[2])

# 1. Conferir hashes SHA-256 dos CSVs usados
orders_p = os.path.join(CSV_DIR, "olist_orders_dataset.csv")
reviews_p = os.path.join(CSV_DIR, "olist_order_reviews_dataset.csv")
hashes = {}
for fn in sorted(os.listdir(CSV_DIR)):
    if fn.endswith(".csv") and fn != "olist_geolocation_dataset.csv":
        p = os.path.join(CSV_DIR, fn)
        hashes[fn] = hashlib.sha256(open(p, "rb").read()).hexdigest()

# Carregar hashes de referencia da reexecucao
ref_json = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados", "reexecucao_resultados.json")
ref_hashes = json.load(open(ref_json, encoding="utf-8")).get("csv_sha256", {})
hash_match = {k: (hashes.get(k) == v) for k, v in ref_hashes.items()}

# 2. Carregar pedidos e avaliacoes seguindo exatamente a regra R4 e recorte comercial (1/1/2017 a 31/8/2018)
orders = pd.read_csv(orders_p, parse_dates=[
    "order_purchase_timestamp",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
])
reviews = pd.read_csv(reviews_p, parse_dates=[
    "review_creation_date",
    "review_answer_timestamp",
])

# Filtrar recorte comercial de pedidos entregues (mesma regra de Q4 em analise.py / reexecucao.py)
mask_recorte = (
    (orders["order_status"] == "delivered")
    & (orders["order_purchase_timestamp"] >= "2017-01-01")
    & (orders["order_purchase_timestamp"] < "2018-09-01")
    & orders["order_delivered_customer_date"].notna()
    & orders["order_estimated_delivery_date"].notna()
)
ord_del = orders.loc[mask_recorte, [
    "order_id", "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"
]].copy()

# Atraso em dias civis (mesma definicao de analise.py: DATE(delivered) - DATE(estimated))
ord_del["dias_atraso"] = (
    ord_del["order_delivered_customer_date"].dt.normalize()
    - ord_del["order_estimated_delivery_date"].dt.normalize()
).dt.days
ord_del["atrasado"] = ord_del["dias_atraso"] > 0

def eval_population(df_ord, df_rev, mode):
    """
    mode:
      'disponivel': seleciona ultima resposta disponivel por pedido (R4) sem filtro temporal
      'pos_entrega_dia': filtra respostas com data civil >= data civil da entrega antes de R4
      'pos_entrega_ts': filtra respostas com timestamp >= timestamp da entrega antes de R4
    """
    m = df_rev.merge(df_ord[["order_id", "order_delivered_customer_date"]], on="order_id", how="inner")
    if mode == "pos_entrega_dia":
        m = m[m["review_answer_timestamp"].dt.normalize() >= m["order_delivered_customer_date"].dt.normalize()]
    elif mode == "pos_entrega_ts":
        m = m[m["review_answer_timestamp"] >= m["order_delivered_customer_date"]]
    # R4: ultima resposta disponivel (arg_max por review_answer_timestamp, desempate por review_id)
    m = m.sort_values(["order_id", "review_answer_timestamp", "review_id"]).drop_duplicates("order_id", keep="last")
    j = df_ord.merge(m[["order_id", "review_score", "review_answer_timestamp"]], on="order_id", how="inner")
    no_prazo = j.loc[~j["atrasado"], "review_score"].to_numpy()
    atrasado = j.loc[j["atrasado"], "review_score"].to_numpy()
    u_stat, p_val = mannwhitneyu(no_prazo, atrasado, alternative="two-sided")
    n1, n2 = len(no_prazo), len(atrasado)
    # rank-bisserial correlation r = 2*U/(n1*n2) - 1 (positivo quando no_prazo > atrasado)
    r_rb = (2.0 * u_stat) / (n1 * n2) - 1.0
    # Faixa 8-14 dias de atraso
    f_8_14 = j[(j["dias_atraso"] >= 8) & (j["dias_atraso"] <= 14)]
    pct_12_prazo = float((j.loc[~j["atrasado"], "review_score"] <= 2).mean() * 100.0)
    pct_12_8_14 = float((f_8_14["review_score"] <= 2).mean() * 100.0) if len(f_8_14) else None
    return {
        "n_total": int(len(j)),
        "n_no_prazo": int(n1),
        "n_atrasado": int(n2),
        "media_geral": round(float(j["review_score"].mean()), 4),
        "media_no_prazo": round(float(no_prazo.mean()), 4),
        "media_atrasado": round(float(atrasado.mean()), 4),
        "diff_medias": round(float(no_prazo.mean() - atrasado.mean()), 4),
        "mann_whitney_U": float(u_stat),
        "p_value": float(p_val),
        "rank_bisserial": round(float(r_rb), 4),
        "pct_notas_1_2_no_prazo": round(pct_12_prazo, 2),
        "pct_notas_1_2_atraso_8_14": round(pct_12_8_14, 2) if pct_12_8_14 is not None else None,
        "n_atraso_8_14": int(len(f_8_14)),
    }

# Contar quantos pedidos do recorte tem ultima resposta anterior a entrega (dia civil vs timestamp estrito)
m_all = reviews.merge(ord_del[["order_id", "order_delivered_customer_date", "atrasado"]], on="order_id", how="inner")
m_r4 = m_all.sort_values(["order_id", "review_answer_timestamp", "review_id"]).drop_duplicates("order_id", keep="last")
pre_dia = m_r4["review_answer_timestamp"].dt.normalize() < m_r4["order_delivered_customer_date"].dt.normalize()
pre_ts = m_r4["review_answer_timestamp"] < m_r4["order_delivered_customer_date"]

res = {
    "csv_hashes_match_reexecucao": all(hash_match.values()) and len(hash_match) == 8,
    "hash_match_detail": hash_match,
    "n_reviews_csv": int(len(reviews)),
    "diagnostico_recorte_q4": {
        "n_pre_entrega_dia_civil": int(pre_dia.sum()),
        "pct_atrasados_entre_pre_dia": round(float(m_r4.loc[pre_dia, "atrasado"].mean() * 100.0), 2),
        "media_nota_pre_dia": round(float(m_r4.loc[pre_dia, "review_score"].mean()), 4),
        "n_pre_entrega_timestamp_estrito": int(pre_ts.sum()),
        "pct_atrasados_entre_pre_ts": round(float(m_r4.loc[pre_ts, "atrasado"].mean() * 100.0), 2),
        "media_nota_pre_ts": round(float(m_r4.loc[pre_ts, "review_score"].mean()), 4),
    },
    "populacao_disponivel": eval_population(ord_del, reviews, "disponivel"),
    "filtro_pos_entrega_dia_civil": eval_population(ord_del, reviews, "pos_entrega_dia"),
    "filtro_pos_entrega_timestamp_estrito": eval_population(ord_del, reviews, "pos_entrega_ts"),
}

os.makedirs(OUT_DIR, exist_ok=True)
out_p = os.path.join(OUT_DIR, "sensibilidade_q4.json")
json.dump(res, open(out_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(res, ensure_ascii=False, indent=2))
