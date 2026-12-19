# -*- coding: utf-8 -*-
"""
Компоненты заклинания героя (PHB «Компоненты», план «Фокусировка и компоненты», слово игрока 11.12–12.12.2026): чем он
сейчас заменяет материальный компонент — по вещам листа (`equipment`: отметки «надето» и рук) и строкам оружия
(`spells.weapons`: оружие-фокусировка `focus` с отметкой `held`). Читатели — проверка накладывания героем в бою
(`gaps`, движок `dmlib.commands.castcomponents`) и плитка «Фокусировка» листа: какие фокусировки класса есть в
инвентаре (`focus_names`, без отметок «надето»); чем заменить материал, лист не пишет (слово игрока 13.12).

- Жестовый (С) — свободная рука; рука с фокусировкой в руке у заклинания с материалом (и у изобретателя) — тоже;
  «Боевой заклинатель» снимает требование. Для заклинаний каждая вещь в руках занимает одну руку: двуручное и
  универсальное держат одной (слово игрока 12.12).

- Материальный без стоимости и в 2024 — не исчезающий (`material_replaced`) заменяет фокусировка класса заклинания на
  своём месте (`slots.focus_for`; место — `slots.place_of`: в руках — в руке, без места — при себе, иное — надета; щит с
  эмблемой — надетый щит) или мешочек с компонентами (`build.pouch`) при свободной руке: держать его не нужно.
  Заклинание расы, черты, умения класса без заклинательства и класса без фокусировки (класса нет) — только мешочек.
- Изобретатель (TCE, «Необходимый инструмент»; заклинательство с `focus_in_hand`): фокусировка в руках при любом его
  заклинании, мешочек он не использует; с `focus_infused` фокусировка и вещь с его инфузией (`infusion`; слово игрока
  12.12).
- Лист без отметок «надето» (`slots.worn_marked` ложно: старый лист) — каждая фокусировка на своём месте: лист не знает,
  что в руках, и не переспрашивает (слово игрока 12.12: старый лист — как можно бесшовнее).
- Материал со стоимостью или исчезающий — другая механика: фокусировка и мешочек его не заменяют.
"""
from collections import namedtuple

from .attach import attach_place
from .itemrecord import gear_field
from .slots import focus_for, held_hands, place_limit, place_of, worn_marked
from .spellprops import MATERIAL_LETTER, SOMATIC_LETTER
from .stackcount import title_

# Что есть у героя сейчас для компонентов заклинания класса: класс (None — фокусировки нет); свободных рук; фокусировки
# класса на месте [(название, где)] — где: `held` в руке, `shield` на надетом щите (рука со щитом), `worn` надета или
# при себе, `summoned` оружие умения без вещи (призванное оружие договора: в руке ли оно, лист не знает); мешочек
# (название или None); фокусировки класса не на месте [(слова, строка листа или None — закрепляемая лежит без
# носителя)] — их можно надеть или взять; только в руках (`focus_in_hand` заклинательства: изобретатель) —
# фокусировка на месте лишь в руке, не в руках — взять, мешочка нет.
Parts = namedtuple('Parts', 'class_id free foci pouch idle in_hand')


def material_replaced(refs, rec):
    """
    Материальный компонент записи заклинания `rec` заменяют фокусировка и мешочек: материал есть, без стоимости
    (`components.costly`); в 2024 — и не исчезающий (`consumed`, правило редакции `consumed_material_kept`).
    """
    c = rec.get('components') or {}
    if not c.get('material') or c.get('costly'):
        return False
    return not (c.get('consumed') and refs.edition_rules.consumed_material_kept)


def pouch_of(refs, items):
    """Название мешочка с компонентами среди вещей листа `items` (`build.pouch` записи) или None."""
    return next((x['name'] for x in items if gear_field(refs, x, 'pouch')), None)


def _titled(x):
    """Название фокусировки — строки листа; носитель закреплённой — с ней: «Щит (на нём: Эмблема)»."""
    return x['name'] + (' (на нём: %s)' % x['attached'] if x.get('attached') else '')


def _item_focus(refs, x, marked):
    """
    (название, где) фокусировки — вещи листа `x` на своём месте или None: без места (`none`; у записи без `slot` —
    тоже: «Том молчаливого языка» 2014, исключение сверки `refcheck_items.FOCUS_NO_PLACE`) — при себе, иначе надета (в
    руках — в руке); у листа без отметок «надето» (`marked` ложно) — надета. Вещь, что крепится на носитель
    (`attach_place`: эмблема), своей строкой лежит без него — не на месте.
    """
    place = place_of(refs, x)
    if attach_place(refs, x) or (marked and place not in (None, 'none') and not x.get('worn')):
        return None
    return _titled(x), place if place in ('held', 'shield') else 'worn'


def _idle_name(refs, x):
    """
    Фокусировка не на месте — (слова, строка листа): названием (`_titled`) и строкой; вещь, что крепится, — с носителем
    («Эмблема (на щит)», подпись места словаря `slot`) и без строки: надевают носитель, не её.
    """
    carrier = attach_place(refs, x)
    if not carrier:
        return _titled(x), x['name']
    return '%s (на %s)' % (x['name'], ((refs.dictionary().get('slot') or {}).get('values') or {}).get(carrier, carrier)), None


def class_foci(refs, items, class_id, cast=None):
    """
    Вещи листа `items`, что служат фокусировкой заклинаний класса `class_id` с заклинательством `cast`, по порядку
    списка: `slots.focus_for`; у `focus_infused` — и вещь с инфузией (`infusion`); у `focus_in_hand` (изобретатель) —
    только вещь для рук (место `held`): доспех с инфузией фокусировкой не служит. Класса нет — пусто. Читатели —
    `parts` (бой), плитка «Фокусировка» листа и метка строк снаряжения (`focus_rows`).
    """
    cast = cast or {}
    return [x for x in (items if class_id else ())
            if (focus_for(refs, x, class_id) or (cast.get('focus_infused') and x.get('infusion')))
            and not (cast.get('focus_in_hand') and place_of(refs, x) != 'held')]


def focus_rows(refs, items, weapons, class_id, cast=None):
    """
    Строки инвентаря `items`, что служат фокусировкой класса `class_id`, по порядку списка, надеты или нет: вещи
    `class_foci` и вещь, с которой связано оружие-фокусировка (строка оружия `weapons` с `focus` и `item`: оружие
    договора). Призванное оружие без вещи — не в инвентаре. Читатели — плитка «Фокусировка» (`focus_names`) и метка
    строк снаряжения листа (`sheet_spell_numbers._mark_foci`).
    """
    bound = {w['item'] for w in weapons if 'item' in w and class_id in (w.get('focus') or ())}
    mine = {id(x) for x in class_foci(refs, items, class_id, cast)}
    return [x for x in items if id(x) in mine or x['name'] in bound]


def focus_names(refs, items, weapons, class_id, cast=None):
    """
    Названия фокусировок класса в инвентаре (`focus_rows`), без отметок «надето»; носитель закреплённой — с ней
    («Щит (на нём: Эмблема)»). Первая — та, что легла набором при создании; плитка «Фокусировка» листа пишет её,
    остальные — в окне.
    """
    return list(dict.fromkeys(_titled(x) for x in focus_rows(refs, items, weapons, class_id, cast)))


def foci_named(refs, items):
    """
    Что из вещей листа `items` читают плитка «Фокусировка» и метка строк снаряжения сверх надетого: фокусировки
    (`build.focus`), носители закреплённого (`attached`), вещи с инфузией (`infusion`: фокусировка изобретателя) —
    {('focus', название, закреплённое)}. По нему `dm char item` пересчитывает лист, когда такую вещь взяли, убрали
    или на носитель закрепили (`inventory.named_in_sheet`).
    """
    return {('focus', title_(x), x.get('attached')) for x in items
            if x.get('attached') or x.get('infusion') or gear_field(refs, x, 'focus')}


def parts(refs, items, weapons, class_id, cast=None):
    """
    Что у героя с вещами `items` и строками оружия `weapons` есть для компонентов заклинания класса `class_id` (None —
    фокусировки нет: раса, черта, умение класса без заклинательства, класс без фокусировки) с заклинательством `cast`
    (`build.spellcasting` класса: `focus_in_hand`, `focus_infused`) — `Parts`. Названия — строк листа (по ним команды
    `dm char item`). Оружие-фокусировка строки (`focus`: оружие договора) — в руке, если строка в руках (`held`); строка
    умения без вещи (призванное оружие) — `summoned`; у листа без отметок «надето» — в руке. Только в руках — не в руке не годится, вещь не для рук (доспех с
    инфузией) не берётся и в «взять». Свободных рук — предел места `held` (`slots.place_limit`) без вещей в руках и
    щита (`slots.held_hands`): для заклинаний каждая — одна рука (двуручное держат одной); у листа без отметок
    «надето» занятых нет.
    """
    cast = cast or {}
    in_hand, marked, foci, idle = bool(cast.get('focus_in_hand')), worn_marked(items), [], []
    for x in class_foci(refs, items, class_id, cast):
        got = _item_focus(refs, x, marked)
        if got and (got[1] == 'held' or not in_hand):
            foci.append(got)
        else:
            idle.append(_idle_name(refs, x))
    for w in weapons if class_id else ():
        if class_id not in (w.get('focus') or ()):
            continue
        if 'item' not in w:
            foci.append((w['name'], 'summoned'))
        elif w.get('held') or not marked:
            foci.append((w['item'], 'held'))
        else:
            idle.append((w['item'], w['item']))
    busy = len(held_hands(refs, items))
    return Parts(class_id, max(0, place_limit(refs, items, 'held') - busy), list(dict.fromkeys(foci)),
                 None if in_hand else pouch_of(refs, items), list(dict.fromkeys(idle)), in_hand)


def gaps(refs, rec, got, without=(), somatic_busy_hands=False):
    """
    Каких компонентов записи заклинания `rec` героем с `got` (`parts`) не закрыть: [`focus` — фокусировки в руках нет
    (только в руках: изобретатель — при любом заклинании), `material` — материал без стоимости заменить нечем,
    `somatic` — свободной руки нет]. `without` — буквы компонентов, которых у способа нет (`no_components`: «В», «С»,
    «М»); `somatic_busy_hands` — жестовый и с занятыми руками («Боевой заклинатель», `build.somatic_busy_hands`). Рука
    с фокусировкой (в руке, щит с эмблемой; призванное оружие договора — в руке: лист не знает, призвано ли, слово игрока
    12.12) делает жест у заклинания с материалом, который способ не снял, и у изобретателя.
    """
    c = rec.get('components') or {}
    held_focus = any(where in ('held', 'summoned') for _name, where in got.foci)
    hand_focus = held_focus or any(where == 'shield' for _name, where in got.foci)
    material = bool(c.get('material')) and MATERIAL_LETTER not in without
    out = []
    if got.in_hand:
        if not held_focus:
            out.append('focus')
    elif material and material_replaced(refs, rec) and not (got.foci or (got.pouch and got.free)):
        out.append('material')
    if c.get('somatic') and SOMATIC_LETTER not in without and not (
            somatic_busy_hands or got.free or (hand_focus and (material or got.in_hand))):
        out.append('somatic')
    return out
