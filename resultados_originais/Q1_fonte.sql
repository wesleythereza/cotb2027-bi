SELECT date_trunc('month', o.order_purchase_timestamp) AS mes,
       CASE WHEN upper(trim(c.customer_state)) IN ('AC','AP','AM','PA','RO','RR','TO') THEN 'Norte'
      WHEN upper(trim(c.customer_state)) IN ('AL','BA','CE','MA','PB','PE','PI','RN','SE') THEN 'Nordeste'
      WHEN upper(trim(c.customer_state)) IN ('DF','GO','MT','MS') THEN 'Centro-Oeste'
      WHEN upper(trim(c.customer_state)) IN ('ES','MG','RJ','SP') THEN 'Sudeste' ELSE 'Sul' END AS regiao,
       round(sum(i.price), 2) AS receita
FROM stg.order_items i
JOIN stg.orders o ON o.order_id = i.order_id
JOIN stg.customers c ON c.customer_id = o.customer_id
WHERE o.order_status NOT IN ('canceled','unavailable')
  AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-08-31'
GROUP BY 1, 2 ORDER BY 1, 2;
