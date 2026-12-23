"""Запускать в отдельной тестовой БД PostgreSQL с доступным LLVM."""
import csv, json, random, platform, sys
from itertools import product
from pathlib import Path
from datetime import datetime, timezone
from statistics import median
import psycopg

base = Path(__file__).resolve().parent
def read_sql(file):
    return [s.strip() for s in (base/file).read_text(encoding="utf-8").split(";") if s.strip()]

def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")

def walk(p):
    yield p
    for child in p.get("Plans", []):
        yield from walk(child)

def main():
    key = datetime.now(timezone.utc).strftime("bench_%Y%m%d_%H%M%S")
    out = base/key
    out.mkdir()
    queries = dict(enumerate(read_sql("queries.sql"), 1))  # загружаем четыре запроса из queries.sql
    configs = dict(enumerate(product(["1MB","64MB"], ["1MB","4GB"], ["off","on"]), 1))  # восемь комбинаций трех параметров
    rng = random.Random(5224)  # фиксируем случайный порядок для повторяемости
    rows = []
    with psycopg.connect(autocommit=True, prepare_threshold=None) as c:  # подключаемся к тестовой базе
        sql = c.execute
        sql("SET jit=on")  # включаем jit для проверки его доступности
        if not sql("SELECT pg_jit_available()").fetchone()[0]:
            raise RuntimeError("Нужна сборка PostgreSQL с доступным JIT")
        sql("CREATE SCHEMA " + key)  # отдельная схема для каждого запуска
        sql("SET search_path TO " + key)
        sql("SET max_parallel_workers_per_gather=0")  # отключаем параллельное выполнение для сравнения
        sql("SET hash_mem_multiplier=2")
        sql("SET jit_above_cost=0")  # jit разрешен даже для дешевых запросов
        sql("SET jit_inline_above_cost=-1")  # отключаем встраивание функций jit
        sql("SET jit_optimize_above_cost=-1")  # отключаем дополнительную оптимизацию jit
        sql("SET jit=off")
        for statement in read_sql("setup.sql"):  # создаем и наполняем таблицы
            sql(statement)
        settings = {k:sql("SHOW "+k).fetchone()[0] for k in  # сохраняем исходные настройки сервера
            "block_size shared_buffers max_parallel_workers_per_gather hash_mem_multiplier jit_above_cost jit_inline_above_cost jit_optimize_above_cost seq_page_cost random_page_cost default_statistics_target".split()}
        counts = {t:sql(f"SELECT count(*),pg_total_relation_size('{t}') FROM {t}").fetchone() for t in ["buyers","orders","items"]}
        dump(out/"environment.json",dict(version=sql("SELECT version()").fetchone()[0],schema=key,
             python=sys.version,os=platform.platform(),psycopg=psycopg.__version__,settings=settings,counts_bytes=counts,configs=configs,queries=queries))
        for repeat in range(6):  # один прогревочный раунд и пять измерений
            pairs = list(product(queries,configs))
            rng.shuffle(pairs)  # перемешиваем порядок запуска запросов
            for pos,(q,cf) in enumerate(pairs,1):
                mem,cache,jit = configs[cf]
                for k,v in zip(["work_mem","effective_cache_size","jit"],[mem,cache,jit]):
                    sql(f"SET {k}='{v}'")  # устанавливаем параметры перед запросом
                data = sql("EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) "+queries[q]).fetchone()[0][0]  # получаем реальный план, время и буферы
                plan = data["Plan"]
                nodes = list(walk(plan))
                name = f"r{repeat}_q{q}_c{cf}.json"
                dump(out/name,data)  # сохраняем полный план в json
                rows.append(dict(repeat=repeat,position=pos,query=q,config=cf,work_mem=mem,  # собираем показатели замера в одну строку
                  effective_cache_size=cache,jit=jit,jit_functions=data.get("JIT",{}).get("Functions",0),
                  jit_ms=data.get("JIT",{}).get("Timing",{}).get("Total",0),
                  planning_ms=data["Planning Time"],execution_ms=data["Execution Time"],
                  estimated_cost=plan["Total Cost"],estimated_rows=plan["Plan Rows"],actual_rows=plan["Actual Rows"],
                  temp_read=plan["Temp Read Blocks"],temp_written=plan["Temp Written Blocks"],
                  hits=plan["Shared Hit Blocks"],reads=plan["Shared Read Blocks"],
                  nodes="/".join(n["Node Type"] for n in nodes),sort=plan.get("Sort Method",""),
                  batches=max(n.get("Hash Batches",n.get("HashAgg Batches",0)) for n in nodes),file=name))
            write_csv(out/"raw.csv", rows)  # записываем результаты после каждого раунда
            print(key,repeat,len(rows),flush=True)
    summarize(rows, out, queries, configs)

def summarize(rows, out, queries, configs):
    summary=[]
    for q,cf in product(queries,configs):
        samples = [r for r in rows if r["query"]==q and r["config"]==cf and r["repeat"]]  # берем все измерения, кроме прогрева
        times = [r["execution_ms"] for r in samples]
        assert len(samples)==5 and all(not r["jit_functions"] or r["jit"]=="on" for r in samples)  # проверяем число замеров и режим jit
        summary.append(dict(query=q,config=cf,median_ms=median(times),min_ms=min(times),max_ms=max(times),  # считаем медиану, минимум и максимум
          median_jit_ms=median(r["jit_ms"] for r in samples),median_temp_written=median(r["temp_written"] for r in samples)))
    write_csv(out/"summary.csv",summary)

if __name__=="__main__":
    main()
