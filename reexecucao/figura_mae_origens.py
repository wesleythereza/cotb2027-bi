"""Gera a Figura 1 do artigo (MAE por origem e no teste final) a partir de validation/."""
import json, os, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
B = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
mo = json.load(open(os.path.join(B, 'validation', 'forecast_validation.json')))['metrics_by_origin']
ho = json.load(open(os.path.join(B, 'validation', 'audit_exports.json')))['forecast_recalculated']
names = {'Ingênuo': 'Último valor', 'Média de 4 semanas': 'Média de 4 semanas', 'SES': 'SES', 'Holt amortecido': 'Holt amortecido', 'ARIMA(1,1,1)': 'ARIMA(1,1,1)'}
hmap = {'Ingênuo': 'Ingênuo (último valor)', 'Média de 4 semanas': 'Média móvel (4 semanas)', 'SES': 'Suavização exponencial simples', 'Holt amortecido': 'Holt amortecido', 'ARIMA(1,1,1)': 'ARIMA(1,1,1)'}
orig = ['40', '44', '48', '52', '56', '60']; x = list(range(7)); lab = ['40', '44', '48*', '52†', '56', '60', '74\n(teste final)']
st = {'Ingênuo': ('o', '-', '#000000'), 'Média de 4 semanas': ('s', '-', '#000000'), 'SES': ('^', ':', '#555555'), 'Holt amortecido': ('D', '--', '#555555'), 'ARIMA(1,1,1)': ('v', '-.', '#000000')}
fig, ax = plt.subplots(figsize=(6.4, 2.6), dpi=300)
for m, (mk, ls, c) in st.items():
    y = [mo[o][m]['MAE'] / 1000 for o in orig] + [ho[hmap[m]]['MAE'] / 1000]
    ax.plot(x, y, marker=mk, ls=ls, color=c, lw=1.2 if m != 'Média de 4 semanas' else 2.0, ms=5, label=names[m], mfc='white' if m in ('SES', 'Holt amortecido') else c)
ax.axvline(5.5, color='#999999', lw=0.8)
ax.set_xticks(x); ax.set_xticklabels(lab, fontsize=9); ax.set_ylabel('MAE (R$ mil)', fontsize=9)
ax.set_xlabel('Origem (semanas de treino)', fontsize=9); ax.tick_params(labelsize=9)
ax.grid(axis='y', lw=0.4, color='#dddddd'); ax.spines[['top', 'right']].set_visible(False)
ax.legend(fontsize=8, ncol=5, frameon=False, loc='lower center', bbox_to_anchor=(0.5, 1.0), handlelength=2.2, columnspacing=1.0)
fig.tight_layout(); fig.savefig(os.path.join(B, 'reexecucao', 'resultados', 'figura2_mae_origens.png'))
