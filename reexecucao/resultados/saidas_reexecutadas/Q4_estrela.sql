SELECT CASE WHEN f.atraso_dias <= 0 THEN '1. no prazo' WHEN f.atraso_dias <= 3 THEN '2. 1 a 3 dias'
     WHEN f.atraso_dias <= 7 THEN '3. 4 a 7 dias' WHEN f.atraso_dias <= 14 THEN '4. 8 a 14 dias' ELSE '5. mais de 14 dias' END AS faixa, count(*) AS pedidos,
       round(avg(f.nota_avaliacao), 2) AS nota_media,
       round(100.0 * avg(CASE WHEN f.nota_avaliacao <= 2 THEN 1 ELSE 0 END), 1) AS pct_notas_baixas
FROM dw.fato_pedidos f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
WHERE f.entregue AND f.nota_avaliacao IS NOT NULL AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1 ORDER BY 1;
