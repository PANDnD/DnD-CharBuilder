# -*- coding: utf-8 -*-
"""
Правка внесённой вещи листа (план «Одежда и свои вещи», Ш7): название, описание, звезда сюжетной, поля своей вещи —
у `count` штук строки, правилом стопки (`slots`). Одна правка у `dm char item "<вещь>" --rename/--text/--quest/--<поле
своей вещи>` и правки списка конструктора.
"""
from .attach import add_item
from .itemrecord import RECORD, hands_needed
from .itemref import ItemRefError
from .ownfields import edited_record
from .ownform import own_faults
from .slots import (INSTANCE_STATE, _row, back_to_stack, base_name, link_by_name, place_marks, place_of, record_of,
                    refuse_service_mark, renamed, split_mark, take_away, take_one)
from .stackcount import StackError, count_of, title_, with_count

# своё у экземпляра, а не у вещи: надета и то, что держит вне стопки (`slots.INSTANCE_STATE`); такие же (`add_like`)
# его не берут
COPY_STATE = ('worn', *INSTANCE_STATE)


def add_like(refs, items, name, count=1):
    """
    Ещё `count` таких же вещей, как в строке `name` (число строки списка вещей конструктора, `set_count`): та же запись,
    своя запись, описание и ★, без своего у экземпляра (`COPY_STATE`: надета, настроена, привязана…), под названием без
    пометки места и номера (`slots.base_name`); в список — правилом стопки и прикреплений (`attach.add_item`): такие же
    складываются в число строки. → (вещи, название строки, куда легли).
    """
    x = _row(items, name)
    one = {k: v for k, v in x.items() if k not in COPY_STATE}
    added = add_item(refs, items, renamed(refs, with_count(one, x['name'], count), base_name(refs, x, items)))
    return added.items, added.name


def set_count(refs, items, name, count):
    """
    Число штук строки `name` — `count` (поле числа, «−» и «+» списка вещей конструктора): меньше — лишние убраны
    (`slots.take_away`), больше — недостающие такими же (`add_like`: у надетой, настроенной — своей строкой), то же —
    как есть. Меньше одной — отказ `StackError`: убрать строку — «убрать». → (вещи, название строки, где вещь).
    """
    have = count_of(_row(items, name))
    if count < 1:
        raise StackError('число — от 1; убрать вещь — корзиной')
    if count < have:
        return take_away(refs, items, name, have - count)
    if count > have:
        return add_like(refs, items, name, count - have)
    return items, name


def edit_row(refs, items, name, new_name=None, count=1, text=None, quest=None, fields=None):
    """
    Правка `count` штук строки `name` списка `items` (None — вся строка): из стопки они выходят своей строкой
    (`slots.take_one`: под `new_name`, без него — свободным названием; вся строка — она сама; надетая — с прежней
    пометкой места, `_keep_mark`), служебный номер в `new_name` — отказ (`slots.refuse_service_mark`); `text` — новое описание разметкой листа (None — не трогать), `quest` — звезда
    сюжетной вещи (None — не трогать). Звезда — своё поле, не `star` умений: в готовых листах звёзды на предметах
    стояли до движка и значили «дорогая вещь», общее поле сделало бы их сюжетными разом. `fields` — поля своей вещи
    словами (`_record`; None — не трогать). Правленая без своего (сняли звезду, свой текст) — обратно в стопку
    (`slots.back_to_stack`). Отказ правила стопки — `StackError`, негодная своя запись — `ItemRefError`.
    → (вещи — копия, название строки, где вещь, {поле: прежнее} — `text` разметкой, если сменился; `quest`, если дан;
    `record` и `worn` — `_record`; переименованные соседи — `back_to_stack`).
    """
    count = count_of(_row(items, name)) if count is None else count
    new_name = _keep_mark(refs, _row(items, name), new_name, count)
    refuse_service_mark(refs, items, name, new_name)
    items, one = take_one(refs, items, name, new_name, count)
    row, before = _row(items, one), {}
    if text is not None and text != row.get('text', ''):
        before['text'] = row.get('text', '')
        row['text'] = text
    if quest is not None:
        before['quest'] = bool(row.get('quest'))
        if quest:
            row['quest'] = True
        else:
            row.pop('quest', None)
    if fields is not None:
        before.update(_record(refs, row, fields))
    items, got, renamed = back_to_stack(refs, items, one)
    return items, got, before, renamed


def _keep_mark(refs, x, new_name, count):
    """
    Новое название надетой строки `x` с её пометкой места (слово игрока 18.12.2026): «Кинжал (правая рука)» →
    «Кинжал отца» — «Кинжал отца (правая рука)», вещь остаётся в той же руке. Только когда правится вся строка (из
    стопки отделённые не надеты) и в новом названии своей пометки нет (`slots.split_mark`); иначе — как дано.
    """
    if new_name is None or not x.get('worn') or count != count_of(x):
        return new_name
    marks = place_marks(refs)
    code = split_mark(title_(x), marks, lambda _p: False)[1]
    if code is None or split_mark(new_name.strip(), marks, lambda _p: False)[1] is not None:
        return new_name
    return '%s (%s)' % (new_name.strip(), marks[code])


def _record(refs, row, fields):
    """
    Своя запись строки `row` по полям `fields` (`ownfields.edited_record`: у вещи по записи — добавка); не сменилась —
    ничего. Вещь по записи без ссылки — её узнаёт по названию сборка (`slots.record_of`) — с добавкой получает ссылку
    на эту запись с её таблицами (`slots.link_by_name`): добавка лежит только у вещи со ссылкой
    (`itemrecord.added_record`). Негодная (`ownform.own_faults`)
    — отказ `ItemRefError` с причинами. Надетая, у которой сменилось место или руки (`slots.place_of`,
    `itemrecord.hands_needed`), — снята (слово игрока 18.12.2026). → {`record`: прежняя или None, `worn`: True, если
    снята} — пусто, если запись та же.
    """
    # своя вещь (своя запись без ссылки) под названием записи — не вещь по записи: отказ даст `own_faults`
    rid = (row.get('ref') or {}).get('id') or (None if RECORD in row else record_of(refs, row))
    rec = edited_record(refs, row.get(RECORD), fields, rid)
    if rec == row.get(RECORD):
        return {}
    was, place = row.get(RECORD), (place_of(refs, row), hands_needed(refs, row))
    if rec is None:
        row.pop(RECORD, None)
    else:
        row[RECORD] = rec
        if rid and not row.get('ref'):
            link_by_name(refs, row, rid)
    faults = own_faults(refs, row)
    if faults:
        raise ItemRefError('; '.join(faults))
    out = {'record': was}
    if row.get('worn') and (place_of(refs, row), hands_needed(refs, row)) != place:
        row['worn'] = False
        out['worn'] = True
    return out
