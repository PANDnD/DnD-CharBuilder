# -*- coding: utf-8 -*-
"""
Общие мелочи сборки: знак числа, ключ сортировки по алфавиту, таблица «с уровня N», слово при числе.
Сюда идёт только то, что берут три и больше разделов и у чего нет раздела-хозяина
(и `МИНУС`, без которого нет `знак`), и разбор, одинаковый у движка и сборки (`named_numbers`).
"""


МИНУС = '−'


def знак(n):
    return '+%d' % n if n >= 0 else '%s%d' % (МИНУС, -n)


def слово(n, формы):
    """Слово при числе: `формы` на 1, 2 и 5 — 1 фут, 2 фута, 5 футов."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return формы[0]
    return формы[1] if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else формы[2]


def слово_атаки(n):
    """Слово при числе атак: «1 атака», «2 атаки»."""
    return слово(n, ('атака', 'атаки', 'атак'))


def ключ(s):
    """Ключ сортировки по алфавиту: регистр не важен, «ё» = «е»."""
    return str(s).lower().replace('ё', 'е')


def на_уровне(строки, ур):
    """
    Таблица «с уровня N» — одна форма у всех (решение игрока 17.10.2026): список строк с
    `level` (`attacks`, `speed_levels`, `cantrips`, `spells_known`, `progression`, `by_level`,
    `by_slot`, `marks.levels`, `aura.levels`). Строки с `level` не выше `ур`, слитые по порядку уровней — позднее поле
    перекрывает раннее («Ярость»: на 3 уровне только `total`, на 9 только `die`); ни одна не
    достигнута — {}.
    """
    out = {}
    for p in sorted(строки or [], key=lambda p: p['level']):
        if p['level'] <= ур:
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
