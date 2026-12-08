# -*- coding: utf-8 -*-
"""
Часть урона строкой (форма словаря `form.damage_part`: кости `dice` и вид `type`): «1к8 рубящий»,
с прибавкой и костями сверх — «1к8+3 рубящий + 1к8 излучение». Одна сборка на всех: строки атаки и
пункты `on_attack` листа, урон заклинаний, строка таблицы снаряжения (`gearrow`), карточка вещи
сервера. Подписи вида — перечень `form.damage_types`; вид `weapon` («как у оружия строки») — вид
урона оружия строки. Записи по id даёт читатель (`lookup`): лист, сервер и показ движка.
Урон заклинания строкой (`spell_parts`, `spell_line`): кости на уровне героя и ячейке, число раз,
части одного вида, «к попаданию оружием», условие и рост от ячейки — одна сборка на лист и бой.
"""
from . import ifform
from .dice import add_dice, num
from .upcast import growth_words, part_at

KINDS = 'form.damage_types'
# Модификатор характеристики словом — у урона и лечения заклинания без героя (каталог конструктора, `mod` None).
MOD_WORD = 'мод.'
# вид `weapon` — как у оружия строки: подпись — `plus` ключа `type` формы `on_hit`
WEAPON = 'weapon'
ON_HIT_FORM = 'form.on_hit'
# Подпись добавки урона заклинания `deals[].extra` без вида атаки (`from`, 2014): «+1к6 излучение к попаданию оружием».
EXTRA_WEAPON = 'к попаданию оружием'
# Описание части урона в словаре: подписи вида атаки добавки (`from`) и роста.
DEALS = 'mech.deals'


def damage_kind(lookup, kind, of_weapon=None):
    """Подпись вида урона («излучение»); `weapon` — вид урона оружия строки (`of_weapon`), без него — «как у оружия»."""
    if kind == WEAPON and of_weapon:
        kind = of_weapon
    if kind == WEAPON:
        return ((lookup(ON_HIT_FORM) or {}).get('keys', {}).get('type', {}).get('plus') or {}).get(WEAPON, kind)
    return ((lookup(KINDS) or {}).get('values') or {}).get(kind, kind)


def kind_short(lookup, kind):
    """Вид урона на плашке: сокращение формы (`abbr`: «руб.»), без сокращения — полная подпись («огонь»)."""
    return ((lookup(KINDS) or {}).get('abbr') or {}).get(kind) or damage_kind(lookup, kind)


def part_kind(lookup, part, of_weapon=None):
    """
    Подпись вида части: один вид (`type`) или один из списка по условию либо на выбор (`types`: «звук или кислота»);
    без вида — ''.
    """
    if part.get('type'):
        return damage_kind(lookup, part['type'], of_weapon)
    return ' или '.join(damage_kind(lookup, t) for t in part.get('types') or [])


def with_kind(dice, kind):
    """«2к10» и «огонь» → «2к10 огонь»; без вида — кости как есть."""
    return '%s %s' % (dice, kind) if kind else str(dice)


def damage(dice, bonus, kind, beyond=()):
    """
    Урон строкой: «1к8+3 рубящий + 1к8 излучение». Кости без «к» («1» у безоружного удара) — сразу
    числом, меньше 0 не бывает; `kind` — подпись (`damage_kind`); `beyond` — готовые части своим видом.
    """
    n = num(dice)
    as_number = str(max(0, n + bonus)) if n is not None else add_dice(dice, bonus)
    return with_kind(as_number, kind) + ''.join(' + ' + x for x in beyond)


def part(lookup, part_, bonus=0, of_weapon=None):
    """Часть урона `{dice, type}` строкой: «1к8 рубящий», с прибавкой — «1к8+3 рубящий»."""
    return damage(part_['dice'], bonus, part_kind(lookup, part_, of_weapon))


def spell_part(lookup, part, mod, level, slot, base, kind=None):
    """
    Одна часть урона заклинания (`mech.deals[i]`) без обёртки: «2к10 огонь», «3 × 1к4+1 силовое поле» — кости на
    уровне персонажа `level` (`by_level`) и на ячейке `slot` заклинания уровня `base` (`upcast.part_at`), модификатор
    `mod` — у части с `mod`. Костей нет (без `dice` до первого уровня `by_level`): с `mod` — один модификатор числом
    («3 огонь»), без него — None; добавка к попаданию (`extra`) без костей — None и с `mod` (клинок до 5 уровня:
    «Могущественное колдовство» ставит `mod` всем частям, но урона при попадании ещё нет). «+… к попаданию оружием»,
    условие и рост словами («(+… за уровень ячейки выше)») ставит `spell_line`; строка атаки клинка берёт часть как
    есть. `kind` — подпись вида вместо своей (`spell_parts`: у частей одного вида — одна, у последней). `mod` None —
    героя нет (каталог конструктора): модификатор словом (`MOD_WORD`: «1к8 + мод.», «мод. огонь»).
    """
    if not part_at(part, None, base, lookup, level)[0] and (not part.get('mod') or part.get('extra')):
        return None
    dice, count = part_at(part, slot, base, lookup, level)
    if mod is None and part.get('mod'):
        text = add_dice(dice, 0) + ' + ' + MOD_WORD if dice else MOD_WORD
    else:
        text = add_dice(dice, (mod or 0) if part.get('mod') else 0) if dice else str(max(0, mod or 0))
    if count:
        text = '%d × %s' % (count, text)
    return with_kind(text, part_kind(lookup, part) if kind is None else kind)


def spell_parts(lookup, deals, mod, level, slot, base):
    """
    Части урона заклинания `[(часть mech.deals, её урон — spell_part)]`. Части одного вида (`same_type` — того же
    вида, что часть перед ней: «Снаряд хаоса» 2к8 + 1к6) подписаны видом один раз, у последней: «2к8» и «1к6 звук или
    кислота …» — `spell_line` соединит их через « + ». Модификатор (`mod`) ставится каждой части со своим флагом — у
    группы одного урона он должен стоять у одной части (сегодня ни у одной записи с `same_type` его нет).
    """
    out = []
    for i, d in enumerate(deals):
        head = next((x for x in reversed(deals[:i + 1]) if not x.get('same_type')), d)
        after = deals[i + 1] if i + 1 < len(deals) else {}
        kind = '' if after.get('same_type') else part_kind(lookup, head)
        out.append((d, spell_part(lookup, d, mod, level, slot, base, kind)))
    return out


def extra_word(lookup, part):
    """
    Подпись добавки урона `part` (`deals[].extra`): по виду атаки `from` — подпись значения словаря («при попадании
    броском атаки», 2024: слова next.dnd.su у каждой записи); без него — `EXTRA_WEAPON` (2014).
    """
    if not part.get('from'):
        return EXTRA_WEAPON
    return lookup(DEALS)['keys']['from']['values'][part['from']]


def spell_line(lookup, parts, slot=None):
    """
    «2к10 огонь», «3 × 1к4+1 силовое поле», «+1к6 к попаданию оружием»: урон заклинания строкой из готовых частей
    `[(часть mech.deals, её урон — spell_part)]` — здесь только обёртка: «+… к попаданию оружием» (подпись добавки —
    `extra_word`); условие (`if`) и
    рост от ячейки — в одних скобках через «; »: «5 холод (+5 за уровень ячейки выше; существу, попавшему …)»;
    части без урона на этом уровне (None) нет. `slot` — ячейка известна («адское
    возмездие» тифлинга как 2-го уровня — 3к10): прибавка уже в костях, роста в скобках нет, скобка условия остаётся. Часть того же вида (`same_type`)
    клеится через « + » к предыдущей части подборки — голова её группы должна быть в той же подборке. Подпись вида атаки
    (`from`, 2024) — один раз на строку, у первой показанной добавки с ним: «+2к8 излучение при попадании Рукопашным
    оружием или Безоружным ударом (…); +1к8 излучение (цель: …)»; без `from` (2014) — у каждой добавки, как была.
    """
    out, said = [], set()
    for d, s in parts:
        if s is None:
            continue
        if d.get('extra'):
            s = '+%s' % s if d.get('from') in said else '+%s %s' % (s, extra_word(lookup, d))
            if d.get('from'):
                said.add(d['from'])
        growth = growth_words(d, lookup, lookup(DEALS)['keys'])
        notes = [growth] if growth and slot is None else []
        if d.get('if'):
            notes.append(ifform.words(d['if'], lookup))
        if notes:
            s += ' (%s)' % '; '.join(notes)
        # часть того же вида (`same_type`) — одним уроном с частью перед ней: «2к8 + 1к6 …»
        if d.get('same_type') and out:
            out[-1] += ' + ' + s
        else:
            out.append(s)
    return '; '.join(out)
