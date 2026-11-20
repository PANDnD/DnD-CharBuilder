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

Новый уровень — одного класса (PHB, гл. 6): взятого или нового (`raised`); нового — если выполнены требования к
характеристикам (их проверяет сборка, `Multiclass`: какие классы можно взять — `offers`, нельзя — ошибка сборки
`order/<n>`). Прежние строки `classes` и уровни героя в `order` стоят, новый класс — последней строкой, новый уровень —
последним в `order`.

Хиты нового уровня (`hp_rolls`, слово игрока 20.11.2026): выброшенное на кости нового уровня — свободно (поставить,
отменить — уровень средним), броски прежних уровней стоят.

Под одним ключом с уровнем меняется только число подготовленных; выборы новых уровней — новыми
ключами (`…@N#…`). Это держит тест «каждый класс 1→20» (`test_levelup.py`).
"""
from collections import Counter

from .build import build, build_without_stale
from .recipe import character_level, classes_of, hero_order, hp_rolls
from .refs import DEFAULT_BOOKS, Refs
from .sources_kit import STARTING_EQUIPMENT
from .spells import COPIED_FIELD
from .update import with_books

# Поля рецепта, которые свободны при повышении (слово игрока 26.10.2026); классы, их порядок уровней, выборы и
# книги — по своим правилам ниже. Прочие поля, и новые, о которых здесь не знают, стоят.
FREE_FIELDS = ('personality', 'bio', 'name', 'alignment')
OWN_RULES = ('classes', 'order', 'choices', 'books', 'hp_rolls')
FIELD_TITLES = {'race': 'раса', 'subrace': 'разновидность', 'background': 'предыстория',
                'abilities': 'характеристики', 'tomes': 'прочитанные тома',
                COPIED_FIELD: 'переписанные в книгу заклинания'}


def _past(old, refs, offers=False):
    """
    Старый рецепт как его открывает конструктор (книги его записей, без ответов на выборы,
    которых у героя нет) и его сборка; `offers` — книги, классы которых можно взять впервые: та же сборка с
    `class_offers` (`build`), без второй.
    """
    return build_without_stale(with_books(old, refs), refs, offers=offers)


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


def raised(old, cls, roll=None):
    """
    Рецепт `old` уровнем выше в классе `cls`: взятый — его строка `classes` уровнем +1, новый — строкой
    `{class, level: 1}` в конце; `order` — прежний порядок уровней героя (`hero_order`) и `cls` последним, если классов
    стало два и больше или `order` в `old` был; `roll` — выброшенное на кости хитов нового уровня: `hp_rolls` — броски
    прежних уровней ровно до прежнего уровня героя (`recipe.hp_rolls`) и `roll` последним; без него поле как было
    (новый уровень — средним). Без проверок: можно ли так — `review`, границы броска — сборка. Одна правка рецепта на
    `dm char levelup` (страница ведёт ту же правку своей функцией).
    """
    rows = [dict(c) for c in old.get('classes') or []]
    i = next((j for j, c in enumerate(rows) if c.get('class') == cls), None)
    if i is None:
        rows.append({'class': cls, 'level': 1})
    else:
        rows[i]['level'] = int(rows[i].get('level') or 1) + 1
    out = dict(old, classes=rows)
    if len(rows) > 1 or 'order' in old:
        out['order'] = hero_order(old) + [cls]
    if roll is not None:
        out['hp_rolls'] = hp_rolls(old, character_level(old)) + [roll]
    return out


def offers(old, books, refs):
    """
    Классы, которые герой с рецептом `old` может взять впервые новым уровнем, и почему нельзя (`class_offers` сборки:
    требования к характеристикам на уровне героя + 1): головы классов книг `books` — книг рецепта уровнем выше
    (добавленная при повышении книга даёт свои классы). → [{id, why, unchecked, requires}]: `requires` — требования
    классов героя и нового формы `class_requires` сборки ({характеристика: [{class, min, any, ok, have}]}). Сборка —
    старого рецепта как в разборе (`_past`: книги его записей, без устаревших ответов), классы — голов книг `books`;
    со сборкой рецепта на книгах `books` это одно и то же, пока книги не убраны (убранная — нарушение повышения).
    """
    return _past(old, refs, list(books or DEFAULT_BOOKS))[1]['class_offers']


def review(old, new, refs=None, with_offers=False, built=None):
    """
    Повышение героя с рецептом `old` до рецепта `new` одним разбором — для страницы и сервера:
    {'level': уровни героя [старый, новый] (у 20 — [20, 20]), 'raised': повышенный класс {class, level: [было, стало]}
    (было 0 — новый класс) или None (повышен не ровно один класс на один уровень), 'locked': пути запертых выборов,
    'fields': запертые поля рецепта (`race`, `subrace`, `background`, `abilities`, `tomes`, `spellbook_copied`,
    `class` — первый класс, `classes/<i>/subclass` — выбранный подкласс строки `i` — что было решено или сделано в
    игре), 'books': книги, которые не убрать, 'violations': что в `new` нарушает повышение, 'open': несделанные выборы
    сборки `new` без запертых (неотвеченный выбор стартового снаряжения заперт и не ждёт ответа) — по ним страница,
    сервер и `dm char levelup` решают, всё ли выбрано}; с `with_offers` — и 'offers': какие классы можно взять впервые
    этим повышением (`offers` по книгам `new`, из той же сборки старого рецепта). Выборы, которых у героя с `new` нет
    (их убирает сборка), не сверяются: их ответы ничего не дают. Книги обоих рецептов — с дописанными книгами их
    записей: запись новой книги в `new` — новая книга, её добавлять можно. `built` — сборка рецепта `new` без вещей,
    если она у вызывающего уже есть (`build`, `build_without_stale`): берётся, когда у `new` книги записей уже
    дописаны (`with_books` его не меняет), иначе `new` собирается заново. Старый и новый рецепт — по одной сборке.
    """
    refs = refs or Refs()
    booked = with_books(new, refs)
    total = built if built is not None and booked == new else None
    new = booked
    old, result = _past(old, refs, new['books'] if with_offers else False)
    fixed = _fixed(result)
    waiting = {c['path'] for c in result['open']}
    # и пустое в старом рецепте стоит (томов не было — при повышении не прочитать)
    fields = sorted((set(FIELD_TITLES) | set(old)) - set(FREE_FIELDS) - set(OWN_RULES) - waiting)
    fields += ['class'] + ['classes/%d/subclass' % i for i, c in enumerate(old.get('classes') or [])
                           if c.get('subclass')]
    if total is None:
        total = build(new, refs)
    was = character_level(old)
    out = {'level': [was, min(20, was + 1)], 'raised': _raised_class(old, new), 'locked': sorted(fixed),
           'fields': fields, 'books': list(old.get('books') or DEFAULT_BOOKS),
           'open': [c for c in total['open'] if c['path'] not in fixed]}
    if with_offers:
        out['offers'] = result['class_offers']
    if result['errors']:
        return dict(out, violations=['прежний рецепт с ошибками — сперва исправить в полном '
                                     'конструкторе: %s' % '; '.join(result['errors'])])
    return dict(out, violations=_violations(old, new, fixed, waiting, total, refs))


def _violations(old, new, fixed, waiting, total, refs):
    """
    Сообщения о том, что в `new` меняет прошлое: класс и уровень, книги, поля, броски хитов прежних уровней (без поля и
    `null` — одно и то же, `recipe.hp_rolls`), выборы (`total` — сборка `new`).
    """
    out = _class_rules(old, new)
    was = character_level(old)
    out += ['хиты %d уровня: бросок решён раньше, при повышении не меняется' % (i + 1)
            for i, (a, b) in enumerate(zip(hp_rolls(old, was), hp_rolls(new, was))) if a != b]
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


def _level_steps(old, new):
    """Насколько вырос уровень каждого класса от `old` к `new`: {класс: (было, стало)} — только изменившиеся."""
    was = {cls: n for cls, _sub, n in classes_of(old)}
    now = {cls: n for cls, _sub, n in classes_of(new)}
    return {cls: (was.get(cls, 0), now.get(cls, 0)) for cls in dict.fromkeys(list(was) + list(now))
            if was.get(cls, 0) != now.get(cls, 0)}


def _raised_class(old, new):
    """Повышенный класс {class, level: [было, стало]}, если от `old` к `new` вырос ровно один класс на один уровень."""
    steps = _level_steps(old, new)
    if len(steps) != 1:
        return None
    (cls, (was, now)), = steps.items()
    return {'class': cls, 'level': [was, now]} if now == was + 1 else None


def _class_rules(old, new):
    """
    Классы при повышении: первый класс тот же; прежние строки `classes` в прежнем порядке, новый класс — одной строкой
    в конце; уровень героя ровно +1 одному классу (герой нескольких классов, уровень не вырос, — класс повышения не
    выбран); подкласс класса — прежний или впервые, если его не было; прежние уровни героя в `order` те же, новый —
    последним.
    """
    if not classes_of(new):
        return ['класс: у героя нет класса']
    was_rows, now_rows = classes_of(old), classes_of(new)
    several = len(was_rows) > 1 or len(now_rows) > 1
    rows = _row_rules([c for c, _s, _n in was_rows], [c for c, _s, _n in now_rows])
    out = list(rows)
    was, now = character_level(old), sum(n for _c, _s, n in now_rows)
    if was >= 20:
        out.append('уровень: 20 — выше не бывает')
    elif now == was and len(was_rows) > 1:
        out.append('класс повышения не выбран: новый уровень — одного из классов героя или нового')
    elif now != was + 1:
        out.append('уровень: повышение — с %d на %d, а не на %d' % (was, was + 1, now))
    elif _raised_class(old, new) is None:
        out.append('уровень: повышение — один уровень одного класса')
    subclass = {c: s for c, s, _n in now_rows}
    for cls, sub, _n in was_rows:
        if sub and cls in subclass and subclass[cls] != sub:
            out.append('подкласс%s: решено раньше, при повышении не меняется' % (' (%s)' % cls if several else ''))
    order = hero_order(old)
    # строки классов уже не те — порядок уровней расходится вслед за ними: второй строкой не повторять
    if not rows and hero_order(new)[:len(order)] != order:
        out.append('порядок уровней: решено раньше — прежние уровни героя не меняются, новый — последним')
    return out


def _row_rules(was, now):
    """Строки `classes` (имена классов по порядку): первый класс тот же; прежние — на местах; новый — одной, в конце."""
    if was and now[0] != was[0]:
        return ['класс: решено раньше, при повышении не меняется']
    gone = [c for c in was if c not in now]
    if gone:
        return ['класс «%s»: решено раньше, при повышении не убрать' % c for c in gone]
    if now[:len(was)] != was or len(now) > len(was) + 1:
        return ['классы: прежние строки classes — на своих местах, новый класс — одной строкой в конце']
    return []
