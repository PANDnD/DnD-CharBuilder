# -*- coding: utf-8 -*-
"""
Надеть, снять, настроить вещь списка листа — одна правка на движок (`dm char item --wear/--unwear/--attune/
--unattune`) и окно «Экипировка» конструктора (шаг 7.9г). Правило стопки 7.2 (`chargen.slots`): надевается и
настраивается один экземпляр — из стопки он выходит своей строкой; снятая вещь без своего возвращается в стопку.
Функции берут список вещей листа и отдают новый из копий, исходный не трогают.

Окну — правка с проверкой сборкой (`apply`: что сборка считает ошибкой — места, руки, предел настройки героя,
условие настройки) и ячейки готовыми полями (`board`): страница правил не знает.
"""
import collections
import copy

from .build import build
from .gearrow import needs_attunement
from .slots import (_row, attuned_of, back_to_stack, base_name, counted_attuned, dons_itself, has_room, held_hands,
                    refused_attuned, take_one, take_to_wear, over_attunement, place_limit, place_of, worn_limited,
                    worn_marked)
from .stackcount import StackError, count_of, item_words, sheet_item, title_, with_count
from .update import _mark_worn


class EquipError(StackError):
    """Отказ правки «надеть, снять, настроить» с причиной: настройки не требует, предел настройки."""


def wear(refs, items, name, on):
    """
    Надеть (`on`) или снять вещь `name`. Надеть — `slots.take_to_wear` (из стопки — отделённая одна, в руках — с
    пометкой руки; рук не хватит — `StackError`) и отметка `worn`; снять — отметка снята, надетая прежде — обратно
    в стопку (`back_to_stack`), пометка места уходит. → (вещи, название строки, отметка `worn` до правки,
    [(прежнее, новое)] соседей, которых переименовало правило стопки).
    """
    if on:
        out, got = take_to_wear(refs, items, name)
        x = _row(out, got)
        before = x.get('worn')
        x['worn'] = True
        return out, got, before, []
    out = copy.deepcopy(items)
    x = _row(out, name)
    before = x.get('worn')
    x['worn'] = False
    if not before:
        return out, name, before, []
    out, got, moved = back_to_stack(refs, out, name)
    return out, got, before, moved


def attunable(refs, x):
    """
    Вещь листа `x` настраивается: её запись по ссылке (`ref.id`) требует настройки (`gearrow.needs_attunement`). Вещь
    без ссылки — нет, даже если название — запись: её сперва связывают (`dm char item --ref`). Одно правило на отказ
    и на окно.
    """
    return needs_attunement(refs.records.get((x.get('ref') or {}).get('id')) or {})


def attune_refusal(refs, items, name, on, limit, refused=()):
    """
    Почему вещь `name` не настроить (DMG «Настройка») — до правки: запись настройки не требует (или вещи без
    записи); настроено станет больше предела `limit` или две копии одного предмета (`slots.over_attunement`).
    Настроенные считаются правилом сборки (`slots.counted_attuned`): вещь из `refused` (на неё герою не настроиться,
    `slots.refused_attuned` сборки) предел не занимает. Снять настройку можно всегда. Условие предмета (класс, раса,
    мировоззрение) — сборка (`items._attune_condition`). → причина или None.
    """
    if not on:
        return None
    x = _row(items, name)
    if not attunable(refs, x):
        return '«%s» настройки не требует' % item_words(x)
    after = counted_attuned([dict(e, attuned=True) if e is x else e for e in items], refused)
    problems = over_attunement(after, limit)
    return 'так не настроиться: %s' % '; '.join(problems) if problems else None


def attune(refs, items, name, on, limit, refused=()):
    """
    Настроить (`on`) вещь `name` или снять настройку: отказ `attune_refusal` (`refused` — ему) — `EquipError`; из
    стопки — один экземпляр (`slots.take_one`), отметка `attuned`, вещь без своего — обратно в стопку
    (`back_to_stack`). → (вещи, строка правки — отделённая, название строки после правки, отметка `attuned` до правки,
    соседи — как у `wear`).
    """
    why = attune_refusal(refs, items, name, on, limit, refused)
    if why:
        raise EquipError(why)
    out, one = take_one(refs, items, name)
    x = _row(out, one)
    before = x.get('attuned')
    x['attuned'] = bool(on)
    out, got, moved = back_to_stack(refs, out, one)
    return out, one, got, before, moved


def _apply_wear(refs, items, name, on, _before):
    """Строка `apply`: надеть или снять (`wear`)."""
    return wear(refs, items, name, on)[0]


def _apply_attune(refs, items, name, on, before):
    """Строка `apply`: настроить или снять настройку (`attune`) — предел и настроенные героя по сборке `before`."""
    return attune(refs, items, name, on, before['sheet']['sheet']['attunement']['total'],
                  refused_attuned(before['attunement']))[0]


APPLY_OPS = {'wear': _apply_wear, 'attune': _apply_attune}


def marked(refs, items, result):
    """
    Вещи с отметками «надето»: у списка страницы без них ни у одной вещи — как у нового героя: доспех и щит, что
    надела сборка `result` (`build()['worn']`: лучший доспех и щит), тем же правилом, что обновление листа
    (`update._mark_worn`: строку «Щит» с `count` 2 надетой не отметить), и мирские вещи мест (`_dressed`); с
    отметками — как есть.
    """
    return items if worn_marked(items) else _dressed(refs, _mark_worn(items, result['worn'])[0])


def _dressed(refs, items):
    """
    Мирские вещи снаряжения, что новый герой надевает сам (`slots.dons_itself`: одежда, амулет), — надеты по порядку
    списка, каждая строка раз, пока место свободно (`slots.has_room`); из
    стопки — одна своей строкой (`slots.take_to_wear`), остальные лежат. Магические — нет: у нового героя это копии
    изобретателя с настройкой, на странице их надевает слово игрока.
    """
    out = items
    for name in [x['name'] for x in items]:
        x = _row(out, name)
        place = place_of(refs, x)
        if (x.get('worn') or refs.file.get(sheet_item(x)[0]) != 'equipment' or not dons_itself(place, False)
                or not has_room(refs, out, x, place)):
            continue
        out, got = take_to_wear(refs, out, name)
        _row(out, got)['worn'] = True
    return out


def marked_build(recipe, refs, items, prepare_all=False):
    """
    (вещи с отметками «надето», их сборка): список без отметок размечается сборкой (`marked`) и собирается заново —
    КД, атаки и ячейки окна по одному размеченному списку (у «Кольчуги» и «Щита ×2» без отметок сборка до разметки
    надела бы щит, а разметка его не надевает). С отметками — одна сборка. `prepare_all` — как у `build`.
    """
    result = build(recipe, refs, items=items, prepare_all=prepare_all)
    if worn_marked(items):
        return items, result
    items = marked(refs, items, result)
    return items, build(recipe, refs, items=items, prepare_all=prepare_all)


def _new_errors(before, after):
    """
    Ошибки сборки `after`, которых не было в сборке `before`: сравнение — по тождеству (`Fault.key`: правка
    переименовывает строки — рука, отделённая из стопки, сосед в стопке, — и текст прежней ошибки меняется, а ошибка
    та же), по числу одинаковых. → записи `after` как есть.
    """
    was = collections.Counter(e.key for e in before['errors'])
    new = []
    for e in after['errors']:
        if was[e.key]:
            was[e.key] -= 1
        else:
            new.append(e)
    return new


def apply(recipe, refs, items, op, name, on):
    """
    Правка окна «Экипировка»: `op` — строка `APPLY_OPS` (надеть/снять, настроить/снять настройку) вещи `name`.
    Список без отметок «надето» сперва размечается сборкой (`marked_build`). Предел настройки и число настроенных — героя
    (сборка до правки: `attunement.total`, у Изобретателя 4/5/6; вещь, на которую не настроиться, предел не занимает).
    Надеть и настроить проверяет сборка после правки (`slots.overflow`: места, руки, надетая стопка;
    `slots.over_attunement`; `items._attune_condition`): ошибка сборки, которой до правки не было (`_new_errors`:
    без пометок места и номеров — переименование строки правкой ошибку новой не делает), — отказ `EquipError` с ней.
    Ошибки, что были до правки (лист, правленый руками), не мешают — этим окно мягче `dm char item`: движок
    отказывает в любой правке листа, где надето больше положенного. Правка, которая меняет ошибку по сути (ещё одно
    кольцо сверх предела), — новая. Снять — без проверки: снятое не нарушает правил, а прежняя ошибка при этом
    меняется. → новый список вещей.
    """
    if op not in APPLY_OPS:
        raise EquipError('нет такой правки экипировки: %r' % op)
    items, before = marked_build(recipe, refs, items)
    out = APPLY_OPS[op](refs, items, name, bool(on), before)
    if on:
        new = _new_errors(before, build(recipe, refs, items=out))
        if new:
            raise EquipError('; '.join(map(str, new)))
    return out


def _slot_cells(refs, items, rows):
    """
    Ячейки окна по местам словаря `slot` в его порядке: место с пределом — всегда, без предела (наготове, без
    места) — когда есть вещь. `used` — надетых строк, у места с пределом — что идут в предел (`slots.worn_limited`: в
    месте не для всех вещей — магических); у «в руках» — сумма рук (`slots.held_hands`: щит держит одну; у листа, правленого руками,
    бывает больше предела), предел — рук; у прочих — `slots.place_limit` (на шее с надетым священным символом — на
    одну больше). Что в ячейке надето и что подходит — строки `rows` (`item_rows`) с её местом (`slot`) и отметкой
    `worn`.
    """
    slot = refs.dictionary()['slot']
    limits, out = slot.get('limits') or {}, []
    for code, label in slot['values'].items():
        mine = [x for x in rows if x['slot'] == code]
        if code not in limits and not mine:
            continue
        used = (sum(n for _name, n in held_hands(refs, items)) if code == 'held'
                else len(worn_limited(refs, items, code)) if code in limits else sum(x['worn'] for x in mine))
        out.append({'id': code, 'label': label, 'limit': place_limit(refs, items, code), 'used': used})
    return out


def item_rows(refs, items, result):
    """
    Вещи окна «Экипировка» готовыми полями — по размеченному списку `items`, в его порядке, и его сборке `result`
    (`marked_build`): [{name, title — название без пометки места (`slots.base_name`: по нему страница находит
    вещь после правки), slot — место или None, worn, count, attunable — запись требует настройки, attuned, refused —
    фраза книги, если герою не настроиться, unchecked — что не проверено, attached — закреплённая на ней вещь
    (`chargen.attach`: эмблема на щите) или None}]. Вердикт настройки — сборки
    (`result['attunement']`, по названию — ключу строки); у вещи без условия — `refused` None.
    """
    verdict = {x['name']: x for x in result['attunement']}
    rows = []
    for x in items:
        said = verdict.get(title_(x)) or {}
        rows.append({'name': x['name'], 'title': base_name(refs, x, items), 'slot': place_of(refs, x),
                     'worn': bool(x.get('worn')), 'count': sheet_item(x)[1], 'attunable': attunable(refs, x),
                     'attuned': bool(x.get('attuned')), 'refused': said.get('refused'),
                     'unchecked': list(said.get('unchecked') or []), 'attached': x.get('attached')})
    return rows


def board(refs, items, result, rows):
    """
    Окно «Экипировка» готовыми полями — по тому же списку и сборке, что строки вещей `rows` (`item_rows`: строки, КД и
    атаки — по одному списку): {slots: ячейки (`_slot_cells`), held: [{name, hands}] — чем заняты руки, щит тоже
    (`slots.held_hands`; сумма — `used` ячейки «в руках»), attunement: {used, total, names — настроенные, что занимают
    предел (`counted_attuned`), строками {name, count?}: число страница пишет сама (`itemTitle` стола)}, ac: {v, hint} —
    плитка КД листа (`id` `ac`)}.
    """
    sheet = result['sheet']['sheet']
    ac = next((t for t in sheet.get('stats') or [] if t.get('id') == 'ac'), {})
    attuned = attuned_of(counted_attuned(items, refused_attuned(result['attunement'])))
    return {'slots': _slot_cells(refs, items, rows),
            'held': [{'name': name, 'hands': n} for name, n in held_hands(refs, items)],
            'attunement': dict(sheet.get('attunement') or {}, names=[with_count({}, x['name'], count_of(x))
                                                                      for x in attuned]),
            'ac': {'v': ac.get('v'), 'hint': ac.get('hint') or []}}
