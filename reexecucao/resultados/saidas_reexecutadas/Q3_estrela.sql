SELECT c.uf, count(*) AS pedidos_entregues,
       round(100.0 * avg(CASE WHEN f.com_atraso THEN 1 ELSE 0 END), 1) AS pct_atraso,
       round(avg(f.nota_avaliacao), 2) AS nota_media
FROM dw.fato_pedidos f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_cliente c ON c.sk_cliente = f.sk_cliente
WHERE f.entregue AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1 ORDER BY pct_atraso DESC;
