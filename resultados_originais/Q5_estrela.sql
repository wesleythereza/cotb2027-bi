WITH p AS (SELECT f.sk_cliente, count(*) AS n
           FROM dw.fato_pedidos f JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
           WHERE f.status_pedido NOT IN ('canceled','unavailable') AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
           GROUP BY 1)
SELECT count(*) AS clientes, sum(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS recompraram,
       round(100.0 * avg(CASE WHEN n > 1 THEN 1 ELSE 0 END), 2) AS taxa_recompra
FROM p;
