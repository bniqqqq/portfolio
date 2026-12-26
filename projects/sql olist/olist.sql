-- 1
SELECT 
customer_state AS state,
COUNT(*) AS kolichestvo,
ROUND(EXTRACT(EPOCH FROM AVG(order_approved_at - order_purchase_timestamp)) / 86400, 3) AS oplata,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY (order_approved_at - order_purchase_timestamp))) / 86400, 3) AS mediana_oplat,
ROUND(EXTRACT(EPOCH FROM AVG(order_delivered_carrier_date - order_approved_at)) / 86400, 2) AS peredacha_v_dostavku,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY (order_delivered_carrier_date - order_approved_at))) / 86400, 2) AS mediana_peredacha_v_dostavku,
ROUND(EXTRACT(EPOCH FROM AVG(order_delivered_customer_date - order_delivered_carrier_date)) / 86400, 2) AS dostavka,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY (order_delivered_customer_date - order_delivered_carrier_date))) / 86400, 2) AS mediana_dostavka
FROM olist_orders INNER JOIN olist_customers USING (customer_id)
WHERE order_status = 'delivered' AND order_approved_at IS NOT NULL AND order_purchase_timestamp IS NOT NULL
	AND order_delivered_carrier_date IS NOT NULL AND order_delivered_customer_date IS NOT NULL
	AND EXTRACT(EPOCH FROM(order_approved_at - order_purchase_timestamp)) >= 0
	AND EXTRACT(EPOCH FROM(order_delivered_carrier_date - order_approved_at)) >= 0
	AND EXTRACT(EPOCH FROM(order_delivered_customer_date - order_delivered_carrier_date)) >= 0
GROUP BY customer_state
ORDER BY dostavka DESC;
SELECT
payment_type,
COUNT(*) AS kolichestvo,
ROUND(EXTRACT(EPOCH FROM AVG(order_approved_at - order_purchase_timestamp)) / 3600, 3) AS oplata,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY (order_approved_at - order_purchase_timestamp))) / 3600, 3) AS mediana_oplat
FROM olist_order_payments INNER JOIN olist_orders USING(order_id)
WHERE EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) >= 0
GROUP BY payment_type;
WITH nxt AS (
SELECT 
customer_unique_id AS usr,
LEAD(order_purchase_timestamp) OVER (PARTITION BY customer_unique_id ORDER BY order_purchase_timestamp) - order_purchase_timestamp AS raz
FROM olist_orders INNER JOIN olist_customers USING(customer_id)
WHERE order_purchase_timestamp IS NOT NULL AND order_status <> 'unavailable'
	AND order_status <> 'canceled'
)
SELECT 
ROUND(EXTRACT(EPOCH FROM AVG(raz)) / 86400, 2) AS next_zakaz,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY raz)) / 86400, 2) AS next_zakaz75,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY raz)) / 86400, 2) AS next_zakaz50,
ROUND(EXTRACT(EPOCH FROM PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY raz)) / 86400, 3) AS next_zakaz25
FROM nxt 
WHERE raz IS NOT NULL;
WITH pokaz AS (
SELECT
customer_unique_id AS cus,
MAX(customer_state) AS state,
ROUND(EXTRACT(EPOCH FROM ('2018-10-18' - MAX(order_purchase_timestamp))) / 86400, 2) AS last_zakaz,
ROUND(SUM(pay), 2) AS tot_sum,
COUNT(order_purchase_timestamp) AS kolichestvo
FROM olist_orders INNER JOIN olist_customers USING(customer_id)
	INNER JOIN (SELECT order_id, SUM(payment_value) AS pay FROM olist_order_payments GROUP BY order_id) USING(order_id)
WHERE order_status NOT IN ('canceled', 'unavailable')
GROUP BY customer_unique_id
)
SELECT 
state, 
kolichestvo AS kolichestvo_zakazov,
COUNT(cus) AS kolichestvo_customer,
ROUND(AVG(last_zakaz), 2) AS last_zakaz,
ROUND(AVG(tot_sum), 2) AS tot_sum
FROM pokaz
GROUP BY state, kolichestvo
HAVING COUNT(cus) >= 10
ORDER BY state, kolichestvo
























