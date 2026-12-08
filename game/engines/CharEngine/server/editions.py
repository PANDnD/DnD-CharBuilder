"""
Редакции правил сервера конструктора: какие включены (переменная `paths.EDITIONS_ENV`), какая у страницы по умолчанию и
справочники каждой — `Refs` своей редакции с наследием открытых книг (`chargen.legacy`: книги 2014 у правил 2024),
перечитанные, когда их файлы поменялись. Ручки берут справочники редакции и книг рецепта (`of_recipe`) или названных в
запросе (`refs`); редакция не включена — 400 с причиной.
"""
import os
import threading
from pathlib import Path

from fastapi import HTTPException

from chargen.legacy import legacy_list, legacy_refs, list_file, open_books
from chargen.recipe import books_of, edition_of
from chargen.refs import (DEFAULT_EDITION, EDITIONS, dictionary_dir, reference_dir, sheet_blank_dir,
                          sheet_overlay_file, sheet_terms_file)

from .paths import EDITIONS_ENV

# (редакция, книги наследия) → (штамп файлов, Refs). Справочники без наследия держатся всегда, с наследием — последние
# `LEGACY_KEPT` сочетаний книг: каждое — ещё один `Refs` (~20 МБ), а сочетаний книг 2014 — до 64 (сайт — на DS220j).
_refs = {}
_LOCK = threading.Lock()
LEGACY_KEPT = 2


def enabled():
    """
    Включённые редакции — коды переменной `EDITIONS_ENV` через запятую, по порядку; нет её (или пусто) — только 2014.
    Читается при каждом вызове: импорт модуля окружения не читает. Код не из `chargen.refs.EDITIONS` — 500 с причиной
    на запросе (опечатка в настройке сайта видна, а не молча 2014).
    """
    codes = [x.strip() for x in os.environ.get(EDITIONS_ENV, "").split(",") if x.strip()] or [DEFAULT_EDITION]
    unknown = [x for x in codes if x not in EDITIONS]
    if unknown:
        raise HTTPException(500, "%s: нет редакции %s; есть %s" % (EDITIONS_ENV, ", ".join(unknown), ", ".join(EDITIONS)))
    return codes


def default():
    """Редакция страницы по умолчанию: 2014, если включена, иначе первая включённая."""
    codes = enabled()
    return DEFAULT_EDITION if DEFAULT_EDITION in codes else codes[0]


def _stamp(edition, legacy):
    """
    Файлы, из которых собран `Refs` редакции: справочники, словари, бланк, «что это» листа, накладка бланка; с книгами
    наследия `legacy` — и справочники прежней редакции и список наследия.
    """
    dirs = {Path(reference_dir(edition)), Path(dictionary_dir()), Path(sheet_blank_dir())}
    files = [Path(sheet_terms_file())]
    if legacy:
        dirs.add(Path(reference_dir(legacy_list(edition)['from'])))
        files.append(Path(list_file(edition)))
    files = [p for d in sorted(dirs) for p in sorted(d.glob("*.json"))] + files
    overlay = sheet_overlay_file(edition)
    files += [Path(overlay)] if overlay else []
    return tuple((str(p), p.stat().st_mtime_ns) for p in files)


def _kept(key):
    """Справочник `key` — последним использованным; сочетаний книг наследия больше `LEGACY_KEPT` — старейшее уходит."""
    _refs[key] = _refs.pop(key)
    old = [k for k in _refs if k[1]]
    for k in old[:-LEGACY_KEPT]:
        del _refs[k]


def refs(edition=None, books=()):
    """
    Справочники редакции `edition` (нет — `default`) с наследием книг `books` рецепта (`chargen.legacy.open_books`) —
    заново, если какой-то их файл поменялся; каждое сочетание в своём кэше (`_kept`). Код не из
    `chargen.refs.EDITIONS` — 400 «нет такой редакции»; не включена на этом сервере — 400.
    """
    edition = edition or default()
    if edition not in EDITIONS:
        raise HTTPException(400, "нет такой редакции правил: %s" % edition)
    if edition not in enabled():
        raise HTTPException(400, "Правила %s на этом сервере не включены." % edition)
    key = (edition, open_books(edition, books))
    stamp = _stamp(*key)
    # ручки синхронные — FastAPI зовёт их из пула потоков: чтение, сборка, перестановка и вытеснение — под одним замком
    with _LOCK:
        if _refs.get(key, (None,))[0] != stamp:
            _refs[key] = (stamp, legacy_refs(edition, books))
        _kept(key)
        return _refs[key][1]


def of_recipe(recipe):
    """Справочники редакции и книг наследия рецепта `recipe` (`chargen.recipe.edition_of`: без поля — 2014)."""
    return refs(edition_of(recipe), books_of(recipe))
