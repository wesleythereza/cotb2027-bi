from pathlib import Path
import sys,json,warnings,platform
ROOT=Path(__file__).resolve().parent
if (ROOT/'deps').exists():sys.path.insert(0,str(ROOT/'deps'))
import numpy as np,pandas as pd,statsmodels,scipy
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.arima.model import ARIMA
R=ROOT/'artifact/ProvaDeConceito_BI_Olist/resultados'
if not R.exists():R=ROOT/'resultados_originais'
OUT=ROOT/'validation';OUT.mkdir(exist_ok=True)
w=pd.read_csv(R/'serie_semanal.csv',index_col=0,parse_dates=True)['real'].asfreq('W-MON')
assert len(w)==86 and not w.isna().any() and (w>0).all()
def forecasts(tr,h):
    with warnings.catch_warnings(record=True) as alerts:
        warnings.simplefilter('always')
        ar=ARIMA(tr,order=(1,1,1)).fit()
        pred={'Ingênuo':np.repeat(tr.iloc[-1],h),'Média de 4 semanas':np.repeat(tr.iloc[-4:].mean(),h),
            'Holt amortecido':ExponentialSmoothing(tr,trend='add',damped_trend=True,seasonal=None).fit(optimized=True).forecast(h).values,
            'SES':ExponentialSmoothing(tr,trend=None,seasonal=None).fit(optimized=True).forecast(h).values,
            'ARIMA(1,1,1)':ar.forecast(h).values}
    return pred,ar,[str(a.message) for a in alerts]
def metrics(y,p):
    e=np.array(y)-np.array(p)
    return {'MAE':float(np.abs(e).mean()),'RMSE':float(np.sqrt((e**2).mean())),'MAPE':float((np.abs(e/np.array(y))).mean()*100)}
pred,ar,alerts=forecasts(w.iloc[:74],12)
original=pd.read_csv(R/'previsoes.csv',index_col=0,parse_dates=True)
original_names=['Ingênuo (último valor)','Média móvel (4 semanas)','Holt amortecido','Suavização exponencial simples','ARIMA(1,1,1)']
refit={k:{**metrics(w.iloc[74:],v),'max_abs_difference_export':float(np.max(np.abs(v-original[col].values)))} for (k,v),col in zip(pred.items(),original_names)}
recs=[];all_alerts=[]
# Six expanding training windows wholly before the final holdout.
for cutoff in [40,44,48,52,56,60]:
    ps,model,ws=forecasts(w.iloc[:cutoff],12)
    all_alerts.extend({'cutoff':cutoff,'warning':s} for s in ws)
    for name,p in ps.items():
        for h,(y,yh) in enumerate(zip(w.iloc[cutoff:cutoff+12].values,p),1):
            recs.append({'training_weeks':cutoff,'origin':str(w.index[cutoff-1].date()),'horizon':h,'week':str(w.index[cutoff+h-1].date()),'model':name,'observed':y,'predicted':yh})
df=pd.DataFrame(recs);df.to_csv(OUT/'rolling_predictions.csv',index=False)
summary={name:metrics(g.observed,g.predicted) for name,g in df.groupby('model')}
origins={str(cut):{name:metrics(g.observed,g.predicted) for name,g in sub.groupby('model')} for cut,sub in df.groupby('training_weeks')}
result={'versions':{'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'pandas':pd.__version__,'statsmodels':statsmodels.__version__,'scipy':scipy.__version__},
 'holdout_refit':refit,'holdout_warnings':alerts,'rolling_design':{'cutoffs':[40,44,48,52,56,60],'horizon':12,'pairs_per_model':72,'overlapping':True,'last_observation':str(w.index[71].date())},'rolling_metrics':summary,'metrics_by_origin':origins,'rolling_warnings':all_alerts}
(OUT/'forecast_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result[k] for k in ['holdout_refit','rolling_design','rolling_metrics','holdout_warnings','rolling_warnings']},ensure_ascii=False,indent=2))
