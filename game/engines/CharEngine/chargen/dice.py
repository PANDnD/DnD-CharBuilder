# -*- coding: utf-8 -*-
"""
Кость — одна грамматика на проект: бросок справочников и листа («1к8», «1к4+1», число — урон без
костей, «1» у безоружного удара) и ввод боя («1d8+2», «2d6+1d8+3»). Слагаемое броска (`TERM`) —
кости «NкM» или «NdM» (сколько можно не писать: «к6») либо число. Запись броска в справочниках —
«NкM», «NкM+K» («1к4+1», «10к6+40») или число (`бросок_годен`); вид кости — «кM» («к10» — кость
хитов, «к8» — кость превосходства; `вид_годен`). Читают лист конструктора (`простые_кости`,
`число`, `среднее`, `add_dice`, `грани`) и движок: `dmlib.dicecalc` (разбор и запись броска — `parse_roll`,
`write_roll`, ошибка разбора `RollError`) и проверка словаря (`mechcheck._check`, виды `dice` и `die`) — через
`mechanics.chargen_module`.
"""
import re

from .common import МИНУС


# слагаемое броска: знак, кости «NкM» / «NdM» или число
TERM = re.compile(r'\s*([+\-])?\s*(?:(\d*)\s*[dкDК]\s*(\d+)|(\d+))(?!\w)')
# кости через «к» внутри текста — их показ через «d»
DIE_K = re.compile(r'(?<!\w)(\d*)к(\d+)')
# бросок одними костями одного вида: «2к6»
ROLL = re.compile(r'^(\d+)к(\d+)$')
# вид кости: «к10»
DIE = re.compile(r'^к(\d+)$')
# запись броска в справочниках: кости одного вида и прибавка со знаком — «1к4+1»
ROLL_PLUS = re.compile(r'^\d+к\d+(?:[+%s]\d+)?$' % МИНУС)


def простые_кости(x):
    """«2к6» → (2, 6); не кости одного вида без прибавки (число, «1к4+1», «к6») — None."""
    m = ROLL.match(x) if isinstance(x, str) else None
    return (int(m.group(1)), int(m.group(2))) if m else None


def бросок_годен(x):
    """Запись броска справочника: «NкM», «NкM+K» или число (не строкой) не меньше 0."""
    if isinstance(x, str):
        return bool(ROLL_PLUS.match(x))
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def вид_годен(x):
    """Запись вида кости: «кM»."""
    return isinstance(x, str) and bool(DIE.match(x))


def грани(кость):
    """Грани вида кости: «к10» → 10; не вид кости — ValueError."""
    m = DIE.match(кость) if isinstance(кость, str) else None
    if not m:
        raise ValueError('не вид кости: «%s»' % кость)
    return int(m.group(1))


def число(x):
    """Бросок без костей — число: 5 или «5» → 5; кости или не бросок — None."""
    if isinstance(x, int) and not isinstance(x, bool):
        return x
    return int(x) if isinstance(x, str) and x.isdigit() else None


def среднее(кости, строго=False):
    """
    Среднее броска: «1к6» → 3.5, «1» → 1 (урон безоружного удара без костей); не кости — 0,
    `строго` — ошибка (выбор оружия клинка по среднему не должен молча терять кость «1к6+1»).
    """
    к = простые_кости(кости)
    if к:
        return к[0] * (к[1] + 1) / 2
    n = число(кости)
    if строго and n is None:
        raise ValueError('кость не разобрана: «%s»' % кости)
    return n or 0


class RollError(ValueError):
    """Запись броска не читается (`parse_roll`)."""


def parse_roll(text):
    """
    «1d8+2 колющий» → ([(1, 8)], 2, 'колющий'): кости (сколько, грани), прибавка и что осталось словом — вид урона.
    Читаются «2d6+1d8+3», «5» и запись через «к» листа и справочников — «1к8+2», минус — и «-», и «−». Не читается или
    кости со знаком минус — `RollError`. Разбор один на проект: бой движка зовёт его через `dmlib.dicecalc.parse_dice`.
    """
    s = str(text or '').replace(МИНУС, '-').strip()
    pos, dice, plus, first = 0, [], 0, True
    while True:
        m = TERM.match(s, pos)
        if not m or (not first and not m.group(1)):
            break
        if m.group(3):
            if m.group(1) == '-':
                raise RollError('кости со знаком минус не бывают: «%s»' % text)
            dice.append((int(m.group(2) or 1), int(m.group(3))))
        else:
            plus += (-1 if m.group(1) == '-' else 1) * int(m.group(4))
        pos, first = m.end(), False
    if first:
        raise RollError('не читаются кости «%s» — пиши как 1d8+2 или 2d6+1d8+3' % text)
    return dice, plus, s[pos:].strip(' ,;')


def roll_bounds(text):
    """
    Пределы броска записью справочника: «1к8+1» → (2, 9), «1к4−1» → (0, 3), число — (оно, оно); меньше нуля не
    бывает. Не бросок или остаток словом — `RollError`. Читает запас вещи при находке (`itemref.item_stock`: «всего»
    в пределах броска `build.found`) и сверка формы.
    """
    dice, plus, rest = parse_roll(str(text))
    if rest:
        raise RollError('не бросок: «%s»' % text)
    return max(0, sum(n for n, _f in dice) + plus), max(0, sum(n * f for n, f in dice) + plus)


def write_roll(dice, plus=0, die='к'):
    """
    Бросок записью: [(1, 8)], 2 → «1к8+2» (`die` — буква кости: «к» листа и справочников, «d» боя), отрицательная
    прибавка — через `МИНУС`; без костей — число строкой. Обратная `parse_roll`.
    """
    s = '+'.join('%s%s%s' % (n, die, f) for n, f in dice)
    if not s:
        return str(plus)
    if plus:
        s += '%s%s' % ('+' if plus > 0 else МИНУС, abs(plus))
    return s


def add_dice(dice, plus, times=1):
    """
    Бросок «`dice` + `plus` × `times`» одной записью через «к» — точная сумма слагаемыми: кости одной грани
    складываются по числу костей (порядок граней — как в `dice`, новые — в конце), числа — числом. «1к8» + 3 →
    «1к8+3», «10к6+40» + «3к6» × 2 → «16к6+40», «2к8» + «1к6» × 2 → «2к8+2к6», 5 + 5 × 2 → «15», «1к4+1» + 3 →
    «1к4+4»; без прибавки — бросок как есть. Не бросок или остаток словом («1к6 огонь») — `RollError`.
    """
    base, base_plus, rest = parse_roll(str(dice))
    more, more_plus, more_rest = parse_roll(str(plus))
    if rest or more_rest:
        raise RollError('не бросок: «%s» + «%s»' % (dice, plus))
    counts = {}
    for n, f in base + [(n * times, f) for n, f in more]:
        counts[f] = counts.get(f, 0) + n
    return write_roll([(n, f) for f, n in counts.items() if n], base_plus + more_plus * times)
