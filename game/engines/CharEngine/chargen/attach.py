# -*- coding: utf-8 -*-
"""
Вещь, что крепится на другую вещь листа (`build.attach`: эмблема 2024 — на щит, слово игрока 12.12.2026): своей строкой
листа она не остаётся — у строки носителя поле `attached` (id записи прикреплённой вещи), такой носитель в стопку не
ложится (`slots._stackable`). Её фокусировка — фокусировка носителя (`slots.focus_for`), действует на его месте.
Носителя нет — вещь лежит своей строкой, пока он не появится: новый носитель её берёт. Крепится только вещь без своего
(`_plain`: своё название, описание не из записи, звезда сюжетной) — у носителя от неё остаётся один id записи, своё
пропало бы; своя лежит строкой.

Одно правило на все пути, что кладут вещь в список листа: стартовый набор (`sheet`), `dm char item --add`, окно
«Добавить вещь» (`add_item`: крепится только новая вещь или на новый носитель), смена набора в конструкторе
(`inventory.follow_kit` — по спискам без прикреплений, `detached`).
"""
import copy
from collections import namedtuple

from .itemrecord import gear_field
from .slots import add_to_stack, base_name, own_part, place_of, record_text, take_away, take_one
from .stackcount import count_of, sheet_item, with_count

# Что сделало добавление вещи (`add_item`): вещи, название её строки (вся прикреплена — последний носитель),
# переименованные соседи (`slots._settle`), легла ли в стопку (строк от правила стопки не прибавилось), на какие носители
# легли её штуки [названия], что новый носитель взял [id прикреплённых].
Added = namedtuple('Added', 'items name moved stacked on took')


def attach_place(refs, x):
    """Место носителя, на который крепится вещь листа `x` (`build.attach` её записи или группы), или None."""
    return gear_field(refs, x, 'attach')


def _plain(refs, x, items):
    """Вещь листа без своего: название — запись (без номера по соседям `items`, `slots.base_name`), описание — не своё,
    не сюжетная (`slots.own_part`)."""
    return base_name(refs, x, items) == sheet_item(x)[0] and own_part(refs, x) == ('', False)


def _carriers(refs, items, place, only=None):
    """Носители места `place` без прикреплённого (строка `only`, если названа) — надетые первыми, затем по списку."""
    rows = [y for y in items if place_of(refs, y) == place and not y.get('attached') and not attach_place(refs, y)
            and (only is None or y['name'] == only)]
    return sorted(rows, key=lambda y: not y.get('worn'))


def _attach_one(refs, items, piece, carrier):
    """
    Штуку строки `piece` — на носитель `carrier` (строки по названию): штука уходит из строки (`slots.take_away`),
    носитель получает `attached`; носитель-стопка делится (`slots.take_one`), надетая стопка — надетым остаётся тот, что
    с прикреплённым. → (вещи, (id прикреплённой, название носителя)).
    """
    rid = sheet_item(next(y for y in items if y['name'] == piece))[0]
    items = take_away(refs, items, piece, 1)[0]
    name = carrier
    if count_of(next(y for y in items if y['name'] == name)) > 1:
        worn = next(y for y in items if y['name'] == name).get('worn')
        items, name = take_one(refs, items, name)
        if worn:
            next(y for y in items if y['name'] == carrier)['worn'] = False
            next(y for y in items if y['name'] == name)['worn'] = True
    next(y for y in items if y['name'] == name)['attached'] = rid
    return items, (rid, name)


def settle(refs, items, piece=None, carrier=None, limit=None):
    """
    Прикрепить к носителям вещи без своего, что крепятся (`attach_place`, `_plain`), по штуке (`_attach_one`): только из
    строки `piece` и только на строку `carrier`, если названы, и не больше `limit` штук. → (вещи — копия, [(id
    прикреплённой, название носителя)]).
    """
    items, done = copy.deepcopy(items), []
    while limit is None or len(done) < limit:
        pair = next(((x['name'], c[0]['name']) for x in items
                     if attach_place(refs, x) and _plain(refs, x, items) and (piece is None or x['name'] == piece)
                     for c in [_carriers(refs, items, attach_place(refs, x), carrier)] if c), None)
        if pair is None:
            break
        items, one = _attach_one(refs, items, *pair)
        done.append(one)
    return items, done


def add_item(refs, items, x):
    """
    Новая вещь листа `x` — правилом стопки (`slots.add_to_stack`), затем прикрепления только её (`settle`): её штуки —
    на носители, новый носитель — штуки без носителя. Чужие лежащие вещи не трогаются. → `Added`.
    """
    before = len(items)
    items, name, moved = add_to_stack(refs, items, x)
    stacked, n = len(items) == before, count_of(x)
    if attach_place(refs, x):
        items, done = settle(refs, items, piece=name, limit=n)
        on = [c for _r, c in done]
        rest = any(y['name'] == name for y in items)
        return Added(items, name if rest or not on else on[-1], moved, stacked, on, [])
    items, done = settle(refs, items, carrier=name, limit=n)
    return Added(items, name, moved, stacked, [], [r for r, _c in done])


def detached(refs, items):
    """
    Список без прикреплений: у носителя снято `attached`, прикреплённая — своей строкой (описание записи, правило
    стопки по всему списку: своя эмблема с тем же названием — другая строка). По нему смена набора и строки изменений
    сводят вещи к долям набора, где эмблема и щит — разные строки.
    """
    out, pieces = copy.deepcopy(items), []
    for x in out:
        if x.get('attached'):
            pieces.append(x.pop('attached'))
    for rid in pieces:
        out = add_to_stack(refs, out, with_count({'text': record_text(refs, rid), 'ref': {'id': rid}}, rid, 1))[0]
    return out


def attach_lines(old, new):
    """Строки изменений прикреплений списка `old` → `new`: прикреплена к носителю, снята с носителя."""
    def pairs(items):
        return {(x['attached'], x['name']) for x in items if x.get('attached')}
    was, now = pairs(old), pairs(new)
    return (['вещи: %s — на «%s»' % p for p in sorted(now - was)]
            + ['вещи: с «%s» снято: %s' % (c, r) for r, c in sorted(was - now)])
