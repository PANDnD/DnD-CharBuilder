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

Правила здесь работают над снимком папки, а не над диском: снимок — {name, files}, `name` — имя папки (у папки
`sheet` — с папкой над ней, «Лира (Бард)/sheet», если хранилище её знает), `files` — {путь внутри папки: текст}
для рецепта и пяти блоков на верхнем уровне и в `sheet/`, `dirs` — {подпапка: её снимок или None — не прочитана}
(правилам не нужен: по нему сервер находит папку героя «Имя (Класс)»). `write` отвечает тем же {путь: текст} — что
записать.
Читает папку диска в снимок `read_folder`, пишет на диск `put`; у сайта снимок читает и пишет страница.
"""
import io
import json
import os
import re

from .homebrewgear import SNAPSHOT_PATH
from .recipe import classes_of
from .recipeform import recipe_field
from .refs import BLOCKS

RECIPE_FILE = 'build.json'
SHEET_FILES = tuple(b + '.json' for b in BLOCKS) + (RECIPE_FILE,)
NESTED = 'sheet'
# что хранилище может записать в папку героя: рецепт и блоки листа — в неё или в её `sheet/` (`write`)
WRITABLE = frozenset(SHEET_FILES) | {NESTED + '/' + f for f in SHEET_FILES}
# отказ хранилища, когда `writable` ложно
WRITABLE_SAID = 'files — {файл листа или рецепта: текст}: ' + ', '.join(sorted(WRITABLE))


def writable(files):
    """Можно ли хранилищу записать `files` — {путь из `WRITABLE`: текст} (ответ `write`)."""
    return isinstance(files, dict) and all(k in WRITABLE and isinstance(v, str) for k, v in files.items())
# ключ блока `meta`: дата и время сборки конструктора, что записал лист, `ГГГГММДДЧЧММ` UTC (`write`)
BUILDER = 'builder'


def layout():
    """Что читать из папки героя в снимок: имена рецепта и блоков листа и подпапка листа — для хранилища страницы."""
    return {'files': sorted(SHEET_FILES), 'nested': NESTED}


def _base(folder):
    """Имя самой папки снимка, без папки над ней."""
    return folder['name'].rsplit('/', 1)[-1]


def _sheet_in(folder, d):
    return any(_at(d, f) in folder['files'] for f in SHEET_FILES)


def _at(d, f):
    return d + '/' + f if d else f


def sheet_dir(folder):
    """
    Где в папке блоки листа: '' — в ней самой (она `sheet` или лист лежит прямо в ней); `sheet` — в её `sheet/`
    (приключение, герой, сохранённый раньше); листа нет — ''.
    """
    if _base(folder) == NESTED or _sheet_in(folder, ''):
        return ''
    return NESTED if _sheet_in(folder, NESTED) else ''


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


def class_change(folder, recipe, classes):
    """
    Первый класс рецепта `recipe` — не тот, что у папки `folder`: (было, стало, откуда «было»): 'hero' — у героя в папке
    (рецепт в ней), 'name' — в названии папки («Лира (Бард)», у папки `sheet` — папки над ней: последние скобки с одним из
    `classes`, id классов справочника; папка после смены класса не переименовывается). Те же или не узнать — None.
    """
    parts = folder['name'].split('/')
    named = parts[-2] if parts[-1] == NESTED and len(parts) > 1 else parts[-1]
    now = first_class(recipe)
    for was, source in ((first_class(read_recipe(folder)), 'hero'),
                        (next((x for x in reversed(re.findall(r'\(([^()]*)\)', named)) if x in classes), ''), 'name')):
        if was and now and was != now:
            return was, now, source
    return None


def hero_dir(folder, recipe):
    """
    Куда писать героя: '' — в саму папку, иначе имя новой папки в ней. Выбрана папка героя — в ней (или в её `sheet/`)
    уже лист или рецепт, или это сама `sheet` (обновление, повышение уровня) — она. Иначе это папка, где герои лежат: в
    ней — новая папка «Имя (Класс)».
    """
    if _base(folder) == NESTED or existing(folder) or read_recipe(folder) is not None:
        return ''
    return folder_name(recipe)


def existing(folder):
    """Блоки листа, которые в папке уже есть."""
    d = sheet_dir(folder)
    return [b + '.json' for b in BLOCKS if _at(d, b + '.json') in folder['files']]


class FolderError(ValueError):
    """Файл листа или рецепта в папке героя — не JSON: текстом для страницы (сервер — 400) и окна запуска."""


def _load(folder, f):
    """Файл `f` папки листа снимка `folder` разобранным JSON; не JSON — `FolderError` с именем файла и папки."""
    path = _at(sheet_dir(folder), f)
    try:
        return json.loads(folder['files'][path])
    except json.JSONDecodeError as e:
        raise FolderError("%s в папке %s — не JSON (строка %d, знак %d): файл испорчен, герой не открыт"
                          % (path, folder['name'], e.lineno, e.colno)) from e


def read_sheet(folder):
    """Пять блоков готового листа или None, если какого-то нет."""
    if len(existing(folder)) < len(BLOCKS):
        return None
    return {b: _load(folder, b + '.json') for b in BLOCKS}


def read_recipe(folder):
    """Рецепт героя из папки; нет его — None."""
    if _at(sheet_dir(folder), RECIPE_FILE) not in folder['files']:
        return None
    return _load(folder, RECIPE_FILE)


def _text(data):
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def write(folder, sheet, recipe, builder=None):
    """
    Что записать в папку `folder`: {путь внутри неё: текст} — блоки листа и рецепт туда, где лежит лист (`sheet_dir`).
    Есть ли уже лист — решает вызывающий. `builder` — сборка конструктора, что пишет лист (`update.versions.stamp`):
    ключ `BUILDER` блока `meta`; None (папка разработки, версии нет) — ключа нет, прежний убирается.
    """
    d = sheet_dir(folder)
    blocks = dict(sheet, meta=_with_builder(sheet['meta'], builder))
    out = {_at(d, b + '.json'): _text(blocks[b]) for b in BLOCKS}
    out[_at(d, RECIPE_FILE)] = _text(recipe)
    return out


def _with_builder(meta, builder):
    """Копия блока `meta` с ключом `BUILDER` = `builder` или без него (`builder` None)."""
    out = {k: v for k, v in meta.items() if k != BUILDER}
    if builder:
        out[BUILDER] = builder
    return out


def read_folder(path):
    """
    Снимок папки диска `path`: рецепт и блоки листа на верхнем уровне и в `sheet/`, тексты как есть, с концами строк;
    хоумбрю кампании (`homebrewgear.SNAPSHOT_PATH`: у самой папки, у папки `sheet` — над ней), если есть; `dirs` —
    подпапки верхнего уровня, кроме `sheet` (её файлы уже в `files`), значения None — не прочитаны. Папки нет —
    пустой снимок: её создаст запись.
    """
    path = os.path.abspath(path)
    base = os.path.basename(path)
    name = os.path.basename(os.path.dirname(path)) + '/' + base if base == NESTED else base
    files = {}
    for d in ('', NESTED):
        for f in SHEET_FILES:
            p = os.path.join(path, d, f)
            if os.path.isfile(p):
                with io.open(p, encoding='utf-8', newline='') as fh:
                    files[_at(d, f)] = fh.read()
    # хоумбрю кампании — у папки кампании или над папкой `sheet`: вещи кампании окна «Добавить вещь»
    kept = os.path.join(os.path.dirname(path) if base == NESTED else path, *SNAPSHOT_PATH.split('/'))
    if os.path.isfile(kept):
        with io.open(kept, encoding='utf-8', errors='replace') as fh:   # не UTF-8 — разбор его не узнает (`kept_items`)
            files[SNAPSHOT_PATH] = fh.read()
    dirs = []
    if os.path.isdir(path):
        with os.scandir(path) as entries:
            dirs = sorted(e.name for e in entries if e.is_dir() and e.name != NESTED)
    return {'name': name, 'files': files, 'dirs': dict.fromkeys(dirs)}


def _inside(path, sub):
    path = os.path.abspath(path)
    return os.path.join(path, sub) if sub else path


def sheet_path(path, folder=None):
    """Папка листа на диске: `path` или её `sheet/` (`sheet_dir`). `folder` — уже прочитанный снимок `path`."""
    return _inside(path, sheet_dir(folder or read_folder(path)))


def put(path, files):
    """Записать {путь внутри папки: текст} (`write`) в папку диска `path`: каждый файл через `.tmp` и замену."""
    for rel, text in files.items():
        f = os.path.join(path, *rel.split('/'))
        os.makedirs(os.path.dirname(f), exist_ok=True)
        tmp = f + '.tmp'
        with io.open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        os.replace(tmp, f)


def write_to(path, sheet, recipe):
    """Записать лист и рецепт в папку диска `path` (`write`, `put`); возвращает папку листа."""
    folder = read_folder(path)
    put(path, write(folder, sheet, recipe))
    return sheet_path(path, folder)
