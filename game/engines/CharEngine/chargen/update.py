# -*- coding: utf-8 -*-
"""
Обновление готового листа по новому рецепту — повышение уровня, новые выборы.

Лист собирается заново из нового рецепта, но значения игры берутся из старого
листа. Что чьё (решение игрока, 14.10.2026):

- из рецепта — подзаголовок, характеристики, спасброски, навыки, пассивная
  внимательность, максимум хитов, КД, инициатива, скорость, мастерство, кости
  хитов, умения класса и расы (с id записи — `ref`), «Устойчивость и уязвимости», id
  записей с механикой (`mechRefs`), блоки затрат (`costBlocks`), таблицы вещей по ссылке (`tables`), «всего» у ресурсов, кто их тратит (`spentBy`) и восполнение по событию (`regain`),
  ячеек, владение снаряжением, настройка предметов (сколько настроено и предел —
  по вещам листа и рецепту, решение игрока 21.10.2026),
  заклинательство и известные заклинания; КД и строки атаки — по снаряжению листа,
  а не стартовому;
- из листа — имя, кампания, вкладки, тема, текущие и временные хиты, остатки
  ресурсов и ячеек, эффекты, снаряжение, монеты, умения, добавленные в
  игре, строки атаки вещей, которых нет в справочнике, заклинания, добавленные в игре,
  «Черты и биография» (кроме строк
  «Раса, предыстория, мировоззрение», которые собрал конструктор и игрок не правил),
  «Памятка».

Текущие хиты растут на прирост максимума (при пересчёте от надетых вещей — в той же доле от
максимума, с округлением вниз), остаток ресурса — на прирост «всего» (у костей хитов — по частям вида кости,
`hitdice.carried_parts`).

Снаряжение (шаги 7.0б, 7.1а; слово игрока 11.11.2026): как в листе — по стартовому набору пересчёт его не меняет,
КД и атаки — по нему; копии изобретателя — разницей наборов рецептов. Лист до отметок «надето» получает их от сборки
(лучший доспех и щит); снятое в игре остаётся снятым.
Что умения и ресурсы дал конструктор, а что — игра, видно по старому рецепту:
собранное из него — конструктора; ресурс с id из `build.resource` записи справочника —
тоже конструктора, и копии ресурса магической вещи (`<id>_N`, `refs.numbered_ids`). Остаток ресурса вещи, у которой
сменилось число копий (`<id>` ↔ `<id>_1`), переходит к первой копии. Так же имя, монеты и строки «Раса,
предыстория, мировоззрение»: если в листе они такие же, как в собранном из старого
рецепта (игра их не меняла), — берутся из нового.
"""
import copy

from .build import build
from .hitdice import HIT_DICE, carried_parts, parts_words
from .inventory import diff_lines, follow_copies, with_tables
from .slots import название, вещь_листа, с_отметками
from .refs import COMMON_SLOT, DEFAULT_BOOKS, PACT_SLOT, SLOT_BLOCKS, numbered_base, resources_made
from .sheet_html import from_html

ВЛАДЕНИЕ = 'Владение снаряжением'


def _item_copy_was(sid, item_ids, old):
    """
    Id ресурса старого листа (`old` — {id: ресурс}), чей остаток переходит к ресурсу `sid` нового: тот же id; у ресурса
    магической вещи (основа `numbered_base` — из `item_ids`), которого в старом листе нет, — при смене числа копий:
    `<id>_1` ← `<id>`, `<id>` ← `<id>_1` (остаток первой копии; копии по порядку снаряжения). Нет — None. Запасное
    правило `_items_was`: сначала — та же строка вещи по названию.
    """
    if sid in old:
        return sid
    base = numbered_base(sid)
    was = base if sid == base + '_1' else base + '_1' if sid == base else None
    return was if base in item_ids and was in old else None


def _items_was(new, item_ids, old):
    """
    {id ресурса нового листа: id старого, чей остаток к нему переходит} — у строк ресурса магических вещей (основа id —
    из `item_ids`) сначала по названию строки (оно — вещь листа и копия: «Меч №2: жизни»): остаток остаётся у своей
    вещи, когда номер копии сменился (вещь с новым запасом при находке встала в снаряжении раньше — `<id>_1` стал
    другой вещью); иначе — `_item_copy_was`, если та старая строка не взята по названию другой. Прочие ресурсы — тот же id.
    """
    names = {}
    for sid, x in old.items():
        if numbered_base(sid) in item_ids:
            names.setdefault((numbered_base(sid), x.get('name')), sid)
    by_name = {r['id']: names[(numbered_base(r['id']), r.get('name'))] for r in new
               if numbered_base(r['id']) in item_ids and (numbered_base(r['id']), r.get('name')) in names}
    taken = set(by_name.values())
    out = {}
    for r in new:
        was = by_name.get(r['id']) or _item_copy_was(r['id'], item_ids, old)
        if was and (was not in taken or by_name.get(r['id']) == was):
            out[r['id']] = was
    return out


def _между(n, lo, hi):
    return max(lo, min(hi, n))


def _preparing(recipe, refs):
    """
    [(класс, запись заклинательства)] готовящих классов рецепта по порядку `classes`: запись класса с `prepare: prepared`
    не выше его уровня; класс, который ещё не дорос до своего умения колдовства (паладин 1), — не в списке.
    """
    out = []
    for c in recipe.get('classes') or []:
        if not c.get('class'):
            continue
        ур = int(c.get('level') or 1)
        умение = next((rid for rid, rec in refs.where('classes', {'class': c['class']})
                       if int(rec.get('level') or 0) <= ур
                       and (refs.build(rid).get('spellcasting') or {}).get('prepare') == 'prepared'), None)
        if умение:
            out.append((c['class'], умение))
    return out


def sheet_prepared(spells):
    """
    Подготовка игрока в блоке заклинаний листа `spells`: {класс: {имя карточки: подготовлено ли}} по записям `prepare`
    карточек ([{class, prepared, always?}]) — без всегда подготовленных (домен — не выбор игрока).
    """
    out = {}
    for lv in (spells or {}).get('levels') or []:
        for s in lv.get('spells') or []:
            for p in s.get('prepare') or []:
                if not p.get('always'):
                    out.setdefault(p.get('class'), {})[s.get('name')] = bool(p.get('prepared'))
    return out


def prepared_from_sheet(recipe, sheet, refs):
    """
    Рецепт, где подготовленные заранее (`<умение>#prepared`) каждого готовящего класса — как в листе: в игре их меняет
    `dm char prepare`, а конструктор при открытии героя должен показать то, что сейчас. Всегда подготовленные (домен)
    — не в счёт. Класс, который не готовит или ещё не дорос до своего умения колдовства (паладин 1 уровня), — без
    ключа; нет таких классов — рецепт как есть.
    """
    готовят = _preparing(recipe, refs)
    if not готовят or not sheet:
        return recipe
    по_имени = {refs.title(x): x for x, f in refs.file.items() if f == 'spells'}
    было = sheet_prepared(sheet.get('spells'))
    out = dict(recipe, choices=dict(recipe.get('choices') or {}))
    for cls, умение in готовят:
        out['choices']['%s#prepared' % умение] = [по_имени[n] for n, on in (было.get(cls) or {}).items()
                                                   if on and n in по_имени]
    return out


def with_books(recipe, refs):
    """
    Рецепт, где в `books` (без поля — PHB) дописаны книги его записей: расы, разновидности,
    класса, подкласса и ответов на выборы. Герой, собранный до поля `books` (расы VGM, MToF, TTP
    шага 10а), открывается в конструкторе без правки рецепта руками; так же рецепт читает
    `dm char new`.
    """
    ids = [recipe.get(k) for k in ('race', 'subrace')]
    for c in recipe.get('classes') or []:
        ids.append(c.get('class'))
        if c.get('subclass'):
            ids += [x for x, _rec in refs.where('classes', {'class': c.get('class'), 'subclass': c['subclass']})][:1]
    ids += [x for v in (recipe.get('choices') or {}).values() if isinstance(v, list) for x in v]
    books = list(recipe.get('books') or DEFAULT_BOOKS)
    for x in ids:
        if isinstance(x, str) and x in refs.records and refs.hidden(x, books):
            books.append(refs.books(x)[0])
    return dict(recipe, books=books)


def _основа(имя):
    """Имя умения без пометок в скобках: «Медленное падение (… на 20)» → «Медленное падение»."""
    return имя.split(' (')[0]


def _from_item(refs, card):
    """
    Карточка заклинания от вещи снаряжения: её главный источник (`of`) — магический предмет (тот же признак, что у
    ресурсов вещей в `update`); вещь главная, только когда заклинание не даёт ничто другое
    (`sheet_spells._доступные`). Её даёт сборка по вещам листа, не рецепт.
    """
    return refs.file.get(card.get('of')) == 'magic-items'


def _gear(old, old_recipe, recipe, refs, items):
    """
    Снаряжение обновлённого листа и сборка по нему → (сборка старого рецепта, сборка нового, вещи, строки изменений).
    Список со страницы (`items`) — снаряжение как есть, КД и атаки — по нему, в изменениях — разница с листом
    (`inventory.diff_lines`; при смене набора список ведёт сервер конструктора — `inventory.follow_kit`). Без него (движок:
    `dm char pick`, `dm char levelup`, `dm char item`) — снаряжение листа как есть: по стартовому набору оно не
    пересчитывается (слово игрока 11.11.2026: вещи в игре — только командами вещей), КД и атаки — по нему; копии
    изобретателя — разницей наборов рецептов (`inventory.follow_copies`: сменили инфузию). Лист до отметок «надето»
    получает их от сборки (`_отметить`).
    """
    was_result = build(old_recipe, refs)
    было = was_result['sheet']
    вещи = old['sheet'].get('equipment') or []
    if items is not None:
        return was_result, build(recipe, refs, items=items), copy.deepcopy(items), diff_lines(refs, вещи, items)
    отметки = с_отметками(вещи)
    вещи, gear_changes = copy.deepcopy(вещи), []
    if recipe != old_recipe:
        вещи, gear_changes = follow_copies(вещи, было['sheet'].get('equipment') or [],
                                           build(recipe, refs)['sheet']['sheet'].get('equipment') or [])
    новый = build(recipe, refs, items=вещи)
    надето = []
    if not отметки:
        # лист до отметок «надето»: их ставит сборка; КД и прочее — заново по поставленным
        # (строку «Щит ×2» надетой не отметить — и КД без него)
        вещи, надето = _отметить(вещи, новый['worn'])
        новый = build(recipe, refs, items=вещи)
        # магические вещи сборка сама не надевает и не настраивает — это слово игрока
        if any(refs.file.get(вещь_листа(x)[0]) == 'magic-items' for x in вещи):
            надето.append('магические вещи не надеты и не настроены — отметь: dm char item "…" --wear, --attune')
    return was_result, новый, вещи, надето + gear_changes


def update(old, old_recipe, recipe, refs, от_вещей=False, items=None):
    """
    {'sheet': пять блоков, 'changes': [что поменялось словами], 'errors', 'open'}.
    `old` — пять блоков готового листа, `old_recipe` — рецепт, из которого он собран.
    `от_вещей` — пересчёт после того, как герой надел или снял вещь (`dm char item --wear`):
    максимум хитов меняется (PHB, гл. 7: смена модификатора Телосложения — «как с 1 уровня»),
    текущие — в той же доле от максимума, с округлением вниз (слово игрока 21.10.2026: было
    полное — полное, было 70% — 70% нового).
    `items` — список вещей героя со страницы конструктора (шаг 7.9б): снаряжение листа — он (`_gear`).
    """
    was_result, новый, вещи, gear_lines = _gear(old, old_recipe, recipe, refs, items)
    было = was_result['sheet']
    нов = новый['sheet']
    out = copy.deepcopy(old)
    s, o, n = out['sheet'], old['sheet'], нов['sheet']
    sp, osp = out['spells'], old.get('spells') or {}
    изм = _шапка(out, old, было, нов, вещи, gear_lines, refs)
    изм += _хиты(s, o, n, от_вещей)
    _блоки_рецепта(s, n)
    изм += _ресурсы(s, o, n, было, refs)
    _ячейки(s, o, n)
    изм += _умения(s, o, n, было)
    _атаки(sp, osp, нов)
    изм += _заклинания(sp, osp, нов, было, recipe, refs)
    _владение_доп(sp, osp, нов)
    изм += _биография(out, было, нов, refs.blank)
    return {'sheet': out, 'changes': изм, 'errors': новый['errors'], 'open': новый['open']}


def _шапка(out, old, было, нов, вещи, gear_lines, refs):
    """
    Подзаголовок — из нового листа; имя и монеты — из нового, если игра их не меняла (в листе — как в собранном из
    старого рецепта); снаряжение — вещи листа (`_gear`) с таблицами из записи. → строки изменений.
    """
    s, o, n = out['sheet'], old['sheet'], нов['sheet']
    изм = []
    out['meta']['subtitle'] = нов['meta']['subtitle']
    # Имя, монеты — то же: не менялись в игре — из нового рецепта.
    if old['meta'].get('name') == было['meta']['name'] != нов['meta']['name']:
        изм.append('имя: %s → %s' % (old['meta'].get('name'), нов['meta']['name']))
        out['meta']['name'] = нов['meta']['name']
    s['equipment'] = вещи
    изм += gear_lines
    # таблицы вещей — из записи: в игре они не правятся; в `changes` не идёт, это не изменение рецепта
    if s.get('equipment'):
        s['equipment'] = [with_tables(x, refs) for x in s['equipment']]
    if o.get('coins') == было['sheet'].get('coins') and o.get('coins') != n['coins']:
        s['coins'] = n['coins']
    return изм


def _хиты(s, o, n, от_вещей):
    """
    Хиты: максимум — новый, текущие растут на прирост; при пересчёте от надетых вещей (`от_вещей`) — в той же доле от
    максимума, с округлением вниз. → строки изменений.
    """
    изм = []
    прирост = n['hp']['max'] - o['hp'].get('max', 0)
    текущие = o['hp'].get('current', 0)
    if от_вещей and o['hp'].get('max'):
        текущие = текущие * n['hp']['max'] // o['hp']['max']
    elif not от_вещей:
        текущие += прирост
    s['hp'] = {'max': n['hp']['max'], 'temp': o['hp'].get('temp', 0),
               'current': _между(текущие, 0, n['hp']['max'])}
    if прирост:
        изм.append('хиты: максимум %d → %d, текущие %d → %d'
                   % (o['hp'].get('max', 0), n['hp']['max'], o['hp'].get('current', 0), s['hp']['current']))
    return изм


def _блоки_рецепта(s, n):
    """
    Блоки, которые лист берёт только из рецепта: характеристики, навыки, пассивные, переносимый вес, настройка,
    пометки и окна спасбросков и проверок, «Устойчивость и уязвимости», id записей с механикой, блоки затрат. В
    `changes` не идут.
    """
    for k in ('stats', 'statsNote', 'abilities', 'skills', 'passive', 'abilitiesNote', 'carry', 'attunement'):
        if k in n:
            s[k] = n[k]
    # пометки и окно блока «Спасброски», окно «Проверки» (прибавки и что можно включить) — только из рецепта: нет в новом — нет и в листе
    for k in ('savesRolls', 'savesHint', 'checksHint'):
        if n.get(k):
            s[k] = n[k]
        else:
            s.pop(k, None)
    # «Устойчивость и уязвимости» — только из рецепта: нет в новом — нет и в листе
    if n.get('defenses'):
        s['defenses'] = n['defenses']
    else:
        s.pop('defenses', None)
    # id записей с механикой — только из рецепта, поле есть всегда (лист до 9.0-к его получает);
    # в `changes` не идёт: это не изменение рецепта
    s['mechRefs'] = n['mechRefs']
    # блоки затрат (`costBlocks`) — только из рецепта: набор и подписи словаря, лист до этого поля его получает
    s['costBlocks'] = n['costBlocks']


def _ресурсы(s, o, n, было, refs):
    """
    Ресурсы: «всего» — новое, остаток растёт на прирост; ресурсы из игры остаются. → строки изменений.
    """
    изм = []
    старые = {x['id']: x for x in o.get('resources') or []}
    свои_было = {x['id'] for x in было['sheet'].get('resources') or []}
    # и все, что заводят записи справочника: ресурс, которого конструктор больше не даёт
    # (Дикий облик с «Архидруидом» — без ограничения), из листа уходит, даже если старый
    # рецепт уже собирается без него
    свои_было |= {res['id'] for rid in refs.records for res in resources_made(refs.build(rid))}
    рес = []
    # ресурсы магических вещей: их копии (`<id>_N`) — свои; остаток — своей строки вещи по названию, при смене
    # числа копий — первой копии (`_items_was`)
    вещей = {res['id'] for rid in refs.records if refs.file.get(rid) == 'magic-items'
             for res in resources_made(refs.build(rid))}
    было_ids = _items_was(n.get('resources') or [], вещей, старые)
    for r in n.get('resources') or []:
        r = dict(r)
        было_id = было_ids.get(r['id'])
        if r['id'] == HIT_DICE and было_id:
            изм += _hit_dice_carry(r, старые[было_id])
        elif было_id:
            ст = старые[было_id]
            r['left'] = _между(ст.get('left', 0) + r['total'] - ст.get('total', 0), 0, r['total'])
            if r['total'] != ст.get('total'):
                изм.append('%s: всего %s → %d' % (r['name'], ст.get('total'), r['total']))
        else:
            изм.append('новый ресурс: %s (%d)' % (r['name'], r['total']))
        рес.append(r)
    ids = {r['id'] for r in рес}
    рес += [x for x in o.get('resources') or [] if x['id'] not in ids and x['id'] not in свои_было
            and numbered_base(x['id']) not in вещей]
    s['resources'] = рес
    return изм


def _hit_dice_carry(r, old):
    """
    Кости хитов при «Обновить»: части и всего — нового листа, остаток — старой строки `old` по частям
    (`hitdice.carried_parts`; `r` — копия строки нового листа, её части копируются здесь). → строки изменений: части
    поменялись — «Кости хитов: к10 ×4 → к10 ×4, к8 ×2».
    """
    r['parts'] = [dict(p) for p in r['parts']]
    carried_parts(r, old)
    old_parts = old.get('parts') or []
    if [(p['die'], p['total']) for p in old_parts] != [(p['die'], p['total']) for p in r['parts']]:
        return ['%s: %s → %s' % (r['name'], parts_words(old_parts), parts_words(r['parts']))]
    return []


def _ячейки(s, o, n):
    """
    Блоки ячеек (`refs.SLOT_BLOCKS`: общие и договора колдуна): «всего» — новое, остаток растёт на прирост; в новом
    листе блока нет — нет и в обновлённом.
    """
    common, pact = SLOT_BLOCKS[COMMON_SLOT], SLOT_BLOCKS[PACT_SLOT]
    было = {k: o.get(k) or {} for k in (common, pact)}
    for k in (common, pact):
        if not n.get(k):
            s.pop(k, None)
            continue
        старые = {x['level']: x for x in было[k].get('levels') or []}
        яч = copy.deepcopy(n[k])
        for x in яч['levels']:
            ст = старые.get(x['level'])
            if ст:
                x['left'] = _между(ст.get('left', 0) + x['total'] - ст.get('total', 0), 0, x['total'])
        s[k] = яч


def _умения(s, o, n, было):
    """
    Умения: конструктора — новые, из игры — как были; ★ сохраняется. Умение узнаётся по имени без пометок в скобках:
    «Медленное падение (… на 20)» на 5 уровне — «(… на 25)», то же умение, а не убранное и новое. → строки изменений.
    """
    изм = []
    свои_было = {x['name'] for x in было['sheet'].get('features') or []}
    было_по_основе = {_основа(x['name']): x['name'] for x in было['sheet'].get('features') or []}
    звезда = {_основа(x['name']) for x in o.get('features') or [] if x.get('star')}
    # текст умения, правленый в листе (не тот, что дала сборка старого рецепта), — как в листе:
    # «Воинское звание» Горты — своя рота, а не книжный абзац. Сравнение — текстом (`from_html`): лист, собранный до
    # экранирования («D&D», «<5» как есть), не правлен — его текст заменяет собранный экранированным
    собран = {x['name']: from_html(x.get('text')) for x in было['sheet'].get('features') or []}
    правлено = {x['name']: x['text'] for x in o.get('features') or []
                if x['name'] in собран and 'text' in x and from_html(x['text']) != собран[x['name']]}
    умения = [dict(x, star=_основа(x['name']) in звезда, **({'text': правлено[x['name']]}
                                                           if x['name'] in правлено else {}))
              for x in n.get('features') or []]
    имена = {x['name'] for x in умения}
    основы = {_основа(x) for x in имена}
    for x in умения:
        # пункт `on_attack` от вещи или заговора-клинка (`from`) — по листу, как строка атаки: не
        # изменение рецепта (иначе `dm char item` счёл бы лист отставшим)
        if x['name'] in свои_было or x.get('from'):
            continue
        прежнее = было_по_основе.get(_основа(x['name']))
        if прежнее and прежнее not in имена:
            изм.append('умение: %s → %s' % (прежнее, x['name']))
        else:
            изм.append('новое умение: %s' % x['name'])
    # умение конструктора, которого в новом листе нет: заменено более поздним или скрыто
    for x in было['sheet'].get('features') or []:
        if x['name'] not in имена and _основа(x['name']) not in основы:
            изм.append('убрано умение: %s' % x['name'])
    # умения из игры — как были; пункты от вещей и заговоров-клинков (`from`) старого листа — нет:
    # их даёт новый
    умения += [x for x in o.get('features') or [] if x['name'] not in свои_было and x['name'] not in имена
               and not x.get('from')]
    s['features'] = умения
    return изм


def _атаки(sp, osp, нов):
    """
    Строки атаки: конструктора (с `from`) — заново; ручные (без `from`: «Рапира (парадная)», «Короткий лук» у вещи
    без записи) — как были, если имени нет среди новых (вещь со ссылкой под тем же названием заменяет ручную строку
    своей).
    """
    атаки = list(нов['spells']['weapons'])
    имена = {x['name'] for x in атаки}
    атаки += [x for x in osp.get('weapons') or [] if not x.get('from') and x['name'] not in имена]
    sp['weapons'] = атаки


def unprepared_by_class(levels):
    """
    Заклинания уровней блока листа `levels`, не подготовленные ни одним готовящим классом (карточки с `prepare`, ни
    одна запись не `prepared`): {уровень: {класс: [имена]}} — у каждого класса карточки (заклинание из списков жреца
    и друида — у обоих). Одно число у «Обновить» (`_заклинания`: новые неподготовленные — числом, из книги — по имени)
    и шага «Заклинания» конструктора (`unprepared` ответа сборки: «ещё: Жрец 12, Волшебник 3 (в книге)»).
    """
    out = {}
    for lv in levels or []:
        for s in lv.get('spells') or []:
            rows = s.get('prepare') or []
            if rows and not any(p.get('prepared') for p in rows):
                for p in rows:
                    out.setdefault(lv['level'], {}).setdefault(p['class'], []).append(s['name'])
    return out


def _заклинания(sp, osp, нов, было, recipe, refs):
    """
    Заклинания: заклинательство и известные — из рецепта; добавленные игрой (свиток, предмет, карточка «Ритуалы»
    волшебника) — как были, на своём уровне. Заклинания без строк «Заклинательства» (заговор «Мистического лучника») —
    тоже из рецепта. Заклинание вещи снаряжения (`_from_item`: главный источник карточки — магический предмет, тот же
    признак, что у ресурсов вещей, `_ресурсы`) даёт сборка по вещам листа, как пункт `on_attack` с `from`: не «новое
    заклинание» и не «забытое» (иначе `dm char item` счёл бы лист отставшим), а из старого листа не переносится —
    сняли вещь, ушло и оно. → строки изменений.
    """
    изм = []
    # у героя без заклинательства новая сборка без вещей не даёт ни строк, ни уровней — блок всё равно
    # пересобирается, если в старом листе были заклинания вещей: сняли последнюю — ушли и они
    had_item_spells = any(_from_item(refs, s) for lv in osp.get('levels') or [] for s in lv.get('spells') or [])
    if нов['spells'].get('casting') or нов['spells'].get('levels') or had_item_spells:
        if 'casting' in нов['spells']:
            sp['casting'] = нов['spells']['casting']
        else:
            sp.pop('casting', None)
        sp['legend'] = нов['spells'].get('legend') or sp.get('legend', '')
        # `было` собрано без вещей листа: карточки вещей в нём — только от магической вещи стартового набора
        свои = {s['name'] for lv in было['spells'].get('levels') or [] for s in lv.get('spells') or []
                if not _from_item(refs, s)}
        уровни = copy.deepcopy(нов['spells'].get('levels') or [])
        имена = {s['name'] for lv in уровни for s in lv['spells']}
        # Подготовленные — по каждому готовящему классу: выбраны в рецепте (`<умение>#prepared` класса) — по нему;
        # нет — как в листе (их меняет игра, `dm char prepare`); всегда подготовленные — всегда. Отметка старой
        # карточки `always` — не подготовка игрока, не переносится (как в `prepared_from_sheet`): «Мастерство
        # заклинателя», бывшее «всегда», после шага 7.10 — неподготовленное, пока его не подготовят.
        в_рецепте = {refs.records.get(k.split('#')[0], {}).get('class') for k in recipe.get('choices') or {}
                     if k.endswith('#prepared')}
        было_гот = sheet_prepared(osp)
        for lv in уровни:
            for s in lv['spells']:
                for p in s.get('prepare') or []:
                    if not p.get('always') and p['class'] not in в_рецепте \
                            and s['name'] in было_гот.get(p['class'], {}):
                        p['prepared'] = было_гот[p['class']][s['name']]
        if нов['spells'].get('prepare'):
            sp['prepare'] = нов['spells']['prepare']
        else:
            sp.pop('prepare', None)
        for lv in osp.get('levels') or []:
            for s in lv.get('spells') or []:
                if s.get('name') in свои or s.get('name') in имена or _from_item(refs, s):
                    continue
                куда = next((x for x in уровни if x['level'] == lv.get('level')), None)
                if куда is None:
                    уровни.append(dict(lv, spells=[]))
                    куда = уровни[-1]
                куда['spells'].append(s)
        # Неподготовленные ни одним классом (список жреца, книга волшебника) — числом: новый круг ячеек открывает
        # жрецу сразу полтора десятка заклинаний.
        # В книге волшебника (карточка с записью класса книги) — её новые заклинания выбраны в рецепте, называются.
        не_гот = {n for by in unprepared_by_class(уровни).values() for names in by.values() for n in names}
        книга = {p['class'] for p in нов['spells'].get('prepare') or [] if p.get('title') == 'Книга заклинаний'}
        в_книге = {s['name'] for lv in уровни for s in lv['spells']
                   if any(p['class'] in книга for p in s.get('prepare') or [])}
        from_items = {s['name'] for lv in уровни for s in lv['spells'] if _from_item(refs, s)}
        изм += ['новое заклинание: %s' % x for x in sorted(имена - свои - не_гот - from_items)]
        новые = (имена - свои) & не_гот
        изм += ['в книге: %s' % x for x in sorted(новые & в_книге)]
        if новые - в_книге:
            изм.append('доступно для подготовки новых: %d' % len(новые - в_книге))
        изм += ['забыто заклинание: %s' % x for x in sorted(свои - имена)]
        if уровни or 'levels' in нов['spells']:
            sp['levels'] = уровни
        else:
            # новая сборка уровней не даёт (сняли последнюю вещь-источник у героя без заклинательства) — блок как у
            # неё: ни уровней, ни подписи меток
            sp.pop('levels', None)
            sp.pop('legend', None)
    return изм


def _владение_доп(sp, osp, нов):
    """
    Строка владения снаряжением (`ВЛАДЕНИЕ`) в доп. блоках вкладки заклинаний — из нового листа на своём месте;
    прочие блоки — как в листе.
    """
    новое_владение = next((x for x in нов['spells']['extra'] if x['title'] == ВЛАДЕНИЕ), None)
    sp['extra'] = [новое_владение if x.get('title') == ВЛАДЕНИЕ and новое_владение else x
                   for x in osp.get('extra') or []]
    if новое_владение and not any(x.get('title') == ВЛАДЕНИЕ for x in sp['extra']):
        sp['extra'].append(новое_владение)


def _отметить(вещи, надетые):
    """
    Лист до отметок «надето»: их ставит сборка — лучший доспех и щит, как у нового героя
    (`надетые` — названия вещей листа без «×N», как их отдаёт `build`: «Кольчуга отца» со
    ссылкой на «Кольчужную рубаху»). Строку в несколько штук («Щит ×2») надетой не отметить —
    надевается одна: строка остаётся ненадетой (отметки ставятся по названиям, деление их бы сбило), в
    изменения — команда, которая отделит одну сама. → (вещи с `worn`, строки изменений).
    """
    out, изм = [], []
    for x in вещи:
        n = вещь_листа(x)[1]
        надета = название(x) in надетые
        if надета and n > 1:
            изм.append('%s — не надет: надевается один — `dm char item "%s" --wear` отделит его'
                       % (x.get('name'), название(x)))
            надета = False
        elif надета:
            изм.append('надето: %s' % x.get('name'))
        out.append(dict(x, worn=надета))
    return out, изм


def _кратко(v):
    v = str(from_html(v)).replace('\n', ' / ')
    return v if len(v) <= 60 else v[:57] + '…'


def _биография(out, было, нов, бланк_листа):
    """
    «Черты и биография» — из листа; но то, что собрал конструктор и игрок не правил (в листе —
    как в собранном из старого рецепта или как в бланке), — из нового рецепта: строки «Раса,
    предыстория, мировоззрение» (`k`/`v`), «Характер и черты» (`name`/`text`), текст «Внешности»
    и «Биографии». Новые строки, которых в листе нет, добавляются. Правлено ли — сравнением текстом (`from_html`):
    лист до экранирования не правлен; тот же текст, только экранированный, заменяется без строки в изменениях.
    Возвращает [что поменялось].
    """
    изм = []

    def разделы(bl):
        return {x.get('title'): x for x in (bl.get('traits') or {}).get('sections') or []}
    стар, свои, новые, бланк = разделы(out), разделы(было), разделы(нов), разделы(бланк_листа)
    for title, н in новые.items():
        с = стар.get(title)
        if not с or с.get('type') != н.get('type'):
            continue
        if н.get('type') == 'prose':
            if from_html(с.get('text')) in (from_html((свои.get(title) or {}).get('text')),
                                            from_html((бланк.get(title) or {}).get('text'))) \
                    and с.get('text') != н.get('text'):
                if from_html(с.get('text')) != from_html(н.get('text')):
                    изм.append('%s: %s' % (title, _кратко(н.get('text'))))
                с['text'] = н.get('text')
            continue
        if н.get('type') not in ('kv', 'list'):
            continue
        k, v = ('k', 'v') if н['type'] == 'kv' else ('name', 'text')
        было_ = {i.get(k): i.get(v) for i in (свои.get(title) or {}).get('items') or []}
        # прочерк бланка («—», «— (подкласс), N ур.», «…») — лист сохранён до того, как
        # конструктор стал заполнять раздел
        бланк_ = {i.get(k): i.get(v) for i in (бланк.get(title) or {}).get('items') or []}
        нов_ = {i.get(k): i.get(v) for i in н.get('items') or []}
        for i in с.get('items') or []:
            кл = i.get(k)
            if кл in нов_ and from_html(i.get(v)) in (from_html(было_.get(кл)), from_html(бланк_.get(кл))) \
                    and i.get(v) != нов_[кл]:
                if from_html(i.get(v)) != from_html(нов_[кл]):
                    изм.append('%s: %s → %s' % (кл, _кратко(i.get(v)), _кратко(нов_[кл])))
                i[v] = нов_[кл]
        if н['type'] == 'kv':
            # «Характеристики» и «Хиты» конструктор больше не пишет (слово игрока); в старых
            # листах они начинаются с «Стандартный набор…» / «N + M на 1 ур.» — убрать
            с['items'] = [i for i in с.get('items') or [] if not (
                i.get('k') == 'Характеристики' and str(i.get('v')).startswith(('Стандартный набор', 'Покупка значений', 'Броски'))
                or i.get('k') == 'Хиты' and ' на 1 ур.' in str(i.get('v')))]
        # строка, которой нет в старом листе («Черты характера» в листе со «Связью», «Размер» в
        # листе до 17.10.2026), встаёт на своё место по порядку нового листа — после той строки
        # нового, что в старом есть; строка бланка — только заполненная
        строки = с.setdefault('items', [])
        поз = len(строки)
        for i in н.get('items') or []:
            j = next((n for n, x in enumerate(строки) if x.get(k) == i.get(k)), None)
            if j is not None:
                поз = j + 1
            elif н['type'] == 'kv' or i.get(v) != бланк_.get(i.get(k)):
                изм.append('%s: %s' % (i.get(k), _кратко(i.get(v))))
                строки.insert(поз, dict(i))
                поз += 1
    return изм
