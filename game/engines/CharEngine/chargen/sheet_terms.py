# -*- coding: utf-8 -*-
"""
Лист героя: «что это» у подписей (`about`) — окно стола и конструктора у слова, без значка (Р6-8 П7). Текст — запись
справочника, разметкой листа (`to_html`): характеристики, плитки табло, хиты, кости хитов и «Вдохновение» — записи
`sheet.<id строки листа>` (`system/templates/sheet-terms.json`, `refs.sheet_terms_file`: канон движка его не
читает); навыки — текст своей записи `skill.*`; строки атаки — у мастерства `about`, у свойств оружия `parts` по слову
(`sheet_weapon_marks._weapon_marks`). Нет записи —
нет поля: свои плитки мастера, чувства, ресурсы умений (у них окно — описание умения).
"""
from .sheet_html import to_html

# Префикс записей «что это» строк листа: `sheet.` + `id` строки (`str`, `ac`, `hitdice`, `inspiration`) или `hp`.
TERM_PREFIX = 'sheet.'
HP_TERM = 'hp'


def term_text(refs, rid):
    """Текст записи `rid` разметкой листа — поле `about`; нет записи или текста — None."""
    text = (refs.records.get(rid) or {}).get('text')
    return to_html(text) if text else None


def add_terms(refs, s):
    """
    Поле `about` блока `sheet` листа `s`: строки характеристик, плитки табло и ресурсы — по `id` строки, хиты — `hp`;
    запись `sheet.<id>` есть — поле есть. Навыки получают его при сборке (`term_text` их записи).
    """
    for row in (s.get('abilities') or []) + (s.get('stats') or []) + (s.get('resources') or []):
        about = term_text(refs, TERM_PREFIX + str(row.get('id')))
        if about:
            row['about'] = about
    about = term_text(refs, TERM_PREFIX + HP_TERM)
    if about and s.get('hp') is not None:
        s['hp']['about'] = about
