# -*- coding: utf-8 -*-
"""
Общие мелочи сборки: знак числа, ключ сортировки по алфавиту, таблица «с уровня N», слово при числе.
Сюда идёт только то, что берут три и больше разделов и у чего нет раздела-хозяина
(и `MINUS`, без которого нет `знак`), и разбор, одинаковый у движка и сборки (`named_numbers`, `timed`).
"""


MINUS = '−'


def signed(n):
    return '+%d' % n if n >= 0 else '%s%d' % (MINUS, -n)


def check_bonuses(pb):
    """
    Бонус мастерства `pb` к проверке: {proficient — с владением, expert — с компетентностью, дважды (PHB, гл. 1)}. Одно
    правило у навыка (`Sheet._sheet_skills`) и инструмента листа (`OwnedLines.tool_rows`).
    """
    return {'proficient': pb, 'expert': 2 * pb}


def word(n, word_forms):
    """Слово при числе: `word_forms` на 1, 2 и 5 — 1 фут, 2 фута, 5 футов."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return word_forms[0]
    return word_forms[1] if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else word_forms[2]


def attacks_word(n):
    """Слово при числе атак: «1 атака», «2 атаки»."""
    return word(n, ('атака', 'атаки', 'атак'))


def timed(m):
    """
    Механика записи `m` — на время: есть срок, событие `until` или длительность `duration` («Ярость»). Одно правило
    у листа (`Sheet._standing_mech`: в постоянную не берёт) и движка (`dmlib.mechanics.timed`).
    """
    return bool(m.get('until') or m.get('duration'))


def key(s):
    """Ключ сортировки по алфавиту: регистр не важен, «ё» = «е»."""
    return str(s).lower().replace('ё', 'е')


def capital(text):
    """Строка с заглавной первой буквы, остальное как есть (подписи фильтров из словарей справочника)."""
    return text[:1].upper() + text[1:]


def at_level(lines, lvl):
    """
    Таблица «с уровня N» — одна форма у всех (решение игрока 17.10.2026): список строк с
    `level` (`attacks`, `speed_levels`, `cantrips`, `spells_known`, `progression`, `by_level`,
    `by_slot`, `marks.levels`, `aura.levels`). Строки с `level` не выше `lvl`, слитые по порядку уровней — позднее поле
    перекрывает раннее («Ярость»: на 3 уровне только `total`, на 9 только `die`); ни одна не
    достигнута — {}.
    """
    out = {}
    for p in sorted(lines or [], key=lambda p: p['level']):
        if p['level'] <= lvl:
            out.update(p)
    return out


def named_numbers(text):
    """
    Пары «<кто>=<число>» через запятую («Хрум=10, Гоблин=3») → [(имя, число)] по порядку, имя без пробелов по краям;
    пустые части пропускаются, `text` пусто или None — []. Часть не той формы (нет «=», пустое имя, число не из цифр) —
    `ValueError` с этой частью: отказ своими словами говорит зовущий, он же решает о повторе и о том, кто такое имя.
    Одно правило у `--temp` урона (`dmlib.commands.fight_damage._temp_taken`) и запаса по видам (`itemref.stock_by_kind`).
    """
    out = []
    for part in [x.strip() for x in (text or '').split(',') if x.strip()]:
        name, eq, num = part.rpartition('=')
        if not eq or not name.strip() or not num.strip().isdecimal():
            raise ValueError(part)
        out.append((name.strip(), int(num)))
    return out
