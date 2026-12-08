# -*- coding: utf-8 -*-
"""
Строка таблицы снаряжения PHB (глава 5) и огнестрельного оружия DMG (глава 9): урон и свойства оружия, КД,
требование Силы и Скрытность доспеха — из `build` записи и её группы (`category`). Слова строки и свойства с пометкой в скобках —
в словаре механики (`form.gear_row`), подписи вида урона, характеристик и Скрытности — в их ключах
словаря; в записи строки не хранятся. Одна сборка на всех: строка листа, подсказка конструктора,
показ записи (`chargen.shown`: `dm get`, подача в сцене, `lore get`, `lore gear`, поиск `lore`).
Что запись — оружие: `is_weapon`, одно на лист, бой и `dm char item`. Правила свойств оружия — флаги
`build` записей свойств: читают `property_flag`, `hands_of`, `reach_feet` (досягаемость атаки). Оружие с правкой магического предмета и
его вид: `merged_weapon`, `weapon_kinds`, одни на строку листа и бой; действует ли предмет — `magic_works`,
настройка — `needs_attunement`, `is_attuned`; бьёт ли вещь как магическое оружие — `weapon_magic`, магический ли
она предмет — `magic_item_of`.
Импортирует только сборку части урона (`chargen.damage`), подпись условия (`chargen.ifform`), слово при числе
(`chargen.common`) и текст с основой (`chargen.refs.record_texts`); записи по id даёт читатель (`lookup`).
"""
from . import ifform
from .common import word
from .damage import part
from .refs import form_labels, record_field, record_texts

FORM = 'form.gear_row'
# Пустая ячейка таблицы книги («—»: вес свечи) — так и хранится в записи; в склеенную строку
# вещи (лист, плашка конструктора) не идёт.
EMPTY_CELL = '—'
# Пометка свойства оружия в скобках: ключ `build.weapon` → вид пометки (`notes` в `form.gear_row`).
NOTES = {'range': 'range', 'versatile': 'versatile', 'shots': 'shots'}
# Связка боеприпасов 2024 словами (`bundle` записи): «связка 20 шт.» (`row_parts`).
BUNDLE_WORDS = 'связка %d шт.'


def is_weapon(rec):
    """Запись — оружие таблицы книги: есть группа и `build.weapon` (не черта «Страж», не свойство, не правило)."""
    return bool(rec.get('category') and (rec.get('build') or {}).get('weapon'))


def rule_text(rec):
    """Первый абзац `text` записи — правило оружия («опутан, пока не высвободится»)."""
    return str(rec.get('text') or '').split('\n')[0].strip()


def property_flag(properties, key, lookup):
    """Свойство оружия из `properties` с флагом `build.key` (`thrown`, `heavy`, `heavy_abilities`, `dual_wield`,
    `reach_bonus`) — его id (первое такое), нет — None: у флага с числами правила (`heavy.sizes`, `heavy_abilities`,
    `reach_bonus`) их берут у этого свойства."""
    return next((p for p in properties if ((lookup(p) or {}).get('build') or {}).get(key)), None)


def reach_feet(properties, book, lookup):
    """Досягаемость рукопашной атаки оружием со свойствами `properties` (`merged_weapon`) в футах: книга `book` (правило
    `refs.REACH_RULE`, `build.reach`) и прибавка свойства с флагом `reach_bonus` («Досягаемость» — глефа, 10 фт). Одно
    правило у строки атаки листа (`sheet_attacks._weapon_row`) и боя (`attackwith.weapon_reach_feet`)."""
    prop = property_flag(properties, 'reach_bonus', lookup)
    return book + (((lookup(prop) or {}).get('build') or {}).get('reach_bonus') if prop else 0)


def heavy_hinders(properties, size, lookup):
    """Помеха тяжёлого оружия: у свойства из `properties` с флагом `heavy` («Тяжёлое») размер `size` среди его
    `build.heavy.sizes` (Маленький, Крошечный) — id этого свойства, иначе None. Одно правило у листа конструктора
    (`sheet_weapon_marks._weapon_rolls`) и боя (`attackwith.heavy_mark`). У свойства с флагом нет `build.heavy.sizes` или
    список пуст — `RefError` (`refs.record_field`): правило без своих чисел молча не считается."""
    prop = property_flag(properties, 'heavy', lookup) if size else None
    return prop if prop and size in record_field(prop, lookup(prop), 'build.heavy.sizes') else None


def heavy_ability_hinders(properties, ranged, scores_of, lookup):
    """Помеха тяжёлого оружия 2024: у свойства из `properties` с `build.heavy_abilities` («Тяжёлое») значение
    характеристики вида атаки (`ranged` — `ranged`, иначе `melee`) ниже `min` — (код характеристики, `min`), иначе None;
    размер помехи не даёт. `scores_of()` — {характеристика: значение}, зовётся, только когда правило есть (у 2014 его нет).
    Одно правило у листа конструктора (`sheet_weapon_marks._weapon_rolls`) и боя (Е6). Помеха 2014 по размеру —
    `heavy_hinders`."""
    prop = property_flag(properties, 'heavy_abilities', lookup)
    rule = ((lookup(prop) or {}).get('build') or {}).get('heavy_abilities') if prop else None
    ability = (rule or {}).get('ranged' if ranged else 'melee')
    return (ability, rule['min']) if ability and scores_of()[ability] < rule['min'] else None


def hands_of(properties, lookup):
    """Сколько рук занимает оружие со свойствами `properties`: наибольшее `hands`, без такого — одна."""
    return max([1] + [((lookup(p) or {}).get('build') or {}).get('hands') or 1 for p in properties])


def merged_weapon(rec, magic):
    """
    `build.weapon` записи `rec`, у магического (`magic` — его `magic_weapon`) с правкой предмета: урон
    (поверх), свойства сверх основы, дальность, если у основы её нет. Одно на строку атаки листа и вид
    атаки в бою: отсюда характеристика, «одной рукой», «метательное», бонус.
    """
    w = dict(rec['build']['weapon'])
    if not magic:
        return w
    if magic.get('damage'):
        w['damage'] = dict(w.get('damage') or {}, **magic['damage'])
    own = list(w.get('properties') or [])
    w['properties'] = own + [p for p in magic.get('properties') or [] if p not in own]
    if magic.get('range') and not w.get('range'):
        w['range'] = magic['range']
    return w


def needs_attunement(rec):
    """Магический предмет `rec` требует настройки."""
    return bool(rec.get('attunement'))


def is_attuned(item):
    """Вещь листа настроена, и настройка в силе: отметка `attuned`, условие предмета не отказало (`refused`)."""
    return bool(item.get('attuned')) and not item.get('refused')


def magic_works(rec, item):
    """Действует ли магический предмет `rec`, вещь листа `item`: настроен или настройки не требует. Лист и бой."""
    return is_attuned(item) or not needs_attunement(rec)


def weapon_magic(build, rec, item, magic_item):
    """
    Правка магического оружия вещи, если она бьёт как магическое оружие: магический предмет (`magic_item`) и действует
    (`magic_works`: настроен или настройки не требует) — `build.magic_weapon` записи, без поля — {} (магическое
    без прибавок: «Булава ужаса»); иначе None. Одно правило у листа (`Attacks._magic`) и боя (`attackwith._row_magic`).
    """
    return (build.get('magic_weapon') or {}) if magic_item and magic_works(rec, item) else None


def magic_item_of(v):
    """
    Вещь листа `v` — магический предмет (справочник `magic-items`), действует она или нет
    (`sheet_weapon_filter.magic_fits`).
    """
    return v.get('ref') == 'magic-items'


# Почему вещь при себе не действует — код `inactive` способа заклинания вещи (поле карточки `casts`, его пишет
# `inactive_reason`) и его слова; словами — `inactive_words`.
INACTIVE = {'worn': 'не надета и не в руках', 'attuned': 'не настроена'}
# Признак условия `if` сборки магического предмета (`build.if`) и его значения, которые сборка проверяет
# (`inactive_reason`): при себе и настроен. Без него предмет действует надетым.
ITEM_CHECKED = {'item': ('carried', 'attuned')}


def inactive_reason(rec, build, item):
    """
    Почему магический предмет `rec` (сборка `build` с основой), вещь листа `item`, при себе не действует — код
    `INACTIVE`: требует настройки и не настроен (`magic_works`) — `attuned`; не надет и не в руках, а условие записи этого
    требует (`ITEM_CHECKED`) — `worn`. Действует — None. Одно правило у сборки листа (`items._inactive_reason`) и способа
    вещи листа без рецепта (`dmlib.commands.castway._gear_ways`).
    """
    if not magic_works(rec, item):
        return 'attuned'
    if item.get('worn') or (build.get('if') or {}).get('item') in ITEM_CHECKED['item']:
        return None
    return 'worn'


def inactive_words(code):
    """
    Почему вещь способа при себе не действует, словами: «вещь не настроена» (код `INACTIVE`); код, которого словарь не
    знает (лист новее движка), — как есть: «вещь <код>». Одни слова у «Наложения» листа
    (`sheet_spell_cards._casting_notes`), отказа боя (`dmlib.commands.castway._inactive_text`) и строки заклинания
    `dm sheet --author` (`dmlib.sheetspells.spell_line`).
    """
    return 'вещь %s' % INACTIVE.get(code, code)


def weapon_kinds(group, weapon, lookup, magic=None):
    """
    (дальнобойное, метательное) оружия: `group` — `build` его группы, `weapon` — `merged_weapon`.
    `magic` — `magic_weapon`, если бой спрашивает, чем можно метнуть: `charge_throw` («Молот грома» за
    заряд) строку листа не меняет, поэтому лист его не передаёт.
    """
    thrown = property_flag(weapon.get('properties') or [], 'thrown', lookup)
    return bool(group.get('ranged')), bool(thrown or (magic or {}).get('charge_throw'))


def gear_row(rec, lookup):
    """
    {столбец: текст} строки таблицы — те из `damage`, `properties`, `ac`, `strength`, `stealth`,
    что у записи есть. Строка — только у записи из группы таблицы (`category`): у безоружного удара
    и импровизированного оружия её нет. `lookup(id)` — запись справочника по id или None (группа
    записи, записи словаря механики — как в файле или раскрытые, всё равно).
    """
    if not rec.get('category'):
        return {}
    b = rec.get('build') or {}
    form = lookup(FORM)
    out = {}
    if b.get('weapon') is not None:
        out.update(_weapon(b['weapon'], form, lookup))
    out.update(_armor(rec, b, form, lookup))
    return out


def row_parts(rec, lookup, no_drawbacks=False):
    """
    {столбец: слова} строки таблицы книги по записи `rec` (у щита КД — прибавкой), нет строки — пусто: «1к8 рубящий» и
    «Универсальное (1к10)»; «КД 16», «Сил 13» и «Скрытность: помеха»; связка боеприпасов 2024 (`bundle`, `container`
    записи; в 2014 число — скобкой названия «Стрелы (20)») — «связка 20 шт. (Колчан для стрел)»: одна вещь листа — одна
    связка, штук конструктор не считает. Начало описания вещи листа (`item_text`), столбец
    окна «Добавить вещь» и строка окна «Экипировка» (`info.line`). `no_drawbacks` — доспех как основа магического без
    его недостатков (`armor_no_drawbacks`: «Мифрильный доспех»): без требования Силы и Скрытности.
    """
    b = rec.get('build') or {}
    row = gear_row(rec, lookup)
    parts = {k: row[k] for k in ('damage', 'properties') if k in row}
    if 'ac' in row:
        parts['ac'] = ('КД +%s' if 'bonus' in (b.get('ac') or {}) else 'КД %s') % row['ac']
    if 'strength' in row and not no_drawbacks:
        parts['strength'] = row['strength']
    if 'stealth' in row and not no_drawbacks:
        parts['stealth'] = 'Скрытность: %s' % row['stealth'].lower()
    if rec.get('bundle'):
        parts['bundle'] = BUNDLE_WORDS % rec['bundle'] + (' (%s)' % rec['container'] if rec.get('container') else '')
    return parts


def item_text(rec, lookup, no_drawbacks=False):
    """
    Описание вещи снаряжения листа по записи `rec`: строка таблицы книги (`row_parts`) и вес. Его же
    сверяет `dm char item --ref`: совпало — описание не мастера, его можно заменить. Набора снаряжения в листе нет —
    он ложится своими вещами (`slots.kit_contents`). `no_drawbacks` — как у `row_parts`. Пометки вещи к себе (`build.marks`
    без `field` — не к строке владения, `ownedline.is_line_mark`; снаряжение 2024: «Огниво» — «Бонусным действием —
    зажечь …») — за весом через «; »: правило вещи, которое игрок помнит сам.
    """
    weight = table_cell(rec, 'weight')
    marks = [t for m in (rec.get('build') or {}).get('marks') or [] if not m.get('field') for t in m.get('marks') or []]
    row = ', '.join([*row_parts(rec, lookup, no_drawbacks).values(), *([weight] if weight else [])])
    return '; '.join(([row] if row else []) + marks)


def table_cell(rec, key):
    """Ячейка таблицы книги `key` («price», «weight») записи `rec`; нет её или она пустая («—») — пусто."""
    return rec[key] if rec.get(key) and rec[key] != EMPTY_CELL else ''


def magic_words(rec):
    """Вид, редкость и настройка магического предмета по записи `rec`: «Оружие (любой меч), легендарное, требуется
    настройка паладином» — начало его строки в листе (`magic_item_text`) и столбец окна «Добавить вещь» (`info.line`)."""
    return ', '.join(x for x in (rec.get('category_text'), rec.get('rarity_text'), rec.get('attunement')) if x)


def magic_item_text(rec, lookup, with_base=False):
    """
    Строка снаряжения магического предмета по записи `rec`: «Чудесный предмет, необычный, требуется
    настройка. <текст записи>» — целиком: лист видит игрок (длинное сокращает вывод `dm sheet` мастеру).
    У разновидности — только свой текст, без текста основы (у «Камня Йоун» это статья про все камни):
    «Разновидность «Камня Йоун» (Мастерство): …» и так называет основу. Разновидность, что берёт сборку
    основы (`build.inherit_base`: «Меч ответа (Возразитель)»), — и текст основы за своим, по цепочке
    (`refs.record_texts`): свой текст называет только отличие, правила — у основы. `with_base` — подсказка
    конструктора: за текстом ещё текст основы и без наследования, обрезает подсказка.
    """
    kind = magic_words(rec)
    texts = [text for _rid, text in record_texts(rec, lookup, every_base=with_base)]
    return ' '.join([kind + '.'] * bool(kind) + texts)


def _weapon(w, form, lookup):
    """Урон «1к8 рубящий» и свойства «Метательное (дис. 20/60), универсальное (1к8)», «Боекомплект (6 выстрелов)» оружия;
    свойство с условием (`property_if`, 2024: «Кавалерийская пика») — условием словами в скобках: «Двуручное (если
    персонаж не верхом)»; руки оружия от условия не зависят (`hands_of`), решает игрок."""
    out = {}
    d = w.get('damage')
    if d:
        out['damage'] = part(lookup, d)
    parts = []
    conditions = w.get('property_if') or {}
    for i, p in enumerate(w.get('properties') or []):
        word = p if i == 0 else p.lower()
        for key, kind in NOTES.items():
            if p in form['notes'][kind] and w.get(key):
                word += ' (%s)' % _note(key, w[key], form)
        if p in conditions:
            word += ' (%s)' % ifform.words(conditions[p], lookup)
        parts.append(word)
    if parts:
        out['properties'] = ', '.join(parts)
    return out


def _note(key, value, form):
    """Пометка свойства в скобках: дистанция «дис. 20/60» (`range`), выстрелы боекомплекта «6 выстрелов» (`shots`) или
    кости двумя руками «1к8»."""
    if key == 'range':
        return '%s %d/%d' % (form['words']['range'], value['normal'], value['long'])
    if key == 'shots':
        return shots_words(value, form)
    return value


def shots_words(shots, form):
    """Выстрелы боекомплекта словами: «6 выстрелов», «2 выстрела» (`weapon.shots`; слово при числе — `words.shot` формы
    строки `form`). Одно для пометки строки таблицы и подсказки конструктора (`info.item`)."""
    return '%d %s' % (shots, word(shots, form['words']['shot']))


def _armor(rec, b, form, lookup):
    """КД «14 + модификатор Лов (макс. 2)» (у щита — прибавка), «Сил 13» и «Помеха» доспеха."""
    out = {}
    ac = b.get('ac') or {}
    # подписи характеристик — ссылкой на форму (`of` + `labels_key`): `lookup` бывает и по сырым записям словаря
    spec = lookup('build.ac')['keys']['abilities']
    ability = form_labels(lookup('form.%s' % spec['of']), spec)
    if 'bonus' in ac:
        out['ac'] = str(ac['bonus'])
    elif 'base' in ac:
        group = ((lookup(rec['category']) or {}).get('build') or {}).get('ac') or {}
        s = str(ac['base'])
        for a in group.get('abilities') or []:
            s += ' + %s %s' % (form['words']['modifier'], ability[a].capitalize())
        if group.get('max') is not None:
            s += ' (%s %d)' % (form['words']['max'], group['max'])
        out['ac'] = s
    if b.get('strength'):
        out['strength'] = '%s %d' % (ability['str'].capitalize(), b['strength'])
    if b.get('stealth'):
        out['stealth'] = lookup('build.stealth')['values'][b['stealth']].capitalize()
    return out
