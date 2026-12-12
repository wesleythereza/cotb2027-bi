"""
Teste independente de elegibilidade temporal para Q4 (contraexemplo P1).

Demonstra a diferença entre:
  (a) equivalência entre duas implementações (origem vs. DW) que aplicam a mesma regra de última nota;
  (b) invariante independente sobre eventos de origem (exigir resposta estritamente posterior à entrega).

Uso: python reexecucao/teste_elegibilidade_q4.py <pasta_de_saida>
Grava teste_elegibilidade_q4.json.
"""
import json, os, sys
from datetime import datetime

OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")
os.makedirs(OUT, exist_ok=True)

# Fixture sintética com 3 pedidos entregues:
# - P1: resposta anterior à entrega (mesmo dia, 2h antes)
# - P2: resposta posterior à entrega
# - P3: duas avaliações (uma anterior, uma posterior à entrega)
EVENTOS = [
    {"pedido": "P1", "entrega": "2018-05-10 14:00:00", "avaliacoes": [("2018-05-10 12:00:00", 1)]},
    {"pedido": "P2", "entrega": "2018-05-10 14:00:00", "avaliacoes": [("2018-05-11 09:00:00", 5)]},
    {"pedido": "P3", "entrega": "2018-05-10 14:00:00", "avaliacoes": [("2018-05-09 18:00:00", 2), ("2018-05-12 10:00:00", 4)]},
]

def ts(s):
    return datetime.fromisoformat(s)

def ultima_disponivel(eventos):
    out = {}
    for e in eventos:
        ult = max(e["avaliacoes"], key=lambda x: ts(x[0]))
        out[e["pedido"]] = {"ts_resp": ult[0], "nota": ult[1], "entrega": e["entrega"]}
    return out

def ultima_pos_entrega(eventos):
    out = {}
    for e in eventos:
        elegiveis = [a for a in e["avaliacoes"] if ts(a[0]) > ts(e["entrega"])]
        if elegiveis:
            ult = max(elegiveis, key=lambda x: ts(x[0]))
            out[e["pedido"]] = {"ts_resp": ult[0], "nota": ult[1], "entrega": e["entrega"]}
    return out

def verifica_invariante_pos_entrega(selecionados):
    violacoes = [p for p, d in selecionados.items() if ts(d["ts_resp"]) <= ts(d["entrega"])]
    return {"passou": len(violacoes) == 0, "violacoes": violacoes}

orig_disponivel = ultima_disponivel(EVENTOS)
dw_disponivel = ultima_disponivel(EVENTOS)
pos_entrega = ultima_pos_entrega(EVENTOS)

inv_disponivel = verifica_invariante_pos_entrega(dw_disponivel)
inv_pos_entrega = verifica_invariante_pos_entrega(pos_entrega)

assert orig_disponivel == dw_disponivel
assert not inv_disponivel["passou"] and inv_disponivel["violacoes"] == ["P1"]
assert inv_pos_entrega["passou"] and list(pos_entrega.keys()) == ["P2", "P3"]
assert pos_entrega["P3"]["nota"] == 4

res = {
    "fixture_is_synthetic": True,
    "equivalencia_origem_vs_dw_disponivel": orig_disponivel == dw_disponivel,
    "media_disponivel": round(sum(d["nota"] for d in dw_disponivel.values()) / len(dw_disponivel), 4),
    "invariante_pos_entrega_sobre_disponivel": inv_disponivel,
    "pedidos_elegiveis_pos_entrega": list(pos_entrega.keys()),
    "media_pos_entrega": round(sum(d["nota"] for d in pos_entrega.values()) / len(pos_entrega), 4),
    "invariante_pos_entrega_sobre_filtrada": inv_pos_entrega,
}
with open(os.path.join(OUT, "teste_elegibilidade_q4.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print(json.dumps(res, ensure_ascii=False, indent=2))
