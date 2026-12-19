# -*- coding: utf-8 -*-
"""
Места на теле (`build.slot`; запись вещи листа — `itemrecord`): куда вещь надевается и не надето ли
больше положенного. Одна проверка на всех: сборка листа (ошибкой) и `dm char item --wear`
(отказом); пределы — данными у `slot` в словаре сборки (`limits`), справочников достаточно,
рецепт не нужен.

Стопки (шаг 7.2): одинаковые вещи листа — одной строкой «Кинжал ×3»; изменение одного экземпляра
отделяет его своей строкой, снятый без своего возвращается в стопку. Правило одно на движок
(`dm char item`) и окна конструктора: функции стопки берут список вещей листа и отдают новый из
копий, исходный не трогают. Форма вещи листа та же: пометка места и номер — часть названия.
"""
import copy
import json
import re

from .common import word
from .gearrow import gear_row, item_text, magic_item_text
from .itemrecord import RECORD, gear_field, hands_needed, item_base, item_record, magic_row
from .refbuild import numbered_base, resources_made
from .sheet_html import to_html
from .stackcount import TAIL, StackError, count_of, item_words, sheet_item, tail_words, title_, typed_count, with_count

GEAR_FILES = ('equipment', 'magic-items')   # справочники вещей листа: снаряжение и магические предметы
TOOLS_FILE = 'tools'   # справочник инструментов: стартовый набор и окно «Добавить вещь» кладут их ссылкой на запись
HANDS = ('right_hand', 'left_hand')         # пометки рук (`words` словаря `slot`), правая первой


def worn_marked(items):
    """
    Лист с отметками «надето»: ключ `worn` есть хоть у одной вещи. Без них — лист до этого
    шага (или новый герой): сборка надевает лучшее сама.
    """
    return any('worn' in x for x in items)


def attuned_of(items):
    """Вещи листа с отметкой «настроено» — одно число `attunement.used` для сборки и движка."""
    return [x for x in items if x.get('attuned')]


ATTUNEMENT = 'item.attunement'   # правило настройки (DMG): базовый предел — `build.attunement_max`


def attunement_limit(refs):
    """Сколько предметов существо настраивает одновременно по правилу настройки (DMG) — `build.attunement_max`
    записи `item.attunement` (умолчание под тем же ключом, которым его поднимают умения: `build.attunement_max`
    изобретателя — их считает лист, `_attunement`)."""
    return refs.field(ATTUNEMENT, 'build.attunement_max')


def refused_attuned(entries):
    """
    Названия вещей, настроенных, а герою на них не настроиться: записи условия настройки сборки (`build()['attunement']`,
    `items.attune_conditions`) с ошибкой. Такая вещь не действует и в число настроенных не идёт (`counted_attuned`).
    """
    return {x['name'] for x in entries if x['error']}


def counted_attuned(items, refused):
    """
    Вещи листа для числа настроенных и предела: настроенная, на которую не настроиться (`refused` — названия без
    «×N», `refused_attuned`), — ненастроенной. Одно правило на сборку (`used`) и отказ «больше предела»
    (`equip.attune_refusal`, `dm char item --attune`).
    """
    return [dict(x, attuned=False) if x.get('attuned') and title_(x) in refused else x for x in items]


def over_attunement(items, limit):
    """
    [почему так не настроиться] (DMG «Настройка»): настроено больше предела; две копии одного
    предмета (по записи `ref.id`, без неё — по названию).
    """
    nn = attuned_of(items)
    out = ['настроено %d предметов, а можно %d' % (len(nn), limit)] if len(nn) > limit else []
    ids = [sheet_item(x)[0] for x in nn]
    out += ['на две копии «%s» не настроиться' % rid for rid in sorted({x for x in ids if ids.count(x) > 1})]
    return out


def item_charges(refs, rid):
    """
    Заряды вещи — `build.resource` записи `rid`, если это магический предмет (запись снаряжения зарядов не даёт),
    иначе None. Одно правило у строки зарядов листа (`items._item_resources`) и счётчика по ссылке (`dm char item
    --counter`).
    """
    res = refs.build(rid).get('resource') if refs.file.get(rid) == 'magic-items' else None
    return res if isinstance(res, dict) else None


def item_resources(refs, rid):
    """
    Ресурсы, которые магический предмет `rid` заводит в листе (`refbuild.resources_made` его сборки): заряды
    (`build.resource`) и свои счётчики свойств — заклинаний (`spells[].resource`) и вариантов (`options[].resource`);
    не магический предмет — []. Одно правило «у вещи есть строки ресурса» у листа (`items._item_resources`,
    `_item_part_resources`) и решения `dm char item`, пересчитывать ли лист (`inventory.named_in_sheet`).
    """
    return resources_made(refs.build(rid)) if refs.file.get(rid) == 'magic-items' else []


def part_resources(build):
    """
    Свои счётчики свойств сборки `build` вещи — ресурсы, которые она заводит (`refbuild.resources_made`), кроме своего
    ресурса записи (заряды `build.resource` — сам этот объект, не id: счётчик свойства под id зарядов — нарушение,
    его называет `refcheck_resources.item_part_resources_own`). Одно правило у листа (`item_part_resources`) и сверки
    набора справочников.
    """
    return [x for x in resources_made(build) if x is not build.get('resource')] if isinstance(build, dict) else []


def item_part_resources(refs, rid):
    """
    Свои счётчики свойств магического предмета `rid` (`part_resources` его сборки): раз до рассвета на заклинание
    («Лира строительства»), свой счётчик варианта («Посох грома и молнии»); не магический предмет — [].
    """
    return part_resources(refs.build(rid)) if refs.file.get(rid) == 'magic-items' else []


def magic_build(refs, rid):
    """Сборка `build` записи `rid`, если это магический предмет (запас при находке бывает только у него), иначе {}."""
    return refs.build(rid) if refs.file.get(rid) == 'magic-items' else {}


def found_resources(build):
    """
    Ресурсы сборки `build` вещи с меткой `found` — «всего» у них задаёт мастер при находке в пределах броска
    `build.found` («Вор девяти жизней» — 1к8 + 1 заряд): запас копии — `ref.stock` её строки снаряжения
    (`itemref.item_stock`), лист берёт его вместо `total` (`items._copy_rows`).
    """
    return [x for x in resources_made(build) if x.get('found')] if isinstance(build, dict) else []


def kind_label(res):
    """
    Имя вида запаса при находке — ресурса с меткой `found` (`found_resources`): подпись `label`, без неё — id. Одно
    правило у подсказки `stock_flag`, слов запаса `stock_words`, разбора `itemref.stock_by_kind` и полей окна
    (`catalog._stock`).
    """
    return res.get('label') or res['id']


def stock_flag(build, command=''):
    """
    Как назвать запас при находке вещи со сборкой `build` (`found_resources`) в `--stock`, в обратных кавычках вместе
    с началом команды `command`: один помеченный ресурс — `--stock <N>`; несколько — по видам (`kind_label`: «Ожерелье
    молитвенных чёток» — `--stock "Благословения=<N>, …"`) и с видами после: «по видам: Благословения, …». Одна
    подсказка у отказа `itemref.item_stock` и заметки листа `items._stock_notes` (окно «Добавить вещь» говорит её
    словами страницы, `itemref.page_text`).
    """
    kinds = [kind_label(x) for x in found_resources(build)]
    if len(kinds) == 1:
        return '`%s--stock <N>`' % command
    return '`%s--stock "%s=<N>, …"` по видам: %s' % (command, kinds[0], ', '.join(kinds))


def stock_words(build, stock):
    """
    Запас при находке `stock` (`ref.stock`: {id ресурса: число}) вещи со сборкой `build` словами ответа `dm char
    item`: один помеченный ресурс — число («7»), по видам — вид и число по порядку записи («Лечения 3, Кары 1»).
    """
    found = [x for x in found_resources(build) if x['id'] in stock]
    if len(found_resources(build)) == 1:
        return ', '.join(str(stock[x['id']]) for x in found)
    return ', '.join('%s %d' % (kind_label(x), stock[x['id']]) for x in found)


def row_resource(build, sid):
    """
    Ресурс сборки `build` (`refbuild.resources_made`), чья строка листа — `sid`: сам id или копия `<id>_N`
    (`refbuild.numbered_base`); нет — None.
    """
    return next((x for x in resources_made(build) if x['id'] in (sid, numbered_base(sid))), None) \
        if isinstance(build, dict) else None


def charges_row(build, sid):
    """
    Строка `sid` ресурса листа — заряды вещи со сборкой `build` (её `build.resource`: сам id или копия `<id>_N`,
    `refbuild.numbered_base`), а не строка своего счётчика её свойства (заклинания, варианта:
    `items._item_part_resources`). Одно правило у «Кто тратит» листа (`sheet_spent._item_spends`, способ заклинания
    вещи — `_item_way_spends`: у строки зарядов цена, у своего счётчика — без) и боя (`use_row`).
    """
    own = build.get('resource') if isinstance(build, dict) else None
    own = own.get('id') if isinstance(own, dict) else None
    return isinstance(own, str) and own in (sid, numbered_base(sid))


def row_option(build, sid):
    """
    Вариант вещи со сборкой `build` (`options[]`), чей свой счётчик (`resource`) — строка `sid` листа (сам id или
    копия `<id>_N`); нет — None. Одно правило у «Кто тратит» (`sheet_spent._item_spends`) и боя (`use_row`: строка
    варианта, названная `--with`, — этот вариант).
    """
    res = row_resource(build, sid)
    return next((x for x in build.get('options') or [] if (x.get('resource') or {}).get('id') == res['id']), None) \
        if res else None


def use_row(build, sid):
    """
    Строка `sid` листа — применение вещи со сборкой `build`: её заряды (`charges_row`) или свой счётчик варианта
    (`row_option`), а не ресурс её заклинания (то — наложение, `combat use --from предмет`). Бой находит по ней вещь
    и копию (`dmlib.commands.namedspend._charged_item`).
    """
    return charges_row(build, sid) or row_option(build, sid) is not None


def item_spell_build(refs, rid):
    """
    Заклинания вещи — `build.spells` записи `rid`, если это магический предмет, иначе None. Одно правило у источника
    заклинаний листа (`items._item_spell_sources`, строки ресурсов её заклинаний — `items._item_part_resources`) и
    решения `dm char item`, пересчитывать ли лист (`inventory.named_in_sheet`).
    """
    spells = refs.build(rid).get('spells') if refs.file.get(rid) == 'magic-items' else None
    return spells if isinstance(spells, dict) else None


def place_of(refs, x):
    """Место на теле вещи листа или None — не носится: поле `slot` вещи (`itemrecord.gear_field`)."""
    return gear_field(refs, x, 'slot')


def dons_itself(place, magic):
    """
    Вещь места `place` (`magic` — магический предмет) новый герой надевает сам, если место свободно: мирская — с
    местом (одежда, амулет символа набора — слово игрока 12.12.2026), кроме боеприпасов (наготове их кладёт слово
    игрока); магическая — и без места. Доспех и щит выбирает КД сборки, в руки вещь сама не идёт. Читатели — сборка
    нового героя (`items._wear_copies`) и разметка списка страницы без отметок (`equip.marked`).
    """
    return place not in ('armor', 'shield', 'held') and (magic or place not in (None, 'ammo'))


def focus_for(refs, x, class_id):
    """
    Служит ли вещь листа `x` заклинательной фокусировкой заклинаний класса `class_id`: её `build.focus` (записи, основы
    или группы — `itemrecord.gear_field`: «Магическая фокусировка» у жезла) называет класс (`classes`), любой класс
    (`any_class`) или мирскую фокусировку, чьи классы берутся (`as`: посох 2024 — как «Мистический фокусирующий
    предмет»). Носитель прикреплённой вещи (`attached`: щит с эмблемой, `chargen.attach`) — фокусировка, если она
    фокусировка. Надета ли вещь на своё место, решает читатель (`place_of`).
    """
    for thing in (x, {'name': x['attached']} if x.get('attached') else None):
        focus = (gear_field(refs, thing, 'focus') or {}) if thing else {}
        if focus.get('as'):
            focus = refs.build(focus['as']).get('focus') or {}
        if focus.get('any_class') or class_id in (focus.get('classes') or ()):
            return True
    return False


def _row_name(x):
    """Строка листа словами для отказа: с числом, пометкой места и номером (`stackcount.item_words`)."""
    return item_words(x)


def held_hands(refs, items, name=_row_name):
    """
    [(название строки — `name(строка)`, рук)] надетого в руках и щита — в одну штуку (надетая стопка — свой отказ
    `overflow`, в сумму не идёт, чтобы не говорить о ней дважды): в руках — руки вещи (`itemrecord.hands_needed`), щит —
    одна.
    Сумма — занятые руки: предел `held` (`overflow`) и ячейка «в руках» окна «Экипировка».
    """
    out = []
    for x in items:
        item_place = x.get('worn') and place_of(refs, x)
        if item_place in ('held', 'shield') and count_of(x) == 1:
            out.append((name(x), hands_needed(refs, x) if item_place == 'held' else 1))
    return out


def limited(refs, x, place):
    """
    Вещь листа `x` места `place` идёт в его предел: в месте для всех вещей (`counts_all` словаря `slot`: доспех, щит,
    руки, одежда, кольца) — любая, в прочих — только магическая (`itemrecord.magic_row`): предел мест DMG — правило
    магических предметов (слово игрока 15.12.2026). Читатели — `place_limit`, `overflow`, `used` ячейки окна
    «Экипировка» и самонадевание (`items._wear_copies`, `equip._dressed`).
    """
    return place in ((refs.dictionary().get('slot') or {}).get('counts_all') or ()) or magic_row(refs, x)


def worn_limited(refs, items, place):
    """Надетые вещи листа `items` места `place`, что идут в его предел (`limited`)."""
    return [x for x in items if x.get('worn') and place_of(refs, x) == place and limited(refs, x, place)]


def place_limit(refs, items, place):
    """
    Сколько вещей места `place`, что идут в предел (`limited`), можно надеть разом листу `items`: предел `limits`
    словаря `slot`; сверх него — одна надетая такая вещь групп `over_limit` этого места (`_in_groups`: на шее —
    священный символ и ещё одна вещь, слово игрока 12.12). Места без предела — None. Читатели — отказ `overflow` и
    ячейка окна «Экипировка» (`equip._slot_cells`).
    """
    slot = refs.dictionary().get('slot') or {}
    limit, groups = (slot.get('limits') or {}).get(place), (slot.get('over_limit') or {}).get(place)
    if limit is None or not groups:
        return limit
    return limit + int(any(_in_groups(refs, x, groups) for x in worn_limited(refs, items, place)))


def has_room(refs, items, x, place):
    """
    Вещь листа `x` места `place` можно надеть сверх надетого в `items`: в руках — сумма рук с ней не больше предела
    (`held_hands`, `hands_needed`); иначе вещь не идёт в предел (`limited`), у места предела нет или надетых в пределе
    (`worn_limited`) меньше `place_limit`. Одно правило у вещей, что надеваются сами: новый герой
    (`items._wear_copies`), список страницы без отметок (`equip._dressed`), вещь нового набора (`inventory._give`).
    """
    limit = place_limit(refs, items, place)
    if limit is None:
        return True
    if place == 'held':
        return sum(n for _name, n in held_hands(refs, items)) + hands_needed(refs, x) <= limit
    return not limited(refs, x, place) or len(worn_limited(refs, items, place)) < limit


def _in_groups(refs, x, groups):
    """Вещь листа `x` — из групп `groups`: её запись или основа (`itemrecord.item_record`) — группа, вещь группы
    (`category`) или служит как она (фокусировка `as`: «Амулет благочестия» — священный символ)."""
    return any(r.id in groups or r.record.get('category') in groups or (r.build().get('focus') or {}).get('as') in groups
               for r in item_record(refs, x))


def overflow(refs, items, name=_row_name):
    """
    [почему так не надеть] для надетых вещей листа: больше, чем предел их места (`place_limit`: одна пара
    обуви, один плащ, колец — 10, на шее — и священный символ сверх одной вещи; в месте не для всех вещей считаются
    только магические — `limited`), надетая вещь в нескольких штуках («Щит ×2» — надевается
    один; так бывает только у листа, правленого руками: `dm char item --wear` отделяет одну сам,
    `take_to_wear`; боеприпасы наготове, `ammo`, — стопкой можно) и занято
    больше рук, чем две: предел `held` — сумма рук вещей в руках (`hands_needed`) и надетого щита.
    `name` — чем названа строка в отказе: сборка зовёт ещё раз с названием без пометок (`items._worn_faults`) — те же
    отказы в том же порядке.
    """
    dictionary_ = refs.dictionary().get('slot') or {}
    limits, captions = dictionary_.get('limits') or {}, dictionary_.get('values') or {}
    every = dictionary_.get('counts_all') or ()
    out, by_place = [], {}
    for x in items:
        if not x.get('worn'):
            continue
        item_place, count = place_of(refs, x), count_of(x)
        if count > 1 and item_place != 'ammo':
            out.append('«%s» %s — %s одна: сними и надень снова — `--wear` отделит её из стопки'
                       % (name(x), *(('в руках', 'берётся') if item_place == 'held' else ('надета', 'надевается'))))
        if item_place and limited(refs, x, item_place):
            by_place.setdefault(item_place, []).append(name(x))
    for item_place, names in by_place.items():
        limit = place_limit(refs, items, item_place)
        if limit is not None and item_place != 'held' and len(names) > limit:
            out.append('надето больше, чем можно (%s%s — %d): %s'
                       % (captions.get(item_place, item_place), '' if item_place in every else ', магических', limit,
                          ', '.join(names)))
    on_hand = held_hands(refs, items, name)
    if 'held' in limits and sum(n for _name, n in on_hand) > limits['held']:
        out.append('заняты больше рук, чем есть (%d): %s'
                   % (limits['held'], ', '.join('%s — %d' % x for x in on_hand)))
    return out


def record_text(refs, rid, of=None):
    """
    Описание вещи листа по её записи — одно на лист конструктора, `dm char item --add/--ref` и правило
    стопки: магического предмета — `magic_item_text`, снаряжения — `item_text`; записи нет — пусто. Магический
    предмет на основе (`itemrecord.item_base`: `of` — `ref.of` вещи, без него `base_item` записи) — сперва строка основы, если у неё есть
    строка таблицы (оружие, доспех, щит; у боеприпасов — нет): «Боевой молот: 1к8 дробящий, …, 2 фнт. Оружие
    (любое), редкое. …» — без неё в листе не видно, что это за вещь. Описание — разметкой листа (`sheet_html.to_html`):
    так оно ложится в лист, и сверки «описание из записи или мастера» сравнивают разметку с разметкой.
    """
    rec = refs.records.get(rid) or {}
    if refs.file.get(rid) != 'magic-items':
        return to_html(item_text(rec, refs.records.get))
    own = magic_item_text(rec, refs.records.get)
    base_id = item_base(refs, rid, of)
    if refs.file.get(base_id) != 'equipment' or not gear_row(refs.records[base_id], refs.records.get):
        return to_html(own)
    row = item_text(refs.records[base_id], refs.records.get, no_drawbacks=bool(refs.build(rid).get('armor_no_drawbacks')))
    return to_html(' '.join(x for x in ('%s: %s%s' % (base_id, row, '' if row.endswith('.') else '.'), own) if x))


def kit_contents(refs, rid, n=1):
    """
    Вещи `n` наборов снаряжения `rid` (запись с `build.contents`: «Набор путешественника») — [(id записи, сколько:
    состав × `n`)] по порядку книги: снаряжение, затем инструменты; не набор — []. Набор — не вещь листа: в лист он
    ложится этими вещами, у каждой своя запись, — стартовый набор (`sources_kit._item`), `dm char item --add` и окно
    «Добавить вещь» (`itemref.new_items`), плашки варианта (`info.contents`). Состав — только ссылки (сторож
    разработки — `check_equipment.py`).
    """
    c = (refs.build(rid) or {}).get('contents') if refs.file.get(rid) == 'equipment' else None
    return [(x, k * n) for f in ('equipment', TOOLS_FILE) for x, k in ((c or {}).get(f) or {}).items()]


def mark_labels(slot):
    """
    Пометки места в названии вещи листа {код: подпись} по записи `slot` словаря сборки: подписи мест
    (`values`: «кольцо», двуручное — «в руках») и рук (`words`: «правая рука», «левая рука»). Запись даёт
    вызывающий: конструктор — `Refs.dictionary`, движок — `mechanics.dictionary`.
    """
    return {**slot['values'], **slot['words']}


def place_marks(refs):
    """Пометки места (`mark_labels`) по справочникам конструктора."""
    return mark_labels(refs.dictionary()['slot'])


def split_mark(stem, marks, is_record):
    """
    (название без пометки места и номера, код пометки или None) — название `stem` — ключ строки, без числа, пометки
    `marks` — `mark_labels`. Пометка — только точная подпись в скобках в конце названия: «Стрелы (20)»,
    «Камень Йоун (Защита)» — названия, не пометки. Номер «№k» — артефакт правила стопки (`free_name`), не
    своё имя: снимается, когда `is_record(название без него)` — вещь та же (`_parts`: запись вещи или
    соседняя строка того же названия и той же записи).
    """
    code = None
    for c, label in marks.items():
        tail = ' (%s)' % label
        if stem.endswith(tail):
            stem, code = stem[:-len(tail)], c
            break
    plain = re.sub(r' №\d+$', '', stem)
    return (plain if plain != stem and is_record(plain) else stem), code


def _record(x, plain):
    """Чья вещь листа `x` под названием `plain`: (запись по ссылке, без неё — само название; основа `ref.of`)."""
    ref = x.get('ref') or {}
    return ref.get('id') or plain, ref.get('of')


def _parts(refs, x, items=(), name=None):
    """
    (название без пометки места и номера — `split_mark`; код пометки или None; сколько) строки `x` или, без
    неё, названия `name` (ключ строки без числа: одна штука без ссылки — новая вещь до строки). Номер
    снимается, когда без него название — запись вещи (у вещи со ссылкой — её `ref.id`, без ссылки — запись
    снаряжения или магического предмета, которую поставит `renamed`: «Кинжал №2» → «Кинжал»), или когда в
    списке `items` есть другая строка того же названия (без пометки, её номер не снимается) и той же
    записи (`_record`): «Палка №2» рядом с «Палкой», «Кольцо деда №2 (кольцо)» рядом с «Кольцом деда» на
    «Кольце плавания» — та же вещь. «Ключ №3» один, без записи — своё название. Сама строка в `items` не
    мешает: её номер в сравнении не снимается.
    """
    row = x or {}
    stem, n = (title_(row), count_of(row)) if x is not None else (name, 1)
    rid = (row.get('ref') or {}).get('id')
    marks = place_marks(refs)

    def is_record(plain):
        if rid == plain if rid else refs.file.get(plain) in GEAR_FILES:
            return True
        return any(split_mark(title_(y), marks, lambda _p: False)[0] == plain
                   and _record(y, plain) == _record(row, plain) for y in items)
    return (*split_mark(stem, marks, is_record), n)


def base_name(refs, x=None, items=(), name=None):
    """
    Название вещи листа `x` (или названия `name` без строки — `_parts`) без пометки места: «Кинжал (правая рука)» →
    «Кинжал» (число — поле строки, в названии его нет); номер правила стопки — по записи и по соседям в `items`
    (`_parts`).
    """
    return _parts(refs, x, items, name)[0]


def stack_key(refs, x, items=()):
    """
    Что делает две вещи листа одной вещью: название без пометки (`base_name`) и запись — по
    ссылке, без неё название (как `sheet_item`), с основой (`ref.of`), запасом, заданным при находке
    (`ref.stock`: два «Вора девяти жизней» с 7 и 3 зарядами — не одна стопка), заклинанием внутри (`ref.spell`:
    свитки разных заклинаний под одним своим названием) и своей записью (`itemrecord.RECORD`: «Топор деда» с другим
    уроном — другая вещь). «Кинжал» и «Кинжал +1» — разные. Номер — по соседям в `items` (`_parts`).
    """
    base, ref = base_name(refs, x, items), x.get('ref') or {}
    return (base, ref.get('id') or base, ref.get('of'), tuple(sorted((ref.get('stock') or {}).items())),
            ref.get('spell'), json.dumps(x[RECORD], ensure_ascii=False, sort_keys=True) if RECORD in x else None)


def attack_key(refs, x, items=()):
    """
    Что делает строки снаряжения одной вещью для строки атаки листа (шаг 7.11): та же вещь (`stack_key`, номер — по
    соседям в `items`) с теми же числами — настройка, привязка к умению (`bound`), копия изобретателя, ссылка на чужой
    счётчик (`counter`). Своё описание и
    звезда чисел не меняют: отделённый со своим текстом «Кинжал №2» — та же вещь, что «Кинжал ×2»; надетая копия
    («Кинжал (правая рука)») — тоже.
    """
    return (stack_key(refs, x, items), bool(x.get('attuned')), tuple(x.get('bound') or ()), bool(x.get('infusion')),
            tuple(sorted((x.get('counter') or {}).items())))


def own_name(refs, x):
    """
    Своё название строки снаряжения — без пометки места, номер оставлен: «Меч ответа №2 (правая рука)» → «Меч
    ответа №2». У разных вещей (`attack_key`) своих названий одних не бывает — это держит правило стопки
    (`free_name` с `item`, `_free_or_refuse`): по нему названа строка атаки вещи (`attack_groups`).
    """
    return split_mark(title_(x), place_marks(refs), lambda _plain: False)[0]


def _number(name):
    """Номер правила стопки в названии («Меч №2» → 2), без номера — 1."""
    m = re.search(r' №(\d+)$', name)
    return int(m.group(1)) if m else 1


def _group_names(refs, owns):
    """
    Имена строк атаки групп `attack_groups` (`owns` — свои названия строк каждой группы, `own_name`): наименьшее по
    номеру своё название строк вещи — «Кинжал» у «Кинжал ×2», «Кинжал №2» со своим описанием и «Кинжал (правая
    рука)»; настроенный «Меч ответа №2» — «Меч ответа №2». Свои названия разных вещей различны (правило стопки),
    так что имя вещи не зависит от соседей: надеть, снять, отделить со своим описанием, переименовать, настроить
    соседа его не меняют; висячий «№2» у стопки снимается, когда в неё ложится такая же (`_settle`). Лист, правленый
    руками, с одним названием у разных вещей — у второй свободный номер по порядку, мимо своих названий других вещей
    (`free_name`), строки не сводятся.
    """
    names, every = [], {n for own in owns for n in own}
    for own in owns:
        name = min(own, key=_number)
        if name in names:
            name = free_name(refs, [{'name': n} for n in set(names) | every], re.sub(r' №\d+$', '', name))
        names.append(name)
    return names


def attack_groups(refs, items):
    """
    Вещи листа для строк атаки (шаг 7.11) — одна строка атаки на вещь (`attack_key`): [{'name' — имя строки атаки
    (`_group_names`), 'rows' — строки снаряжения вещи, 'first' — название первой из них (ключ строки, поле `item` строки
    атаки: по нему движок находит вещь), 'spare' — копий вне рук (её можно достать: «Второй рукой»)}] по порядку
    первой строки. Одно место для сборки листа (`items._from_sheet`), движка (`attack_names`) и решения о пересчёте
    (`inventory.named_in_sheet`).
    """
    groups = {}
    for x in items:
        groups.setdefault(attack_key(refs, x, items), []).append(x)
    rows = list(groups.values())
    names = _group_names(refs, [[own_name(refs, x) for x in r] for r in rows])
    return [{'name': name, 'rows': r, 'first': title_(r[0]),
             'spare': sum(count_of(x) for x in r if not x.get('worn'))} for name, r in zip(names, rows)]


def attack_names(refs, items):
    """
    {название строки снаряжения: имя строки атаки её вещи} (`attack_groups`) — одно правило на сборку листа и движок
    (`dm char item`: ответ о числах, строка атаки вещи у `--bind`).
    """
    return {x.get('name'): g['name'] for g in attack_groups(refs, items) for x in g['rows']}


def own_part(refs, x):
    """
    Своё у вещи для сравнения со стопкой: текст, если он не пуст и не текст записи (стартовый и
    `--add --ref` пишут текст записи — это не своё), и звезда сюжетной. Настроенная, привязанная к
    умению и копия изобретателя в стопку не идут вовсе (`_stackable`).
    """
    text = str(x.get('text') or '')
    return text if text and text != record_text(refs, *stack_key(refs, x)[1:3]) else '', bool(x.get('quest'))


def own_text(refs, x):
    """Своё описание вещи (`own_part`) без текста записи, если он стоит за ним (`itemref.new_item`, `about_too`)."""
    text, about = own_part(refs, x)[0], record_text(refs, *stack_key(refs, x)[1:3])
    return text[:-len(about) - 1] if about and text.endswith('\n' + about) else text


def with_own_text(refs, x, own):
    """
    Описание вещи листа `x` с новым своим `own` (разметка; окно «Изменить» показывает и правит только своё — `own_text`):
    текст записи, что стоял за своим или был всем описанием (стартовый, `--add --ref`), остаётся за новым своим; пустое
    своё — один текст записи. Без текста записи в описании — только `own`.
    """
    text, about = str(x.get('text') or ''), record_text(refs, *stack_key(refs, x)[1:3])
    if about and (text == about or text.endswith('\n' + about)):
        return '%s\n%s' % (own, about) if own else about
    return own


def linked_text(refs, x, about):
    """
    Описание вещи листа `x`, которую связывают с новой записью (описание записи — `about`): пустое и текст прежней
    записи — новое; своё, за которым стоит текст прежней, — своё и новое; только своё — None, остаётся как есть.
    """
    own, text = own_text(refs, x), str(x.get('text') or '')
    if not own:
        return about
    return '%s\n%s' % (own, about) if own != text and about else None


# своё у экземпляра, что держит вещь вне стопки: настроена, привязана к умению, копия изобретателя, ссылка на чужой
# счётчик зарядов, прикреплённая вещь (`_stackable`; такие же у `itemedit.add_like` его не берут)
INSTANCE_STATE = ('attuned', 'bound', 'infusion', 'counter', 'attached')


def _stackable(x):
    """
    Может ли вещь лежать в стопке: нет своего у экземпляра (`INSTANCE_STATE`: настроена, привязана к умению, копия
    изобретателя, ссылка на чужой счётчик зарядов `counter`, прикреплённая вещь `attached` — щит с эмблемой,
    `chargen.attach`).
    """
    return not any(x.get(k) for k in INSTANCE_STATE)


def joins(refs, a, b, items=()):
    """
    Две вещи листа складываются: обе могут лежать в стопке, одна вещь (`stack_key`, номер — по соседям в
    `items`), своё то же.
    """
    return _stackable(a) and _stackable(b) and stack_key(refs, a, items) == stack_key(refs, b, items) \
        and own_part(refs, a) == own_part(refs, b)


def _row(items, name):
    """Строка списка с точным названием `name`; нет — отказ."""
    hit = next((x for x in items if x.get('name') == name), None)
    if hit is None:
        raise StackError('в снаряжении нет: %s' % name)
    return hit


def _others_own(refs, items, item, skip=None):
    """Свои названия (`own_name`) строк `items` других вещей, чем `item` (другой `attack_key`), кроме `skip`."""
    key = attack_key(refs, item, items)
    return {own_name(refs, y) for y in items if y is not skip and y is not item and attack_key(refs, y, items) != key}


def free_name(refs, items, base, mark=None, skip=None, item=None, prefer=None):
    """
    Свободное название для строки `base` (с пометкой места `mark`, код словаря): `prefer` (своё название строки с
    номером — надеваемой, вернувшейся в сумку: имя вещи не меняется) или `base`, если ни у какой другой строки (кроме
    `skip`) нет того же названия; иначе с номером — «Кинжал №2», «Кольцо №2 (кольцо)». С `item` — строкой
    вещи, для которой название, — своё название (без пометки) не занято и у строки другой вещи (`own_name`: «Меч
    ответа (правая рука)» настроенный держит «Меч ответа» от обычного из сумки). Номер, а не скобки: в скобках —
    пометки места и названия записей («Стрелы (20)»).
    """
    tail = ' (%s)' % place_marks(refs)[mark] if mark else ''
    taken = {title_(x) for x in items if x is not skip}
    others = _others_own(refs, items, item, skip) if item is not None else set()
    stems = ([prefer] if prefer else []) + [base] + ['%s №%d' % (base, k) for k in range(2, len(items) + 3)]
    return next(stem + tail for stem in stems if stem + tail not in taken and stem not in others)


def record_of(refs, x=None, name=None):
    """
    Запись вещи листа `x` без ссылки (или вещи под названием `name` без строки), которую сборка узнаёт по названию:
    её название без пометки — запись снаряжения или магического предмета → id записи; иначе (и у вещи со
    ссылкой) None. По ней ссылку ставят переименованной (`renamed`) и свободной вещи стартового набора
    (`sources_kit._to_kit`). Набор снаряжения (`kit_contents`) — не вещь: строка с его названием ссылку на него не
    получает.
    """
    rid = base_name(refs, x, name=name)
    return rid if not (x or {}).get('ref') and refs.file.get(rid) in GEAR_FILES and not kit_contents(refs, rid) else None


def renamed(refs, x, new):
    """
    Копия вещи листа под новым названием `new` (ключ строки, без числа; число штук строки остаётся —
    `stackcount.with_count`). Вещь без ссылки сборка узнаёт по названию, поэтому у
    переименованной ссылка ставится прежним названием (`record_of`), если это запись снаряжения или
    магического предмета, — с таблицами записи. Одно место для любого переименования: `--rename`,
    пометка места, отделённый из стопки, номер.
    """
    out = with_count(copy.deepcopy(x), new, count_of(x))
    rid = record_of(refs, x)
    if rid and new != title_(x):
        link_by_name(refs, out, rid)
    return out


def link_by_name(refs, x, rid):
    """
    Вещи листа `x` (правится на месте), которую сборка узнавала по названию (`record_of` → `rid`), — ссылка на эту
    запись с таблицами записи: название больше не держит запись (`renamed`) или к вещи легла добавка — она только у вещи
    со ссылкой (`itemedit._record`).
    """
    x['ref'] = {'id': rid}
    x.pop('tables', None)
    if refs.tables(rid):
        x['tables'] = refs.tables(rid)


def _hands(refs, items, skip=None):
    """
    [(вещь, [руки])] надетого в руках и щита: щит — левая; оружие с пометкой руки — его рука; прочее
    (двуручное «в руках», лист до 7.2 без пометки) — по порядку списка, правая первой, сколько рук
    берёт (`руки`), из незанятых пометками.
    """
    out, unmarked = [], []
    for x in items:
        if x is skip or not x.get('worn'):
            continue
        slot = place_of(refs, x)
        if slot == 'shield':
            out.append((x, ['left_hand']))
        elif slot == 'held':
            code = _parts(refs, x)[1]
            if code in HANDS:
                out.append((x, [code]))
            else:
                unmarked.append(x)
    for x in unmarked:
        taken = [h for _x, hs in out for h in hs]
        out.append((x, [h for h in HANDS if h not in taken][:hands_needed(refs, x)]))
    return out


def wear_mark(refs, items, x):
    """
    Код пометки места вещи `x`, которую надевают (или надетой без пометки — её руки по `_hands`, вещь
    ищется по названию: `x` может быть копией вызывающего): в
    руках двуручное — «в руках» (`held`), одноручное — первая свободная рука, правая первой; свободных
    рук меньше, чем берёт вещь (`руки`), — отказ `StackError` текстом предела рук (`_no_free_hand`);
    прочие места — их код; боеприпасы, «без места» (`none`: камни Йоун) и вещь без места — без пометки
    (вышедшая из стопки — с номером, `free_name`).
    """
    slot = place_of(refs, x)
    if slot == 'held':
        if x.get('worn'):
            if hands_needed(refs, x) > 1:
                return 'held'
            own_hands = next((hs for y, hs in _hands(refs, items) if y.get('name') == x.get('name')), [])
            return own_hands[0] if own_hands else HANDS[0]
        taken = [h for _y, hs in _hands(refs, items, skip=x) for h in hs]
        free = [h for h in HANDS if h not in taken]
        if len(free) < hands_needed(refs, x):
            _no_free_hand(refs, items, x)
        return 'held' if hands_needed(refs, x) > 1 else free[0]
    return None if slot in (None, 'ammo', 'none') else slot


def _no_free_hand(refs, items, x):
    """
    Отказ: вещь `x` взять некуда — свободных рук (`_hands`) меньше, чем она берёт. Текст — предел рук
    `overflow` по списку, где `x` одной штукой надета под своим названием (вещи в руках — под их
    настоящими названиями, `x` — под тем, что в сумке: пометки ей ещё не дали). Пустым он не бывает:
    занятые руки `_hands` — не больше суммы рук в `лишнее` (или там надетая стопка — свой отказ), с `x` —
    больше предела.
    """
    one = dict(with_count(x, title_(x), 1), worn=True)
    raise StackError('; '.join(overflow(refs, [y for y in items if y is not x] + [one])))


def _free_or_refuse(refs, items, new_name, x):
    """
    Новое название строки `x`: занято другой строкой (ключ) или своё название (`own_name`) — у строки другой
    вещи («Меч ответа (правая рука)» настроенный, а переименовывают обычный в «Меч ответа») — отказ: две строки
    (две строки атаки) под одним названием не различить.
    """
    one = renamed(refs, x, new_name)
    key = attack_key(refs, one, items)
    hit = next((y for y in items if y is not x and title_(one) == title_(y)), None) or next(
        (y for y in items if y is not x and own_name(refs, y) == own_name(refs, one)
         and attack_key(refs, y, items) != key), None)
    if hit is not None:
        raise StackError('в снаряжении уже есть «%s» — две вещи под одним названием не различить' % item_words(hit))


def refuse_service_mark(refs, items, name, new_name):
    """
    Название игрока `new_name` строки `name` с номером «№k», который правило стопки снимет (`_parts`: без него —
    запись вещи или её соседняя строка), — отказ: вещь осталась бы под прежним названием («Ручной топор №7» у
    «Ручного топора ×3» — «не тронуто») или записалась с номером, который пропадёт при следующем сложении. Свой
    номер вещи без записи («Ключ №3», «Кинжал отца №2») — название. Без `new_name` — ничего.
    """
    if new_name is None:
        return
    one = renamed(refs, _row(items, name), typed_count(new_name)[0])
    plain, _code, _n = _parts(refs, one, items)
    full = split_mark(title_(one), place_marks(refs), lambda _p: False)[0]
    if plain != full:
        raise StackError('«%s»: номер «%s» служебный — им стопка различает строки одной вещи; возьми другое '
                         'название' % (title_(one), full[len(plain):].strip()))


def take_one(refs, items, name, new_name=None, count=1):
    """
    `count` экземпляров из строки `name` — своей строкой: из «Кинжал ×3» по одному — «Кинжал ×2» и отделённый под
    `new_name` (без него — свободным названием, `free_name`: «Кинжал №2»), из «Кинжал ×5» по три — «Кинжал ×2» и
    «Кинжал №2 ×3»; отделённые — сразу за стопкой, не надетыми (надевает вызывающий: из колчана «Стрелы ×20»
    отделённая стрела — в сумке). `count` — всё число строки — она сама (под `new_name` со своим числом, если дано:
    вся строка под новым названием); больше, чем есть, или меньше одной — отказ. `new_name`, занятое другой строкой,
    — отказ: две строки под одним названием не различить; с числом в названии («×N», «[N шт.]») — отказ: сколько —
    `count`. Служебный номер в `new_name` проверяет вызывающий (`refuse_service_mark`). → (вещи, название
    отделённой строки).
    """
    items = copy.deepcopy(items)
    x = _row(items, name)
    i, n = items.index(x), count_of(x)
    if count < 1 or count > n:
        raise StackError('в «%s» %d — отделить %d нельзя' % (item_words(x), n, count))
    if new_name is not None:
        if typed_count(new_name)[0] != new_name.strip():
            raise StackError('%s; новое название — без него, сколько штук — `--count N`%s'
                             % (tail_words(new_name), ', всю стопку — `--count %d`' % n if n > 1 else ''))
        _free_or_refuse(refs, items, new_name, x)
        if count < n and typed_count(new_name)[0] == title_(x):
            # стопка остаётся под своим названием — отделённые под ним же дали бы две строки одного названия
            raise StackError('в снаряжении уже есть «%s» — две вещи под одним названием не различить' % new_name)
    if count == n:
        if new_name is None:
            return items, name
        items[i] = renamed(refs, x, new_name)
        return items, items[i]['name']
    base = base_name(refs, x)
    items[i] = with_count(x, title_(x), n - count)
    one = renamed(refs, with_count(x, base, count), new_name or free_name(refs, items, base, item=x))
    if 'worn' in one:
        one['worn'] = False
    items.insert(i + 1, one)
    return items, one['name']


def take_to_wear(refs, items, name):
    """
    Вещь `name` надевают: в руках — всегда с пометкой руки (`wear_mark`); прочее место — с пометкой,
    только когда вещь выходит из стопки; боеприпасы — всей стопкой. Надетая одна — как есть; надетая
    стопка (лист, правленый руками: «Щит ×2») делится — надета одна, стопка снята. Одноручную взять
    некуда (обе руки заняты) — отказ `StackError` (`wear_mark`). Отметку `worn` ставит вызывающий.
    → (вещи — копия, название надеваемой строки).
    """
    x = _row(items, name)
    slot, n = place_of(refs, x), count_of(x)
    if slot == 'ammo' or (n == 1 and (x.get('worn') or slot != 'held')):
        return copy.deepcopy(items), name
    # своё название с номером остаётся («Меч ответа №2» → «Меч ответа №2 (правая рука)»): имя вещи не меняется
    out, stem = take_one(refs, items, name, free_name(refs, items, base_name(refs, x), wear_mark(refs, items, x),
                                                      item=x, prefer=own_name(refs, x)))
    if n > 1 and x.get('worn'):
        out[items.index(x)]['worn'] = False
    return out, stem


def _target(refs, items, x):
    """Строка, в которую ложится вещь `x`: не надетая с тем же (`joins`), у боеприпасов — и надетая (колчан, первой)."""
    fit = [y for y in items if y is not x and joins(refs, x, y, items)
           and (not y.get('worn') or place_of(refs, y) == 'ammo')]
    return next((y for y in fit if y.get('worn')), fit[0] if fit else None)


def _item_name(refs, items, x, own=None):
    """
    Название, которое берёт строка вещи `x` (её в `items` нет), ложась в список: наименьшее по номеру своё название
    (`own_name`) других строк той же вещи (`attack_key`: «Кинжал (правая рука)» — «Кинжал»), без них — `own`
    (своё название вернувшейся одинокой строки: «Меч ответа №2» держит номер — имя её строки атаки) или None.
    """
    key = attack_key(refs, x, items)
    rows = [own_name(refs, y) for y in items if attack_key(refs, y, items) == key]
    return min(rows, key=_number) if rows else own


def _settle(refs, items, x, i, own=None):
    """
    Ненадетая вещь `x` (её в списке `items` нет) ложится на место `i`: в стопку (`_target`) числом,
    иначе своей строкой. Название — наименьшее своё название своей вещи (`_item_name`; одинокая вернувшаяся — `own`,
    своё), свободное от чужих (`free_name` с вещью); у стопки, в которую легла, — тоже: «Меч ответа №2» с
    освободившимся «Меч ответа» становится «Меч ответа ×2», висячего номера у стопки нет. Строка без ссылки, в
    которую легла вещь со ссылкой (та же вещь — запись её названия: «Набор для грима» и запись инструмента), получает
    её ссылку и таблицы записи. Надетая под тем же названием без пометки получает пометку места — названия
    различимы. Меняет `items` (копию вызывающего). → (вещи, название строки, [(прежнее, новое)] переименованных
    соседей — и стопки, сменившей название).
    """
    into = _target(refs, items, x)
    if into is not None:
        # висячий номер у стопки снимается; без номера — название как есть (колчан и сумка «Стрелы» — одна вещь)
        was, row = title_(into), into['name']
        others = [y for y in items if y is not into]
        stem = was if _number(was) == 1 else free_name(refs, items, base_name(refs, into), skip=into, item=into,
                                                        prefer=_item_name(refs, others, into))
        at = next(k for k, y in enumerate(items) if y is into)
        items[at] = into = with_count(into, stem, count_of(into) + count_of(x))
        if x.get('ref') and not into.get('ref'):
            into['ref'] = copy.deepcopy(x['ref'])
            if x.get('tables'):
                into['tables'] = copy.deepcopy(x['tables'])
        return items, into['name'], [] if stem == was else [(row, into['name'])]
    base, moved = base_name(refs, x), []
    for j, y in enumerate(items):
        code = y.get('worn') and title_(y) == base and wear_mark(refs, items, y)
        if code:
            items[j] = renamed(refs, y, free_name(refs, items, base, code, skip=y, item=y, prefer=own_name(refs, y)))
            moved.append((y['name'], items[j]['name']))
    one = renamed(refs, with_count(x, base, count_of(x)),
                  free_name(refs, items, base, item=x, prefer=_item_name(refs, items, x, own)))
    items.insert(i, one)
    return items, one['name'], moved


def add_to_stack(refs, items, x):
    """
    Новая вещь листа `x` (её `ref` уже стоит: он в ключе стопки; «Кинжал ×3» — три) — в стопку того же
    (`joins`) или новой строкой в конец под свободным названием. → (вещи, название строки,
    переименованные соседи — `_settle`).
    """
    items = copy.deepcopy(items)
    return _settle(refs, items, x, len(items))


def back_to_stack(refs, items, name):
    """
    Вещь `name`, снятая с тела или у которой снято своё (звезда, свой текст, настройка, привязка; правку
    делает вызывающий до вызова): ненадетая — пометка места уходит, без своего — обратно в стопку, иначе на
    своём месте списка под наименьшим своим названием своей вещи (одинокая — под своим, `_settle`); надетая остаётся
    как есть, а ставшая другой вещью с чужим своим названием — с номером. → (вещи, название строки, переименованные
    соседи — `_settle`).
    """
    items = copy.deepcopy(items)
    x = _row(items, name)
    if x.get('worn'):
        # стала другой вещью (настроена, привязана в руке) — своё название не должно совпасть с чужим
        if own_name(refs, x) not in _others_own(refs, items, x):
            return items, name, []
        code = split_mark(title_(x), place_marks(refs), lambda _plain: False)[1]
        i = items.index(x)
        items[i] = renamed(refs, x, free_name(refs, items, base_name(refs, x), code, skip=x, item=x))
        return items, items[i]['name'], []
    i = items.index(x)
    del items[i]
    return _settle(refs, items, x, i, own_name(refs, x))


def take_away(refs, items, name, count=1):
    """
    Убрать из строки `name` `count` штук: «Кинжал ×3» − 1 → «Кинжал ×2»; все (её число) — строки нет.
    Больше, чем есть, или меньше одной — отказ. → (вещи, название оставшейся строки или None).
    """
    items = copy.deepcopy(items)
    x = _row(items, name)
    n, k = count_of(x), count
    if k < 1 or k > n:
        raise StackError('в «%s» %d — убрать %d нельзя' % (item_words(x), n, k))
    if k == n:
        items.remove(x)
        return items, None
    i = items.index(x)
    items[i] = with_count(x, title_(x), n - k)
    return items, items[i]['name']


def convert(refs, items):
    """
    Лист старой формы — число хвостом названия («Кинжал ×3») — в нынешнюю: «Кинжал» и поле `count` (решение игрока
    01.12: лист переводится сам при первом открытии; переводят движок при чтении листа и конструктор при открытии).
    Строки по порядку: ненадетая с хвостом без `count` ложится правилом стопки (`_settle`) на своё место — та же вещь
    (`joins`) складывается в её строку, одноимённая другая (свой текст, другая запись) — рядом под свободным названием
    «№k»; надетая (колчан «Стрелы (20) ×2») остаётся на месте с числом, название занято — свободное. `count: 1`
    (лист, правленый руками) снимается: у одной штуки поля нет. Строку, которую
    не взять (хвост и `count` сразу, хвост и в остатке названия), перевод не трогает — её называет
    `stackcount.old_rows`. Исходный список не меняется; повторный вызов ничего не делает.
    → (строки, сколько переведено, [(было, стало)] строк, легших рядом под другим названием).
    """
    out, done, apart = copy.deepcopy(list(items or [])), 0, []
    for x in list(out):
        if type(x.get('count')) is int and x['count'] == 1:     # одна штука — без поля: так пишет `with_count`
            del x['count']
            done += 1
            continue
        was = str(x.get('name') or '')
        stem, n = typed_count(was)
        if 'count' in x or not TAIL.search(was) or TAIL.search(stem):
            continue
        i = next(j for j, y in enumerate(out) if y is x)
        del out[i]
        row, done = with_count(x, stem, n), done + 1
        if x.get('worn'):
            taken = {title_(y) for y in out}
            out.insert(i, row if stem not in taken else renamed(refs, row, free_name(refs, out, stem, item=row)))
            got, joined = out[i]['name'], False
        else:
            size = len(out)
            out, got, _moved = _settle(refs, out, row, i)
            joined = len(out) == size
        if not joined and got != stem:
            apart.append((was, got))
    return out, done, apart


def convert_words(done, apart, whose=''):
    """
    Строка ответа о переводе листа (`convert`): «лист переведён: 3 строки — число вещей теперь полем», легшие рядом
    — по строке: «Клинок ×2» — другая вещь, чем «Клинок»: лежит как «Клинок №2». `whose` — чей лист («спутника
    «Лиандер»»); пусто — героя. Одна строка на движок и конструктор.
    """
    head = 'лист%s переведён: %d %s — число вещей теперь полем' % (' ' + whose if whose else '', done,
                                                                   word(done, ('строка', 'строки', 'строк')))
    return '; '.join([head] + ['«%s» — другая вещь, чем «%s»: лежит как «%s»' % (was, typed_count(was)[0], got)
                               for was, got in apart])
