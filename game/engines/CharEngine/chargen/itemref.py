# -*- coding: utf-8 -*-
"""
Ссылка вещи листа на запись справочника (`item_ref`): какая запись годится, основа магического
оружия (`_weapon_base`), доспеха (`_armor_base`) и боеприпасов (`_ammo`), подсказка основ (`_bases`), основы
предмета списком (`base_options`), название новой вещи по записи, основе и заклинанию (`default_name`), новая строка
снаряжения (`new_item`), новые строки по записи — с набором снаряжения вещами (`new_items`), запас, заданный
мастером при находке (`item_stock`: `ref.stock`), заклинание, записанное в свиток или татуировку (`item_spell`:
`ref.spell`; какие можно — `spell_options`), своя запись новой вещи (`record`: разбор полей — `ownfields`, годность —
`ownform.own_faults`).
Её зовут `dm char item --ref "<запись>" [--of "<основа>"] [--stock N] [--spell "<заклинание>"]` (смена записи
внесённой — `relinked_ref`) и `--add` с полями своей вещи: движок переводит отказ `ItemRefError` в свой.
Описание вещи по записи — `slots.record_text`.
"""
import re

from .dice import RollError, roll_bounds
from .gearrow import is_weapon
from .itemrecord import RECORD
from .items import weapon_fits
from .common import named_numbers, key
from .ownform import own_faults
from .slots import (GEAR_FILES, TOOLS_FILE, base_name, found_resources, item_spell_build, kit_contents, magic_build,
                    kind_label, record_text, stock_flag, place_of)
from .stackcount import item_words, typed_count, with_count


class ItemRefError(ValueError):
    """Запись или основа не годится для вещи листа; текст — причина и что назвать."""


def _weapon_base(refs, rid, of, base):
    """
    Основа магического оружия для `--of`: у предмета с одной основой (`base_item`: «Солнечный
    клинок» — длинный меч) другой нет; у предмета «на любом мече» (фильтр `magic_weapon.weapons`)
    — оружие под фильтром (`chargen.items.weapon_fits`); «на любом оружии» — любое оружие
    справочника снаряжения. Без основы — отказ: строки атаки у такой вещи не будет. Магические
    боеприпасы (`_ammo`: «Боеприпасы, +1», «Стрела убийства») — основа из записей боеприпасов
    (место `ammo`), без неё вещь не встанет наготове.
    """
    weapons = (refs.build(rid).get('magic_weapon') or {}).get('weapons')
    ammo = _ammo(refs, weapons)
    kind, on = ('боеприпасы', 'боеприпасах') if ammo else ('оружие', 'оружии')
    fits = _weapon_fits(refs, ammo)
    if not of:
        if not base:
            raise ItemRefError('«%s» — назови основу `--of "<%s>"`%s'
                           % (rid, kind, ': одно из — %s' % ', '.join(_bases(refs, weapons, fits))
                              if weapons else ''))
        return
    if base and of != base:
        raise ItemRefError('«%s» — только на «%s», другой основы нет' % (rid, base))
    if not fits(of):
        raise ItemRefError('--of «%s» — не %s: «%s» делается на %s' % (of, kind, rid, on))
    if not weapon_fits(refs, of, weapons):
        raise ItemRefError('--of «%s» — «%s» делается на одном из: %s'
                       % (of, rid, ', '.join(_bases(refs, weapons, fits))))


def _armor_base(refs, rid, of, kind):
    """
    Основа вещи вида `kind` без своей основы: у не доспеха `--of` — отказ, основы у неё нет. Основа
    магического доспеха — доспех справочника снаряжения (место `armor`, есть `ac.base`), у предмета с
    `base_armors` — из его списка; группа доспехов основы КД не даёт, отказ называет её доспехи. Без
    `--of` доспех без своего места — отказ со списком, если он есть.
    """
    if of and kind != 'armor':
        raise ItemRefError('--of «%s» — у «%s» основы нет' % (of, rid))
    armors = refs.build(rid).get('base_armors')
    fits = _armor_fits(refs)

    def allowed(x):
        return fits(x) and weapon_fits(refs, x, armors)
    if not of:
        if kind == 'armor' and not refs.build(rid).get('slot'):
            raise ItemRefError('«%s» — назови основу `--of "<доспех>"`: одно из — %s'
                           % (rid, ', '.join(_bases(refs, armors, fits))) if armors else
                           '«%s» — на любой основе: назови её `--of "<доспех>"`' % rid)
        return
    if refs.build(of).get('armor_kind'):
        raise ItemRefError('--of «%s» — группа доспехов, назови доспех: %s'
                       % (of, ', '.join(x for x in refs.expand('equipment', [of]) if allowed(x))))
    if not fits(of):
        raise ItemRefError('--of «%s» — не доспех: «%s» делается на доспехе' % (of, rid))
    if not weapon_fits(refs, of, armors):
        raise ItemRefError('--of «%s» — «%s» делается на одном из: %s'
                       % (of, rid, ', '.join(_bases(refs, armors, fits))))


def _weapon_fits(refs, ammo):
    """Годится ли запись снаряжения основой магического оружия: боеприпасы (место `ammo`) у магических боеприпасов,
    иначе оружие (`is_weapon`)."""
    def fits(x):
        return place_of(refs, {'name': x}) == 'ammo' if ammo else is_weapon(refs.records.get(x) or {})
    return fits


def _armor_fits(refs):
    """Годится ли запись снаряжения основой магического доспеха: доспех (место `armor`) со своим КД (`ac.base`)."""
    def fits(x):
        return place_of(refs, {'name': x}) == 'armor' and 'base' in (refs.build(x).get('ac') or {})
    return fits


def base_options(refs, rid):
    """
    Основы магического предмета `rid` — то же, что принимает `--of` (`item_ref`): `{'fixed': основа}` у предмета с одной
    (`base_item`); `{'choices': [основы]}` у оружия и боеприпасов (фильтр `magic_weapon.weapons`, без него — всё оружие)
    и доспеха без своего места (`base_armors`, без них — любой доспех) — по порядку `_bases`; иначе `{}` (основы нет:
    кольцо, зелье, обычная вещь). Окно «Добавить вещь» конструктора показывает их выбором.
    """
    b = refs.build(rid)
    if b.get('base_item'):
        return {'fixed': b['base_item']}
    kind = (refs.records.get(rid) or {}).get('magic_category')
    if kind == 'weapon':
        weapons = (b.get('magic_weapon') or {}).get('weapons')
        return {'choices': _bases(refs, weapons or {}, _weapon_fits(refs, _ammo(refs, weapons)))}
    if kind == 'armor' and not b.get('slot'):
        return {'choices': _bases(refs, b.get('base_armors') or {}, _armor_fits(refs))}
    return {}


# Запись «<общее>, +N» («Оружие, +1», «Доспех, +2»): на основе её вещь зовётся основой с бонусом — «Секира +1».
PLUS_RECORD = re.compile(r'^.+, (\+\d+)$')


def default_name(refs, rid, of=None, spell=None):
    """
    Название новой вещи по записи `rid`, основе `of` и заклинанию в ней `spell`, пока игрок не назвал свою (окно
    «Добавить вещь»): вещь с заклинанием внутри — «<основа разновидностей> (<заклинание>)»: «Свиток заклинания
    (Огненный шар)» (по названию свиток находит `dm char spellbook --scroll` у строки без `ref.spell`); запись
    «<общее>, +N» на основе — «Секира +1»; прочая на основе — «Доспех моряка (Кольчуга)», у записи со скобкой в конце —
    в ту же скобку: «Доспех сопротивления (кислота; Стёганый доспех)»; без основы — сама запись. Основа-связка — без
    числа штук (`BUNDLE`): «Стрелы +1», «Стрела убийства (Стрелы)».
    """
    if spell:
        return '%s (%s)' % ((refs.records.get(rid) or {}).get('base') or rid, spell)
    if not of:
        return rid
    of = BUNDLE.sub('', of)
    m = PLUS_RECORD.match(rid)
    if m:
        return '%s %s' % (of, m.group(1))
    return '%s; %s)' % (rid[:-1], of) if rid.endswith(')') else '%s (%s)' % (rid, of)


def new_item(refs, name, rid=None, of=None, text=None, quest=False, stock=None, spell=None, books=None, about_too=False,
             count=1, record=None):
    """
    Новая строка снаряжения листа: название `name` (ключ строки, без числа) из `count` штук (`stackcount.with_count`;
    хвост числа во вводе разбирает вызывающий — `stackcount.typed_count`), ссылка на запись `rid` с основой `of`,
    запасом при находке `stock` и заклинанием внутри `spell` (книги `books` — `item_spell`) (`item_ref`; отказ —
    `ItemRefError`), описание — `text` или, без него, текст записи; `about_too` — своё, за ним с новой строки
    текст записи (галка окна «Добавить вещь»); сюжетная — `quest`; своя запись — `record` (поле `itemrecord.RECORD`:
    у вещи без ссылки — своя, со ссылкой — добавка; негодная — отказ причинами `ownform.own_faults`). Ссылка
    стоит до сложения: она в ключе стопки (`slots.stack_key`). Инструмент (`tools.json`, основы нет) — ссылкой на
    свою запись, как его кладёт стартовый набор. → (строка, описание записи — пусто без `rid`). Её зовёт `new_items`
    — одна на `dm char item --add` и окно «Добавить вещь» конструктора.
    """
    for named, flag, what in ((stock_named(stock), '--stock', 'запаса при находке'), (spell, '--spell', 'заклинания')):
        if named and not rid:
            raise ItemRefError('«%s» — без записи справочника %s нет: `%s` лишний'
                               % (item_words(with_count({}, name, count)), what, flag))
    if rid and refs.file.get(rid) == TOOLS_FILE and not of:
        item_stock(refs, rid, stock)
        item_spell(refs, rid, spell, books)
        ref, about, tables = {'id': rid}, record_text(refs, rid), []
    else:
        ref, about, tables = item_ref(refs, rid, of, stock, spell, books) if rid else (None, '', [])
    words = '%s\n%s' % (text, about) if text and about and about_too else text or about
    row = with_count(dict({'text': words}, **({'quest': True} if quest else {}),
                          **({'ref': ref} if ref else {}), **({'tables': tables} if tables else {}),
                          **({RECORD: record} if record is not None else {})), name, count)
    faults = own_faults(refs, row)
    if faults:
        raise ItemRefError('; '.join(faults))
    return row, about


def kit_command(rid):
    """Команда, которой набор снаряжения `rid` ложится своими вещами, — для отказов (`page_text` её снимает)."""
    return '`--add "%s" --ref "%s"`' % (rid, rid)


def new_items(refs, name, rid=None, of=None, text=None, quest=False, stock=None, spell=None, books=None, about_too=False,
              count=1, record=None):
    """
    Новые строки снаряжения по `new_item` → (строки, описание записи, набор ли); `name` — без числа, сколько — `count`.
    Набор снаряжения (`rid` — запись с
    `build.contents`, `slots.kit_contents`) — не вещь: его вещи, каждая своей строкой со своей записью, числом из
    состава, умноженным на `count` («Набор путешественника» ×2 — 20 факелов); описание — пусто. Отказы набору:
    основа, свой текст, «сюжетная», запас, заклинание и своя запись `record` (они у вещи, а не у пачки вещей); название не набора («Рюкзак» со ссылкой на набор
    положил бы весь набор молча); название набора без ссылки (своя вещь под ним снова стала бы набором строкой).
    Прочее — одна строка `new_item`. Одна на `dm char item --add` и окно «Добавить вещь» конструктора; тексты отказов
    — с флагами движка, страница переводит их `page_text`.
    """
    parts = kit_contents(refs, rid) if rid else []
    stem = base_name(refs, name=name)
    if not rid and kit_contents(refs, stem):
        raise ItemRefError('«%s» — набор снаряжения, а не вещь: своими вещами он ложится по ссылке на запись (%s)'
                           % (stem, kit_command(stem)))
    if not parts:
        row, about = new_item(refs, name, rid, of, text, quest, stock, spell, books, about_too, count, record)
        return [row], about, False
    # основа — первой: с ней окно «Добавить вещь» зовёт набор по записи и основе (`default_name`), не его названием
    # названо ли — явно у каждого: `0 in (None, False, '')` истинно (0 == False), запас 0 потерялся бы молча
    extra = [w for w, named in (('`--of`', of not in (None, '')), ('`--text`', text not in (None, '')),
                                ('`--quest`', quest is True), ('`--stock`', stock_named(stock)),
                                ('`--spell`', spell not in (None, '')), ('поля своей вещи', record is not None))
             if named]
    if extra:
        raise ItemRefError('«%s» — набор снаряжения: %s — у вещи, а не у набора; положи набор без них (%s) и правь '
                           'его вещи' % (rid, ', '.join(extra), kit_command(rid)))
    if stem != rid:
        raise ItemRefError('«%s» — не название набора «%s»: набор кладётся под своим названием (%s), «×N» — сколько '
                           'наборов' % (stem, rid, kit_command(rid)))
    parts = kit_contents(refs, rid, count)
    return [new_item(refs, x, x, count=k)[0] for x, k in parts], '', True


def _ammo(refs, weapons):
    """
    Фильтр оружия `weapons` магического предмета — на боеприпасах: все вещи его `ids` (категории
    раскрываются: «Боеприпасы» — стрелы, болты, снаряды, иглы) стоят на месте `ammo`.
    """
    ids = refs.expand('equipment', (weapons or {}).get('ids') or [])
    return bool(ids) and all(place_of(refs, {'name': x}) == 'ammo' for x in ids)


def _bases(refs, bases, fits):
    """
    Основы под фильтр `bases` для подсказки, оружия и доспехов: из его `ids` по их порядку (категории
    раскрываются), без `ids` — всё, что годится (`fits`), из справочника по порядку файла.
    """
    candidates = refs.expand('equipment', bases['ids']) if bases.get('ids') else \
        [x for x in refs.records if refs.file[x] == 'equipment']
    return [x for x in candidates if fits(x) and weapon_fits(refs, x, bases)]


def relinked_ref(refs, x, rid, of, stock=None, spell=None):
    """
    Ссылка внесённой вещи листа `x` на запись `rid` (`dm char item "<вещь>" --ref`): `item_ref` всех книг; у строки
    со своей записью или добавкой (`itemrecord.RECORD`) — ещё и годность строки с новой ссылкой (`ownform.own_faults`:
    своя запись со ссылкой — только добавка того, чего у новой записи нет), иначе отказ `ItemRefError` с путём: убрать
    и положить заново. Без сторожа лист листа без рецепта сохранился бы с негодной записью молча.
    """
    ref, about, tables = item_ref(refs, rid, of, stock, spell)
    faults = own_faults(refs, dict(x, ref=ref))
    if faults:
        raise ItemRefError('%s. Механика строки с записью «%s» не сходится — убери вещь (`--remove`) и положи заново: '
                           '`--add … --ref`, место и фокусировку, которых у записи нет, — `--slot`, `--focus`'
                           % ('; '.join(faults), rid))
    return ref, about, tables


def item_ref(refs, rid, of, stock=None, spell=None, books=None):
    """
    Ссылка вещи на запись справочника (`--ref "<запись>" [--of "<основа>"] [--spell "<заклинание>"]`): запись
    снаряжения или магического предмета; у записи-основы разновидностей («Доспех, +1, +2 или
    +3», «Пояс силы великана») — отказ, нужна разновидность: записи с полем `base` (у обычного
    «Зелья лечения» — «Зелье лечения (обычное)»); основа, записанная в
    предмете (`base_item`: «Эльфийская кольчуга» — кольчужная рубаха, «Щит, +1» — щит, посох —
    боевой посох), — единственная, `--of` может назвать только её; у предмета «на любой
    основе» («Доспех, +1») — `--of`, доспех справочника снаряжения; основа магического оружия и
    магических боеприпасов — `_weapon_base`, доспеха — `_armor_base`. Оружие это или нет — по виду записи `magic_category`.
    Набор снаряжения (`slots.kit_contents`) — отказ: он не вещь, ложится своими вещами (`new_items`). Запас, который
    задаёт мастер при находке (`stock`, `item_stock`), — `ref.stock`; у вещи с таким запасом без него — отказ.
    Заклинание, записанное в вещь (`spell`, книги `books` — `item_spell`), — `ref.spell`; у свитка и татуировки
    заклинания без него — отказ.
    → `({id, of?, stock?, spell?}, описание, таблицы)`: описание вещи для строки снаряжения (`slots.record_text`); таблицы записи
    (`Refs.tables`: у разновидности магического предмета — только свои).
    """
    if refs.file.get(rid) not in GEAR_FILES:
        raise ItemRefError('«%s» — нет такой вещи в справочниках снаряжения и магических предметов' % rid)
    if kit_contents(refs, rid):
        raise ItemRefError('«%s» — набор снаряжения, а не вещь: ссылкой на него строка не станет; в снаряжение он '
                           'кладётся своими вещами (%s)' % (rid, kit_command(rid)))
    variants = [x for x, rec in refs.records.items()
                if refs.file.get(x) in GEAR_FILES and rec.get('base') == rid]
    if variants:
        raise ItemRefError('«%s» — основа разновидностей, назови одну: %s' % (rid, ', '.join(variants)))
    base = refs.build(rid).get('base_item')
    if of and refs.file.get(of) != 'equipment':
        raise ItemRefError('--of «%s» — нет такой вещи в справочнике снаряжения' % of)
    kind = (refs.records.get(rid) or {}).get('magic_category')
    if kind == 'weapon':
        _weapon_base(refs, rid, of, base)
    elif base:
        if of and of != base:
            raise ItemRefError('«%s» — только на «%s», другой основы нет' % (rid, base))
    else:
        _armor_base(refs, rid, of, kind)
    ref = {'id': rid}
    if of and of != base:
        ref['of'] = of
    found = item_stock(refs, rid, stock)
    if found is not None:
        ref['stock'] = found
    spell = item_spell(refs, rid, spell, books)
    if spell:
        ref['spell'] = spell
    return ref, record_text(refs, rid, ref.get('of')), refs.tables(rid)


def held_spell_level(refs, rid):
    """Уровень заклинания, записанного в вещь `rid` (`held_spell_level` разновидностей «Свитка заклинания» и
    «Татуировки заклинания»; не `spell_level` — запись с ним заклинание, `mechanics.is_spell`), числом: 0 — заговор;
    вещь без заклинания внутри — None."""
    level = (refs.records.get(rid) or {}).get('held_spell_level') if refs.file.get(rid) in GEAR_FILES else None
    return None if level is None else int(level)


def spell_options(refs, rid, books=None):
    """
    Заклинания, которые можно записать в вещь `rid` (DMG «Свиток заклинания», TCE «Татуировка заклинания»: одно
    заклинание любого класса, его уровень — уровень вещи `held_spell_level`; заклинание выше или ниже своего уровня
    книги в вещь не пишут), из книг рецепта `books` (`Refs.hidden`; None — всех книг: `dm char item`), по имени
    (`common.key`). Вещь без заклинания внутри — []. Одно правило у проверки `item_spell` и окна «Добавить вещь»
    (`catalog.texts`).
    """
    level = held_spell_level(refs, rid)
    if level is None:
        return []
    schools = held_spell_schools(refs, rid)
    return sorted((x for x, rec in refs.records.items()
                   if refs.file.get(x) == 'spells' and int(rec.get('spell_level') or 0) == level
                   and (not schools or rec.get('school') in schools)
                   and not (books is not None and refs.hidden(x, books))), key=key)


def held_spell_schools(refs, rid):
    """
    Школы заклинания, которое пишут в вещь `rid` (`build.spells.spells[]` с `held_spell` и `schools`: «Зачарованное
    оружие» 2024 — пять школ, «Зачарованный доспех» — ограждение и иллюзия): коды `form.schools`; любая школа — пусто.
    """
    held = [x for x in (item_spell_build(refs, rid) or {}).get('spells') or [] if x.get('held_spell')]
    return {s for x in held for s in x.get('schools') or []}


def _held_words(level):
    """Какое заклинание пишется в вещь уровня `level` — словами отказа: «заговор», «заклинание 3 уровня»."""
    return 'заговор' if not level else 'заклинание %d уровня' % level


def item_spell(refs, rid, spell, books=None):
    """
    Заклинание `spell` вещи `rid` (`--spell`, окно «Добавить вещь») — `ref.spell` строки снаряжения: у вещи с
    заклинанием внутри (`held_spell_level`) — обязательно и из `spell_options` по книгам `books`; у прочих — None.
    Отказ (`ItemRefError`): не названо у такой вещи; названо у вещи без заклинания внутри; не заклинание справочника,
    не того уровня, не той школы (`held_spell_schools`: «Зачарованный доспех» 2024), книга не включена.
    """
    level = held_spell_level(refs, rid)
    spell = (spell or '').strip() or None
    if level is None:
        if spell:
            raise ItemRefError('«%s» — заклинания внутри у этой вещи нет: `--spell` лишний' % rid)
        return None
    if not spell:
        raise ItemRefError('«%s» — назови заклинание, записанное в вещь (%s): `--spell "<заклинание>"`'
                           % (rid, _held_words(level)))
    if spell in spell_options(refs, rid, books):
        return spell
    rec = refs.records.get(spell) if refs.file.get(spell) == 'spells' else None
    if rec is None:
        raise ItemRefError('--spell «%s» — нет такого заклинания в справочнике' % spell)
    own = int(rec.get('spell_level') or 0)
    if own != level:
        raise ItemRefError('«%s» — %s, а в «%s» пишется %s' % (spell, _held_words(own), rid, _held_words(level)))
    schools = held_spell_schools(refs, rid)
    if schools and rec.get('school') not in schools:
        raise ItemRefError('«%s» — школа «%s», а в «%s» пишутся заклинания школ: %s' % (
            spell, refs.label('spellcasting', ['schools'], rec.get('school')), rid,
            ', '.join(refs.label('spellcasting', ['schools'], s) for s in sorted(schools))))
    raise ItemRefError('«%s» — %s' % (spell, refs.hidden(spell, books)))


def stock_named(said):
    """Назван ли запас при находке (`--stock`, поле «запас»): не None, не пустая строка, не без видов; 0 — назван."""
    return bool(said) if isinstance(said, dict) else said is not None and str(said).strip() != ''


def stock_roll(refs, rid):
    """
    Бросок запаса при находке вещи `rid` (`build.found`) и его пределы (`dice.roll_bounds`) → `(бросок, меньше всего,
    больше всего)`: «1к8+1» — `('1к8+1', 2, 9)`; запаса при находке у вещи нет (ресурса с меткой `found`) — None;
    бросок не читается — отказ `ItemRefError`. Одно правило у `item_stock` и поля «запас» окна «Добавить вещь».
    """
    build = magic_build(refs, rid)
    if not found_resources(build):
        return None
    try:
        low, high = roll_bounds(build.get('found'))
    except RollError:
        raise ItemRefError('«%s» — бросок запаса записи не читается: «%s»' % (rid, build.get('found')))
    return build['found'], low, high


def item_stock(refs, rid, said):
    """
    Запас вещи `rid`, который мастер задал при находке (`--stock`; слово игрока 15.11: лист показывает заданное, а не
    наибольшее и не среднее): у её ресурса с меткой `found` (`slots.found_resources`) «всего» — число в пределах броска
    записи `build.found` («1к8+1» — 2–9, `dice.roll_bounds`); у нескольких помеченных ресурсов — по видам
    (`stock_by_kind`). → {id ресурса: число} — `ref.stock` строки снаряжения; запаса у вещи нет — None. Отказ
    (`ItemRefError`): запас есть, а не назван (пустая строка — тоже, `stock_named`; как назвать —
    `slots.stock_flag`) или вне броска; назван у вещи без запаса. Одно правило у `dm char item --add/--ref/--stock` и окна «Добавить вещь».
    """
    build = magic_build(refs, rid)
    found = found_resources(build)
    named = stock_named(said)
    if not found:
        if named:
            raise ItemRefError('«%s» — запас при находке у этой вещи не задают: `--stock` лишний' % rid)
        return None
    text, low, high = stock_roll(refs, rid)
    roll = '%s — от %d до %d' % (text, low, high)
    if not named:
        raise ItemRefError('«%s» — запас задаёт мастер при находке: назови его %s (%s)'
                           % (rid, stock_flag(build), roll))
    if len(found) > 1:
        return stock_by_kind(rid, found, said, roll, (low, high), stock_flag(build))
    n = str(said).strip()
    if not n.isdecimal() or not low <= int(n) <= high:
        raise ItemRefError('«%s» — запас «%s» не в пределах броска: %s' % (rid, said, roll))
    return {found[0]['id']: int(n)}


def stock_by_kind(rid, found, said, roll, bounds, flag):
    """
    Запас при находке по видам (`item_stock`: у вещи `rid` несколько ресурсов с меткой `found` — бусины Ожерелья
    молитвенных чёток): `said` — {вид: N} (страница) или пары «<вид>=<N>» через запятую (`--stock`:
    `common.named_numbers`, как `--temp` урона), вид — id ресурса или его имя (`slots.kind_label`), регистр не важен. →
    {id ресурса: N} только названных видов: не названный — без строки (бусин этого вида нет). Отказ (`ItemRefError`): не
    пары и не целые (голое число — тоже; как назвать — `flag`), вид не из `found`, вид дважды, N = 0 (вида нет — его не
    называют), сумма вне пределов броска `bounds` (`roll` — словами).
    """
    labels = {x['id']: kind_label(x) for x in found}
    kinds = {key.lower(): k for k, label in labels.items() for key in (k, label)}
    try:
        pairs = _kind_numbers(said, labels) if isinstance(said, dict) else named_numbers(str(said))
    except ValueError as e:
        raise ItemRefError('«%s» — запас по видам, а не «%s»: назови его %s (%s)' % (rid, e, flag, roll))
    out = {}
    for name, n in pairs:
        k = kinds.get(name.lower())
        if k is None:
            raise ItemRefError('«%s» — вида «%s» у вещи нет (виды: %s)' % (rid, name, ', '.join(labels.values())))
        if k in out:
            raise ItemRefError('«%s» — вид «%s» назван дважды' % (rid, labels[k]))
        if not n:
            raise ItemRefError('«%s» — у вида «%s» запас 0: вид, бусин которого нет, не называют' % (rid, labels[k]))
        out[k] = n
    if not bounds[0] <= sum(out.values()) <= bounds[1]:
        words = ', '.join('%s=%d' % (labels[k], n) for k, n in out.items())
        raise ItemRefError('«%s» — запас «%s» не в пределах броска: всего %d, а %s'
                           % (rid, words, sum(out.values()), roll))
    return out


def _kind_numbers(said, labels):
    """
    Запас по видам `said` ({вид: N}) — парами (вид, N), как `named_numbers`; N не целое от 0 — `ValueError` с именем
    вида (`labels` — {id: имя}).
    """
    for name, n in said.items():
        if type(n) is not int or n < 0:
            raise ValueError('%s=%s' % (labels.get(name, name), n))
    return list(said.items())


# Флаги движка в отказе набору снаряжения (`new_items`) — словами страницы (`page_text`).
PAGE_FLAGS = {'`--of`': 'основа', '`--text`': 'описание', '`--quest`': 'сюжетная',
              'назови его `--stock <N>`': 'назови его в поле «запас»', '`--stock`': 'запас',
              ': `--spell "<заклинание>"`': ' — кнопкой «Заклинание»', '`--spell` лишний': 'заклинание не задают',
              '`--spell`': 'заклинание',
              '--spell «': 'заклинание «'}


def page_text(text):
    """Отказ `ItemRefError` словами страницы, без флагов движка: «назови основу `--of "<оружие>"`» — «назови основу
    (оружие)», «--of «Кинжал» — …» — «основа «Кинжал» — …», «назови его `--stock <N>`» — «назови его в поле «запас»»,
    по видам (`--stock "<вид>=<N>, …"`) — «назови его в полях «запас»»; у набора снаряжения команда (`kit_command`)
    снимается, флаги — словами (`PAGE_FLAGS`, по порядку)."""
    text = re.sub(r' \(`--add "[^"]*" --ref "[^"]*"`\)', '', text)
    text = re.sub(r'назови его `--stock "[^"`]*"`', 'назови его в полях «запас»', text)
    for flag, word in PAGE_FLAGS.items():
        text = text.replace(flag, word)
    return re.sub(r' `--of "<([^>]*)>"`', r' (\1)', text).replace('--of «', 'основа «')


NEAREST_MAX = 3   # сколько ближайших записей называет подсказка
# Запись-связка: число штук в скобках в конце названия («Стрелы (20)»): «×N» строки со ссылкой на неё — N связок.
BUNDLE = re.compile(r' \(\d+\)$')


def nearest_records(refs, name):
    """
    Записи снаряжения и магических предметов, близкие к названию своей вещи `name` («Стрелы ×20» без ссылки), — для
    подсказки «такой записи нет, ближайшая — …»; название (без хвоста числа ввода и пометки места, `slots.base_name`) — запись или
    пусто — []. Ближе — запись, с которой начинается название по целому слову («Длинный меч деда» → «Длинный меч»,
    длинная первой); затем запись, где название — целые слова («Стрелы» → «Стрелы (20)», «Болты» → «Арбалетные болты
    (20)»), по порядку справочников. Не больше `NEAREST_MAX`. Одна на `dm char item --add` и окно «Добавить вещь».
    """
    stem = base_name(refs, name=typed_count(name)[0]).strip()
    if not stem or refs.file.get(stem) in GEAR_FILES:
        return []
    low = stem.lower()
    ids = [x for x in refs.records if refs.file.get(x) in GEAR_FILES]
    inside = sorted((x for x in ids if low.startswith(x.lower() + ' ')), key=len, reverse=True)
    words = [x for x in ids if (' %s ' % low) in ' %s ' % x.lower().replace('(', ' ').replace(',', ' ')]
    out = []
    for x in inside + words:
        if x not in out:
            out.append(x)
    return out[:NEAREST_MAX]
