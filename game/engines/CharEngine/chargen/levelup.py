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
  ответить можно сейчас; кроме стартового снаряжения (`equipment` выбора, слово игрока 11.11.2026): его выборы —
  только в полном конструкторе, при повышении заперты и без ответа, вещи в игре — командами вещей;
- подкласс, если его ещё не было (на каком уровне он даётся, сверяет сборка);
- выбор с числом по Бонусу мастерства (`pick_proficiency`: «Ритуальный заклинатель»), пока к нему можно добавить.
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

from .abilities import UNSPENT_POINTS
from .build import build, build_without_stale
from .levelscale import MAX_LEVEL
from .recipe import books_of, can_raise, character_level, classes_of, edition_of, hero_order, hp_rolls, subclass_from
from .recipeform import COPIED_FIELD, FIELD_TITLES, recipe_field
from .refcosts import SLOT_BLOCKS
from .legacy import legacy_refs
from .update import with_books

# Поля рецепта, которые свободны при повышении (слово игрока 26.10.2026); классы, их порядок уровней, выборы и
# книги — по своим правилам ниже. Прочие поля, и новые, о которых здесь не знают, стоят.
FREE_FIELDS = ('personality', 'bio', 'name', 'alignment')
OWN_RULES = ('classes', 'order', 'choices', 'books', 'hp_rolls')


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
    снаряжения (`equipment`) стоит и без ответа; выбор, к которому с уровнем можно добавить (`grows`: число —
    Бонус мастерства, «Ритуальный заклинатель»), не стоит: на прежнем уровне его ответ полон.
    """
    waiting = {c['path'] for c in result['open']}
    return {c['path']: c for c in result['choices']
            if not c.get('prepared') and not c.get('in_game') and not c.get('grows')
            and (c['path'] not in waiting or c['equipment'])}


def locked(old, refs=None):
    """
    Пути выборов, которые при повышении героя с рецептом `old` менять нельзя: ответ на них
    (или его отсутствие) стоит как в `old`. Для страницы — запереть их.
    """
    refs = refs or legacy_refs(edition_of(old), books_of(old))
    return set(_fixed(_past(old, refs)[1]))


def own_class(old):
    """
    Класс, в котором герой с рецептом `old` повышается без вопроса, — единственный его класс (слово игрока 20.11.2026:
    новый класс — только явно). Классов несколько, ни одного или расти некуда (`can_raise`) — None.
    """
    rows = classes_of(old)
    return rows[0][0] if len(rows) == 1 and can_raise(old) else None


def raised(old, cls, roll=None):
    """
    Рецепт `old` уровнем выше в классе `cls`: взятый — его строка `classes` уровнем +1, новый — строкой
    `{class, level: 1}` в конце; `order` — прежний порядок уровней героя (`hero_order`) и `cls` последним, если классов
    стало два и больше или `order` в `old` был; `roll` — выброшенное на кости хитов нового уровня: `hp_rolls` — броски
    прежних уровней ровно до прежнего уровня героя (`recipe.hp_rolls`) и `roll` последним; без него поле как было
    (новый уровень — средним). Без проверок: можно ли так — `review`, границы броска — сборка. Одна правка рецепта на
    `dm char levelup` и страницу (сервер конструктора, `/api/hero` режима повышения).
    """
    rows = [dict(c) for c in recipe_field(old, 'classes') or []]
    i = next((j for j, c in enumerate(rows) if c.get('class') == cls), None)
    if i is None:
        rows.append({'class': cls, 'level': 1})
    else:
        rows[i]['level'] = (rows[i].get('level') or 1) + 1
    out = dict(old, classes=rows)
    if len(rows) > 1 or 'order' in old:
        out['order'] = hero_order(old) + [cls]
    if roll is not None:
        out['hp_rolls'] = hp_rolls(old, character_level(old)) + [roll]
    return out


def upto(recipe, n, refs):
    """
    Рецепт героя `recipe` до уровня героя `n` — обратное `raised`: уровни героя `order[:n]` (`hero_order`), строки
    `classes` на своих местах с уровнем по ним — класс без уровней убран, подкласс класса ниже уровня его выбора
    (`recipe.subclass_from` по справочникам `refs`) снят; `order` — когда классов осталось два и больше (одно правило
    со страницей: у одного класса поля нет); `hp_rolls` — броски уровней 1…`n`, если поле было; прочитанные тома (`tomes`) и переписанное в
    книгу (`spellbook_copied`) — уровнем героя не выше `n` (уровня выше `n` у рецепта до `n` ещё нет). Ответы на выборы старших
    уровней стоят: сборка их не применяет (`stale`). Без проверок `n` (1…уровень героя — у вызывающего). Для «было →
    стало» уровня героя (сервер конструктора, `/api/level`).
    """
    order = hero_order(recipe)[:n]
    rows = []
    for c in recipe_field(recipe, 'classes') or []:
        level = order.count(c.get('class'))
        if not level:
            continue
        row = dict(c, level=level)
        feature = subclass_from(refs, row['class']) if row.get('subclass') else None
        if feature and level < int(feature[1].get('level') or 1):
            row.pop('subclass')
        rows.append(row)
    out = {k: v for k, v in recipe.items() if k != 'order'}
    out['classes'] = rows
    if len(rows) > 1:
        out['order'] = order
    if 'hp_rolls' in recipe:
        out['hp_rolls'] = (recipe_field(recipe, 'hp_rolls') or [])[:n]
    for field in ('tomes', COPIED_FIELD):
        if field in recipe:
            out[field] = [t for t in recipe_field(recipe, field) or [] if not _above(t, n)]
    return out


def _above(row, n):
    """
    Запись `{id, level}` рецепта (том, переписанное в книгу) — уровня героя выше `n`; неверный уровень — не выше: его
    ошибку скажет сборка.
    """
    level = row.get('level') if isinstance(row, dict) else None
    return type(level) is int and level > n


def offers(old, books, refs):
    """
    Классы, которые герой с рецептом `old` может взять впервые новым уровнем, и почему нельзя (`class_offers` сборки:
    требования к характеристикам на уровне героя + 1): головы классов книг `books` — книг рецепта уровнем выше
    (добавленная при повышении книга даёт свои классы). → [{id, why, unchecked, requires}]: `requires` — требования
    классов героя и нового формы `class_requires` сборки ({характеристика: [{class, min, any, ok, have, met}]}). Сборка —
    старого рецепта как в разборе (`_past`: книги его записей, без устаревших ответов), классы — голов книг `books`;
    со сборкой рецепта на книгах `books` это одно и то же, пока книги не убраны (убранная — нарушение повышения).
    """
    return _past(old, refs, list(books or refs.default_books))[1]['class_offers']


def review(old, new, refs=None, with_offers=False, built=None, old_refs=None, prepare_all=False):
    """
    Повышение героя с рецептом `old` до рецепта `new` одним разбором — для страницы и сервера:
    {'level': уровни героя [старый, новый] (у предела — он дважды), 'can_raise': есть ли куда расти (`can_raise`),
    'raised': повышенный класс {class, level: [было, стало]} (было 0 — новый класс) или None (повышен не ровно один
    класс на один уровень), 'locked': пути запертых выборов,
    'fields': запертые поля рецепта (`race`, `subrace`, `background`, `abilities`, `tomes`, `spellbook_copied`,
    `class` — первый класс, `classes/<i>/subclass` — выбранный подкласс строки `i` — что было решено или сделано в
    игре), 'books': книги, которые не убрать, 'violations': что в `new` нарушает повышение, 'open': несделанные выборы
    сборки `new` без запертых (неотвеченный выбор стартового снаряжения заперт и не ждёт ответа; неистраченные очки
    покупки сохранённого героя — тоже: характеристики заперты) — по ним страница,
    сервер и `dm char levelup` решают, всё ли выбрано, 'new': пути выборов и несделанного нового уровня (`_new_paths`),
    'prepared': сколько заклинаний можно подготовить [{class, pick: [было, стало]}] — классы, где число сменилось (0 —
    готовить начал)}; с `with_offers` — и 'offers': какие классы можно взять впервые этим повышением (`offers` по книгам `new`, из той же сборки старого рецепта) и 'offer_scores': характеристики, по
    которым они сверены (`Multiclass.offer_scores`). Выборы, которых у героя с `new` нет
    (их убирает сборка), не сверяются: их ответы ничего не дают. Книги обоих рецептов — с дописанными книгами их
    записей: запись новой книги в `new` — новая книга, её добавлять можно. `built` — сборка рецепта `new` без вещей,
    если она у вызывающего уже есть (`build`, `build_without_stale`): берётся, когда у `new` книги записей уже
    дописаны (`with_books` его не меняет), иначе `new` собирается заново. Старый и новый рецепт — по одной сборке.
    `prepare_all` — сборка `new` с обязательной подготовкой (`build`: сервер конструктора); старого — без неё.
    `old_refs` — справочники `old`, когда у него другие книги наследия (`chargen.legacy`: книгу 2014 героя 2024 сняли
    на странице), иначе `refs` его не соберут и разбор не дойдёт до нарушения «книгу не убрать»; нет — `refs`.
    """
    refs = refs or legacy_refs(edition_of(new), books_of(new))
    booked = with_books(new, refs)
    total = built if built is not None and booked == new else None
    new = booked
    old, result = _past(old, old_refs or refs, books_of(new) if with_offers else False)
    fixed = _fixed(result)
    # неистраченные очки покупки у сохранённого героя повышения не ждут: характеристики решены раньше и заперты
    # (слово игрока 08.12; у нового героя — несделанное поле)
    waiting = {c['path'] for c in result['open'] if c['kind'] != UNSPENT_POINTS}
    # и пустое в старом рецепте стоит (томов не было — при повышении не прочитать)
    fields = sorted((set(FIELD_TITLES) | set(old)) - set(FREE_FIELDS) - set(OWN_RULES) - waiting)
    fields += ['class'] + ['classes/%d/subclass' % i for i, c in enumerate(recipe_field(old, 'classes') or [])
                           if c.get('subclass')]
    if total is None:
        total = build(new, refs, prepare_all=prepare_all)
    was = character_level(old)
    out = {'level': [was, min(MAX_LEVEL, was + 1)], 'can_raise': can_raise(old), 'raised': _raised_class(old, new),
           'locked': sorted(fixed), 'fields': fields, 'books': books_of(old),
           'open': [c for c in total['open'] if c['path'] not in fixed
                    and not (c['kind'] == UNSPENT_POINTS and c['path'] in fields)],
           'new': _new_paths(old, result, total), 'prepared': _prepared_growth(result, total)}
    if with_offers:
        out['offers'], out['offer_scores'] = result['class_offers'], result['offer_scores']
    if result['errors']:
        return dict(out, violations=['прежний рецепт с ошибками — сперва исправить в полном '
                                     'конструкторе: %s' % '; '.join(map(str, result['errors']))])
    return dict(out, violations=_violations(old, new, fixed, waiting, total, refs))


def _paths(result):
    """Пути выборов сборки и её несделанного (подкласс, поле рецепта — не выборы)."""
    return {c['path'] for c in result['choices'] + result['open']}


def _new_paths(old, was, now):
    """
    Выборы и несделанное нового уровня: есть в сборке `now` и не было в сборке `was` прежнего рецепта `old`, кроме
    открывшихся под ответом на ждавшее с прежних уровней (подкласс, выбор): их уровень (`at`; у вложенного — выбора, что
    его дал, `via`) у их класса, а без класса у героя уже был.
    """
    every = {c['path']: c for c in now['open'] + now['choices']}
    levels = {cls: level for cls, _sub, level in classes_of(old)}

    def past(c):
        if c.get('via') in every:
            return past(every[c['via']])
        level = levels.get(c['class'], 0) if c.get('class') else character_level(old)
        return c.get('at') is not None and c['at'] <= level

    return sorted(p for p in set(every) - _paths(was) if not past(every[p]))


def _prepared_growth(was, now):
    """Сколько можно подготовить в сборках `was` и `now`: [{class, pick: [было, стало]}] — только изменившееся."""
    before, after = ({c['path']: c for c in r['choices'] if c.get('prepared')} for r in (was, now))
    return [{'class': c['class'], 'pick': [before[p]['pick'] if p in before else 0, c['pick']]} for p, c in after.items()
            if p not in before or before[p]['pick'] != c['pick']]


def gains(was, now):
    """
    Что меняют в числах листа повышение: от листа `was` (пять блоков, как в папке героя) к листу `now` (тот, что запишет
    сохранение) — только изменившееся: {'hp': максимум хитов [было, стало], 'abilities': [{id, k — подпись блока
    характеристики, score: значение [было, стало]}] (том, увеличение характеристик, черта), 'proficiency': бонус
    мастерства строками плитки [было, стало], 'slots': [{block — ключ блока листа (`refcosts.SLOT_BLOCKS`), level,
    total: [было, стало]}]}. Временные ячейки — не в счёт.
    """
    was, now = was['sheet'], now['sheet']
    out = {}
    hp = [(s.get('hp') or {}).get('max', 0) for s in (was, now)]
    if hp[0] != hp[1]:
        out['hp'] = hp
    before = {a['id']: a.get('score') for a in was.get('abilities') or [] if a.get('id')}
    abilities = [{'id': a['id'], 'k': a.get('k', ''), 'score': [before[a['id']], a.get('score')]}
                 for a in now.get('abilities') or [] if a.get('id') in before and before[a['id']] != a.get('score')]
    if abilities:
        out['abilities'] = abilities
    bonus = [next((x['v'] for x in s.get('stats') or [] if x.get('id') == 'proficiency'), '') for s in (was, now)]
    if all(bonus) and bonus[0] != bonus[1]:   # лист без `id` плиток (старый) — не сравнить
        out['proficiency'] = bonus
    slots = []
    for block in SLOT_BLOCKS.values():
        before, after = ({x['level']: x.get('total', 0) for x in (s.get(block) or {}).get('levels') or []} for s in (was, now))
        slots += [{'block': block, 'level': n, 'total': [before.get(n, 0), after.get(n, 0)]}
                  for n in sorted(set(before) | set(after)) if before.get(n, 0) != after.get(n, 0)]
    if slots:
        out['slots'] = slots
    return out


def _violations(old, new, fixed, waiting, total, refs):
    """
    Сообщения о том, что в `new` меняет прошлое: класс и уровень, книги, поля, броски хитов прежних уровней (без поля и
    `null` — одно и то же, `recipe.hp_rolls`), выборы (`total` — сборка `new`).
    """
    out = _class_rules(old, new)
    was = character_level(old)
    out += ['хиты %d уровня: бросок решён раньше, при повышении не меняется' % (i + 1)
            for i, (a, b) in enumerate(zip(hp_rolls(old, was), hp_rolls(new, was))) if a != b]
    removed = [b for b in books_of(old) if b not in books_of(new)]
    if removed:
        out.append('книги: при повышении можно добавить, но не убрать — %s' % ', '.join(removed))
    for field in sorted(set(old) | set(new)):
        if field in FREE_FIELDS or field in OWN_RULES or field in waiting:
            continue
        if _field_value(old, field) != _field_value(new, field):
            out.append('%s: решено раньше, при повышении не меняется' % FIELD_TITLES.get(field, field))
    was, now = (recipe_field(r, 'choices') or {} for r in (old, new))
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
    if not can_raise(old):
        out.append('уровень: %d — выше не бывает' % MAX_LEVEL)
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
