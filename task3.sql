SET work_mem = '1MB'; -- память на операцию
EXPLAIN (ANALYZE, BUFFERS) -- измеряем план и время
WITH item_counts AS ( -- считаем позиции отдельно
    SELECT order_id, COUNT(*) AS n
    FROM items
    GROUP BY order_id
)
SELECT
    b.id AS buyer_id,
    COUNT(o.id) AS orders_n,
    COALESCE(SUM(i.n), 0) AS items_n,
    COALESCE(SUM(o.amount), 0) AS total_kopeks
FROM buyers b
LEFT JOIN orders o -- сохраняем покупателей без заказов
    ON o.buyer_id = b.id
    AND o.placed >= DATE '2025-01-01'
    AND o.placed < DATE '2025-05-01'
LEFT JOIN item_counts i
    ON i.order_id = o.id
GROUP BY b.id -- одна строка на покупателя
ORDER BY b.id;
