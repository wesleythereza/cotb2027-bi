WITH rv AS (SELECT order_id, arg_max(review_score, review_answer_timestamp) AS nota
            FROM stg.reviews GROUP BY order_id)
SELECT upper(trim(c.customer_state)) AS uf, count(*) AS pedidos_entregues,
       round(100.0 * avg(CASE WHEN CAST(o.order_delivered_customer_date AS DATE)
                               > CAST(o.order_estimated_delivery_date AS DATE) THEN 1 ELSE 0 END), 1) AS pct_atraso,
       round(avg(rv.nota), 2) AS nota_media
FROM stg.orders o
JOIN stg.customers c ON c.customer_id = o.customer_id
LEFT JOIN rv ON rv.order_id = o.order_id
WHERE o.order_delivered_customer_date IS NOT NULL
  AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1 ORDER BY pct_atraso DESC;
