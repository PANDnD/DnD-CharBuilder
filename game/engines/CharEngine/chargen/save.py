# -*- coding: utf-8 -*-
"""
Запись листа: пять блоков и рецепт `build.json` в папку листа героя.

Новый герой — в папку «Имя (Класс)» внутри выбранной, блоки прямо в ней, без `sheet/`
(слово игрока 15.10.2026). Стол и движок читают лист только из папки `sheet`: чтобы играть,
папку переименовать в `sheet` или переложить её содержимое в `sheet/` кампании.
Готовый лист открывается и обновляется, где бы ни лежал: прямо в выбранной папке, в её
`sheet/` (герои, сохранённые раньше, и кампании) или это сама папка `sheet`.
Рецепт лежит там же: лист и то, из чего он собран, — один набор. Стол и движок
читают только пять блоков, рецепта они не видят.
"""
import io
import json
import os
import re

from .refs import БЛОКИ, load_json

РЕЦЕПТ = 'build.json'


def _лист_в(d):
    return any(os.path.exists(os.path.join(d, f)) for f in [b + '.json' for b in БЛОКИ] + [РЕЦЕПТ])


def sheet_dir(path):
    """
    Папка с блоками листа: сама папка — если она `sheet` или лист лежит прямо в ней; её
    `sheet/` — если лист там (кампания, герой, сохранённый раньше); иначе — сама папка.
    """
    path = os.path.abspath(path)
    if os.path.basename(path) == 'sheet' or _лист_в(path):
        return path
    вложенная = os.path.join(path, 'sheet')
    return вложенная if _лист_в(вложенная) else path


def folder_name(recipe):
    """
    «Лира (Бард)»: имя героя и первый класс, без знаков, которых не бывает в именах папок. У героя нескольких классов —
    тоже первый: он не меняется никогда, а папку создаёт только запись нового героя (обновление и повышение пишут в
    ту же папку, `hero_dir`), — метка не устаревает.
    """
    имя = str(recipe.get('name') or '').strip() or 'Безымянный'
    класс = next((c.get('class') for c in recipe.get('classes') or [] if c.get('class')), '')
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', '%s (%s)' % (имя, класс) if класс else имя)
    return s.strip(' .') or 'Безымянный'


def hero_dir(path, recipe):
    """
    Куда писать героя. Выбрана папка героя — в ней (или в её `sheet/`) уже лист или рецепт,
    или это сама `sheet` (обновление, повышение уровня) — она. Иначе это папка, где герои
    лежат: в ней — новая папка «Имя (Класс)».
    """
    path = os.path.abspath(path)
    if os.path.basename(path) == 'sheet' or existing(path) or read_recipe(path) is not None:
        return path
    return os.path.join(path, folder_name(recipe))


def existing(path):
    """Блоки листа, которые в папке уже есть."""
    d = sheet_dir(path)
    return [b + '.json' for b in БЛОКИ if os.path.exists(os.path.join(d, b + '.json'))]


def read_sheet(path):
    """Пять блоков готового листа или None, если какого-то нет."""
    d = sheet_dir(path)
    out = {}
    for b in БЛОКИ:
        f = os.path.join(d, b + '.json')
        if not os.path.exists(f):
            return None
        out[b] = load_json(f)
    return out


def read_recipe(path):
    f = os.path.join(sheet_dir(path), РЕЦЕПТ)
    if not os.path.exists(f):
        return None
    return load_json(f)


def _write(f, данные):
    tmp = f + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(данные, ensure_ascii=False, indent=1) + '\n')
    os.replace(tmp, f)


def write(path, sheet, recipe):
    """Пишет блоки листа и рецепт; возвращает папку листа. Есть ли уже лист — решает вызывающий."""
    d = sheet_dir(path)
    os.makedirs(d, exist_ok=True)
    for b in БЛОКИ:
        _write(os.path.join(d, b + '.json'), sheet[b])
    _write(os.path.join(d, РЕЦЕПТ), recipe)
    return d
