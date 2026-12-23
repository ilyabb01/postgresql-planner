-- таблица покупателей, id уникальный
CREATE TABLE buyers(id integer PRIMARY KEY);
-- заказы с внешним ключом на покупателя, датой и суммой в копейках
CREATE TABLE orders(id integer PRIMARY KEY, buyer_id integer NOT NULL REFERENCES buyers,
  placed date NOT NULL, amount integer NOT NULL);
-- позиции заказов, порядковый номер уникален внутри заказа
CREATE TABLE items(order_id integer NOT NULL REFERENCES orders, line_no smallint NOT NULL,
  product integer NOT NULL, PRIMARY KEY(order_id,line_no));
-- создаем 50 тысяч покупателей
INSERT INTO buyers SELECT i FROM generate_series(1,50000) g(i);
-- генерируем 500 тысяч заказов с датами за 2025 год
INSERT INTO orders
SELECT i, 1+(i*7919::bigint%50000), date '2025-01-01'+(i*137%365),
  100+(i*104729::bigint%999901) FROM generate_series(1,500000) g(i);
-- создаем по две позиции на каждый заказ, всего миллион
INSERT INTO items
SELECT i, n, 1+((i*37+n*13)%10000)
FROM generate_series(1,500000) g(i) CROSS JOIN generate_series(1,2) v(n);
-- индекс по дате заказа, нужен для сравнения планов
CREATE INDEX orders_date ON orders(placed);
-- обновляем статистику таблиц для планировщика
VACUUM (ANALYZE) buyers;
VACUUM (ANALYZE) orders;
VACUUM (ANALYZE) items;
