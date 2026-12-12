SELECT date_trunc('month', t.data) AS mes, c.regiao, round(sum(f.valor_item), 2) AS receita
FROM dw.fato_vendas f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_cliente c ON c.sk_cliente = f.sk_cliente
WHERE f.status_pedido NOT IN ('canceled','unavailable') AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1, 2 ORDER BY 1, 2;
