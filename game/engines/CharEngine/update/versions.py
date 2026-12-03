# -*- coding: utf-8 -*-
"""
Версия установки конструктора и проверка новой версии на GitHub (только стандартная библиотека).

`version.json` лежит в папке конструктора среза и установки (`VERSION_FILE`, путь от корня):
`{"commit": "<40 hex>", "built": "YYYY-MM-DDTHH:MM:SSZ"}`; пишет его сборка среза (`release_char.py`). Срезы до его
переноса держали его в корне (`ROOT_VERSION_FILE`): это место знает только проверка архива — откат из ZIP. `relation`
сравнивает версии: равные `commit` — одна версия, иначе по дате `built` (SHA не упорядочены; разные `commit` при равной дате — одна версия). Скачивание и проверка архива —
`update.archive`.
"""
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from urllib.request import urlopen

VERSION_FILE = 'game/engines/CharEngine/version.json'
ROOT_VERSION_FILE = 'version.json'      # место в срезах до переноса (`update.archive`)
REPO_URL = 'https://github.com/PANDnD/DnD-CharBuilder'   # страница проекта: её открывает медальон лаунчера
RAW_URL = 'https://raw.githubusercontent.com/PANDnD/DnD-CharBuilder/main/' + VERSION_FILE
ZIP_URL = REPO_URL + '/archive/refs/heads/main.zip'
MAX_DOWNLOAD = 200 * 1024 * 1024
MAX_VERSION_BYTES = 4096
BUILT_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
STAMP_FORMAT = '%Y%m%d%H%M'             # сборка конструктора в листе (`stamp`)
CHUNK = 64 * 1024
SAY_EVERY = 5 * 1024 * 1024
DOWNLOAD_TIMEOUT = 30


class UpdateError(Exception):
    """Ошибка обновления; текст — по-русски, для показа игроку."""


@dataclass(frozen=True)
class Version:
    commit: str
    built: str


def parse_version(data):
    """`Version` из текста или байтов `version.json`; не разбирается — `UpdateError`."""
    try:
        obj = json.loads(data)
    except (ValueError, UnicodeDecodeError) as e:
        raise UpdateError('version.json не разбирается: %s' % e) from e
    if not isinstance(obj, dict):
        raise UpdateError('version.json: ожидался объект')
    commit, built = obj.get('commit'), obj.get('built')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise UpdateError('version.json: «commit» должен быть SHA из 40 символов 0-9a-f')
    try:
        datetime.strptime(built, BUILT_FORMAT)
    except (TypeError, ValueError) as e:
        raise UpdateError('version.json: «built» должен быть датой вида ГГГГ-ММ-ДДTЧЧ:ММ:ССZ') from e
    return Version(commit, built)


def relation(a, b):
    """Версия `a` относительно `b`: `same`, `newer` или `older`."""
    if a.commit == b.commit:
        return 'same'
    ta, tb = (datetime.strptime(x.built, BUILT_FORMAT) for x in (a, b))
    return 'same' if ta == tb else 'newer' if ta > tb else 'older'


def read_installed(root):
    """Версия установки в папке `root` (`VERSION_FILE`) или None: файла нет или он не разбирается. Копия в корне
    установки (срезы до переноса) не читается: её убирает обновление."""
    try:
        with open(os.path.join(root, *VERSION_FILE.split('/')), 'rb') as f:
            return parse_version(f.read(MAX_VERSION_BYTES))
    except (OSError, UpdateError):
        return None


def stamp(version):
    """Дата и время сборки `version` (UTC) одной строкой без знаков, `ГГГГММДДЧЧММ`: ключ `builder` блока `meta` листа."""
    return datetime.strptime(version.built, BUILT_FORMAT).strftime(STAMP_FORMAT)


def builder_stamp(root):
    """`stamp` установки в папке `root`; нет `version.json` (папка разработки) или он не разбирается — None."""
    version = read_installed(root)
    return stamp(version) if version else None


def fetch_remote(timeout=3):
    """Версия на GitHub или None: нет сети или ответ не разбирается."""
    try:
        with urlopen(RAW_URL, timeout=timeout) as r:
            return parse_version(r.read(MAX_VERSION_BYTES))
    except (OSError, HTTPException, UpdateError):
        return None


def _mb(n):
    return ('%.1f' % (n / 1024 / 1024)).replace('.', ',')


def download_latest(dest_dir, say=print):
    """Скачать архив ветки main в `dest_dir`; → путь к ZIP. Сеть, размер сверх `MAX_DOWNLOAD` — `UpdateError`."""
    path = os.path.join(dest_dir, 'DnD-CharBuilder-main.zip')
    part = path + '.part'
    try:
        os.makedirs(dest_dir, exist_ok=True)
        with urlopen(ZIP_URL, timeout=DOWNLOAD_TIMEOUT) as r, open(part, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            if total > MAX_DOWNLOAD:
                raise UpdateError('Архив слишком большой: %s МБ (предел %s МБ)' % (_mb(total), _mb(MAX_DOWNLOAD)))
            got = said = 0
            say('Скачиваю обновление…')
            while True:
                chunk = r.read(CHUNK)
                if not chunk:
                    break
                got += len(chunk)
                if got > MAX_DOWNLOAD:
                    raise UpdateError('Архив больше предела %s МБ — скачивание прервано' % _mb(MAX_DOWNLOAD))
                f.write(chunk)
                if got - said >= SAY_EVERY:
                    said = got
                    say('Скачано %s из %s МБ' % (_mb(got), _mb(total)) if total else 'Скачано %s МБ' % _mb(got))
            say('Скачано %s МБ' % _mb(got))
        os.replace(part, path)
        return path
    except (OSError, HTTPException) as e:
        raise UpdateError('Не удалось скачать обновление: %s' % e) from e
    finally:
        if os.path.exists(part):
            os.remove(part)
