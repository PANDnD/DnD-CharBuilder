# -*- coding: utf-8 -*-
"""
Повышение уровня: что меняется на новом уровне, а что решено раньше и стоит.

Слово игрока 17.10.2026: при повышении выбирается только новый уровень, выборы прежних уровней
(навыки, заклинания, черты, подкласс) не меняются, замены, которые правила дают на новом уровне
(`…@N#replace`), — можно. Слово игрока 26.10.2026: личность, биография, имя и мировоззрение при
повышении — свободно; книги добавлять можно, убирать нельзя.

Прошлое — то, что предлагала сборка старого рецепта: ответ на любой её выбор (и отсутствие
ответа на выбор по желанию) стоит, поля рецепта (раса, разновидность, предыстория,
характеристики, прочитанные тома, переписанные в книгу заклинания и любые новые) — тоже. Не прошлое:
- подготовленные заклинания (`#prepared`) — меняются каждый день, а не на уровне;
- выборы, которые меняются в игре (`in_game`: «Модель доспеха», «Оружие договора», «Мастерство
  заклинателя» — `dm char pick`): новое воззвание может потребовать другое оружие договора;
- выбор или поле, которые старая сборка ждала без ответа (справочник разметил их позже), —
  ответить можно сейчас; кроме стартового снаряжения (`STARTING_EQUIPMENT`, слово игрока 11.11.2026): его выборы —
  только в полном конструкторе, при повышении заперты и без ответа, вещи в игре — командами вещей;
- подкласс, если его ещё не было (на каком уровне он даётся, сверяет сборка).
Ответы старого рецепта на выборы, которых у героя уже нет, убираются, как их убирает сервер.

Под одним ключом с уровнем меняется только число подготовленных; выборы новых уровней — новыми
ключами (`…@N#…`). Это держит тест «каждый класс 1→20» (`tests/test_levelup.py`).
"""
from collections import Counter

from .build import build, build_without_stale
from .refs import DEFAULT_BOOKS, Refs
from .sources import STARTING_EQUIPMENT
from .spells import COPIED_FIELD
from .update import with_books

# Поля рецепта, которые свободны при повышении (слово игрока 26.10.2026); классы, выборы и
# книги — по своим правилам ниже. Прочие поля, и новые, о которых здесь не знают, стоят.
FREE_FIELDS = ('personality', 'bio', 'name', 'alignment')
OWN_RULES = ('classes', 'choices', 'books')
FIELD_TITLES = {'race': 'раса', 'subrace': 'разновидность', 'background': 'предыстория',
                'abilities': 'характеристики', 'tomes': 'прочитанные тома',
                COPIED_FIELD: 'переписанные в книгу заклинания'}


def _past(old, refs):
    """
    Старый рецепт как его открывает конструктор (книги его записей, без ответов на выборы,
    которых у героя нет) и его сборка.
    """
    return build_without_stale(with_books(old, refs), refs)


def _fixed(result):
    """
    Выборы сборки, которые стоят {путь: выбор}: без подготовленных, игровых и ждавших ответа; выбор стартового
    снаряжения (`STARTING_EQUIPMENT`) стоит и без ответа.
    """
    waiting = {c['path'] for c in result['open']}
    return {c['path']: c for c in result['choices']
            if not c.get('prepared') and not c.get('in_game')
            and (c['path'] not in waiting or STARTING_EQUIPMENT in c['path'])}


def locked(old, refs=None):
    """
    Пути выборов, которые при повышении героя с рецептом `old` менять нельзя: ответ на них
    (или его отсутствие) стоит как в `old`. Для страницы — запереть их.
    """
    refs = refs or Refs()
    return set(_fixed(_past(old, refs)[1]))


def check(old, new, refs=None):
    """
    Что в рецепте `new` нарушает повышение героя с рецептом `old` (как он лежит в `build.json`)
    на один уровень: список сообщений, пустой — повышение верное.
    """
    return review(old, new, refs)['violations']


def review(old, new, refs=None):
    """
    Повышение героя с рецептом `old` до рецепта `new` одним разбором — для страницы и сервера:
    {'level': [старый уровень, новый] (у 20 — [20, 20]), 'locked': пути запертых выборов, 'fields': запертые поля
    рецепта (`race`, `subrace`, `background`, `abilities`, `tomes`, `spellbook_copied`, `class`, `subclass` —
    что было решено или сделано в игре), 'books': книги, которые не убрать, 'violations': что в `new` нарушает
    повышение, 'open': несделанные выборы сборки `new` без запертых (неотвеченный выбор стартового снаряжения
    заперт и не ждёт ответа) — по ним страница, сервер и `dm char levelup` решают, всё ли выбрано}. Выборы, которых у
    героя с `new` нет (их убирает сборка), не сверяются: их ответы ничего не дают. Книги обоих рецептов — с
    дописанными книгами их записей: запись новой книги в `new` — новая книга, её добавлять можно.
    """
    refs = refs or Refs()
    old, result = _past(old, refs)
    new = with_books(new, refs)
    fixed = _fixed(result)
    waiting = {c['path'] for c in result['open']}
    was_class = _class(old)
    # и пустое в старом рецепте стоит (томов не было — при повышении не прочитать)
    fields = sorted((set(FIELD_TITLES) | set(old)) - set(FREE_FIELDS) - set(OWN_RULES) - waiting)
    fields += ['class'] + (['subclass'] if was_class['subclass'] else [])
    total = build(new, refs)
    out = {'level': [was_class['level'], min(20, was_class['level'] + 1)], 'locked': sorted(fixed),
           'fields': fields, 'books': list(old.get('books') or DEFAULT_BOOKS),
           'open': [c for c in total['open'] if c['path'] not in fixed]}
    if result['errors']:
        return dict(out, violations=['прежний рецепт с ошибками — сперва исправить в полном '
                                     'конструкторе: %s' % '; '.join(result['errors'])])
    return dict(out, violations=_violations(old, new, fixed, waiting, total, refs))


def _violations(old, new, fixed, waiting, total, refs):
    """Сообщения о том, что в `new` меняет прошлое: класс и уровень, книги, поля, выборы (`total` — сборка `new`)."""
    out = _class_rules(old, new)
    removed = [b for b in old.get('books') or DEFAULT_BOOKS if b not in (new.get('books') or DEFAULT_BOOKS)]
    if removed:
        out.append('книги: при повышении можно добавить, но не убрать — %s' % ', '.join(removed))
    for field in sorted(set(old) | set(new)):
        if field in FREE_FIELDS or field in OWN_RULES or field in waiting:
            continue
        if _field_value(old, field) != _field_value(new, field):
            out.append('%s: решено раньше, при повышении не меняется' % FIELD_TITLES.get(field, field))
    was, now = old.get('choices') or {}, new.get('choices') or {}
    present = {c['path'] for c in total['choices']}
    for path, c in fixed.items():
        if path in present and _answer(was.get(path)) != _answer(now.get(path)):
            out.append('%s: выбор %d уровня, при повышении не меняется'
                       % (c.get('title') or path, c.get('at') or 1))
    return out


def _field_value(recipe, field):
    """Поле рецепта для сверки: пустое — None."""
    return recipe.get(field) or None


def _answer(value):
    """Ответ на выбор для сверки — без порядка, с повторами: те же навыки в другом порядке — тот же ответ."""
    return Counter(map(repr, value)) if isinstance(value, list) else value


def _class(recipe):
    """Первый класс рецепта {class, level, subclass}: мультикласса конструктор не собирает."""
    k = dict((recipe.get('classes') or [{}])[0])
    return {'class': k.get('class') or '', 'level': int(k.get('level') or 1),
            'subclass': k.get('subclass') or ''}


def _class_rules(old, new):
    """Класс тот же, уровень ровно +1, подкласс — прежний или впервые, если его не было."""
    count = len(new.get('classes') or [])
    if not count:
        return ['класс: у героя нет класса']
    was, now = _class(old), _class(new)
    out = []
    if count > 1:
        out.append('класс: повышение — одного класса, мультикласса конструктор не собирает')
    if now['class'] != was['class']:
        out.append('класс: решено раньше, при повышении не меняется')
    if was['level'] >= 20:
        out.append('уровень: 20 — выше не бывает')
    elif now['level'] != was['level'] + 1:
        out.append('уровень: повышение — с %d на %d, а не на %d'
                   % (was['level'], was['level'] + 1, now['level']))
    if was['subclass'] and now['subclass'] != was['subclass']:
        out.append('подкласс: решено раньше, при повышении не меняется')
    return out
