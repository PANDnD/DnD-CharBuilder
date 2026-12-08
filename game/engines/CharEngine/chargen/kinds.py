# -*- coding: utf-8 -*-
"""
Вид записи справочника — по её ключам, не по тегу и не по разделу. Одна запись правил на
конструктор, справочник героя (`dmlib.hero`) и проверки: чистые функции над записью, без `Refs`
и без импортов. Файл справочника выбирает вызывающий: `base` есть и у вещей, `class` у вариантов.
"""

CONDITION_PREFIX = 'cond.'      # код id состояний (`is_condition`)


def class_head(rid, rec):
    """Заглавная запись класса: её `class` — она сама."""
    return rec.get('class') == rid


def subclass_head(rid, rec):
    """Заглавная запись подкласса: её `subclass` — она сама."""
    return rec.get('subclass') == rid


def class_feature(rec):
    """Умение класса: есть класс и уровень, подкласса нет. Без уровня — варианты и вводные, не умения."""
    return bool(rec.get('class')) and rec.get('level') is not None and not rec.get('subclass')


def subclass_feature(rec):
    """Умение подкласса: есть подкласс и уровень. Без уровня — голова и вводные записи («Приёмы»)."""
    return bool(rec.get('subclass')) and rec.get('level') is not None


def is_race(rec):
    """Раса справочника рас: разобрана (`build`), не разновидность (`base`), не особенность (`race`)."""
    return bool(rec.get('build')) and not rec.get('base') and not rec.get('race')


def is_subrace(rec):
    """Разновидность справочника рас: есть основа, и это не особенность (`race`)."""
    return bool(rec.get('base')) and not rec.get('race')


def is_background(rec):
    """
    Предыстория справочника предысторий: есть умение (2014) или черта без выбора (`build.feat`, 2024 — умения у неё нет),
    и это не запись умения (`background`).
    """
    return bool(rec.get('feature') or (rec.get('build') or {}).get('feat')) and not rec.get('background')


def is_tome(build):
    """
    Том или руководство по сборке магического предмета `build`: прибавка к характеристике (`asi`) без места ношения
    (`slot`) и основы (`base_item`) — читается, а не носится. 2014 — с `asi_max_raise` (предел выше на прибавку), 2024 —
    `asi_max: 30` («Том чистых мыслей»), «Книга восторженных деяний» — 24. Камни Йоун (`slot: none`), «Пояс дварфов»,
    «Молот грома» (`base_item`) — не тома.
    """
    return bool(build.get('asi')) and 'slot' not in build and 'base_item' not in build


def is_alignment(rec):
    """Мировоззрение справочника предысторий: есть сокращение; у статей раздела правил его нет."""
    return bool(rec.get('abbr'))


def is_language(rec):
    """Язык справочника языков: есть категория; у заголовков категорий («Обычные языки») её нет."""
    return bool(rec.get('category'))


def is_armor(rec, build=None):
    """
    Доспех или щит справочника снаряжения: строка таблицы доспехов — группа (`category`) и КД (`build.ac`); у групп
    («Лёгкий доспех») и правил («Без доспехов») группы нет, у оружия нет КД. `build` — сборка записи, когда её берут
    с наследованием основы (`Refs.build`); без него — своя `build` записи.
    """
    return bool(rec.get('category')) and 'ac' in ((rec.get('build') if build is None else build) or {})


def is_shield(rec):
    """Щит справочника снаряжения: доспех (`is_armor`) с прибавкой к КД (`build.ac.bonus`), а не основой."""
    return is_armor(rec) and 'bonus' in rec['build']['ac']


def is_condition(rid):
    """Состояние: код id `cond.*` (новый вид записи — свой префикс, `!JSON-format.md` §3); тег «состояние» — для
    поиска."""
    return str(rid).startswith(CONDITION_PREFIX)


def is_statblock(rec):
    """Статблок справочника: есть шапка `stats`; тег «статблок» — для поиска, он стоит и у статей о статблоках."""
    return isinstance(rec.get('stats'), dict)
