# -*- coding: utf-8 -*-
"""
«Не складывается» у героя нескольких классов, правило `first` (`build.no_stack: first`, `refs.NO_STACK_FIRST`; PHB,
гл. 6): умение — только от класса, давшего его раньше («Защита без доспехов» варвара и монаха). Одна функция у сборки
(`recipe._no_stack_taken`) и справочника героя движка (`dmlib.hero.build`, через `mechanics.chargen_module`). Правило
`best` — у ресурсов (`sources._join_no_stack`).
"""
from .refs import NO_STACK_FIRST


def no_stack_repeat(rid, taken, build_of, title_of):
    """
    Умение записи `rid` не наступает: у неё `no_stack: first`, и среди уже полученных `taken` (id записей, по порядку
    получения) есть другая запись с тем же правилом и тем же заголовком. `build_of(id)` — сборка записи, `title_of(id)`
    — её заголовок: у сборки — `Refs`, у движка — свои читатели справочника.
    """
    if not rid or build_of(rid).get('no_stack') != NO_STACK_FIRST:
        return False
    title = title_of(rid)
    return any(x != rid and build_of(x).get('no_stack') == NO_STACK_FIRST and title_of(x) == title for x in taken)
