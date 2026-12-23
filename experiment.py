"""Запускать в отдельной тестовой БД PostgreSQL с доступным LLVM."""
import csv, json, random, platform, sys  # модули для файлов, случайного порядка и информации о системе
from itertools import product  # перебор всех комбинаций параметров
from pathlib import Path  # работа с путями к файлам
from datetime import datetime, timezone  # дата и время запуска
from statistics import median  # расчет медианы
import psycopg  # подключение к postgresql

base = Path(__file__).resolve().parent  # папка проекта
def read_sql(file):  # читаем sql из файла
    return [s.strip() for s in (base/file).read_text(encoding="utf-8").split(";") if s.strip()]  # разбиваем файл на отдельные запросы

def write_csv(path, rows):  # сохранение таблицы результатов
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # открываем csv для записи
        w = csv.DictWriter(f, fieldnames=rows[0].keys())  # названия столбцов берем из первой строки
        w.writeheader()  # записываем заголовки
        w.writerows(rows)  # записываем все строки

def dump(path, obj):  # сохранение плана в json
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")  # записываем данные в читаемом виде

def walk(p):  # обход всех узлов плана
    yield p  # возвращаем текущий узел
    for child in p.get("Plans", []):  # ищем вложенные узлы
        yield from walk(child)  # обходим их тем же способом

def main():  # основная часть эксперимента
    key = datetime.now(timezone.utc).strftime("bench_%Y%m%d_%H%M%S")  # уникальное имя запуска по времени
    out = base/key  # папка для результатов
    out.mkdir()  # создаем папку
    queries = dict(enumerate(read_sql("queries.sql"), 1))  # загружаем и нумеруем четыре запроса
    configs = dict(enumerate(product(["1MB","64MB"], ["1MB","4GB"], ["off","on"]), 1))  # все восемь комбинаций трех параметров
    rng = random.Random(5224)  # фиксируем случайный порядок для повторяемости
    rows = []  # список всех замеров
    with psycopg.connect(autocommit=True, prepare_threshold=None) as c:  # подключаемся к тестовой базе
        sql = c.execute  # сокращаем вызов команды sql
        sql("SET jit=on")  # включаем jit для проверки его доступности
        if not sql("SELECT pg_jit_available()").fetchone()[0]:  # проверяем доступность jit
            raise RuntimeError("Нужна сборка PostgreSQL с доступным JIT")  # останавливаемся, если jit недоступен
        sql("CREATE SCHEMA " + key)  # создаем отдельную схему для эксперимента
        sql("SET search_path TO " + key)  # работаем в этой схеме
        sql("SET max_parallel_workers_per_gather=0")  # отключаем параллельные запросы для сравнения
        sql("SET hash_mem_multiplier=2")  # множитель памяти для хеш-операций
        sql("SET jit_above_cost=0")  # порог включения jit
        sql("SET jit_inline_above_cost=-1")  # отключаем jit-встраивание
        sql("SET jit_optimize_above_cost=-1")  # отключаем дорогую оптимизацию jit
        sql("SET jit=off")  # отключаем jit на этапе подготовки базы
        for statement in read_sql("setup.sql"):  # читаем команды создания и наполнения таблиц
            sql(statement)  # выполняем каждую команду
        settings = {k:sql("SHOW "+k).fetchone()[0] for k in  # сохраняем настройки сервера
            "block_size shared_buffers max_parallel_workers_per_gather hash_mem_multiplier jit_above_cost jit_inline_above_cost jit_optimize_above_cost seq_page_cost random_page_cost default_statistics_target".split()}
        counts = {t:sql(f"SELECT count(*),pg_total_relation_size('{t}') FROM {t}").fetchone() for t in ["buyers","orders","items"]}  # считаем строки и размер таблиц в байтах
        dump(out/"environment.json",dict(version=sql("SELECT version()").fetchone()[0],schema=key,  # записываем информацию об окружении
             python=sys.version,os=platform.platform(),psycopg=psycopg.__version__,settings=settings,counts_bytes=counts,configs=configs,queries=queries))
        for repeat in range(6):  # один прогревочный раунд и пять измерений
            pairs = list(product(queries,configs))  # все пары запросов и конфигураций
            rng.shuffle(pairs)  # перемешиваем порядок запуска
            for pos,(q,cf) in enumerate(pairs,1):  # запускаем каждую пару
                mem,cache,jit = configs[cf]  # берем значения трех параметров
                for k,v in zip(["work_mem","effective_cache_size","jit"],[mem,cache,jit]):  # перебираем названия и значения параметров
                    sql(f"SET {k}='{v}'")  # применяем настройки к сеансу
                data = sql("EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) "+queries[q]).fetchone()[0][0]  # выполняем запрос и получаем фактический план
                plan = data["Plan"]  # берем корневой узел плана
                nodes = list(walk(plan))  # собираем все узлы
                name = f"r{repeat}_q{q}_c{cf}.json"  # имя файла с номером раунда, запроса и конфигурации
                dump(out/name,data)  # сохраняем полный план
                rows.append(dict(repeat=repeat,position=pos,query=q,config=cf,work_mem=mem,  # добавляем показатели текущего замера
                  effective_cache_size=cache,jit=jit,jit_functions=data.get("JIT",{}).get("Functions",0),  # фиксируем параметры и число функций jit
                  jit_ms=data.get("JIT",{}).get("Timing",{}).get("Total",0),  # время jit-компиляции
                  planning_ms=data["Planning Time"],execution_ms=data["Execution Time"],  # время планирования и выполнения
                  estimated_cost=plan["Total Cost"],estimated_rows=plan["Plan Rows"],actual_rows=plan["Actual Rows"],  # оценки планировщика и фактическое число строк
                  temp_read=plan["Temp Read Blocks"],temp_written=plan["Temp Written Blocks"],  # чтение и запись временных блоков
                  hits=plan["Shared Hit Blocks"],reads=plan["Shared Read Blocks"],  # попадания в буфер и чтение блоков
                  nodes="/".join(n["Node Type"] for n in nodes),sort=plan.get("Sort Method",""),  # типы узлов и метод сортировки корневого узла
                  batches=max(n.get("Hash Batches",n.get("HashAgg Batches",0)) for n in nodes),file=name))  # максимум партий хеширования и имя плана
            write_csv(out/"raw.csv", rows)  # обновляем csv после каждого раунда
            print(key,repeat,len(rows),flush=True)  # выводим прогресс
    summarize(rows, out, queries, configs)  # подводим итоги всех замеров

def summarize(rows, out, queries, configs):  # расчет итоговой статистики
    summary=[]  # строки итоговой таблицы
    for q,cf in product(queries,configs):  # обрабатываем каждую пару
        samples = [r for r in rows if r["query"]==q and r["config"]==cf and r["repeat"]]  # исключаем прогревочный раунд
        times = [r["execution_ms"] for r in samples]  # берем время выполнения
        assert len(samples)==5 and all(not r["jit_functions"] or r["jit"]=="on" for r in samples)  # проверяем пять замеров и корректность jit
        summary.append(dict(query=q,config=cf,median_ms=median(times),min_ms=min(times),max_ms=max(times),  # медиана, минимум и максимум времени
          median_jit_ms=median(r["jit_ms"] for r in samples),median_temp_written=median(r["temp_written"] for r in samples)))  # медианы времени jit и записи временных блоков
    write_csv(out/"summary.csv",summary)  # сохраняем итоговую таблицу

if __name__=="__main__":
    main()  # запуск эксперимента
