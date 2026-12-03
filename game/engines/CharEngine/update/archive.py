# -*- coding: utf-8 -*-
"""
Проверка и безопасная распаковка скачанного архива среза конструктора (`update.versions` — версии и скачивание).

Архив GitHub — одна верхняя папка со срезом: в ней метка корня `.pandnd-root`, запуск
`game/engines/CharEngine/start.py`, `version.json` — в папке конструктора или в корне (срезы до переноса: их берёт
откат из ZIP; есть оба — версия из папки конструктора), установщик своей системы (`missing`): Windows —
`install/install*.ps1` (срезы прежней раскладки — `install*.ps1` в корне: их берёт откат из ZIP), Linux и macOS —
`install_Linux.sh` (срезы до него — только для Windows). Распаковка идёт по записям, не `extractall`: ни абсолютных путей, ни `..`, ни ссылок, суммарный
размер ограничен.
"""
import os
import re
import stat
import zipfile
from pathlib import Path

from .versions import CHUNK, MAX_VERSION_BYTES, ROOT_VERSION_FILE, VERSION_FILE, UpdateError, parse_version

MAX_UNPACKED = 1024 * 1024 * 1024
REQUIRED = ('.pandnd-root', 'game/engines/CharEngine/start.py')
# Файл версии — наборы, годится любой полный, новое место первым: папка конструктора или корень среза до переноса.
VERSION_PLACES = (VERSION_FILE, ROOT_VERSION_FILE)
VERSIONS = tuple((name,) for name in VERSION_PLACES)
# Установщик по системе (`os.name`) — наборы, годится любой полный, новая раскладка первой: Windows — папка `install`
# или корень среза прежней раскладки.
INSTALLERS = {'nt': (('install/install.ps1', 'install/install-window.ps1', 'install/install-common.ps1'),
                     ('install.ps1', 'install-window.ps1', 'install-common.ps1')),
              'posix': (('install_Linux.sh',),)}


def missing(names, top, system=os.name):
    """Чего не хватает архиву (имена записей `names`, верхняя папка `top`), чтобы его поставить на системе `system`:
    [] — всего хватает. Из наборов файла версии и установщика — недостача ближайшего к полному (при равенстве — новой
    раскладки)."""
    def lack(paths):
        return [p for p in paths if '%s/%s' % (top, p) not in names]

    def nearest(sets):
        return min((lack(s) for s in sets), key=len)
    return lack(REQUIRED) + nearest(VERSIONS) + nearest(INSTALLERS[system])


class BadArchive(UpdateError):
    """Архив — не срез конструктора или небезопасен."""


def _names(z):
    return [i.filename for i in z.infolist()]


def _top(z):
    """Имя единственной верхней папки архива; иначе `BadArchive`."""
    tops = {n.split('/', 1)[0] for n in _names(z)}
    loose = [n for n in _names(z) if '/' not in n]
    if loose:
        raise BadArchive('В корне архива лежат файлы (%s), а должна быть одна папка среза' % loose[0])
    if len(tops) != 1:
        raise BadArchive('В архиве %d верхних папок, а должна быть одна' % len(tops))
    return tops.pop()


def check_archive(zip_path, system=os.name):
    """Архив — срез конструктора, который ставится на системе `system` → его `Version`; иначе `BadArchive` с причиной."""
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise BadArchive('Файл не открывается как ZIP-архив: %s' % e) from e
    with z:
        top = _top(z)
        names = set(_names(z))
        lack = missing(names, top, system)
        if lack:
            raise BadArchive('Это не срез конструктора: в архиве нет %s' % ', '.join(lack))
        version = next(n for n in VERSION_PLACES if '%s/%s' % (top, n) in names)
        try:
            with z.open('%s/%s' % (top, version)) as f:
                return parse_version(f.read(MAX_VERSION_BYTES))
        except UpdateError as e:
            raise BadArchive(str(e)) from e


def _safe_target(dest, name):
    """Путь записи `name` внутри `dest`; опасное имя — `BadArchive`."""
    if name.startswith(('/', '\\')) or re.match(r'^[A-Za-z]:', name) or '\\' in name or ':' in name:
        raise BadArchive('Небезопасный путь в архиве: %s' % name)
    if '..' in name.split('/'):
        raise BadArchive('Небезопасный путь в архиве: %s' % name)
    target = (dest / name).resolve()
    if dest.resolve() not in target.parents:
        raise BadArchive('Путь выходит за папку распаковки: %s' % name)
    return target


def extract_archive(zip_path, dest_dir):
    """Распаковать срез в `dest_dir` → путь к его корню (`dest_dir/<верхняя папка>`)."""
    check_archive(zip_path)
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        top = _top(z)
        root = dest / top
        if root.exists():
            raise UpdateError('Папка %s уже есть — распаковывать некуда' % root)
        infos = z.infolist()
        if sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise BadArchive('Архив после распаковки больше предела %d МБ' % (MAX_UNPACKED // 1024 // 1024))
        targets = []
        for i in infos:
            if stat.S_ISLNK(i.external_attr >> 16):
                raise BadArchive('В архиве ссылка, а ссылок быть не должно: %s' % i.filename)
            targets.append(_safe_target(dest, i.filename))
        written = 0
        for i, target in zip(infos, targets):
            if i.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(target, 'wb') as out:
                while True:
                    chunk = src.read(CHUNK)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_UNPACKED:
                        raise BadArchive('Архив после распаковки больше предела %d МБ' % (MAX_UNPACKED // 1024 // 1024))
                    out.write(chunk)
    return root
