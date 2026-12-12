SELECT coalesce(p.product_category_name, 'sem_categoria') AS categoria,
       round(sum(i.price), 2) AS receita, count(DISTINCT i.order_id) AS pedidos,
       round(avg(i.price), 2) AS preco_medio
FROM stg.order_items i
JOIN stg.orders o ON o.order_id = i.order_id
JOIN stg.products p ON p.product_id = i.product_id
WHERE o.order_status NOT IN ('canceled','unavailable')
  AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1 ORDER BY receita DESC LIMIT 10;
