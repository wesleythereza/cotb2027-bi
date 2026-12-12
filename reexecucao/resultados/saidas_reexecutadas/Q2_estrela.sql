SELECT p.categoria, round(sum(f.valor_item), 2) AS receita,
       count(DISTINCT f.id_pedido) AS pedidos, round(avg(f.valor_item), 2) AS preco_medio
FROM dw.fato_vendas f
JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
JOIN dw.dim_produto p ON p.sk_produto = f.sk_produto
WHERE f.status_pedido NOT IN ('canceled','unavailable') AND t.data BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1 ORDER BY receita DESC LIMIT 10;
