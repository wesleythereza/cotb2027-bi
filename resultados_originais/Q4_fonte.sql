WITH rv AS (SELECT order_id, arg_max(review_score, review_answer_timestamp) AS nota
            FROM stg.reviews GROUP BY order_id),
b AS (SELECT o.order_id,
             date_diff('day', CAST(o.order_estimated_delivery_date AS DATE),
                              CAST(o.order_delivered_customer_date AS DATE)) AS atraso
      FROM stg.orders o
      WHERE o.order_delivered_customer_date IS NOT NULL
        AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31')
SELECT CASE WHEN b.atraso <= 0 THEN '1. no prazo' WHEN b.atraso <= 3 THEN '2. 1 a 3 dias'
     WHEN b.atraso <= 7 THEN '3. 4 a 7 dias' WHEN b.atraso <= 14 THEN '4. 8 a 14 dias' ELSE '5. mais de 14 dias' END AS faixa, count(*) AS pedidos,
       round(avg(rv.nota), 2) AS nota_media,
       round(100.0 * avg(CASE WHEN rv.nota <= 2 THEN 1 ELSE 0 END), 1) AS pct_notas_baixas
FROM b JOIN rv ON rv.order_id = b.order_id
GROUP BY 1 ORDER BY 1;
