# -*- coding: utf-8 -*-
"""
Запись листа: пять блоков и рецепт `build.json` в папку листа героя.

Новый герой — в папку «Имя (Класс)» внутри выбранной, блоки прямо в ней, без `sheet/`
(слово игрока 15.10.2026). Стол и движок читают лист только из папки `sheet`: чтобы играть,
папку переименовать в `sheet` или переложить её содержимое в `sheet/` приключения.
Готовый лист открывается и обновляется, где бы ни лежал: прямо в выбранной папке, в её
`sheet/` (герои, сохранённые раньше, и приключения) или это сама папка `sheet`.
Рецепт лежит там же: лист и то, из чего он собран, — один набор. Стол и движок
читают только пять блоков, рецепта они не видят.
"""
import io
import json
import os
import re

from .recipe import classes_of
from .recipeform import recipe_field
from .refs import BLOCKS, load_json

RECIPE_FILE = 'build.json'


def _sheet_in(d):
    return any(os.path.exists(os.path.join(d, f)) for f in [b + '.json' for b in BLOCKS] + [RECIPE_FILE])


def sheet_dir(path):
    """
    Папка с блоками листа: сама папка — если она `sheet` или лист лежит прямо в ней; её
    `sheet/` — если лист там (приключение, герой, сохранённый раньше); иначе — сама папка.
    """
    path = os.path.abspath(path)
    if os.path.basename(path) == 'sheet' or _sheet_in(path):
        return path
    nested_dir = os.path.join(path, 'sheet')
    return nested_dir if _sheet_in(nested_dir) else path


def folder_name(recipe):
    """
    «Лира (Бард)»: имя героя и первый класс, без знаков, которых не бывает в именах папок. У героя нескольких классов —
    тоже первый: он не меняется никогда, а папку создаёт только запись нового героя (обновление и повышение пишут в
    ту же папку, `hero_dir`), — метка не устаревает.
    """
    name = (recipe_field(recipe, 'name') or '').strip() or 'Безымянный'
    class_ = first_class(recipe)
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', '%s (%s)' % (name, class_) if class_ else name)
    return s.strip(' .') or 'Безымянный'


def first_class(recipe):
    """Первый класс рецепта; нет его — пусто."""
    return next((cls for cls, _subclass, _level in classes_of(recipe or {})), '')


def class_change(path, recipe, classes):
    """
    Первый класс рецепта `recipe` — не тот, что у папки `path`: (было, стало, откуда «было»): 'hero' — у героя в папке
    (рецепт в ней), 'name' — в названии папки («Лира (Бард)», у папки `sheet` — папки над ней: последние скобки с одним из
    `classes`, id классов справочника; папка после смены класса не переименовывается). Те же или не узнать — None.
    """
    path = os.path.abspath(path)
    named = os.path.basename(os.path.dirname(path) if os.path.basename(path) == 'sheet' else path)
    now = first_class(recipe)
    for was, source in ((first_class(read_recipe(path)), 'hero'),
                        (next((x for x in reversed(re.findall(r'\(([^()]*)\)', named)) if x in classes), ''), 'name')):
        if was and now and was != now:
            return was, now, source
    return None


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
    return [b + '.json' for b in BLOCKS if os.path.exists(os.path.join(d, b + '.json'))]


def read_sheet(path):
    """Пять блоков готового листа или None, если какого-то нет."""
    d = sheet_dir(path)
    out = {}
    for b in BLOCKS:
        f = os.path.join(d, b + '.json')
        if not os.path.exists(f):
            return None
        out[b] = load_json(f)
    return out


def read_recipe(path):
    f = os.path.join(sheet_dir(path), RECIPE_FILE)
    if not os.path.exists(f):
        return None
    return load_json(f)


def _write(f, data):
    tmp = f + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    os.replace(tmp, f)


def write(path, sheet, recipe):
    """Пишет блоки листа и рецепт; возвращает папку листа. Есть ли уже лист — решает вызывающий."""
    d = sheet_dir(path)
    os.makedirs(d, exist_ok=True)
    for b in BLOCKS:
        _write(os.path.join(d, b + '.json'), sheet[b])
    _write(os.path.join(d, RECIPE_FILE), recipe)
    return d
