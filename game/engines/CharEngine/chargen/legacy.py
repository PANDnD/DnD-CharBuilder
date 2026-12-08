# -*- coding: utf-8 -*-
"""
Наследие: записи справочников прежней редакции у героя и в кампании новой (2024 — книги 2014, которые игрок открыл при
создании героя). Хозяин списков допуска — файлов `LISTS` в папке `editions` места `system`: `from` — редакция наследия,
`books` — её книги, которые открываются наследием, `admit` — {файл: [id]} допущенных записей, `redirect` — {id прежней
редакции: id новой}, куда ведёт ссылка на заменённую запись. Записи не копируются: их читают из папки прежней редакции
по списку. Слово игрока 06.12: допускается «только 2014» в файлах `LEGACY_FILES`; подрасы и черты — вслед за расой;
id новой редакции всегда побеждает. Сторож списка — проверка разработки `refcheck_legacy.py`.
"""
import copy
import os
from dataclasses import dataclass, field

from .books import TITLES, split as source_books
from .refs import Refs, RefError, installed, load_json, reference_dir

# Списки допуска по редакции, которая открывает наследие: имя файла в папке `editions` места `system`.
LISTS = {'2024': 'legacy-2024.json'}
# Файлы справочников, из которых допускается наследие (слово игрока 06.12): правила, классы, черты, предыстории — нет.
LEGACY_FILES = ('spells', 'bestiary', 'magic-items', 'equipment', 'tools', 'languages', 'races')


def list_file(edition):
    """Путь списка допуска редакции `edition` (`LISTS`) или None — наследия у неё нет."""
    name = LISTS.get(edition)
    return installed('system', 'editions', name) if name else None


def legacy_list(edition):
    """
    Список допуска редакции `edition` (документ файла `list_file`) или None — наследия у неё нет. Файла нет или в нём
    нет `from`, `books`, `admit`, `redirect` — `RefError`: наследие молча не пропадает.
    """
    path = list_file(edition)
    if path is None:
        return None
    if not os.path.isfile(path):
        raise RefError('нет списка наследия редакции %s: %s' % (edition, path))
    doc = load_json(path)
    missing = [k for k in ('from', 'books', 'admit', 'redirect') if k not in doc]
    if missing:
        raise RefError('в списке наследия %s нет полей: %s' % (os.path.basename(path), ', '.join(missing)))
    return doc


@dataclass(frozen=True)
class Legacy:
    """
    Записи наследия для `Refs` новой редакции: `books` — открытые книги прежней (по порядку списка), `records` —
    [(файл, раздел, id, запись)] допущенных записей этих книг, готовых к сборке (`_prepared`), `titles` — {(файл,
    раздел): заголовок раздела} прежней редакции, `dropped` — {id записи расы: выборы, снятые сборкой вида
    (`species_dropped`)}: карточка вида говорит о них строкой.
    """
    books: tuple
    records: list = field(default_factory=list)
    titles: dict = field(default_factory=dict)
    dropped: dict = field(default_factory=dict)


def selectable(edition):
    """Книги прежней редакции, которые открываются наследием у редакции `edition`: {код: название}; наследия нет — {}."""
    doc = legacy_list(edition)
    return {b: TITLES[b] for b in doc['books']} if doc else {}


def open_books(edition, books):
    """Коды книг наследия редакции `edition` среди книг рецепта `books`, по порядку списка; наследия нет — ()."""
    return tuple(b for b in selectable(edition) if b in books)


def _redirected(value, redirect):
    """Значение `build` со ссылками прежней редакции на заменённые записи — id новой (`redirect`), вглубь; копия."""
    if isinstance(value, str):
        return redirect.get(value, value)
    if isinstance(value, dict):
        return {k: _redirected(v, redirect) for k, v in value.items()}
    if isinstance(value, list):
        return [_redirected(v, redirect) for v in value]
    return value


def as_species(build):
    """
    Сборка расы прежней редакции как вида новой (шаг Е8, слово игрока 06.12; PHB 2024 «Предыстории и виды в ранее
    выпущенных книгах»): увеличения характеристик и языки даёт происхождение, не вид. Правило на ключи, не на записи:
    без `asi`, `replace.asi`, `languages`, пометок к языкам (`marks` с `field: languages`) и выборов языка (`languages`)
    и прибавки (`abilities` с `bonus`). Размер, скорость, чувства, черты и прочее — как есть. Копия.
    """
    out = {k: v for k, v in build.items() if k not in ('asi', 'languages')}
    if 'replace' in build:
        out['replace'] = {k: v for k, v in build['replace'].items() if k != 'asi'}
        if not out['replace']:
            del out['replace']
    if 'marks' in build:
        out['marks'] = [m for m in build['marks'] if not (isinstance(m, dict) and m.get('field') == 'languages')]
        if not out['marks']:
            del out['marks']
    if 'choices' in build:
        out['choices'] = [c for c in build['choices'] if not _dropped_choice(c)]
        if not out['choices']:
            del out['choices']
    return out


def _dropped_choice(choice):
    """Что даёт выбор сборки расы, которого у вида нет (`as_species`): 'languages' — язык, 'abilities' — прибавку; иначе ''."""
    if not isinstance(choice, dict):
        return ''
    return 'languages' if 'languages' in choice else 'abilities' if 'abilities' in choice and 'bonus' in choice else ''


def species_dropped(build):
    """Выборы сборки расы, которые снимает `as_species`, по виду: ('abilities', 'languages') — что есть, по порядку."""
    kinds = {_dropped_choice(c) for c in build.get('choices') or []}
    return tuple(k for k in ('abilities', 'languages') if k in kinds)


# Книжные строки расы прежней редакции о том, чего у вида нет (`as_species`): карточка их не показывает.
SPECIES_DROPPED_TEXT = ('asi', 'languages')


def _prepared(file, rec, redirect):
    """
    Запись наследия файла `file` для сборки — копия: ссылки `build` на заменённые записи ведут в новую редакцию; у рас
    (раса, подраса, черта) — сборка вида (`as_species`) и без книжных строк о прибавках и языках
    (`SPECIES_DROPPED_TEXT`).
    """
    out = copy.copy(rec)
    if file == 'races':
        out = {k: v for k, v in out.items() if k not in SPECIES_DROPPED_TEXT}
    if 'build' in rec:
        out['build'] = _redirected(rec['build'], redirect)
        if file == 'races':
            out['build'] = as_species(out['build'])
    return out


def part(edition, books):
    """
    Наследие редакции `edition` при книгах рецепта `books` (`Legacy`) или None — у редакции наследия нет или книг
    прежней в `books` нет. Читаются файлы `admit`, которые лежат в папке прежней редакции (в срезе конструктора
    бестиария 2014 нет — нет и существ наследия, как нет бестиария 2014); запись берётся, если её книга открыта.
    """
    opened = open_books(edition, books)
    if not opened:
        return None
    doc = legacy_list(edition)
    folder = reference_dir(doc['from'])
    out = Legacy(opened)
    for file, ids in doc['admit'].items():
        path = os.path.join(folder, file + '.json')
        if not os.path.isfile(path):
            continue
        wanted = set(ids)
        for sid, sec in load_json(path)['sections'].items():
            out.titles[file, sid] = sec.get('title') or sid
            for rid, rec in (sec.get('records') or {}).items():
                if rid in wanted and any(b in opened for b in source_books(rec.get('source'))):
                    out.records.append((file, sid, rid, _prepared(file, rec, doc['redirect'])))
                    dropped = species_dropped(rec.get('build') or {}) if file == 'races' else ()
                    if dropped:
                        out.dropped[rid] = dropped
    return out


def legacy_refs(edition, books, **where):
    """`Refs` редакции `edition` с наследием книг рецепта `books` (`part`); `where` — папки `Refs` (root, blank…)."""
    return Refs(edition=edition, legacy=part(edition, books), **where)
