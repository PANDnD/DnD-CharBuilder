# -*- coding: utf-8 -*-
"""
Окно «Добавить вещь» конструктора (шаг 7.9в): что можно положить в снаряжение героя (`entries`), поля фильтров каждой
записи — готовыми значениями (страница только сравнивает их с выбранным), подписи значений (`filters`) и подходит ли
вещь герою (`fits` — одно правило, его зовёт сервер; страница не считает). Описания вещей для подсказок, столбцы
таблицы (что это, цена, вес), названия новой вещи на основе и заклинания, которые можно записать в свиток или татуировку, — отдельно (`texts`): от героя
не зависят.

В окне: снаряжение разделов-вещей (`GEAR_SECTIONS`) с ценой без записей-групп («Воинское рукопашное оружие»), вещи
приключений из раздела пояснений (`ADVENTURE_SECTION`: книга не PHB — «Снегоступы (IDRF)»), инструменты с ценой
(`tools.json`: ссылкой на свою запись, как их кладёт стартовый набор), магические предметы, кроме правил;
разновидности (`base`) — не отдельно, а списком `variants` у основы (как `dm char item --ref` отказывает основе):
основы, поля и вердикт основы разновидностей — по её разновидностям (`_options`).
Книга записи вещи — первый код её `source` (`book`): шапка конструктора прячет вещь, только если эта книга — её
переключатель (`Refs.selectable` — книги редакции на выбор) и выключена; прочие коды (у 2014 — DMG, коды приключений)
видны всегда. Сборка вещь по книгам проверяет сама (`Refs.hidden`): у 2014 книги вещей не проверяются (снаряжение,
инструменты и магические предметы — не `Edition.by_book`), у 2024 — проверяются.
"""
import re

from . import info, kinds
from .build import assembled
from .common import capital
from .gearrow import is_weapon, table_cell
from .itemref import base_options, default_name, held_spell_level, spell_options, stock_roll
from .ownfields import own_options
from .refs import COINS
from .slots import GEAR_FILES, TOOLS_FILE, found_resources, kind_label, kit_contents, magic_build, place_of

# Разделы `equipment.json`, записи которых (с ценой) — вещи сумки; еда, товары, постой, пропитание — нет.
GEAR_SECTIONS = ('gear', 'weapon', 'armor', 'kits')
# Раздел пояснений: вещи приключений там без цены (книга не PHB), остальное — правила («О снаряжении», «Монеты»).
# Временно: пока данные держат вещи приключений в «пояснениях»; уйдёт с переносом их в «снаряжение» (7.9в, замечено 3).
ADVENTURE_SECTION = 'about'
BASIC_BOOK = 'PHB'
# Начало строки `unchecked` условия настройки с условием словами (`items._attune_condition`): у пометки окна — «решает
# мастер: …» вместо него.
UNCHECKED_HEAD = 'проверь сам: '
# Подписи полей фильтров окна (заголовки выпадающих списков; `section` страница ставит разделами, `kind` — видами раздела).
FILTER_TITLES = {'section': 'Тип', 'kind': 'Вид', 'rarity': 'Редкость', 'attunement': 'Настройка', 'slot': 'Место на теле',
                 'properties': 'Свойства оружия', 'damage': 'Урон', 'armor': 'Доспех', 'book': 'Источник'}
ATTUNEMENT = {'none': 'не нужна', 'needed': 'нужна', 'requires': 'с условием'}
ARMOR = {'stealth': 'помеха Скрытности', 'strength': 'требует Силы'}
# Разделы окна по порядку (`_sections`): магическое оружие — и в «Оружии», и в «Магических предметах».
SECTIONS = {'weapon': 'оружие', 'armor': 'доспехи и щиты', 'gear': 'снаряжение', 'ammo': 'боеприпасы',
            'tools': 'инструменты', 'kits': 'наборы', 'potions': 'зелья и свитки', 'magic': 'магические предметы'}
# Вид DMG магического предмета → раздел окна кроме «магических».
MAGIC_SECTIONS = {'weapon': 'weapon', 'armor': 'armor', 'potion': 'potions', 'scroll': 'potions'}
AMMO_SLOT = 'ammo'   # место боеприпасов: код словаря `slot` («наготове»)
NO_SLOT = 'none'   # вещь без места на теле: код словаря `slot` («без места»)
# Редкость вещи не из справочника магических предметов (снаряжение, инструменты): своё значение фильтра «Редкость»,
# первым; в перечне `form.rarity` его нет («обычный» — редкость `common` магического предмета).
NONMAGICAL = {'nonmagical': 'не магическое'}


def _groups(refs):
    """Записи-группы: на них ссылается чужая `category` («Тяжёлый доспех», «Инструменты ремесленников»); «Щит» —
    своя же группа, он вещь."""
    return {rec['category'] for rid, rec in refs.records.items() if rec.get('category') and rec['category'] != rid}


def _variants(refs):
    """Основа → её разновидности (записи вещей с `base`), по порядку справочников."""
    out = {}
    for rid, rec in refs.records.items():
        if refs.file.get(rid) in GEAR_FILES and rec.get('base'):
            out.setdefault(rec['base'], []).append(rid)
    return out


def book(refs, rid):
    """Книга записи вещи — первый код её `source` («PHB, XGE» — PHB)."""
    return re.split(r'[\s,;]+', str((refs.records.get(rid) or {}).get('source') or '').strip())[0]


def _listed(refs, rid, groups, variants):
    """Запись — строка окна: вещь сумки (не группа, не разновидность — она под основой)."""
    rec, file_ = refs.records[rid], refs.file.get(rid)
    if rid in groups or (rec.get('base') and rec['base'] in variants and file_ in GEAR_FILES):
        return False
    if file_ == 'equipment':
        if refs.section.get(rid) == ADVENTURE_SECTION:
            return book(refs, rid) != BASIC_BOOK
        return refs.section.get(rid) in GEAR_SECTIONS and 'price' in rec
    if file_ == 'magic-items':
        return bool(rec.get('magic_category'))
    return file_ == TOOLS_FILE and 'price' in rec


def _options(refs, rid, variants=()):
    """
    Основы магического предмета для окна (`itemref.base_options`): у основы разновидностей — по её разновидностям
    («Щит, +1, +2 или +3» — щит; «Боеприпасы, +1…» — боеприпасы): одна у всех — `fixed`, иначе `choices` объединением
    по порядку; у обычной вещи — {}.
    """
    if refs.file.get(rid) != 'magic-items':
        return {}
    opts = [base_options(refs, v) for v in variants] or [base_options(refs, rid)]
    fixed = {o.get('fixed') for o in opts}
    if len(fixed) == 1 and None not in fixed:
        return {'fixed': fixed.pop()}
    out = []
    for o in opts:
        out += [b for b in ([o['fixed']] if o.get('fixed') else o.get('choices') or []) if b not in out]
    return {'choices': out} if out else {}


def _bases_of(refs, rid, variants=()):
    """Записи снаряжения, по которым считается вещь: она сама; у магической — её основы (`_options`)."""
    if refs.file.get(rid) != 'magic-items':
        return [rid]
    o = _options(refs, rid, variants)
    return [o['fixed']] if o.get('fixed') else o.get('choices') or []


def _magic(refs, rid, variants=()):
    """`build` магического предмета для правил основы (владение, недостатки доспеха): у основы разновидностей — с
    полями первой разновидности; у обычной вещи — {}."""
    if refs.file.get(rid) != 'magic-items':
        return {}
    return dict(refs.build(rid), **(refs.build(variants[0]) if variants else {}))


def _kind(refs, rid):
    """Тип записи: вид DMG у магической; группа (`category`) у оружия и доспеха; иначе заголовок раздела справочника."""
    rec = refs.records[rid]
    if refs.file.get(rid) == 'magic-items':
        return rec['magic_category']
    if refs.file.get(rid) == TOOLS_FILE:
        return 'инструменты'
    return rec.get('category') or refs.section_title(rid)


def _sections(refs, rid, slot):
    """Разделы окна записи `rid` с местом `slot` (`SECTIONS`): боеприпасы — по месту, оружие, доспехи, зелья и свитки —
    по записи или виду DMG, наборы — по составу; магический предмет — ещё `magic`."""
    rec = refs.records[rid]
    if refs.file[rid] == 'magic-items':
        own = 'ammo' if slot == AMMO_SLOT else MAGIC_SECTIONS.get(rec['magic_category'])
        return [own, 'magic'] if own else ['magic']
    if refs.file[rid] == TOOLS_FILE:
        return ['tools']
    if slot == AMMO_SLOT:
        return ['ammo']
    if is_weapon(rec):
        return ['weapon']
    if kinds.is_armor(rec, refs.build(rid)):
        return ['armor']
    return ['kits' if kit_contents(refs, rid) else 'gear']


def _attunement(refs, rid):
    rec = refs.records[rid]
    if not rec.get('attunement'):
        return 'none'
    return 'requires' if refs.build(rid).get('requires') else 'needed'


def _slot(refs, rid, bases):
    """Место на теле (`slots.place_of`); у магического оружия и доспеха на любой основе — место основ («в руках»,
    «доспех»), если у всех одно; у инструментов — так же (ремесленные, музыкальные, воровские — «в руках», наборы — без
    места); вещи без места — `NO_SLOT`."""
    slot = place_of(refs, {'name': rid})
    if not slot and bases:
        found = {place_of(refs, {'name': b}) for b in bases}
        slot = found.pop() if len(found) == 1 else None
    return slot or NO_SLOT


def _weapon_fields(refs, bases):
    """Свойства и виды урона оружия — объединение по основам (у обычного одна — сама запись)."""
    props, damage = [], []
    for b in bases:
        w = refs.build(b).get('weapon') or {}
        props += [p for p in w.get('properties') or [] if p not in props]
        kind = (w.get('damage') or {}).get('type')
        if kind and kind not in damage:
            damage.append(kind)
    return props, damage


def _armor_fields(refs, bases):
    """Помеха Скрытности и требование Силы доспеха — есть хоть у одной основы."""
    return [k for k in ARMOR if any(refs.build(b).get(k) for b in bases)]


def entry(refs, rid, variants=()):
    """
    Строка окна по записи `rid`: поля фильтров готовыми значениями — `section` (`_sections`), `kind`, `rarity` (коды; у
    вещи не из магических предметов — `NONMAGICAL`), `attunement`, `slot`, `properties`, `damage`, `armor`, `book`; выбор
    основы `bases` (`_options`) и разновидности `variants`; `file` — справочник; `stock` — поле «запас» (`_stock`).
    """
    rec, bases = refs.records[rid], _bases_of(refs, rid, variants)
    props, damage = _weapon_fields(refs, bases)
    rarity = list(rec.get('rarity') or []) if refs.file[rid] == 'magic-items' else list(NONMAGICAL)
    slot = _slot(refs, rid, bases)
    return {'id': rid, 'file': refs.file[rid], 'section': _sections(refs, rid, slot), 'kind': _kind(refs, rid),
            'rarity': rarity, 'attunement': _attunement(refs, rid),
            'slot': slot,
            'properties': props, 'damage': damage, 'armor': _armor_fields(refs, bases), 'book': book(refs, rid),
            'bases': _options(refs, rid, variants),
            'variants': list(variants), 'stock': _stock(refs, rid, variants)}


def _stock(refs, rid, variants=()):
    """
    Запас, который мастер задаёт при находке (`itemref.stock_roll`), для поля «запас» окна: {запись: {roll, min, max}}
    — у разновидностей по каждой (кладётся разновидность), без них — у самой записи; запаса нет — {}. Запас по видам
    (несколько ресурсов с меткой `found`: бусины Ожерелья молитвенных чёток, `itemref.stock_by_kind`) — ещё `kinds`:
    [{id, label}] по порядку записи — поле на каждый вид.
    """
    out = {}
    for v in variants or [rid]:
        roll = stock_roll(refs, v)
        if roll:
            out[v] = dict(zip(('roll', 'min', 'max'), roll))
            found = found_resources(magic_build(refs, v))
            if len(found) > 1:
                out[v]['kinds'] = [{'id': x['id'], 'label': kind_label(x)} for x in found]
    return out


def _names(refs, x):
    """{запись: {основа: название}} строки окна `x` с выбором основы (`bases.choices`) — у разновидностей, без них — у
    самой записи, на каждой своей основе (`base_options`, `itemref.default_name`); без выбора — пусто."""
    if not x['bases'].get('choices'):
        return {}
    out = {}
    for v in x['variants'] or [x['id']]:
        o = base_options(refs, v)
        out[v] = {b: default_name(refs, v, b) for b in ([o['fixed']] if o.get('fixed') else o.get('choices') or [])}
    return out


def entries(refs, books):
    """Строки окна по порядку справочников: снаряжение, инструменты, магические; без вещей выключенных книг шапки."""
    groups, variants, switches = _groups(refs), _variants(refs), refs.selectable
    out = []
    for file_ in ('equipment', TOOLS_FILE, 'magic-items'):
        for rid in refs.records:
            if refs.file.get(rid) == file_ and _listed(refs, rid, groups, variants) \
                    and not (book(refs, rid) in switches and book(refs, rid) not in books):
                out.append(entry(refs, rid, variants.get(rid, ())))
    return out


def texts(refs, books):
    """
    Тексты окна по книгам `books` (строки `entries` и их разновидности): `tips` — {id: описание `info.item` целиком,
    без предела подсказок страницы: окно показывает его у выбранной вещи},
    `names` — {запись: {основа: название новой вещи}} у строк с выбором основы (`_names`: «Секира +1»; страница ставит
    его в поле «Название»), `spells` — {запись: [заклинания]} у вещей с заклинанием внутри (разновидности свитка и
    татуировки заклинания — `itemref.spell_options` по книгам: что можно в неё записать; окно выбирает заклинание из
    них, вещь — по нему). От героя не зависят: сервер отдаёт их отдельно от каталога (`/api/items/texts`), страница
    берёт один раз на набор книг, а каталог, который перечитывается на каждую пересборку, их не возит.
    `lines` — {id строки: {what, price, weight}} — столбцы таблицы окна: что за вещь словами (`info.line`, у предмета на
    одной основе — с её строкой), цена и вес книги; чего у записи нет — пусто. `coins` — монеты курса записи «Монеты»
    [{id, label — подпись строчными, name, copper, in_change}]: монета цены своей вещи (`server/inventory._own_words`)
    и монеты окна «Монеты» (деление суммы). `purse` — остальное окна «Монеты» (`_purse`). `own` — варианты полей окна
    «Своя вещь» (`ownfields.own_options`: группы, виды урона, свойства, боеприпасы, приёмы, места, фокусировки).
    """
    rows = entries(refs, books)
    ids = [rid for x in rows for rid in (x['id'], *x['variants'])]
    return {'tips': {rid: info.item(refs, rid)['tip'] for rid in ids},
            'lines': {x['id']: {'what': info.line(refs, x['id'], x['bases'].get('fixed')),
                                **{k: table_cell(refs.records[x['id']], k) for k in ('price', 'weight')}} for x in rows},
            'coins': [{'id': c['id'], 'label': c['label'].lower(), 'name': c['name'], 'copper': c['copper'],
                       'in_change': c.get('in_change', True)} for c in refs.field(refs.by_code(COINS), 'coins')],
            'purse': _purse(refs), 'own': own_options(refs),
            'names': {k: v for x in rows for k, v in _names(refs, x).items()},
            'spells': {rid: spell_options(refs, rid, books) for rid in ids if held_spell_level(refs, rid) is not None}}


def _purse(refs):
    """
    Окно «Монеты» по записи «Монеты»: {per_pound — монет в фунте, start_gold — стартовое золото по уровню героя (DMG):
    [{levels, gold, die, times, magic_items: [{rarity, label — подпись редкости `form.rarity`, count}]}]}. Строка без
    золота (2024, уровни 2–4: нет `gold`, `die`, `times`) — только предметы, отдаётся как есть.
    """
    rid = refs.by_code(COINS)
    rarity = (refs.get('form.rarity') or {}).get('values') or {}
    return {'per_pound': refs.field(rid, 'per_pound'),
            'start_gold': [dict(row, magic_items=[dict(x, label=rarity.get(x['rarity'], x['rarity']))
                                                  for x in row['magic_items']])
                           for row in refs.field(rid, 'start_gold')]}


def filters(refs, rows):
    """
    Выпадающие списки окна: {поле: {'title', 'values': [{id, label}]}} — значения, которые есть у строк `rows`: у поля
    со словарём (редкость, настройка, доспех, место) — по его порядку, иначе по порядку первой встречи; подписи — из
    словарей справочника (вид DMG, редкость, место, вид урона), с заглавной. У редкости первым — «Не магическое»
    (`NONMAGICAL`). Разделы — по порядку `SECTIONS`.
    """
    slot = (refs.dictionary().get('slot') or {}).get('values') or {}
    forms = {'section': SECTIONS, 'kind': (refs.get('form.magic_category') or {}).get('values') or {},
             'rarity': dict(NONMAGICAL, **((refs.get('form.rarity') or {}).get('values') or {})),
             'attunement': ATTUNEMENT, 'armor': ARMOR,
             'slot': slot}
    label = {'damage': lambda v: refs.label('weapon', ['damage', 'type'], v)}
    out = {}
    for key, title in FILTER_TITLES.items():
        seen = []
        for x in rows:
            for v in x[key] if isinstance(x[key], list) else [x[key]]:
                if v and v not in seen:
                    seen.append(v)
        form = forms.get(key, {})
        if key != 'kind' and form:
            seen = [v for v in form if v in seen] + [v for v in seen if v not in form]
        name = label.get(key) or (lambda v, f=form: f.get(v, v))
        out[key] = {'title': title, 'values': [{'id': v, 'label': capital(name(v))} for v in seen]}
    return out


def fits(builder, rid, variants=()):
    """
    Подходит ли вещь `rid` (у основы разновидностей — её `variants`) герою сборки `builder` → {'hide': причина или None,
    'marks': [пометки], 'bases': {основа: причины}}. `hide` — переключатель «Подходит герою» прячет (снятый —
    показывает с причиной):
    - оружие, доспех, щит снаряжения без владения (`proficient_weapon`, `proficient_armor` — те же, что у листа);
    - магический предмет с невыполненным условием настройки (`_attune_condition`, `build.requires`); что сборка не
      проверяет (условие словами, мировоззрение не указано — его `unchecked`) — пометкой «решает мастер», не прячется;
    - магическое оружие, доспех, щит, у которого ни одна основа не подходит по владению.
    Нехватка Силы для доспеха (`strength_note`) — пометкой. У вещи с несколькими основами то и другое — у основы
    (`bases`: выбор основы покажет), прячет только «ни одной по владению». Не прячутся инструменты, снаряжение, зелья,
    свитки, боеприпасы, чудесные предметы без условия.
    """
    out = {'hide': None, 'marks': [], 'bases': {}}
    refs = builder.refs
    if refs.file.get(rid) == 'magic-items':
        uu = builder._attune_condition(rid)
        if uu['refused']:
            out['hide'] = 'настройка: %s' % uu['refused']
        out['marks'] += ['решает мастер: %s' % x.removeprefix(UNCHECKED_HEAD) for x in uu['unchecked']]
    magic, bases = _magic(refs, rid, variants), _bases_of(refs, rid, variants)
    strength = builder._values()['str']
    why = {b: _no_proficiency(builder, b, magic) for b in bases}
    weak = {b: builder.strength_note(refs.records.get(b) or {}, magic, strength)[0] for b in bases}
    if len(bases) == 1:
        out['hide'] = out['hide'] or why[bases[0]]
        out['marks'] += [weak[bases[0]]] if weak[bases[0]] else []
        return out
    if bases and all(why.values()) and not out['hide']:
        out['hide'] = 'ни одной основы по владению (%s)' % ', '.join(dict.fromkeys(why.values()))
    out['bases'] = {b: '; '.join(x for x in (why[b], weak[b]) if x) for b in bases if why[b] or weak[b]}
    return out


def _no_proficiency(builder, base_id, magic):
    """Почему герой не владеет основой `base_id` (оружие, доспех, щит) или None; не оружие и не доспех — None."""
    refs, rec = builder.refs, builder.refs.records.get(base_id) or {}
    if is_weapon(rec):
        if builder.proficient_weapon(rec, base_id, magic.get('magic_weapon')):
            return None
    elif kinds.is_armor(rec, refs.build(base_id)):
        if builder.proficient_armor(base_id, magic):
            return None
    else:
        return None
    return 'нет владения: %s' % rec['category'].lower()


def catalog(recipe, refs, items=None):
    """
    Окно «Добавить вещь» для героя рецепта `recipe` с вещами `items`: одна сборка (`build.assembled`), строки окна
    (`entries` по книгам рецепта) с вердиктом `fit` (`fits`) и выпадающие списки (`filters`). → {entries, filters}.
    """
    builder, _sheet = assembled(recipe, refs, items)
    rows = entries(refs, builder.books)
    for x in rows:
        x['fit'] = fits(builder, x['id'], x['variants'])
    return {'entries': rows, 'filters': filters(refs, rows)}
