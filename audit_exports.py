"""Recompute metrics from supplied exports; does not reproduce the raw-data ETL."""
from pathlib import Path
import csv,json,math
ROOT=Path(__file__).resolve().parent
R=ROOT/'resultados_originais'
def rows(name):
    with (R/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
s=rows('serie_semanal.csv');p=rows('previsoes.csv');ci=rows('previsao_intervalo.csv')
j=json.loads((R/'analise_resultados.json').read_text(encoding='utf-8'))
y=[float(r['real']) for r in s[-12:]]
out={}
for name in list(p[0])[1:]:
    yh=[float(r[name]) for r in p];e=[a-b for a,b in zip(y,yh)]
    out[name]={'MAE':sum(abs(v) for v in e)/12,'RMSE':math.sqrt(sum(v*v for v in e)/12),'MAPE':100*sum(abs(v/a) for v,a in zip(e,y))/12}
for name,m in out.items():
    for metric,value in m.items():
        precision=1 if metric=='MAPE' else 0
        assert round(value,precision)==j['previsao']['metricas'][name][metric]
assert len(s)==86 and len(p)==12
assert sum(int(r['pedidos']) for r in rows('Q4.csv'))==96204
assert sum(int(r['pedidos']) for r in rows('Q4.csv')[1:])==6532
effect=1-2*j['diagnostico']['mann_whitney_U']/(6532*89672)
coverage=sum(float(r['p05'])<=a<=float(r['p95']) for r,a in zip(ci,y))/12
print(json.dumps({'metrics':out,'rank_biserial':effect,'interval_coverage':coverage,'mean_interval_width':sum(float(r['p95'])-float(r['p05']) for r in ci)/12},ensure_ascii=False,indent=2))
