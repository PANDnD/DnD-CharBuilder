# -*- coding: utf-8 -*-
"""
Обновление готового листа по новому рецепту — повышение уровня, новые выборы.

Лист собирается заново из нового рецепта, но значения игры берутся из старого
листа. Что чьё (решение игрока, 14.10.2026):

- из рецепта — подзаголовок, характеристики, спасброски, навыки, пассивная
  внимательность, максимум хитов, КД, инициатива, скорость, мастерство, кости
  хитов, умения класса и расы (с id записи — `ref`), «Устойчивость и уязвимости», id
  записей с механикой (`mechRefs`), прибавки умений к урону заклинаний (`spellDamage`), укрытие, которое атаки
  игнорируют (`coverIgnore`), блоки затрат (`costBlocks`), таблицы вещей по ссылке (`tables`), «всего» у ресурсов, кто их тратит (`spentBy`) и восполнение по событию (`regain`),
  ячеек, владение снаряжением, настройка предметов (сколько настроено и предел —
  по вещам листа и рецепту, решение игрока 21.10.2026),
  заклинательство и известные заклинания; КД и строки атаки — по снаряжению листа,
  а не стартовому;
- из листа — имя, приключение, вкладки (кроме прежнего стандартного названия бланка — `OLD_TAB_TITLES`: его
  заменяет название нового листа; это переход формы листа, а не отставание от рецепта — строкой в `form_changes`,
  не в `changes`, как и поля, которых в листе не было, — `NEW_FIELDS`), тема (кроме выбранной в рецепте — поле
  `theme`, `sheetthemes`: она из нового листа; строкой изменений не идёт), текущие и временные хиты, остатки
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
тоже конструктора, и копии ресурса магической вещи (`<id>_N`, `refbuild.numbered_ids`). Остаток ресурса вещи, у которой
сменилось число копий (`<id>` ↔ `<id>_1`), переходит к первой копии. Так же имя, монеты и строки «Раса,
предыстория, мировоззрение»: если в листе они такие же, как в собранном из старого
рецепта (игра их не меняла), — берутся из нового.
"""
import copy
import re

from . import sheetthemes
from .build import build
from .hitdice import HIT_DICE, carried_parts, parts_words
from .inventory import diff_lines, follow_copies, with_tables
from .slots import worn_marked
from .stackcount import item_words, sheet_item, title_
from .recipe import books_of, classes_of
from .recipeform import broken, recipe_field, sift
from .refbuild import numbered_base, resources_made
from .refcosts import COMMON_SLOT, PACT_SLOT, SLOT_BLOCKS
from .refs import COINS
from .save import BUILDER
from .ownedline import OWNED_BLOCK_ID
from .sheet_html import from_html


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


def _same_text(value, *made):
    """
    Строка листа `value` — та же, что одна из собранных `made`: игра её не меняла. Сравнивается текст (`from_html`):
    лист, собранный до экранирования («D&D», «<5» как есть), не правлен.
    """
    return from_html(value) in [from_html(x) for x in made]


def _clamp(n, lo, hi):
    return max(lo, min(hi, n))


def _preparing(recipe, refs):
    """
    [(класс, запись заклинательства)] готовящих классов рецепта по порядку `classes`: запись класса с `prepare: prepared`
    не выше его уровня; класс, который ещё не дорос до своего умения колдовства (паладин 1), — не в списке.
    """
    out = []
    for cls, _subclass, lvl in classes_of(recipe):
        feature = next((rid for rid, rec in refs.where('classes', {'class': cls})
                       if int(rec.get('level') or 0) <= lvl
                       and (refs.build(rid).get('spellcasting') or {}).get('prepare') == 'prepared'), None)
        if feature:
            out.append((cls, feature))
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
    ключа; нет таких классов или ответы рецепта не того вида (`recipeform.broken`) — рецепт как есть.
    """
    prepare_rows = _preparing(recipe, refs)
    if not prepare_rows or not sheet or broken(recipe, 'choices'):
        return recipe
    by_name = {refs.title(x): x for x, f in refs.file.items() if f == 'spells'}
    before = sheet_prepared(sheet.get('spells'))
    out = dict(recipe, choices=dict(recipe.get('choices') or {}))
    for cls, feature in prepare_rows:
        out['choices']['%s#prepared' % feature] = [by_name[n] for n, on in (before.get(cls) or {}).items()
                                                   if on and n in by_name]
    return out


def with_books(recipe, refs):
    """
    Рецепт, где в `books` (без поля — PHB) дописаны книги его записей: расы, разновидности,
    класса, подкласса и ответов на выборы. Герой, собранный до поля `books` (расы VGM, MToF, TTP
    шага 10а), открывается в конструкторе без правки рецепта руками; так же рецепт читает
    `dm char new`. `books` не того вида — рецепт как есть (`recipeform.broken`).
    """
    if broken(recipe, 'books'):
        return recipe
    own, _faults = sift(recipe)
    ids = [own.get(k) for k in ('race', 'subrace')]
    for cls, subclass, _level in classes_of(own):
        ids.append(cls)
        if subclass:
            ids += [x for x, _rec in refs.where('classes', {'class': cls, 'subclass': subclass})][:1]
    ids += [x for v in (own.get('choices') or {}).values() for x in v or []]
    books = books_of(own)
    for x in ids:
        if x in refs.records and refs.hidden(x, books):
            books.append(refs.books(x)[0])
    return dict(recipe, books=books)


def _stem(name):
    """Имя умения без пометок в скобках: «Медленное падение (… на 20)» → «Медленное падение»."""
    return name.split(' (')[0]


def _from_item(refs, card):
    """
    Карточка заклинания от вещи снаряжения: её главный источник (`of`) — магический предмет (тот же признак, что у
    ресурсов вещей в `update`); вещь главная, только когда заклинание не даёт ничто другое
    (`sheet_spells._available`). Её даёт сборка по вещам листа, не рецепт.
    """
    return refs.file.get(card.get('of')) == 'magic-items'


def _gear(old, old_recipe, recipe, refs, items, old_refs=None):
    """
    Снаряжение обновлённого листа и сборка по нему → (сборка старого рецепта, сборка нового, вещи, строки изменений).
    Старый рецепт собирается `old_refs` (нет — `refs`): справочники его книг наследия (`update`).
    Список со страницы (`items`) — снаряжение как есть, КД и атаки — по нему, в изменениях — разница с листом
    (`inventory.diff_lines`; при смене набора список ведёт сервер конструктора — `inventory.follow_kit`). Без него (движок:
    `dm char pick`, `dm char levelup`, `dm char item`) — снаряжение листа как есть: по стартовому набору оно не
    пересчитывается (слово игрока 11.11.2026: вещи в игре — только командами вещей), КД и атаки — по нему; копии
    изобретателя — разницей наборов рецептов (`inventory.follow_copies`: сменили инфузию). Лист до отметок «надето»
    получает их от сборки (`_mark_worn`).
    """
    was_result = build(old_recipe, old_refs or refs)
    before = was_result['sheet']
    gear_items = old['sheet'].get('equipment') or []
    if items is not None:
        return was_result, build(recipe, refs, items=items), copy.deepcopy(items), diff_lines(refs, gear_items, items)
    worn_marks = worn_marked(gear_items)
    gear_items, gear_changes = copy.deepcopy(gear_items), []
    if recipe != old_recipe:
        gear_items, gear_changes = follow_copies(gear_items, before['sheet'].get('equipment') or [],
                                           build(recipe, refs)['sheet']['sheet'].get('equipment') or [])
    fresh_one = build(recipe, refs, items=gear_items)
    worn_notes = []
    if not worn_marks:
        # лист до отметок «надето»: их ставит сборка; КД и прочее — заново по поставленным
        # (строку «Щит ×2» надетой не отметить — и КД без него)
        gear_items, worn_notes = _mark_worn(gear_items, fresh_one['worn'])
        fresh_one = build(recipe, refs, items=gear_items)
        # магические вещи сборка сама не надевает и не настраивает — это слово игрока
        if any(refs.file.get(sheet_item(x)[0]) == 'magic-items' for x in gear_items):
            worn_notes.append('магические вещи не надеты и не настроены — отметь: dm char item "…" --wear, --attune')
    return was_result, fresh_one, gear_items, worn_notes + gear_changes


def update(old, old_recipe, recipe, refs, from_items=False, items=None, old_refs=None):
    """
    {'sheet': пять блоков, 'changes': [что поменялось словами], 'form_changes': [переход формы листа словами —
    прежнее стандартное название вкладки (`_tab_titles`), поля, которых в листе не было (`_new_fields`)], 'errors',
    'open'}. Отставание листа от рецепта (пересчёт тем же рецептом, `dm char item`, `dm char levelup`) — только
    `changes`: переход формы его не значит; игроку показывают обе части.
    `old` — пять блоков готового листа, `old_recipe` — рецепт, из которого он собран.
    `from_items` — пересчёт после того, как герой надел или снял вещь (`dm char item --wear`):
    максимум хитов меняется (PHB, гл. 7: смена модификатора Телосложения — «как с 1 уровня»),
    текущие — в той же доле от максимума, с округлением вниз (слово игрока 21.10.2026: было
    полное — полное, было 70% — 70% нового).
    `items` — список вещей героя со страницы конструктора (шаг 7.9б): снаряжение листа — он (`_gear`).
    `old_refs` — справочники старого рецепта, когда у него другие книги наследия (`chargen.legacy`: книгу 2014 у героя
    2024 сняли или добавили на странице), иначе `refs` старого рецепта не соберут; нет — `refs`.
    """
    was_result, fresh_one, gear_items, gear_lines = _gear(old, old_recipe, recipe, refs, items, old_refs)
    before = was_result['sheet']
    new_sheet = fresh_one['sheet']
    out = copy.deepcopy(old)
    s, o, n = out['sheet'], old['sheet'], new_sheet['sheet']
    sp, osp = out['spells'], old.get('spells') or {}
    changes = _diff_header(out, old, before, new_sheet, gear_items, gear_lines, refs)
    if sheetthemes.dark(refs, recipe.get('theme')) is not None:
        out['meta']['theme'] = new_sheet['meta']['theme']
    changes += _diff_hp(s, o, n, from_items)
    _recipe_blocks(s, n)
    changes += _diff_resources(s, o, n, before, refs)
    _diff_slots(s, o, n)
    changes += _diff_features(s, o, n, before)
    _diff_attacks(sp, osp, new_sheet)
    changes += _spells(sp, osp, new_sheet, before, recipe, refs)
    _diff_extra_proficiency(sp, osp, new_sheet)
    changes += _biography(out, before, new_sheet, refs.blank)
    form_changes = _tab_titles(out['meta'], new_sheet['meta']) + _new_fields(old, before, out)
    return {'sheet': out, 'changes': changes, 'form_changes': form_changes,
            'errors': fresh_one['errors'], 'open': fresh_one['open']}


def _diff_header(out, old, before, new_sheet, gear_items, gear_lines, refs):
    """
    Подзаголовок — из нового листа; имя и монеты — из нового, если игра их не меняла (в листе — как в собранном из
    старого рецепта); снаряжение — вещи листа (`_gear`) с таблицами из записи и меткой фокусировки сборки; сборки конструктора (`BUILDER`) нет.
    → строки изменений.
    """
    s, o, n = out['sheet'], old['sheet'], new_sheet['sheet']
    changes = []
    out['meta']['subtitle'] = new_sheet['meta']['subtitle']
    # пересобранный лист — уже не той сборки конструктора (слово игрока 03.12): ключ снимается; запись сервером
    # конструктора (`save.write`) ставит свой, запись движком (`dm char levelup`, `dm char item`) — нет
    out['meta'].pop(BUILDER, None)
    # Имя, монеты — то же: не менялись в игре — из нового рецепта.
    name, name_new = old['meta'].get('name'), new_sheet['meta']['name']
    if _same_text(name, before['meta']['name']):
        if not _same_text(name, name_new):
            changes.append('имя: %s → %s' % (from_html(name), from_html(name_new)))
        out['meta']['name'] = name_new
    s['equipment'] = gear_items
    changes += gear_lines
    # таблицы вещей — из записи: в игре они не правятся; в `changes` не идёт, это не изменение рецепта
    if s.get('equipment'):
        s['equipment'] = [with_tables(x, refs) for x in s['equipment']]
    # метка фокусировки (`focusMark`) — сборки нового рецепта по этим же вещам (`_gear`: тот же список в том же порядке,
    # `sheet_spell_numbers._mark_foci`): прежняя в строках листа или страницы могла устареть или её нет
    for x, built in zip(s.get('equipment') or [], new_sheet['sheet'].get('equipment') or []):
        x.pop('focusMark', None)
        if built.get('focusMark'):
            x['focusMark'] = built['focusMark']
    # лист до кодов монет (ДР6) и до названий сравнивается без `id` и `name`: иначе неигранные монеты не сошлись бы со
    # сборкой и остались бы без кода, а монеты нового рецепта не пришли бы в лист
    if _coins_uncoded(o.get('coins')) == _coins_uncoded(before['sheet'].get('coins')) and o.get('coins') != n['coins']:
        s['coins'] = n['coins']
    _code_coins(s.get('coins'), refs)
    return changes


def _coins_uncoded(coins):
    """Строки монет листа без полей `id` и `name` — для сравнения листа до кодов и названий со сборкой."""
    return [{k: v for k, v in c.items() if k not in ('id', 'name')} if isinstance(c, dict) else c for c in coins or []]


def _code_coins(coins, refs):
    """Строке монеты без `id` с подписью курса (`COINS`) — `id` по подписи, строке курса без `name` — `name` по `id`; своя
    строка вне курса — как есть. На месте."""
    rates = refs.field(refs.by_code(COINS), 'coins')
    codes = {c['label']: c['id'] for c in rates}
    names = {c['id']: c['name'] for c in rates}
    for c in coins or []:
        if not isinstance(c, dict):
            continue
        if not c.get('id') and c.get('k') in codes:
            c['id'] = codes[c['k']]
        if not c.get('name') and c.get('id') in names:
            c['name'] = names[c['id']]


# Прежние названия вкладок бланка листа (`system/templates/sheet/meta.json`, `tabs`) по `id`: «Лист персонажа» —
# название первой вкладки до 22.11.2026 (теперь «Ресурсы и снаряжение», слово игрока). Свои названия игрока — не они.
OLD_TAB_TITLES = {'sheet': {'Лист персонажа'}}


def _tab_titles(meta, new_meta):
    """
    Вкладка листа с прежним стандартным названием (`OLD_TAB_TITLES`) получает название нового листа; своё название
    игрока и вкладки, которых в новом листе нет, — как были. Правит `meta` на месте. → строки изменений.
    """
    fresh = {t['id']: t['title'] for t in new_meta.get('tabs') or []}
    changes = []
    for tab in meta.get('tabs') or []:
        title = fresh.get(tab.get('id'))
        if title and tab.get('title') != title and tab.get('title') in OLD_TAB_TITLES.get(tab['id'], ()):
            changes.append('вкладка: %s → %s' % (tab['title'], title))
            tab['title'] = title
    return changes


# Поля, которых нет в листах старой формы (до 25.11.2026; «что это» у подписей — до 06.12.2026): (путь к строкам листа
# через списки, поле, что это словами).
NEW_FIELDS = (
    (('sheet', 'stats'), 'feet', 'скорость в футах'),
    (('sheet', 'resources'), 'restoreAmount', 'сколько возвращает отдых'),
    (('spells', 'extra', 'items'), 'id', 'строки «Владения снаряжением»'),
    (('spells', 'prepare'), 'spellbook', 'книга заклинаний'),
    (('spells', 'levels', 'spells'), 'conc_time', 'срок концентрации'),
    (('spells', 'levels', 'spells'), 'fast', 'заклинания бонусным действием и реакцией'),
    (('traits', 'sections', 'items'), 'id', 'строки «Черт и биографии»'),
    (('sheet', 'abilities'), 'about', 'подсказки «что это» у подписей'))


def _rows(sheet, path):
    """Строки листа `sheet` по пути `path`: блок, его список, списки строк этого списка."""
    rows = (sheet.get(path[0]) or {}).get(path[1]) or []
    for key in path[2:]:
        rows = [y for x in rows for y in x.get(key) or []]
    return rows


def _new_fields(old, before, out):
    """
    Переход листа `old` к полям `NEW_FIELDS` — строкой: поля нет ни у одной его строки, а у обновлённого `out` и у
    сборки старого рецепта `before` есть (у одного `out` — его дал новый рецепт, это не переход формы). Нет такого — [].
    """
    def has(sheet, path, field):
        return any(field in x for x in _rows(sheet, path))
    words = [w for path, field, w in NEW_FIELDS
             if not has(old, path, field) and has(before, path, field) and has(out, path, field)]
    return ['новый вид листа: %s' % ', '.join(words)] if words else []


def _diff_hp(s, o, n, from_items):
    """
    Хиты: максимум — новый, текущие растут на прирост; при пересчёте от надетых вещей (`from_items`) — в той же доле от
    максимума, с округлением вниз. Текущие сверх прежнего максимума — прибавка не из листа («Подмога», что ведёт игра):
    её конструктор не знает и не режет, превышение остаётся сверх нового максимума. → строки изменений.
    """
    changes = []
    gain = n['hp']['max'] - o['hp'].get('max', 0)
    excess = max(0, o['hp'].get('current', 0) - o['hp'].get('max', 0))
    current = o['hp'].get('current', 0) - excess
    if from_items and o['hp'].get('max'):
        current = current * n['hp']['max'] // o['hp']['max']
    elif not from_items:
        current += gain
    s['hp'] = {'max': n['hp']['max'], 'temp': o['hp'].get('temp', 0),
               'current': _clamp(current, 0, n['hp']['max']) + excess}
    # «что это» у подписи «Хиты» — из рецепта, как максимум
    if n['hp'].get('about'):
        s['hp']['about'] = n['hp']['about']
    if gain:
        changes.append('хиты: максимум %d → %d, текущие %d → %d'
                   % (o['hp'].get('max', 0), n['hp']['max'], o['hp'].get('current', 0), s['hp']['current']))
    return changes


def _recipe_blocks(s, n):
    """
    Блоки, которые лист берёт только из рецепта: характеристики, навыки, инструменты, пассивные, переносимый вес,
    настройка, пометки и окна спасбросков и проверок, «Устойчивость и уязвимости», id записей с механикой, блоки
    затрат. В `changes` не идут.
    """
    for k in ('stats', 'statsNote', 'abilities', 'skills', 'tools', 'passive', 'abilitiesNote', 'carry', 'attunement'):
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
    # прибавки умений к урону заклинаний — только из рецепта, поле есть всегда (лист до него его получает)
    s['spellDamage'] = n['spellDamage']
    # укрытие, которое атаки игнорируют, — только из рецепта, поле есть всегда (лист до него его получает)
    s['coverIgnore'] = n['coverIgnore']
    # id записей с механикой — только из рецепта, поле есть всегда (лист до 9.0-к его получает);
    # в `changes` не идёт: это не изменение рецепта
    s['mechRefs'] = n['mechRefs']
    # блоки затрат (`costBlocks`) — только из рецепта: набор и подписи словаря, лист до этого поля его получает
    s['costBlocks'] = n['costBlocks']


def _game_resource(row, refs):
    """
    Строка ресурса из игры (`dm char res --add`) — как была; без `restoreAmount` у строки с заменой (элемент `regain` с
    кодом её `restore`) — он по ней: в листе до этого поля его нет, а сборка такие строки не пишет. Рукописный `regain`
    не списком записей не разбирается.
    """
    code, regain = row.get('restore'), row.get('regain')
    if not code or 'restoreAmount' in row or not isinstance(regain, list):
        return row
    own = next((x for x in regain if isinstance(x, dict) and x.get('when') == code and 'amount' in x), None)
    if not own:
        return row
    return dict(row, restoreAmount=refs.restore_fields(code, own['amount'], own.get('set'))['restoreAmount'])


def _diff_resources(s, o, n, before, refs):
    """
    Ресурсы: «всего» — новое, остаток растёт на прирост; ресурсы из игры остаются (`_game_resource`). → строки
    изменений.
    """
    changes = []
    old_rows = {x['id']: x for x in o.get('resources') or []}
    own_before = {x['id'] for x in before['sheet'].get('resources') or []}
    # и все, что заводят записи справочника: ресурс, которого конструктор больше не даёт
    # (Дикий облик с «Архидруидом» — без ограничения), из листа уходит, даже если старый
    # рецепт уже собирается без него
    own_before |= {res['id'] for rid in refs.records for res in resources_made(refs.build(rid))}
    resource_rows = []
    # ресурсы магических вещей: их копии (`<id>_N`) — свои; остаток — своей строки вещи по названию, при смене
    # числа копий — первой копии (`_items_was`)
    item_resource_ids = {res['id'] for rid in refs.records if refs.file.get(rid) == 'magic-items'
             for res in resources_made(refs.build(rid))}
    before_ids = _items_was(n.get('resources') or [], item_resource_ids, old_rows)
    for r in n.get('resources') or []:
        r = dict(r)
        before_id = before_ids.get(r['id'])
        if r['id'] == HIT_DICE and before_id:
            changes += _hit_dice_carry(r, old_rows[before_id])
        elif before_id:
            old_row = old_rows[before_id]
            r['left'] = _clamp(old_row.get('left', 0) + r['total'] - old_row.get('total', 0), 0, r['total'])
            if r['total'] != old_row.get('total'):
                changes.append('%s: всего %s → %d' % (r['name'], old_row.get('total'), r['total']))
        else:
            changes.append('новый ресурс: %s (%d)' % (r['name'], r['total']))
        resource_rows.append(r)
    ids = {r['id'] for r in resource_rows}
    resource_rows += [_game_resource(x, refs) for x in o.get('resources') or []
                      if x['id'] not in ids and x['id'] not in own_before
                      and numbered_base(x['id']) not in item_resource_ids]
    s['resources'] = resource_rows
    return changes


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


def _diff_slots(s, o, n):
    """
    Блоки ячеек (`refcosts.SLOT_BLOCKS`: общие и договора колдуна): «всего» — новое, остаток растёт на прирост; временные
    ячейки круга (`temp`: созданные чародеем, живут до продолжительного отдыха — снимает движок) переносятся как были,
    круг только с временными (`total` 0, в новом листе его нет) — тоже; в новом листе блока нет — нет и в обновлённом.
    """
    common, pact = SLOT_BLOCKS[COMMON_SLOT], SLOT_BLOCKS[PACT_SLOT]
    before = {k: o.get(k) or {} for k in (common, pact)}
    for k in (common, pact):
        if not n.get(k):
            s.pop(k, None)
            continue
        old_rows = {x['level']: x for x in before[k].get('levels') or []}
        slot_copy = copy.deepcopy(n[k])
        for x in slot_copy['levels']:
            old_row = old_rows.pop(x['level'], None)
            if old_row:
                x['left'] = _clamp(old_row.get('left', 0) + x['total'] - old_row.get('total', 0), 0, x['total'])
                if old_row.get('temp'):
                    x['temp'] = old_row['temp']
        slot_copy['levels'] += [{'level': lv, 'total': 0, 'left': 0, 'temp': x['temp']}
                                for lv, x in old_rows.items() if x.get('temp')]
        slot_copy['levels'].sort(key=lambda x: x['level'])
        s[k] = slot_copy


def _diff_features(s, o, n, before):
    """
    Умения: конструктора — новые, из игры — как были; ★ сохраняется. Умение узнаётся по имени без пометок в скобках:
    «Медленное падение (… на 20)» на 5 уровне — «(… на 25)», то же умение, а не убранное и новое. → строки изменений.
    """
    changes = []
    own_before = {x['name'] for x in before['sheet'].get('features') or []}
    before_by_stem = {_stem(x['name']): x['name'] for x in before['sheet'].get('features') or []}
    star = {_stem(x['name']) for x in o.get('features') or [] if x.get('star')}
    # текст умения, правленый в листе (не тот, что дала сборка старого рецепта), — как в листе:
    # «Воинское звание» Горты — своя рота, а не книжный абзац
    made = {x['name']: x.get('text') for x in before['sheet'].get('features') or []}
    # умение под прежней подписью сборки — по записи (`ref`): его правленый текст переходит к новой подписи
    made_by_ref = {x['ref']['id']: x['name'] for x in before['sheet'].get('features') or []
                   if (x.get('ref') or {}).get('id')}
    old_names = {x['name'] for x in o.get('features') or []}
    edited = {}
    for x in o.get('features') or []:
        name = x['name'] if x['name'] in made else made_by_ref.get((x.get('ref') or {}).get('id'))
        if name and (name == x['name'] or name not in old_names) and 'text' in x \
                and not _same_text(x['text'], made[name]):
            edited[name] = x['text']
    features_ = [dict(x, star=_stem(x['name']) in star, **({'text': edited[x['name']]}
                                                           if x['name'] in edited else {}))
              for x in n.get('features') or []]
    name_set = {x['name'] for x in features_}
    stems = {_stem(x) for x in name_set}
    for x in features_:
        # пункт `on_attack` от вещи или заговора-клинка (`from`) — по листу, как строка атаки: не
        # изменение рецепта (иначе `dm char item` счёл бы лист отставшим)
        if x['name'] in own_before or x.get('from'):
            continue
        previous = before_by_stem.get(_stem(x['name']))
        if previous and previous not in name_set:
            changes.append('умение: %s → %s' % (previous, x['name']))
        else:
            changes.append('новое умение: %s' % x['name'])
    # умение конструктора, которого в новом листе нет: заменено более поздним или скрыто
    for x in before['sheet'].get('features') or []:
        if x['name'] not in name_set and _stem(x['name']) not in stems:
            changes.append('убрано умение: %s' % x['name'])
    # умения из игры — как были; пункты от вещей и заговоров-клинков (`from`) старого листа — нет:
    # их даёт новый; и умение конструктора под прежней подписью — запись (`ref`) та же, что у умения нового листа
    # (сборка поменяла скобки: «Свирепые атаки (полуорк)» → «… (+1 кость на крите)»)
    new_refs = {(x.get('ref') or {}).get('id') for x in features_} - {None}
    features_ += [x for x in o.get('features') or [] if x['name'] not in own_before and x['name'] not in name_set
               and not x.get('from') and (x.get('ref') or {}).get('id') not in new_refs]
    s['features'] = features_
    return changes


def _diff_attacks(sp, osp, new_sheet):
    """
    Строки атаки: конструктора (с `from`) — заново; ручные (без `from`: «Рапира (парадная)», «Короткий лук» у вещи
    без записи) — как были, если имени нет среди новых (вещь со ссылкой под тем же названием заменяет ручную строку
    своей).
    """
    attacks = list(new_sheet['spells']['weapons'])
    name_set = {x['name'] for x in attacks}
    attacks += [x for x in osp.get('weapons') or [] if not x.get('from') and x['name'] not in name_set]
    sp['weapons'] = attacks


def unprepared_by_class(levels):
    """
    Заклинания уровней блока листа `levels`, не подготовленные ни одним готовящим классом (карточки с `prepare`, ни
    одна запись не `prepared`): {уровень: {класс: [имена]}} — у каждого класса карточки (заклинание из списков жреца
    и друида — у обоих). Одно число у «Обновить» (`_spells`: новые неподготовленные — числом, из книги — по имени)
    и шага «Заклинания» конструктора (`unprepared` ответа сборки: «ещё: Жрец 12», книга — строками).
    """
    out = {}
    for lv in levels or []:
        for s in lv.get('spells') or []:
            rows = s.get('prepare') or []
            if rows and not any(p.get('prepared') for p in rows):
                for p in rows:
                    out.setdefault(lv['level'], {}).setdefault(p['class'], []).append(s['name'])
    return out


def _spells(sp, osp, new_sheet, before, recipe, refs):
    """
    Заклинания: заклинательство и известные — из рецепта; добавленные игрой (свиток, предмет, карточка «Ритуалы»
    волшебника) — как были, на своём уровне. Заклинания без строк «Заклинательства» (заговор «Мистического лучника») —
    тоже из рецепта. Заклинание вещи снаряжения (`_from_item`: главный источник карточки — магический предмет, тот же
    признак, что у ресурсов вещей, `_diff_resources`) даёт сборка по вещам листа, как пункт `on_attack` с `from`: не «новое
    заклинание» и не «забытое» (иначе `dm char item` счёл бы лист отставшим), а из старого листа не переносится —
    сняли вещь, ушло и оно. → строки изменений.
    """
    changes = []
    # у героя без заклинательства новая сборка без вещей не даёт ни строк, ни уровней — блок всё равно
    # пересобирается, если в старом листе были заклинания вещей: сняли последнюю — ушли и они
    had_item_spells = any(_from_item(refs, s) for lv in osp.get('levels') or [] for s in lv.get('spells') or [])
    if new_sheet['spells'].get('casting') or new_sheet['spells'].get('levels') or had_item_spells:
        if 'casting' in new_sheet['spells']:
            sp['casting'] = new_sheet['spells']['casting']
        else:
            sp.pop('casting', None)
        sp['legend'] = new_sheet['spells'].get('legend') or sp.get('legend', '')
        # `before` собрано без вещей листа: карточки вещей в нём — только от магической вещи стартового набора
        own = {s['name'] for lv in before['spells'].get('levels') or [] for s in lv.get('spells') or []
                if not _from_item(refs, s)}
        levels = copy.deepcopy(new_sheet['spells'].get('levels') or [])
        name_set = {s['name'] for lv in levels for s in lv['spells']}
        # Подготовленные — по каждому готовящему классу: выбраны в рецепте (`<умение>#prepared` класса) — по нему;
        # нет — как в листе (их меняет игра, `dm char prepare`); всегда подготовленные — всегда. Отметка старой
        # карточки `always` — не подготовка игрока, не переносится (как в `prepared_from_sheet`): «Мастерство
        # заклинателя», бывшее «всегда», после шага 7.10 — неподготовленное, пока его не подготовят.
        in_recipe = {refs.records.get(k.split('#')[0], {}).get('class') for k in recipe_field(recipe, 'choices') or {}
                     if k.endswith('#prepared')}
        before_prepared = sheet_prepared(osp)
        for lv in levels:
            for s in lv['spells']:
                for p in s.get('prepare') or []:
                    if not p.get('always') and p['class'] not in in_recipe \
                            and s['name'] in before_prepared.get(p['class'], {}):
                        p['prepared'] = before_prepared[p['class']][s['name']]
        if new_sheet['spells'].get('prepare'):
            sp['prepare'] = new_sheet['spells']['prepare']
        else:
            sp.pop('prepare', None)
        for lv in osp.get('levels') or []:
            for s in lv.get('spells') or []:
                if s.get('name') in own or s.get('name') in name_set or _from_item(refs, s):
                    continue
                dest = next((x for x in levels if x['level'] == lv.get('level')), None)
                if dest is None:
                    levels.append(dict(lv, spells=[]))
                    dest = levels[-1]
                dest['spells'].append(s)
        # Неподготовленные ни одним классом (список жреца, книга волшебника) — числом: новый круг ячеек открывает
        # жрецу сразу полтора десятка заклинаний.
        # В книге волшебника (карточка с записью класса книги) — её новые заклинания выбраны в рецепте, называются.
        not_prepared = {n for by in unprepared_by_class(levels).values() for names in by.values() for n in names}
        spellbook = {p['class'] for p in new_sheet['spells'].get('prepare') or [] if p.get('spellbook')}
        in_book = {s['name'] for lv in levels for s in lv['spells']
                   if any(p['class'] in spellbook for p in s.get('prepare') or [])}
        from_items = {s['name'] for lv in levels for s in lv['spells'] if _from_item(refs, s)}
        changes += ['новое заклинание: %s' % x for x in sorted(name_set - own - not_prepared - from_items)]
        fresh = (name_set - own) & not_prepared
        changes += ['в книге: %s' % x for x in sorted(fresh & in_book)]
        if fresh - in_book:
            changes.append('доступно для подготовки новых: %d' % len(fresh - in_book))
        changes += ['забыто заклинание: %s' % x for x in sorted(own - name_set)]
        if levels or 'levels' in new_sheet['spells']:
            sp['levels'] = levels
        else:
            # новая сборка уровней не даёт (сняли последнюю вещь-источник у героя без заклинательства) — блок как у
            # неё: ни уровней, ни подписи меток
            sp.pop('levels', None)
            sp.pop('legend', None)
    return changes


def _twin(rows, new, label):
    """
    Блок, раздел или строка листа `rows`, та же, что `new` сборки: по `id`; листа до `id` — по подписи (`label` — её
    ключ). Вызывающий ставит ей `id` или заменяет новой: так старый лист переходит в новую форму. Нет — None.
    """
    return next((x for x in rows if x.get('id') == new['id']), None) \
        or next((x for x in rows if not x.get('id') and x.get(label) == new[label]), None)


def _diff_extra_proficiency(sp, osp, new_sheet):
    """
    Блок «Владение снаряжением» (`id` `OWNED_BLOCK_ID`) в доп. блоках вкладки заклинаний — из нового листа на своём месте;
    прочие блоки — как в листе.
    """
    blocks = osp.get('extra') or []
    fresh = next(x for x in new_sheet['spells']['extra'] if x.get('id') == OWNED_BLOCK_ID)
    old = _twin(blocks, fresh, 'title')
    sp['extra'] = [fresh if x is old else x for x in blocks] if old else blocks + [fresh]


def _mark_worn(gear_items, worn_names):
    """
    Лист до отметок «надето»: их ставит сборка — лучший доспех и щит, как у нового героя
    (`worn_names` — названия вещей листа без «×N», как их отдаёт `build`: «Кольчуга отца» со
    ссылкой на «Кольчужную рубаху»). Строку в несколько штук («Щит ×2») надетой не отметить —
    надевается одна: строка остаётся ненадетой (отметки ставятся по названиям, деление их бы сбило), в
    изменения — команда, которая отделит одну сама. → (вещи с `worn`, строки изменений).
    """
    out, changes = [], []
    for x in gear_items:
        n = sheet_item(x)[1]
        is_worn = title_(x) in worn_names
        if is_worn and n > 1:
            changes.append('%s — не надет: надевается один — `dm char item "%s" --wear` отделит его'
                       % (item_words(x), title_(x)))
            is_worn = False
        elif is_worn:
            changes.append('надето: %s' % item_words(x))
        out.append(dict(x, worn=is_worn))
    return out, changes


def _brief(v):
    v = str(from_html(v)).replace('\n', ' / ')
    return v if len(v) <= 60 else v[:57] + '…'


_CLASS_PART = re.compile(r'^(.+?) (\d+) ур\.$')


def class_change(was, now):
    """
    Строка «Класс» биографии (`recipe.classes_text`: «Друид (Круг луны) 2 ур., Плут 6 ур.») — что поменялось, только
    в изменившихся классах (слово игрока 08.12.2026): «Друид (Круг луны) 2 → 3 ур.», новый — «Плут 1 ур. (новый)»,
    убранный — «… (убран)», сменился подкласс — «Друид 1 ур. → Друид (Круг луны) 2 ур.». Строка не разбирается
    (бланк «—», своя запись) — None: тогда пишется целиком.
    """
    def parts(text):
        got = [_CLASS_PART.match(x) for x in str(from_html(text)).split(', ')]
        if not all(got):
            return None
        return {m.group(1).split(' (')[0]: (m.group(1), int(m.group(2)), m.group(0)) for m in got}

    old, new = parts(was), parts(now)
    if old is None or new is None:
        return None
    out = []
    for k, (title, n, whole) in new.items():
        if k not in old:
            out.append('%s (новый)' % whole)
        elif old[k][0] != title:
            out.append('%s → %s' % (old[k][2], whole))
        elif old[k][1] != n:
            out.append('%s %d → %d ур.' % (title, old[k][1], n))
    out += ['%s (убран)' % whole for k, (_t, _n, whole) in old.items() if k not in new]
    return ', '.join(out) or None


def _biography(out, before, new_sheet, sheet_blank):
    """
    «Черты и биография» — из листа; но то, что собрал конструктор и игрок не правил (в листе —
    как в собранном из старого рецепта или как в бланке), — из нового рецепта: строки «Раса,
    предыстория, мировоззрение» (`k`/`v`), «Характер и черты» (`name`/`text`), текст «Внешности»
    и «Биографии». Новые строки, которых в листе нет, добавляются. Тот же текст, только экранированный
    (`_same_text`), заменяется без строки в изменениях. Возвращает [что поменялось].
    """
    changes = []

    def sections(bl):
        return (bl.get('traits') or {}).get('sections') or []
    own, blank = ({x['id']: x for x in sections(bl)} for bl in (before, sheet_blank))
    for new in sections(new_sheet):
        old = _twin(sections(out), new, 'title')
        if not old or old.get('type') != new['type']:
            continue
        old['id'] = new['id']
        if new['type'] == 'prose':
            text = old.get('text')
            if _same_text(text, own[new['id']]['text'], blank[new['id']]['text']) and text != new['text']:
                if not _same_text(text, new['text']):
                    changes.append('%s: %s' % (new['title'], _brief(new['text'])))
                old['text'] = new['text']
        else:
            changes += _biography_rows(old, new, own[new['id']], blank[new['id']])
    return changes


def _biography_rows(old, new, own, blank):
    """
    Строки раздела `old` листа («Раса, предыстория, мировоззрение», «Характер и черты») — по разделу `new` новой сборки:
    что игрок не правил (как в `own` — разделе сборки старого рецепта — или в `blank`, бланке), — из неё; неправленая
    строка старой сборки, которой в новой нет (своя таблица прежней предыстории, стёртый возраст), уходит. Подпись
    строки — как в листе: у одного `id` в обеих сборках она та же. Меняет `old`, → [что поменялось].
    """
    changes = []
    label, v = ('k', 'v') if new['type'] == 'kv' else ('name', 'text')
    lines = old.setdefault('items', [])
    before_ = {i['id']: i[v] for i in own['items']}
    # прочерк бланка («—», «— (подкласс), N ур.», «…») — лист сохранён до того, как
    # конструктор стал заполнять раздел
    blank_ = {i['id']: i[v] for i in blank['items']}
    new_ = {i['id']: i for i in new['items']}
    for i in own['items'] + new['items']:
        row = _twin(lines, i, label)
        if row:
            row['id'] = i['id']
    gone = [i for i in lines if i.get('id') in before_ and i['id'] not in new_
            and _same_text(i.get(v), before_[i['id']])]
    changes += ['убрано: %s: %s' % (i.get(label), _brief(i.get(v))) for i in gone]
    lines[:] = [i for i in lines if i not in gone]
    for i in lines:
        fresh = new_.get(i.get('id'))
        if fresh and _same_text(i.get(v), before_.get(i['id']), blank_.get(i['id'])):
            if not _same_text(i.get(v), fresh[v]):
                was_now = class_change(i.get(v), fresh[v]) if i['id'] == 'class' else None
                changes.append('%s: %s' % (i.get(label), was_now or '%s → %s' % (_brief(i.get(v)), _brief(fresh[v]))))
            i[v] = fresh[v]
    if new['type'] == 'kv':
        # «Характеристики» и «Хиты» конструктор больше не пишет (слово игрока); в старых
        # листах они начинаются с «Стандартный набор…» / «N + M на 1 ур.» — убрать
        lines[:] = [i for i in lines if not (
            i.get('k') == 'Характеристики'
            and str(i.get('v')).startswith(('Стандартный набор', 'Покупка значений', 'Броски'))
            or i.get('k') == 'Хиты' and ' на 1 ур.' in str(i.get('v')))]
    # строка, которой нет в старом листе («Черты характера» в листе со «Связью», «Размер» в
    # листе до 17.10.2026), встаёт на своё место по порядку нового листа — после той строки
    # нового, что в старом есть; строка бланка — только заполненная
    pos = len(lines)
    for i in new['items']:
        j = next((n for n, x in enumerate(lines) if x.get('id') == i['id']), None)
        if j is not None:
            pos = j + 1
        elif new['type'] == 'kv' or i[v] != blank_.get(i['id']):
            changes.append('%s: %s' % (i[label], _brief(i[v])))
            lines.insert(pos, dict(i))
            pos += 1
    return changes
