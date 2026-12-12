WITH p AS (SELECT c.customer_unique_id, count(DISTINCT o.order_id) AS n
           FROM stg.orders o JOIN stg.customers c ON c.customer_id = o.customer_id
           WHERE o.order_status NOT IN ('canceled','unavailable')
             AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
           GROUP BY 1)
SELECT count(*) AS clientes, sum(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS recompraram,
       round(100.0 * avg(CASE WHEN n > 1 THEN 1 ELSE 0 END), 2) AS taxa_recompra
FROM p;
