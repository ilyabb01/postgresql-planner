"""Сборка локального отчёта, включая оригиналы планов PostgreSQL."""
import csv
import json
from pathlib import Path
from statistics import median
from plan_store import read_plans

ROOT = Path(__file__).resolve().parent


def read(folder):
    env = json.loads((folder / 'environment.json').read_text(encoding='utf-8'))
    with (folder / 'raw.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    plans = read_plans(folder)
    if len(rows) != 192 or len(plans) != 192:
        raise ValueError(f'В {folder.name} отсутствует часть измерений')
    points = {}
    for q in range(1, 5):
        for c in range(1, 9):
            samples = sorted((r for r in rows if int(r['query']) == q
                              and int(r['config']) == c and r['repeat'] != '0'),
                             key=lambda r: int(r['repeat']))
            if [r['repeat'] for r in samples] != list('12345'):
                raise ValueError('Ожидалось пять повторов')
            times = [float(r['execution_ms']) for r in samples]
            mid = median(times)
            rec = samples[times.index(mid)]
            fields = {k: int(rec[k]) for k in ('actual_rows', 'batches', 'jit_functions', 'temp_written')}
            fields.update(sort=rec['sort'], nodes=rec['nodes'], times=times, mid=mid)
            points[f'{q}_{c}'] = fields
    return dict(folder=folder.name, points=points, queries=env['queries'], plans=plans)


if __name__ == '__main__':
    data = [read(d) for d in sorted(ROOT.glob('bench_*')) if (d / 'summary.csv').is_file()]
    if not data:
        raise SystemExit('Нет завершённых серий')
    html = (ROOT / 'report_template.txt').read_text(encoding='utf-8')
    content = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<',r'\u003c')
    (ROOT / 'START.html').write_text(html.replace('__RECORDS__', content), encoding='utf-8')
    print('Готово: START.html. Серий:', len(data))
