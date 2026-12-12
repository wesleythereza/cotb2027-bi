# Material complementar — validade semântica de indicadores em uma arquitetura de BI (dados Olist)

Pacote anônimo que acompanha o artigo. Reúne resultados históricos documentados e permite reproduzir as análises descritas na seção de rastreabilidade.

## Conteúdo

| Pasta/arquivo | O que contém | Nível de evidência no artigo |
|---|---|---|
| `codigo_original/` | `etl.py` e `analise.py` da execução original, sem edição | — |
| `resultados_originais/` | saídas preservadas da execução original (consultas, SQL, série, previsões, JSON de carga e análise) | [D] |
| `validation/` | recálculos a partir das saídas exportadas e reavaliação da previsão em seis origens | [R] / [X] |
| `validate_forecast.py`, `audit_exports.py`, `test_semantics.py` | scripts da previsão, dos recálculos e do ensaio sintético (GO → SP) | [R] / [X] |
| `reexecucao/reexecucao.py` | reexecução integral sobre os CSVs públicos e todas as verificações adicionais | [X] |
| `reexecucao/resultados/` | resultados da reexecução, granularidade, comparações por chave, tempos individuais do benchmark (duas execuções) e Figura 2 | [X] |
| `MANIFEST_SHA256.json` | hashes de todos os arquivos do pacote | — |

## Dados

Os CSVs não são redistribuídos. Baixe o *Brazilian E-Commerce Public Dataset by Olist* em
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (licença CC BY-NC-SA 4.0) e extraia os oito arquivos
usados (todos exceto `olist_geolocation_dataset.csv`) em uma pasta, por exemplo `dados/`.
A versão usada na reexecução (obtida em 19/10/2026) está identificada pelos SHA-256 em
`reexecucao/resultados/reexecucao_resultados.json` (`csv_sha256`). Essa versão tem 99.224 avaliações; a execução
original usou um arquivo com 100.000 avaliações, o que explica as diferenças nos indicadores baseados em avaliações.

## Execução

Python 3.12+ e as dependências de `requirements.txt` (para a reexecução: `duckdb`, `pandas`, `numpy`, `scipy`,
`statsmodels`, `matplotlib`).

```text
python reexecucao/reexecucao.py dados/ saida/        # ETL + análise originais, comparações por chave, testes, benchmark
python validate_forecast.py                          # previsão: teste final e seis origens
python reexecucao/teste_elegibilidade_q4.py saida/    # elegibilidade temporal em três pedidos sintéticos
python test_semantics.py                             # ensaio sintético de semântica geográfica e de rótulos
python reexecucao/bateria_comparadores.py saida/      # 14 casos: comparador original x comparador por chave
python reexecucao/granularidade.py saida/             # efeito do endereço por UF, município e CEP; recompra por identidade
python reexecucao/figura_mae_origens.py              # Figura 2 (MAE por origem)
```

`reexecucao.py` executa o código original em `saida/work/` (o ETL apaga e recria o banco DuckDB nessa pasta) e grava
`reexecucao_resultados.json`, as comparações `Q1_compra_vs_atual.csv` e `Q3_compra_vs_atual.csv` e os 30 tempos
individuais por consulta em ordem aleatória. Os tempos dependem do ambiente (duas execuções completas estão em `resultados/`); as demais saídas são determinísticas.

Em `granularidade.json`, clientes recorrentes, pedidos e valor reatribuídos usam pedidos válidos do recorte comercial; as unidades com contagem diferente usam pedidos entregues no período; município e CEP são comparados como registrados na origem.

## Verificações implementadas

1. Reexecução do código original e comparação, por chave, com as saídas preservadas.
2. Comparação origem × modelo dimensional nas cinco consultas (Q1–Q5) com o comparador por contrato de `reexecucao/contrato.py` (colunas declaradas, chaves únicas e não nulas, medidas finitas, mesmo conjunto de chaves; R$ 0,005 em valores e tolerância absoluta de 1e-9 em contagens, percentuais e notas já arredondados). O mesmo módulo é usado na bateria de 14 casos.
3. Quantificação do efeito do endereço mais recente (dimensão tipo 1) por UF, município e CEP (`granularidade.py`) e correção pela UF registrada na transação.
4. Chaves nulas, órfãos por NOT EXISTS, chaves naturais duplicadas, empates de avaliação e consistência de datas. Observação: na Olist, `review_creation_date` é a data de envio da pesquisa; a resposta é `review_answer_timestamp`, usada no teste de avaliação respondida antes da entrega.
5. Bateria de 14 casos determinísticos para os comparadores (`bateria_comparadores.py`): 3 válidos e 11 violações.
6. Benchmark com ordem aleatória, três aquecimentos, 30 execuções por consulta e IC de 95% da razão de medianas por bootstrap.

## Limitações conhecidas

O ensaio de `test_semantics.py` é sintético e serve apenas para isolar o mecanismo. O benchmark caracteriza um ambiente
de nuvem com 2 vCPUs, sem concorrência. Os resultados de previsão usam a série semanal, idêntica na execução original e
na reexecução.
## Ambientes de execução e rastreabilidade por tabela (v2)

* **Reexecução e benchmarks (`reexecucao_resultados.json` e `reexecucao_resultados_execucao2.json`):** executados em Linux (`Python 3.13.16`, `DuckDB 1.5.6`, `pandas 3.0.5`, `numpy 2.5.3`, 2 vCPUs). Os tempos da Tabela 4 do artigo provêm da rodada 1 (`reexecucao_resultados.json`); a rodada 2 (`reexecucao_resultados_execucao2.json`) serve como checagem de variabilidade entre execuções.
* **Previsão (`validation/forecast_validation.json` e `rolling_predictions.csv`):** gerados em Windows com `pandas 3.0.6` e `numpy 2.5.4` (versões fixadas em `requirements.txt`).
* **Mapeamento de tabelas e figuras do artigo:**
  * Tabela 2 (granularidade UF, `customer_city` bruto e prefixo CEP): `reexecucao/granularidade.py` → `reexecucao/resultados/granularidade.json`.
  * Tabela 3 (qualidade) e Tabela 4 (benchmark com tabela auxiliar `dw.local_compra`): `reexecucao/reexecucao.py` → `reexecucao/resultados/reexecucao_resultados.json`.
  * Bateria de 14 casos (3 válidos, 11 violações, incluindo fronteira `R$ 0,006` e cardinalidade escalar de Q5): `reexecucao/bateria_comparadores.py` → `reexecucao/resultados/bateria_comparadores.{json,csv}`.
  * Contraexemplo de elegibilidade temporal de Q4: `reexecucao/teste_elegibilidade_q4.py` → `reexecucao/resultados/teste_elegibilidade_q4.json`.
  * Figura 2 e Tabela 5 (previsão em 6 origens + teste final): `validate_forecast.py` → `validation/forecast_validation.json` e `reexecucao/figura_mae_origens.py`.
* **Ressalvas de proveniência:** os resultados de SCD Tipo 2 (`[D]`) e a execução histórica com `100.000` avaliações (`resultados_originais/`) são evidências documentadas da execução original e não são reexecutados a partir dos 8 CSVs brutos neste pacote.
