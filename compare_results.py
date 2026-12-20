"""Проверка содержимого ответов в существующей схеме. Не входит в замеры."""
from pathlib import Path
import argparse
import csv
import hashlib
import itertools
import re
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent
EXPECTED = [164387, 500000, 1000000, 50000]
LEVELS = list(itertools.product(('1MB', '64MB'), ('1MB', '4GB'), ('off', 'on')))


def check_order(number, rows):
    # Q1 может возвращать заказы с одной датой в произвольном порядке.
    if number == 1:
        keys = (line.split(b'\t')[2] for line in rows)
    elif number == 2:
        keys = ((-int(parts[3]), int(parts[0])) for parts in (line.split(b'\t') for line in rows))
    else:
        return 'not_specified'
    previous = next(keys)
    for k in keys:
        if k < previous:
            raise ValueError(f'Нарушена сортировка Q{number}')
        previous = k
    return 'ok'


def run(schema):
    if not re.fullmatch(r'bench_\d{8}_\d{6}', schema):
        raise ValueError('Укажите имя схемы из environment.json, например bench_20261217_133011')
    statements = [s.strip() for s in (ROOT / 'queries.sql').read_text(encoding='utf-8').split(';') if s.strip()]
    if len(statements) != 4:
        raise ValueError('В queries.sql должно быть четыре запроса')
    records = []
    with psycopg.connect(prepare_threshold=None) as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        cur.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(schema)))
        cur.execute("SET LOCAL DateStyle TO 'ISO, YMD'")
        for param, value in [('max_parallel_workers_per_gather',0),('hash_mem_multiplier',2),
                             ('jit_above_cost',0),('jit_inline_above_cost',-1),('jit_optimize_above_cost',-1)]:
            cur.execute(f'SET LOCAL {param} = {value}')
        for q,query in enumerate(statements,1):
            reference = None
            for cfg,(mem,cache,jit) in enumerate(LEVELS,1):
                for name,val in [('work_mem',mem),('effective_cache_size',cache),('jit',jit)]:
                    cur.execute(f"SET LOCAL {name} = '{val}'")
                with cur.copy('COPY (' + query + ') TO STDOUT') as source:
                    rows = [bytes(row) for row in source]
                if len(rows) != EXPECTED[q-1]:
                    raise ValueError(f'Q{q} / {cfg}: получено {len(rows)} строк')
                order = check_order(q, rows)
                rows.sort()  # Канонический порядок строк. Дубликаты сохраняются.
                if cfg == 1:
                    reference = rows
                elif rows != reference:
                    raise ValueError(f'Ответ Q{q} / {cfg} отличается от конфигурации 1')
                digest = hashlib.sha256()
                for line in rows:
                    digest.update(line)
                records.append([schema,q,cfg,len(rows),order,'yes',digest.hexdigest()])
                print(f'Q{q} / {cfg}: {len(rows)} строк, совпадение', flush=True)
                del rows
    path = ROOT / schema / 'result_check.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as file:
        writer=csv.writer(file)
        writer.writerow(['schema','query','config','rows','order_by','same_as_config_1','sha256_sorted_copy'])
        writer.writerows(records)
    print(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('schema', help='Имя схемы последнего завершённого измерения')
    run(parser.parse_args().schema)
