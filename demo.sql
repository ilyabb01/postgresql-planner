-- Демонстрация для DBeaver и psql. Запускайте весь файл в одном отдельном
-- подключении к учебной базе. Все таблицы временные и удалятся при ROLLBACK.
-- Цель: увидеть разницу в планах. Результаты замеров берутся из experiment.py.
BEGIN;
SET LOCAL search_path TO pg_temp, pg_catalog;
SET LOCAL max_parallel_workers_per_gather = 0;
SET LOCAL hash_mem_multiplier = 2;
SET LOCAL jit_above_cost = 0;
SET LOCAL jit_inline_above_cost = -1;
SET LOCAL jit_optimize_above_cost = -1;
-- При jit = off проверка вернёт false даже на сервере с LLVM.
SET LOCAL jit = on;
SELECT version(), pg_jit_available() AS has_jit;
SET LOCAL jit = off;
CREATE TEMP TABLE buyers(id integer PRIMARY KEY);
CREATE TEMP TABLE orders(id integer PRIMARY KEY, buyer_id integer NOT NULL REFERENCES buyers,
  placed date NOT NULL, amount integer NOT NULL);
CREATE TEMP TABLE items(order_id integer NOT NULL REFERENCES orders, line_no smallint NOT NULL,
  product integer NOT NULL, PRIMARY KEY(order_id,line_no));
INSERT INTO buyers SELECT i FROM generate_series(1,50000) g(i);
INSERT INTO orders
SELECT i, 1+(i*7919::bigint%50000), date '2025-01-01'+(i*137%365),
  100+(i*104729::bigint%999901) FROM generate_series(1,500000) g(i);
INSERT INTO items
SELECT i, n, 1+((i*37+n*13)%10000)
FROM generate_series(1,500000) g(i) CROSS JOIN generate_series(1,2) v(n);
CREATE INDEX orders_date ON orders(placed);
ANALYZE buyers;
ANALYZE orders;
ANALYZE items;


-- Q4. Сравните HashAgg Batches и временные блоки.
-- Конфигурация 1, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT buyer_id, sum(amount) AS total FROM orders
GROUP BY buyer_id;
-- Конфигурация 5, таблица 3
SET LOCAL work_mem = '64MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT buyer_id, sum(amount) AS total FROM orders
GROUP BY buyer_id;

-- Q1. Сравните узел Sort и Index Scan.
-- Конфигурация 1, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT id, buyer_id, placed, amount FROM orders
WHERE placed < DATE '2025-05-01' ORDER BY placed;
-- Конфигурация 3, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '4GB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT id, buyer_id, placed, amount FROM orders
WHERE placed < DATE '2025-05-01' ORDER BY placed;

-- Q2. Сравните Sort Method, Disk и Memory.
-- Конфигурация 1, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT id, buyer_id, placed, amount FROM orders
ORDER BY amount DESC, id;
-- Конфигурация 5, таблица 3
SET LOCAL work_mem = '64MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT id, buyer_id, placed, amount FROM orders
ORDER BY amount DESC, id;

-- Q3. Сравните раздел JIT и число функций.
-- Конфигурация 1, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = off;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT o.id, o.buyer_id, i.product FROM orders o
JOIN items i ON i.order_id = o.id;
-- Конфигурация 2, таблица 3
SET LOCAL work_mem = '1MB';
SET LOCAL effective_cache_size = '1MB';
SET LOCAL jit = on;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT o.id, o.buyer_id, i.product FROM orders o
JOIN items i ON i.order_id = o.id;

ROLLBACK;
