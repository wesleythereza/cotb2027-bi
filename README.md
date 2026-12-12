# Material complementar — Beyond Total Reconciliation: Analytic Contract and Key-Based Verification in an E-Commerce Data Warehouse

Pacote anônimo que acompanha o artigo submetido ao XVIII Computer on the Beach (COTB 2027). Reúne resultados históricos documentados e permite reproduzir as análises, tabelas e figuras descritas no manuscrito.

## Conteúdo

| Pasta/arquivo | O que contém | Nível de evidência no artigo |
|---|---|---|
| `codigo_original/` | `etl.py` e `analise.py` da execução original, sem edição | — |
| `resultados_originais/` | saídas preservadas da execução original (consultas, SQL, série, previsões, JSON de carga e análise) | [D] |
| `validation/` | recálculos a partir das saídas exportadas e reavaliação da previsão em seis origens | [R] / [X] |
| `validate_forecast.py`, `audit_exports.py`, `test_semantics.py` | scripts da previsão, dos recálculos e do ensaio sintético (GO → SP) | [R] / [X] |
| `reexecucao/reexecucao.py` | reexecução integral sobre os CSVs públicos e todas as verificações adicionais | [X] |
| `reexecucao/sensibilidade_q4.py` | análise real de sensibilidade de Q4 e Mann–Whitney ao filtro pós-entrega (dia civil e timestamp estrito) sobre os CSVs públicos | [X] |
| `reexecucao/resultados/` | resultados da reexecução, granularidade, comparações por chave, bateria de 6 comparadores, ilustração sintética Q4, sensibilidade real de Q4, benchmark (duas rodadas) e Figura 2 | [X] |
| `MANIFEST_SHA256.json` | hashes SHA-256 de todos os arquivos do pacote | — |

## Dados

Os CSVs não são redistribuídos. Baixe o *Brazilian E-Commerce Public Dataset by Olist* em
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (licença CC BY-NC-SA 4.0) e extraia os oito arquivos
usados (todos exceto `olist_geolocation_dataset.csv`) em uma pasta, por exemplo `dados/`.
A versão usada na reexecução (obtida em 19/10/2026) está identificada pelos SHA-256 em
`reexecucao/resultados/reexecucao_resultados.json` (`csv_sha256`). Essa versão tem 99.224 avaliações; a execução
original usou um arquivo com 100.000 avaliações, o que explica as diferenças nos indicadores baseados em avaliações.

## Execução

Python 3.12+ e as dependências listadas em `requirements.txt` (`duckdb`, `pandas`, `numpy`, `scipy`,
`statsmodels`, `matplotlib`). Observação: `requirements.txt` fixa as versões do ambiente Windows da previsão (`pandas 3.0.6`, `numpy 2.5.4`); a reexecução integral, a bateria de comparadores e a sensibilidade real de Q4 reproduzem igualmente em `Python 3.12+` / `pandas 3.0+` (testado também em Linux com `pandas 3.0.5` e `3.1.2`).

```text
python reexecucao/reexecucao.py dados/ saida/         # ETL + análise originais, comparações por chave, testes, benchmark
python reexecucao/sensibilidade_q4.py dados/ saida/   # sensibilidade real de Q4 e Mann-Whitney (dia civil e timestamp)
python validate_forecast.py                           # previsão: teste final e seis origens
python reexecucao/teste_elegibilidade_q4.py saida/    # ilustração sintética de elegibilidade temporal (3 pedidos)
python test_semantics.py                              # ensaio sintético de semântica geográfica e de rótulos
python reexecucao/bateria_comparadores.py saida/      # 14 casos x 6 comparadores (padrão e configurados)
python reexecucao/granularidade.py saida/             # efeito do endereço por UF, município e CEP; recompra por identidade
python reexecucao/figura_mae_origens.py               # Figura 2 (MAE por origem)
```

`reexecucao.py` executa o código original em `saida/work/` (o ETL apaga e recria o banco DuckDB nessa pasta) e grava
`reexecucao_resultados.json`, as comparações `Q1_compra_vs_atual.csv` e `Q3_compra_vs_atual.csv` e os 30 tempos
individuais por consulta em ordem aleatória. Os tempos dependem do ambiente (duas execuções completas estão em `resultados/`); as demais saídas analíticas são determinísticas.

Em `granularidade.json`, clientes recorrentes, pedidos e valor reatribuídos usam pedidos válidos do recorte comercial; as unidades com contagem diferente usam pedidos entregues no período; município e CEP são comparados como registrados na origem.

## Verificações implementadas

1. Reexecução do código original e comparação, por chave, com as saídas preservadas.
2. Comparação origem × modelo dimensional nas cinco consultas (Q1–Q5) com o comparador por contrato de `reexecucao/contrato.py` (colunas declaradas, chaves únicas e não nulas, medidas finitas, mesmo conjunto de chaves; R$ 0,005 em valores e tolerância absoluta de 1e-9 em contagens, percentuais e notas já arredondados). O mesmo módulo é usado na bateria de 14 casos.
3. Quantificação do efeito do endereço mais recente (dimensão tipo 1) por UF, município e CEP (`granularidade.py`) e correção via `JOIN` com a tabela auxiliar `dw.local_compra`.
4. Chaves nulas, órfãos por `NOT EXISTS`, chaves naturais duplicadas, empates de avaliação e consistência de datas, além da análise real de sensibilidade de Q4 ao filtro pós-entrega (`sensibilidade_q4.py`). Observação: na Olist, `review_creation_date` é a data de envio da pesquisa (emitida na data estimada de entrega); a resposta é `review_answer_timestamp`.
5. Bateria determinística de 14 propriedades para seis comparadores (`bateria_comparadores.py`): rotina legada (`numpy.allclose`, 5/14), `assert_frame_equal(check_like=True)` padrão (9/14), `SQL EXCEPT ALL` padrão (11/14), `assert_frame_equal` configurado com ordenação por chave e `rtol=0, atol=0.005` (12/14), `SQL EXCEPT ALL` com `ROUND(valor, 2)` (12/14) e comparador por contrato (14/14).
6. Benchmark com ordem aleatória, três aquecimentos, 30 execuções por consulta e IC de 95% da razão de medianas por bootstrap.

## Ambientes de execução e rastreabilidade por tabela

* **Reexecução e benchmarks (`reexecucao_resultados.json` e `reexecucao_resultados_execucao2.json`):** executados em Linux (`Python 3.13.16`, `DuckDB 1.5.6`, `pandas 3.0.5`, `numpy 2.5.3`, 2 vCPUs). Os tempos da Tabela 4 do artigo provêm da rodada 1 (`reexecucao_resultados.json`); a rodada 2 (`reexecucao_resultados_execucao2.json`) serve como checagem de variabilidade entre execuções.
* **Previsão (`validation/forecast_validation.json` e `rolling_predictions.csv`):** gerados em Windows com `pandas 3.0.6` e `numpy 2.5.4` (versões fixadas em `requirements.txt`). **Nota de plataforma:** na reexecução em Linux com versões distintas do otimizador do `statsmodels`, a origem 56 migra de Holt amortecido para SES (alterando a contagem de vitórias de 2 Holt para 1 Holt + 1 SES e o MAE médio de Holt de 63,0 para 63,2 mil), o que reforça a instabilidade do ranking reportada na Seção 4.3.
* **Mapeamento de tabelas e figuras do artigo:**
  * Tabela 2 (granularidade UF, `customer_city` bruto e prefixo CEP): `reexecucao/granularidade.py` → `reexecucao/resultados/granularidade.json`.
  * Tabela 3 (qualidade) e Tabela 4 (benchmark com tabela auxiliar `dw.local_compra`): `reexecucao/reexecucao.py` → `reexecucao/resultados/reexecucao_resultados.json`.
  * Bateria de 14 propriedades (6 comparadores: padrão e configurados): `reexecucao/bateria_comparadores.py` → `reexecucao/resultados/bateria_comparadores.{json,csv}`.
  * Sensibilidade real de Q4 e Mann–Whitney ao filtro pós-entrega: `reexecucao/sensibilidade_q4.py` → `reexecucao/resultados/sensibilidade_q4.json`; ilustração sintética em `reexecucao/teste_elegibilidade_q4.py`.
  * Figura 2 e Tabela 5 (previsão em 6 origens + teste final): `validate_forecast.py` → `validation/forecast_validation.json` e `reexecucao/figura_mae_origens.py`.
* **Ressalvas de proveniência:** os resultados de SCD Tipo 2 (`[D]`) e a execução histórica com `100.000` avaliações (`resultados_originais/`) são evidências documentadas da execução original e não são reexecutados a partir dos 8 CSVs brutos neste pacote. O ensaio de `test_semantics.py` e a ilustração de Q4 (`teste_elegibilidade_q4.py`) são sintéticos e isolam os mecanismos descritos no artigo.
