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
import re

from .build import build
from .gearrow import needs_attunement
from .sheet import AC_TILE
from .slots import (StackError, _row, back_to_stack, base_name, counted_attuned, held_hands, refused_attuned,
                    take_one, take_to_wear, вещь_листа, лишняя_настройка, место, название, руки, с_отметками)
from .update import _отметить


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
    записи); настроено станет больше предела `limit` или две копии одного предмета (`slots.лишняя_настройка`).
    Настроенные считаются правилом сборки (`slots.counted_attuned`): вещь из `refused` (на неё герою не настроиться,
    `slots.refused_attuned` сборки) предел не занимает. Снять настройку можно всегда. Условие предмета (класс, раса,
    мировоззрение) — сборка (`items._условие_настройки`). → причина или None.
    """
    if not on:
        return None
    x = _row(items, name)
    if not attunable(refs, x):
        return '«%s» настройки не требует' % name
    after = counted_attuned([dict(e, attuned=True) if e is x else e for e in items], refused)
    problems = лишняя_настройка(after, limit)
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


def marked(items, result):
    """
    Вещи с отметками «надето»: у списка без них ни у одной вещи (лист до отметок, новый герой) — те, что надела сборка
    `result` (`build()['worn']`: лучший доспех и щит), тем же правилом, что обновление листа (`update._отметить`:
    строку «Щит ×2» надетой не отметить); с отметками — как есть.
    """
    return items if с_отметками(items) else _отметить(items, result['worn'])[0]


def marked_build(recipe, refs, items):
    """
    (вещи с отметками «надето», их сборка): список без отметок размечается сборкой (`marked`) и собирается заново —
    КД, атаки и ячейки окна по одному размеченному списку (у «Кольчуги» и «Щита ×2» без отметок сборка до разметки
    надела бы щит, а разметка его не надевает). С отметками — одна сборка.
    """
    result = build(recipe, refs, items=items)
    if с_отметками(items):
        return items, result
    items = marked(items, result)
    return items, build(recipe, refs, items=items)


def _unmarked_errors(refs, errors, items):
    """
    Ошибки сборки без пометок места и номеров: каждое название строки `items` (с «×N» и без) — названием без
    пометки (`slots.base_name`: «Посох силы (правая рука)», «Меч ответа №2» → «Посох силы», «Меч ответа»), длинные
    первыми. Тождество ошибки до и после правки: правка переименовывает строки (рука, отделённая из стопки, сосед в
    стопке), и текст прежней ошибки меняется, а ошибка та же.
    """
    names = {}
    for x in items:
        base = base_name(refs, x, items)
        names[x.get('name') or ''] = base
        names[название(x)] = base
    names.pop('', None)
    if not names:
        return list(errors)
    pattern = re.compile('|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True)))
    return [pattern.sub(lambda m: names[m.group(0)], e) for e in errors]


def _new_errors(refs, before, items, after, out):
    """
    Ошибки сборки `after` (по списку `out`), которых не было в сборке `before` (по списку `items`): сравнение — без
    пометок места и номеров (`_unmarked_errors`), по числу одинаковых. → строки `after` как есть.
    """
    was = collections.Counter(_unmarked_errors(refs, before['errors'], items))
    new = []
    for e, key in zip(after['errors'], _unmarked_errors(refs, after['errors'], out)):
        if was[key]:
            was[key] -= 1
        else:
            new.append(e)
    return new


def apply(recipe, refs, items, op, name, on):
    """
    Правка окна «Экипировка»: `op` — строка `APPLY_OPS` (надеть/снять, настроить/снять настройку) вещи `name`.
    Список без отметок «надето» сперва размечается сборкой (`marked_build`). Предел настройки и число настроенных — героя
    (сборка до правки: `attunement.total`, у Изобретателя 4/5/6; вещь, на которую не настроиться, предел не занимает).
    Надеть и настроить проверяет сборка после правки (`slots.лишнее`: места, руки, надетая стопка;
    `slots.лишняя_настройка`; `items._условие_настройки`): ошибка сборки, которой до правки не было (`_new_errors`:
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
        new = _new_errors(refs, before, items, build(recipe, refs, items=out), out)
        if new:
            raise EquipError('; '.join(new))
    return out


def _slot_cells(refs, items, rows):
    """
    Ячейки окна по местам словаря `slot` в его порядке: место с пределом — всегда, без предела (наготове, без
    места) — когда есть вещь. `used` — надетых строк; у «в руках» — сумма рук (`slots.held_hands`: щит держит одну; у
    листа, правленого руками, бывает больше предела), предел — рук. `worn` — надетые, `fits` — ненадетые этого места (стопка — одной строкой, надевается одна).
    """
    slot = refs.dictionary()['slot']
    limits, out = slot.get('limits') or {}, []
    for code, label in slot['values'].items():
        mine = [x for x in rows if x['slot'] == code]
        if code not in limits and not mine:
            continue
        worn = [x['name'] for x in mine if x['worn']]
        used = sum(n for _name, n in held_hands(refs, items)) if code == 'held' else len(worn)
        out.append({'id': code, 'label': label, 'limit': limits.get(code), 'unit': 'рук' if code == 'held' else 'вещей',
                    'used': used, 'worn': worn, 'fits': [x['name'] for x in mine if not x['worn']]})
    return out


def board(refs, items, result):
    """
    Окно «Экипировка» готовыми полями по размеченному списку вещей `items` и его сборке `result` (`marked_build`:
    строки, КД и атаки — по одному списку):
    {slots: ячейки (`_slot_cells`), items: [{name, slot — место или None, worn, count, hands — сколько рук берёт
    в руках, attunable — запись требует настройки, attuned, refused — фраза книги, если герою не настроиться,
    unchecked — что не проверено}], attunement: {used, total}, ac: {v, hint} — плитка КД листа}. Вердикт настройки —
    сборки (`result['attunement']`, по названию без «×N»); у вещи без условия — `refused` None.
    """
    verdict = {x['name']: x for x in result['attunement']}
    rows = []
    for x in items:
        n = вещь_листа(x)[1]
        place = место(refs, x)
        said = verdict.get(название(x)) or {}
        rows.append({'name': x['name'], 'slot': place, 'worn': bool(x.get('worn')), 'count': n,
                     'hands': руки(refs, x) if place == 'held' else 0,
                     'attunable': attunable(refs, x),
                     'attuned': bool(x.get('attuned')), 'refused': said.get('refused'),
                     'unchecked': list(said.get('unchecked') or [])})
    sheet = result['sheet']['sheet']
    ac = next((t for t in sheet.get('stats') or [] if t['k'] == AC_TILE), {})
    return {'slots': _slot_cells(refs, items, rows), 'items': rows,
            'attunement': dict(sheet.get('attunement') or {}), 'ac': {'v': ac.get('v'), 'hint': ac.get('hint') or []}}
