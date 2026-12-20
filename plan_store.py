"""Чтение планов новой серии и архивных серий без ручной распаковки."""
import re
from pathlib import Path
from zipfile import ZipFile

NAME = re.compile(r'r[0-5]_q[1-4]_c[1-8]\.json')


def read_plans(folder: Path) -> dict[str, str]:
    archive = folder / 'plans.zip'
    loose = sorted(folder.glob('r*_q*_c*.json'))
    if archive.is_file():
        if loose:
            raise ValueError(f'{folder.name}: две версии планов в одной папке')
        with ZipFile(archive) as z:
            names = z.namelist()
            if len(names) != len(set(names)) or any(not NAME.fullmatch(n) for n in names):
                raise ValueError(f'{archive}: проверьте имена планов')
            return {n: z.read(n).decode('utf-8') for n in names}
    return {p.name: p.read_text(encoding='utf-8') for p in loose}
