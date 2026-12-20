SELECT id, buyer_id, placed, amount FROM orders
WHERE placed < DATE '2025-05-01' ORDER BY placed;
SELECT id, buyer_id, placed, amount FROM orders
ORDER BY amount DESC, id;
SELECT o.id, o.buyer_id, i.product FROM orders o
JOIN items i ON i.order_id = o.id;
SELECT buyer_id, sum(amount) AS total FROM orders
GROUP BY buyer_id;
