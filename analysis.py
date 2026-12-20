"""Сверка файлов опыта без подключения к СУБД. Python 3.10+."""
import csv
from plan_store import read_plans
import json
import random
from decimal import Decimal
from itertools import product
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
TERMS = ('A', 'B', 'C', 'AB', 'AC', 'BC', 'ABC')
LEVELS = list(product(('1MB', '64MB'), ('1MB', '4GB'), ('off', 'on')))
ROWS = {1:164387, 2:500000, 3:1000000, 4:50000}


def require(test, desc):
    if not test:
        raise ValueError(desc)


def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def load_plan(path):
    return json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal)


def flatten(node):
    yield node
    for child in node.get('Plans', []):
        yield from flatten(child)


def effects(values):
    result = {}
    signs = list(product((-1, 1), repeat=3))
    for term in TERMS:
        score = Decimal(0)
        for levels, y in zip(signs, values):
            sign = 1
            for letter in term:
                sign *= levels['ABC'.index(letter)]
            score += sign * y
        result[term] = score / 4
    return result


def compare_plan(folder, record, q, cfg, repeat, plans):
    filename = f'r{repeat}_q{q}_c{cfg}.json'
    require(filename == record['file'], filename + ': некорректное имя')
    plan = json.loads(plans[filename], parse_float=Decimal)
    node = plan['Plan']
    parts = list(flatten(node))
    jit = plan.get('JIT', {})
    mem, cache, switch = LEVELS[cfg-1]
    require((record['work_mem'],record['effective_cache_size'],record['jit']) == (mem,cache,switch),
            filename + ': настройки в raw.csv')
    # В SETTINGS могут отсутствовать параметры, совпадающие с исходными.
    settings = plan['Settings']
    for k,v in [('search_path',folder.name),('work_mem',mem),('effective_cache_size',cache),
                ('jit',switch),('max_parallel_workers_per_gather','0'),('jit_above_cost','0'),
                ('jit_inline_above_cost','-1'),('jit_optimize_above_cost','-1')]:
        if k in settings:
            require(settings[k] == v, f'{filename}: {k}')
    require(node['Actual Rows'] == ROWS[q], filename + ': неожиданное число строк')
    require(switch == 'on' or not jit.get('Functions', 0), filename + ': JIT выключен')
    keys = dict(execution_ms=plan['Execution Time'], planning_ms=plan['Planning Time'],
                jit_functions=jit.get('Functions',0),jit_ms=jit.get('Timing',{}).get('Total',0),
                actual_rows=node['Actual Rows'], estimated_rows=node['Plan Rows'],
                estimated_cost=node['Total Cost'], hits=node['Shared Hit Blocks'],
                reads=node['Shared Read Blocks'], temp_read=node['Temp Read Blocks'],
                temp_written=node['Temp Written Blocks'],
                batches=max(n.get('Hash Batches', n.get('HashAgg Batches',0)) for n in parts))
    for k, v in keys.items():
        require(Decimal(record[k])==v, f'{filename}: {k}')
    require(record['nodes']=='/'.join(n['Node Type'] for n in parts), filename+': узлы')
    require(record['sort']==node.get('Sort Method',''), filename+': сортировка')
    return keys


def check(folder):
    env = load_plan(folder/'environment.json')
    require(env['schema']==folder.name, 'Имя схемы')
    sql = [s.strip() for s in (ROOT/'queries.sql').read_text(encoding='utf-8').split(';') if s.strip()]
    require(len(sql)==4 and all(env['queries'][str(i+1)]==s for i,s in enumerate(sql)), 'Текст запросов')
    require([tuple(env['configs'][str(i)]) for i in range(1,9)]==LEVELS, 'Матрица факторов')
    journal = load_csv(folder/'raw.csv')
    plans = read_plans(folder)
    require(len(journal)==192 and len(plans)==192, 'Ожидалось 192 плана')
    rng = random.Random(5224)
    samples = {(q,c):[] for q,c in product(range(1,5),range(1,9))}
    for rep in range(6):
        order=list(samples)
        rng.shuffle(order)
        for pos,(q,c) in enumerate(order,1):
            r=journal[32*rep+pos-1]
            require([int(r[k]) for k in ('repeat','position','query','config')]==[rep,pos,q,c],
                    f'Блок {rep}, позиция {pos}: нарушен порядок')
            measurements = compare_plan(folder,r,q,c,rep,plans)
            if rep != 0:
                samples[q,c].append(measurements)
    summary = load_csv(folder/'summary.csv')
    require(len(summary)==32 and len({(r['query'],r['config']) for r in summary})==32, 'Размер сводки')
    for s in summary:
        sample = samples[int(s['query']),int(s['config'])]
        times = [r['execution_ms'] for r in sample]
        for k,val in [('median_ms',median(times)),('min_ms',min(times)),('max_ms',max(times)),
                      ('median_jit_ms',median(r['jit_ms'] for r in sample)),
                      ('median_temp_written',median(r['temp_written'] for r in sample))]:
            require(Decimal(s[k]) == val, f"Q{s['query']}, конфигурация {s['config']}: {k}")
    calc=[]
    for q in range(1,5):
        times = [median(r['execution_ms'] for r in samples[q,c]) for c in range(1,9)]
        calc.append(dict(query=q,**effects(times)))
        print('  Q'+str(q)+'  '+'  '.join(f'{v:.3f}' for v in times))
    target=folder/'effects.csv'
    if target.exists():
        saved=load_csv(target)
        require(len(saved)==4, 'Число строк effects.csv')
        for actual, expected in zip(saved,calc):
            require(all(Decimal(actual[k])==v for k,v in expected.items()),'Ошибка в effects.csv')
    else:
        with target.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f, fieldnames=['query',*TERMS])
            writer.writeheader()
            writer.writerows(calc)
    if (folder/'result_check.csv').is_file():
        checks=load_csv(folder/'result_check.csv')
        require(len(checks)==32, 'Число проверок результатов')
        for q in range(1,5):
            part=[r for r in checks if int(r['query'])==q]
            require(sorted(int(r['config']) for r in part)==list(range(1,9)), 'Номера конфигураций')
            require(len({r['sha256_sorted_copy'] for r in part})==1 and
                    all(r['schema']==folder.name and r['same_as_config_1']=='yes'
                        and int(r['rows'])==ROWS[q] and r['order_by']==('ok' if q<=2 else 'not_specified')
                        for r in part), f'Q{q}: различия в протоколе сравнения выдачи')
        print('  Протокол проверки ответов: 32 из 32 совпадают с базовым вариантом своего запроса.')
    print('  Проверено 192 плана, 32 медианы и 28 эффектов.')


if __name__ == '__main__':
    folders=sorted(p for p in ROOT.glob('bench_*') if p.is_dir())
    require(folders, 'Нет каталогов измерений')
    for folder in folders:
        print(folder.name,'| Медианы для конфигураций 1-8, мс')
        check(folder)
    n=len(folders)
    print(f'Проверка пройдена. Серий: {n}. Планов: {192*n}. Прогрев: {32*n}. В расчёте: {160*n}.')
