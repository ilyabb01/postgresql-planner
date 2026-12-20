CREATE TABLE buyers(id integer PRIMARY KEY);
CREATE TABLE orders(id integer PRIMARY KEY, buyer_id integer NOT NULL REFERENCES buyers,
  placed date NOT NULL, amount integer NOT NULL);
CREATE TABLE items(order_id integer NOT NULL REFERENCES orders, line_no smallint NOT NULL,
  product integer NOT NULL, PRIMARY KEY(order_id,line_no));
INSERT INTO buyers SELECT i FROM generate_series(1,50000) g(i);
INSERT INTO orders
SELECT i, 1+(i*7919::bigint%50000), date '2025-01-01'+(i*137%365),
  100+(i*104729::bigint%999901) FROM generate_series(1,500000) g(i);
INSERT INTO items
SELECT i, n, 1+((i*37+n*13)%10000)
FROM generate_series(1,500000) g(i) CROSS JOIN generate_series(1,2) v(n);
CREATE INDEX orders_date ON orders(placed);
VACUUM (ANALYZE) buyers;
VACUUM (ANALYZE) orders;
VACUUM (ANALYZE) items;
