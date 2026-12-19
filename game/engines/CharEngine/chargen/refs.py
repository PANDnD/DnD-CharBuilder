# -*- coding: utf-8 -*-
"""
Справочники для сборки: общие `system/reference/*.json` (редакции — `EDITIONS`: папка и книги; словари проекта — одни
на обе редакции, `dictionary_dir`), «что это» у подписей листа
`system/templates/sheet-terms.json` и бланк листа `system/templates/sheet/`, прочитанные один раз.

Ядро не знает правил — только где они лежат. Что даёт раса, класс или
предыстория, записано полем `build` в их записях; словарь этого поля —
раздел `build` справочника `mechanics`. Приключения ядру не нужно.
"""
import copy
import functools
import io
import json
import os
from dataclasses import dataclass

from . import ifform
from .books import TITLES, split as source_books
from .kinds import is_alignment


# Метка корня установки: файл в корне, общий для всех пакетов, — JSON раскладки {место: путь от корня через `/`}.
# Конструктор движок не импортирует — поиск и разбор метки у него свои (`install_above`, `layout_of`), копия движка:
# их одинаковость стережёт проверка разработки (`rootcopiescheck.py`).
MARKER = '.pandnd-root'
# Места раскладки, которые читает конструктор: метка без них — отказ при поиске корня.
NEEDS = ('system', 'adventures')


class NoInstallRoot(RuntimeError):
    """
    Метки корня установки нет ни в папке поиска, ни выше, или она не читается раскладкой. Не `OSError`: такой
    отказ любой `except OSError` по дороге переодел бы в чужую ошибку.
    """


def install_above(path):
    """Первая папка вверх от `path` (включая её), где лежит `MARKER`; нет до корня диска — None."""
    p = os.path.abspath(path)
    while True:
        if os.path.isfile(os.path.join(p, MARKER)):
            return p
        if os.path.dirname(p) == p:
            return None
        p = os.path.dirname(p)


def _relative(path):
    """Путь места в метке: непустая строка от корня через `/`, без `\\`, диска и `..`."""
    return (isinstance(path, str) and bool(path) and not path.startswith('/') and '\\' not in path
            and ':' not in path and '..' not in path.split('/'))


def layout_of(root, needs=()):
    """
    Раскладка дерева с корнем `root` из его метки: {место: путь от корня через `/`}. Метки нет, она не JSON-словарь
    относительных путей или в ней нет мест `needs` — `NoInstallRoot` с путём метки.
    """
    path = os.path.join(root, MARKER)
    try:
        with open(path, encoding='utf-8-sig') as f:
            layout = json.load(f)
    except (OSError, ValueError) as e:
        raise NoInstallRoot('метка корня установки не читается: %s: %s' % (path, e)) from None
    if not isinstance(layout, dict) or not all(_relative(p) for p in layout.values()):
        raise NoInstallRoot('метка корня установки — не словарь «место → путь от корня»: %s' % path)
    missing = [name for name in needs if name not in layout]
    if missing:
        raise NoInstallRoot('в метке корня установки %s нет мест: %s' % (path, ', '.join(missing)))
    return layout


@functools.cache
def install_root():
    """
    Корень установки — первая папка вверх от этого модуля с меткой `MARKER`; глубина вложенности
    пакета роли не играет. Нет метки или она не читается раскладкой с местами `NEEDS` — `NoInstallRoot`.
    Хозяин путей конструктора — этот модуль: остальные берут корень и папки установки у него. Ищется при
    первом обращении, один раз на процесс; импорт модуля путей не строит.
    """
    start = os.path.dirname(os.path.abspath(__file__))
    root = install_above(start)
    if root is None:
        raise NoInstallRoot('корень установки не найден: нет %s в %s и выше' % (MARKER, start))
    layout_of(root, NEEDS)
    return root


@functools.cache
def install_layout():
    """Раскладка установки из её метки (`layout_of`), один раз на процесс."""
    return layout_of(install_root(), NEEDS)


def installed(name, *parts):
    """Путь места `name` раскладки (`NEEDS`) в установке и `parts` внутри него."""
    return os.path.join(install_root(), *install_layout()[name].split('/'), *parts)


@dataclass(frozen=True)
class Edition:
    """
    Редакция правил для сборки героя: `dir` — папка её справочников в `system/`; `default_books` — книги рецепта без
    поля `books`; `books` — коды книг, которые можно выбрать в конструкторе (подмножество `books.TITLES`), по году
    выхода: книга попадает сюда, когда сделаны все её шаги (`PLAN.md`); `by_book` — справочники, записи которых видны по
    книгам рецепта (`Refs.books`); у остальных книга не проверяется. `hero_sources` — записи правил создания персонажа,
    которые сборка берёт источником каждого героя сразу после предыстории (2024: «Языки персонажа» — Всеобщий и два на
    выбор; в 2014 языки дают раса и предыстория).
    Правила листа, которые у редакций разные, а в данных их не выразить (у 2014 — по умолчанию):
    `shield_needs_training` — щит без владения не даёт КД и штрафов брони нет (2024; в 2014 — бонус КД и штрафы
    «Доспеха без владения»; `sheet_gear._ac_options`); `tool_skill_advantage` — проверка инструментом, которым владеет
    герой, с навыком, которым он тоже владеет, — с Преимуществом (2024, «Умение в инструментах»; пометка строки
    инструмента — `ownedline.tool_rows`); `light_any_weapon` — атака второй рукой «Лёгким» любым оружием, и
    дальнобойным (2024: «Ручной арбалет»; в 2014 — только рукопашным; `sheet_attacks._offhand_ok`).
    `item_spell_proficiency` — заклинание вещи у героя без заклинательства — с бонусом мастерства (DMG 2024; в 2014 — без
    него, СЛ 8 и атака +0, `sheet_spell_numbers._numbers`). `consumed_material_kept` — исчезающий при накладывании
    материальный компонент фокусировка и мешочек не заменяют (2024, «Компоненты»; в 2014 — только материал со стоимостью;
    `castparts.material_replaced`).
    """
    dir: str
    default_books: tuple
    books: tuple
    by_book: tuple
    hero_sources: tuple = ()
    shield_needs_training: bool = False
    tool_skill_advantage: bool = False
    light_any_weapon: bool = False
    item_spell_proficiency: bool = False
    consumed_material_kept: bool = False


# Редакции правил — хозяин имён и книг редакций: папки, книги рецепта по умолчанию и на выбор, справочники по книгам.
# Движок (`roots.REFERENCE`) пока читает только 2014; 2024 — конструктор (`Refs(edition='2024')`) и проверки разработки.
EDITIONS = {
    '2014': Edition('reference', ('PHB',), ('PHB', 'POTA', 'VGM', 'TTP', 'XGE', 'TCE', 'MToF'),
                    ('classes', 'feats', 'races', 'spells')),
    # магические предметы (DMG24) и языки (MM24) — как у 2014, без книги: их книги не выбирают (слово игрока 08.12)
    '2024': Edition('reference-2024', ('PHB24',), ('PHB24',),
                    ('classes', 'feats', 'races', 'spells', 'equipment', 'tools'),
                    ('Языки персонажа',), shield_needs_training=True, tool_skill_advantage=True,
                    light_any_weapon=True, item_spell_proficiency=True, consumed_material_kept=True),
}
# Редакция рецепта без поля `edition` и справочников без названной редакции.
DEFAULT_EDITION = '2014'
# Папка справочников редакции в `system/` (`Edition.dir`): её читают проверки разработки и площадка тестов.
EDITION_DIRS = {k: e.dir for k, e in EDITIONS.items()}


def book_edition(code):
    """
    Редакция книги `code`: та, чьи книги на выбор (`Edition.books`) его называют, кроме 2014; остальные коды — 2014
    (у неё и коды, которые не выбираются: DMG, FTD, коды приключений).
    """
    return next((k for k, e in EDITIONS.items() if k != DEFAULT_EDITION and code in e.books), DEFAULT_EDITION)


# Словари проекта — одни обеим редакциям: `Refs` берёт их из `dictionary_dir()`, а из папки редакции — только данные.
DICTIONARIES = ('calendar.json', 'mechanics.json', 'notes.json')


def reference_dir(edition=DEFAULT_EDITION):
    """Папка общих справочников редакции `edition` в `system` (имя — `EDITIONS`; по умолчанию 2014)."""
    return installed('system', EDITIONS[edition].dir)


def dictionary_dir():
    """Папка словарей проекта (`DICTIONARIES`) — пока среди справочников 2014."""
    return reference_dir()


def sheet_blank_dir():
    """Папка бланка листа `system/templates/sheet`."""
    return installed('system', 'templates', 'sheet')


def sheet_terms_file():
    """
    Справочник «что это» у подписей листа `system/templates/sheet-terms.json` (`sheet_terms`): формы справочника, но
    не в `system/reference` — канон движка (`dm get`, свод ведущего) его не читает, и не в бланке — `campaign` бланк
    копирует в каждое приключение.
    """
    return installed('system', 'templates', 'sheet-terms.json')


# Накладка подписей бланка листа у редакции, чьи слова на листе другие (2024: «Вид» вместо «Расы»), — файл в
# `system/templates`; у редакции без накладки бланк как есть. Форма — `Refs._overlaid`.
SHEET_OVERLAYS = {'2024': 'sheet-2024.json'}


def sheet_overlay_file(edition):
    """Накладка подписей бланка редакции `edition` (`SHEET_OVERLAYS`) или None — её нет."""
    name = SHEET_OVERLAYS.get(edition)
    return installed('system', 'templates', name) if name else None


def _overlaid(blank, overlay):
    """
    Подписи накладки `overlay` — в бланк `blank` ({блок: документ}) на месте: {блок: {id раздела: {title?, items?: {id
    строки: подпись `k`}}}}. Id разделов и строк те же, что у бланка (стол и движок читают лист по id); раздела или строки
    с таким id в бланке нет — `RefError`: накладка разошлась с бланком.
    """
    for block, sections in overlay.items():
        by_id = {s.get('id'): s for s in (blank.get(block) or {}).get('sections') or []}
        for sid, words in sections.items():
            if sid not in by_id:
                raise RefError('накладка бланка: в блоке %s нет раздела «%s»' % (block, sid))
            section = by_id[sid]
            if 'title' in words:
                section['title'] = words['title']
            rows = {x.get('id'): x for x in section.get('items') or []}
            for rid, k in (words.get('items') or {}).items():
                if rid not in rows:
                    raise RefError('накладка бланка: в разделе «%s» блока %s нет строки «%s»' % (sid, block, rid))
                rows[rid]['k'] = k


BLOCKS = ('meta', 'sheet', 'spells', 'traits', 'notes')
# Справочники, где таблица основы — таблица её разновидностей (строка на разновидность, бросок выбора),
# а своя строка уже в тексте разновидности («Зелье большого лечения»: 4к4 + 4): разновидность таблиц
# основы не берёт (`Refs.tables`). Хозяин — этот модуль.
VARIANT_ROW_FILES = ('magic-items',)
# Раздел справочных статей `tools.json`: это не инструменты, а ключа у статей нет.
TOOLS_GENERAL = 'general'
# Виды ключа словаря со списком значений (`values`): перечень общей формы (`of`) раскрывается в
# них. Хозяин — этот модуль: раскрытие, подписи для показа (`shown`) и проверки словаря движка.
VALUE_KINDS = ('value', 'values', 'values|ids', 'number|value')
# Виды ключа словаря, у которых бывает мера числа (`unit`: «фт»): показ пишет её после числа; место
# этого вида получает меру своей формы-перечня, если своей нет. Хозяин — этот модуль.
UNIT_KINDS = ('number', 'number|value')
# Правила объекта на его ключи: `one_of` — из этих ключей хотя бы один, `exclusive` — из этих не больше
# одного. Своё правило описания, без него — его основы `of` (формы или поля, `inherited_rule`). Хозяин —
# этот модуль: его берут раскрытие форм (`unfold`) и проверка словаря движка (`dmlib.mechanics`).
OBJECT_RULES = ('one_of', 'exclusive')
# Поля записи со словарём в справочнике mechanics — записи `<поле>.<ключ>`: `mech` — что применяет бой, `build` — что
# даёт сборка героя. Хозяин — этот модуль: его берут `Refs.dictionary`, словари движка (`dmlib.mechanics.dictionary`)
# и показ `lore`.
DICTIONARY_FIELDS = ('mech', 'build')
# Форма «когда восстанавливается» (`short`, `long`, `dawn`) в справочнике mechanics. Лист пишет код формы ключом
# `restore` ресурса и ячеек, подпись для показа — `restoreLabel`, при рассвете — и сколько восстанавливается
# (элемент `regain` с `when: dawn`; `restore_fields`). Хозяин — этот модуль.
RESTORE_FORM = 'form.restore'
REST_LONG = 'rest.long'           # длинный отдых: сколько костей хитов он возвращает (`build.regain`, `hitdice.hit_dice_row`)
REST_SHORT = 'rest.short'         # короткий отдых; у обоих — нижняя граница срока `min_duration` (`dm time`, `worldtime`)
CRIT_RULE = 'atk.nat-1-20'        # порог крита по книге — умолчание `build.crit` (лист `sheet_attacks`, бой `fight`)
REACH_RULE = 'atk.melee-reach'    # досягаемость рукопашной атаки по книге — `build.reach` (лист `sheet_attacks`, бой `attackwith`)
# Рассвет — код формы, у которого восполнение бывает только заменой (`build.regain` своей записи с этим `when`,
# `regain_replaces`; сверка `formcheck.regain_faults`): рассвет движка читает только её, бросок бросает он же; и только
# ему `dm char res --add --regain`.
REGAIN_RESTORE = 'dawn'
# «Не складывается» у героя нескольких классов (`build.no_stack`, правило — `mechanics.json`): `best` — одна запись
# ресурса того же `id`, запас по лучшему классу (`sources._join_no_stack`); `first` — умение только от класса, давшего его
# раньше (`nostack.no_stack_repeat`: сборка и справочник героя движка).
NO_STACK_BEST = 'best'
NO_STACK_FIRST = 'first'


class RefError(ValueError):
    """
    Справочники не читаются или в них нет нужного (повтор id, нет записи, поля, меры). Ошибка данных, как у соседей
    (`ItemRefError`, `StackError`): движок ловит её своим `store.DATA_ERRORS`, не импортируя ядро; сервер
    конструктора отвечает на неё 400 с текстом.
    """


# Записи правил, чьи числа читают и конструктор, и движок: пометка записи `code` (у `SIZES` — id) — здесь, рядом с их
# читателем `record_field`; id по пометке — `coded`, у `Refs` — `by_code`; движок берёт их через
# `dmlib.mechanics.chargen_module('refs')`.
COINS = 'coins'             # курс монет (equipment.json, поле `coins`): порядок, подписи, `in_change`
SIZES = 'size.categories'   # категории размера по порядку (rules-core.json, `mech.levels`): сторона, порядок
# основа свитков заклинаний (magic-items.json, `build.scroll_copy`): правило переписывания в книгу у строки снаряжения
# без своей записи — читает движок (`dm char spellbook --scroll`)
SPELL_SCROLL = 'spell_scroll'


def coded(records, code):
    """
    Id записи с пометкой `code` (ключ записи `code`, `doc.record`) среди пар `records` (id, запись). Нет такой или их
    несколько — `RefError`: правило без своей записи молча не считается, а пометка одна на установку.
    """
    found = [rid for rid, rec in records if isinstance(rec, dict) and rec.get('code') == code]
    if len(found) != 1:
        raise RefError('записи с кодом «%s» %s' % (code, ', '.join(found) and 'несколько: ' + ', '.join(found) or 'нет'))
    return found[0]


def record_field(rid, rec, path, keys=()):
    """
    Числа правила из данных — одно чтение для конструктора и движка: значение по пути `path` (ключи через точку:
    «coins», «mech.levels») записи `rec` с id `rid`; у объекта — с ключами `keys`. Нет записи (`rec` None), шага пути,
    значения (пусто — то же) или ключа — `RefError` с id записи и путём: правило без своих чисел молча не считается.
    Запись даёт читатель, и какая она — его дело: `Refs.field` — сырая запись общих справочников (без
    `inherited_build` и без слоя приключения), кошелёк движка (`dmlib.sheet.coin_rates`) — запись своего файла канона.
    """
    if rec is None:
        raise RefError('нет записи «%s»' % rid)
    value = rec
    for step in path.split('.'):
        value = value.get(step) if isinstance(value, dict) else None
    missing = [k for k in keys if k not in (value or {})]
    if value is None or value in ([], {}) or missing:
        raise RefError('у записи «%s» нет поля %s' % (rid, ', '.join('%s.%s' % (path, k) for k in missing) or path))
    return value


def coins_copper(coins, rates):
    """Сумма монетами (форма `coins`: {код монеты: сколько}) в медных по курсу `rates` — монетам записи курса
    (`COINS`, поле `coins`: `id`, `copper`). Неизвестный код — `RefError`."""
    rate = {c['id']: c['copper'] for c in rates}
    unknown = [k for k in coins if k not in rate]
    if unknown:
        raise RefError('монеты %s нет в записи курса (код %s)' % (', '.join(unknown), COINS))
    return sum(rate[k] * n for k, n in coins.items())


def in_change(copper, rates, top=None):
    """
    Медные монеты по номиналам сдачи, от крупных: [(сколько, подпись строчными)] — монеты записи курса `rates`
    (`COINS`, поле `coins`) без `in_change: false` (электрум в сдаче не называется) и не дороже `top` медных (цена
    данных — не крупнее своей монеты: «150 зм», а не «15 пм»); ноль — ноль самой мелкой монеты. Одно правило у
    кошелька движка (`dmlib.sheet.copper_as_words`, `copper_as_command`) и цены в листе (`copper_words`).
    """
    pieces, rest = [], int(copper)
    for c in reversed(rates):
        if c.get('in_change', True) and (top is None or c['copper'] <= top):
            n, rest = divmod(rest, c['copper'])
            if n:
                pieces.append((n, c['label'].lower()))
    return pieces or [(0, rates[0]['label'].lower())]


def copper_words(copper, rates, top=None):
    """Медные монеты словами по номиналам сдачи (`in_change`, `top` — самая дорогая монета в медных), от крупных:
    «31 зм 5 см» — как `price` справочника."""
    return ' '.join('%s %s' % x for x in in_change(copper, rates, top))


def coins_top(coins, rates):
    """Самая дорогая монета суммы монетами (форма `coins`) в медных — `top` её записи словами (`copper_words`); сумма
    из нулей — самая мелкая монета."""
    return max((c['copper'] for c in rates if coins.get(c['id'])), default=rates[0]['copper'])


def sheet_coin_row(coin, v):
    """Строка монеты листа {'id': код, 'k': подпись, 'name': название (подсказка при наведении), 'v': сколько} — по
    монете записи курса `coin` (`COINS`, поле `coins`). Одна форма строки для сборки листа и кошелька движка."""
    return {'id': coin['id'], 'k': coin['label'], 'name': coin['name'], 'v': v}


def sheet_coins(coins, rates):
    """Сумма монетами (форма `coins`) строками листа (`sheet_coin_row`) — по монетам записи курса `rates`, от младшей к
    старшей; не называемая в сдаче (`in_change: false` — электрум) — только когда она есть."""
    return [sheet_coin_row(c, coins.get(c['id'], 0)) for c in rates if c.get('in_change', True) or coins.get(c['id'])]


def load_json(path):
    with io.open(path, encoding='utf-8') as f:
        return json.load(f)


def unfolded_dictionary(records):
    """
    {id: запись} справочника mechanics → те же записи с общими формами на месте: формы —
    записи раздела `forms` (ключ `form`). Ключ со списком значений (`VALUE_KINDS`) с
    `of: "<форма>"` или списком форм получает их значения подряд (с `only` — только эти, с `plus` —
    свои после них, свой `values` — подписи поверх подписей формы; ключ вида `UNIT_KINDS` без своей меры
    числа `unit` — меру формы); ключ
    вида object или list с `of`, называющим форму, — её `keys` и свои поверх (`unfold`), а `of` в
    копии уходит (иначе его искали бы среди полей). Запись, где раскрывать нечего, — та же; где есть — копия: сами
    записи не меняются. Одна функция на всех читателей словаря: конструктор (`Refs`), движок
    (`mechanics.dictionary`), проверка снаряжения и тесты движка.
    """
    forms_ = forms(records)
    return {rid: unfold(rec, forms_) for rid, rec in records.items()}


def dictionary_of(records, field):
    """
    {поле: описание} словаря поля записи `field` (`mech`, `build`) среди записей словаря механики `records`
    ({id: запись}, формы раскрыты — `unfolded_dictionary`): записи с id `<field>.<поле>` и ключом `field` (код id, не
    тег: тег «поле механики» — для поиска), каждая — копией с `id` записи. Одна выборка и одна форма на всех:
    конструктор (`Refs.dictionary`), движок (`mechanics.dictionary`), `lore`.
    """
    head = field + '.'
    return {rec['field']: dict(rec, id=rid) for rid, rec in records.items()
            if rid.startswith(head) and rec.get('field')}


def expanded_first(rid, expanded, fallback):
    """
    Запись по id для показа и подписи условия: из словаря механики раскрытым (`expanded`, {id: запись}), иначе
    из своего хранилища читателя (`fallback(id)` — запись или None). Одно правило у движка
    (`mechanics._if_lookup`) и `lore` (`shown_lookup`).
    """
    found = expanded.get(rid)
    return found if found is not None else fallback(rid)


def costs(mech):
    """
    Затраты поля `mech` записи (`mech.cost` — объект или список) списком по порядку; затраты нет — пусто.
    Одна функция на всех читателей затрат: конструктор зовёт её сам, движок — через `dmlib.mechanics.costs`.
    """
    cost = (mech or {}).get('cost') or []
    return cost if isinstance(cost, list) else [cost]


# Значение вида скорости `build.speed` «равна ходьбе» (`walk`): со всеми прибавками и штрафами ходьбы, своя скорость
# вида числом, если больше, остаётся (`sheet._speeds`).
SPEED_AS_WALK = 'walk'


def speed_kinds(spec):
    """
    Виды скорости по порядку — {код: подпись}: ключи общей формы `form.speeds` — самой формы или раскрытой
    записи словаря `build.speed`, кроме её условия `if` (условие скорости вещи — не вид). Все читатели видов
    скорости — отсюда.
    """
    return {k: s.get('label', k) for k, s in (spec.get('keys') or {}).items() if s.get('kind') != 'if'}


def forms(records):
    """{имя формы: запись формы} — записи раздела `forms` среди `records` ({id: запись}), ключ `form`."""
    return {rec['form']: rec for rec in records.values() if isinstance(rec, dict) and rec.get('form')}


def foreign_codes(form, edition):
    """
    Коды перечня `form` (запись формы словаря) только другой редакции — их нет у записей редакции `edition` (ключ
    `EDITIONS`): `editions` формы — {редакция: [коды только её]}; код без пометки — общий обеим. Читатель перечня по
    редакции берёт `values` без них.
    """
    editions = form.get('editions') if isinstance(form.get('editions'), dict) else {}
    return {code for name, codes in editions.items() if name != edition and isinstance(codes, list) for code in codes}


def inherited_rule(spec, base, rule):
    """
    Правило объекта `rule` (`OBJECT_RULES`) описания `spec`: своё, без него — основы `base` (запись формы
    или поля, на которое ссылается `of`; None — основы нет); правила нет — [].
    """
    if rule in spec:
        return spec[rule] or []
    return (base or {}).get(rule) or []


def object_keys(spec, dictionary_):
    """
    Ключи объекта: другого поля того же словаря `dictionary_` (`of`) и свои (`keys`) поверх — свой ключ с тем же
    именем заменяет ключ поля целиком; ключи общей формы уже на месте — `of` на форму раскрыт в словаре
    по тому же правилу (`unfold`).
    """
    if spec.get('of'):
        return dict((dictionary_.get(spec['of']) or {}).get('keys') or {}, **(spec.get('keys') or {}))
    return spec.get('keys') or {}


def of_names(spec):
    """Имена форм, на которые ссылается `of` описания ключа: одно имя или список; `of` нет — []."""
    of = spec.get('of')
    return list(of) if isinstance(of, list) else [of] if of else []


def form_labels(form, spec, edition=None):
    """
    {код: подпись} формы-перечня `form` для места `spec`: `values` формы, а при `labels_key` места — строки ключа формы
    с этим именем («СИЛ» из `abbr` у `form.abilities`); кода без строки там нет или `labels_key` не строка — подпись
    из `values` (такое место называет проверка словаря, `mechcheck._labels_key_malformed`). С редакцией `edition` —
    поверх подписи `edition_values` формы для неё ({редакция: {код: подпись}}: у 2024 «принципиальный», а не
    «законный»); код там не из `values` или редакция не из `EDITIONS` — `RefError`: подпись молча не пропадает.
    Порядок и набор кодов — `values`.
    """
    key = spec.get('labels_key')
    labels = form.get(key) if isinstance(key, str) else None
    labels = dict(labels if isinstance(labels, dict) else {}, **(_edition_values(form).get(edition) or {}))
    return {code: labels.get(code, label) for code, label in form['values'].items()}


def _edition_values(form):
    """`edition_values` формы `form` ({редакция: {код: подпись}}, нет — {}), сверенный с `values` и `EDITIONS`."""
    own = form.get('edition_values') or {}
    wrong = ([name for name in own if name not in EDITIONS]
             + ['%s.%s' % (name, code) for name, labels in own.items() for code in labels if code not in form['values']])
    if wrong:
        raise RefError('edition_values формы %s: нет такой редакции или кода в values — %s'
                       % (form.get('form'), ', '.join(wrong)))
    return own


def unfold(spec, forms, _unfolding=()):
    """
    Описание ключа с раскрытым `of` формы, вглубь по `keys`; нечего раскрыть — то же описание.
    `forms` — {имя формы: запись формы}, сырые или уже раскрытые: раскрытое раскрывается в то же; годится и
    объект с `get(имя)`, который берёт форму, когда её спросят (`chargen.shown.labels`).
    У ключа со списком значений `of` бывает и списком форм — значения форм подряд (`only` — только
    эти, `plus` — свои после них); свой `values` при `of` — подписи поверх подписей формы: свой код
    заменяет подпись того же кода, набор кодов задают форма и `only`; порядок — коды своих подписей
    в их порядке, затем коды формы без своей подписи в порядке формы; мера числа формы (`unit`) —
    месту вида `UNIT_KINDS` без своей; `labels_key` — подписи формы не из `values`, а из её ключа с этим
    именем (`form_labels`: «МДР» из `abbr` у `form.abilities`). Объект с `of` на форму-перечень и `labels_key`
    («характеристики числами»: `build.asi`) — ключи-коды формы с подписями оттуда же и видом
    `keys_kind` у всех, свои `keys` поверх. У объекта или
    списка — ключи формы и свои: свой ключ с именем ключа формы заменяет его целиком; правила
    объекта (`OBJECT_RULES`: `one_of`, `exclusive`) — свои, без них — формы. Форма сама может стоять на другой форме (`of` у записи формы — только
    форма, иначе замечание проверки) — она раскрывается первой; круг форм (`_unfolding` — имена на пути) не раскрывается, его называет
    проверка словаря (`mechcheck`). Одна функция раскрытия: словарь (`unfolded_dictionary`) и подписи
    ключей записи для показа (`chargen.shown.labels`).
    """
    if not isinstance(spec, dict):
        return spec
    out = spec
    names = of_names(spec)
    value_forms = [forms.get(n) for n in names]
    form = value_forms[0] if len(value_forms) == 1 else None
    if names and spec.get('kind') in VALUE_KINDS \
            and all(f is not None and 'values' in f for f in value_forms):
        only = spec.get('only')
        values = {}
        for f in value_forms:
            values.update(form_labels(f, spec))
        values = dict({k: v for k, v in values.items() if only is None or k in only}, **(spec.get('plus') or {}))
        own = spec.get('values') or {}
        out = dict(spec, values=dict({k: v for k, v in own.items() if k in values},
                                     **{k: v for k, v in values.items() if k not in own}))
        # мера числа (`unit`) формы-перечня — месту вида с мерой (`UNIT_KINDS`), у которого своей нет
        unit = next((f['unit'] for f in value_forms if f.get('unit')), None)
        if unit and 'unit' not in spec and spec.get('kind') in UNIT_KINDS:
            out['unit'] = unit
    elif form is not None and spec.get('kind') == 'object' and spec.get('labels_key') and 'values' in form:
        # ключи объекта — коды формы-перечня, подписи — `labels_key`, вид у всех — `keys_kind`
        out = {k: v for k, v in spec.items() if k not in ('of', 'labels_key', 'keys_kind')}
        out['keys'] = dict({code: {'label': label, 'kind': spec.get('keys_kind')}
                            for code, label in form_labels(form, spec).items()},
                           **{k: unfold(ks, forms, _unfolding) for k, ks in (spec.get('keys') or {}).items()})
        return out
    elif form is not None and spec.get('kind') in ('object', 'list', 'object|list') \
            and names[0] not in _unfolding and ('keys' in form or form.get('of')):
        # ключи формы раскрыты вместе с ней (имя формы — на пути), свои — здесь
        form = unfold(form, forms, _unfolding + (names[0],))
        out = {k: v for k, v in spec.items() if k != 'of'}
        out['keys'] = dict(form.get('keys') or {}, **{k: unfold(ks, forms, _unfolding)
                                                      for k, ks in (spec.get('keys') or {}).items()})
        for rule in OBJECT_RULES:
            keys_ = inherited_rule(spec, form, rule)
            if keys_:
                out[rule] = keys_
        return out
    keys = out.get('keys')
    if isinstance(keys, dict):
        fresh = {k: unfold(ks, forms, _unfolding) for k, ks in keys.items()}
        if any(fresh[k] is not keys[k] for k in keys):
            out = dict(out, keys=fresh)
    return out


def record_inherited_build(rec, lookup, seen=()):
    """
    Поле `build` записи `rec` с наследованием основы — одно правило для конструктора (`Refs.build`), боя и сверок
    (`dmlib.recordmerge.record_build` по записи, `dmlib.mechanics.record_build` по id — тонкая над ней; здесь по id —
    `inherited_build`): разновидность с `build.inherit_base` (предыстория «Гладиатор» — «Артист»,
    «Меч ответа (Возразитель)» — «Меч ответа») берёт поля сборки основы (поле `base` записи, вглубь — так же),
    свои — вместо них. Без `inherit_base` основа не наследуется: `base` разновидности расы и прочих магических
    предметов только называет основу. Сборка — из самой записи: у записей справочников конструктора и тестовых `id`
    нет. `lookup(id)` — запись основы или None (бой — с записями приключения). Записи нет или `build` не словарь — пусто;
    основа, уже пройденная по цепочке (`seen`: на себя, A → B → A), не наследуется — своя сборка.
    """
    b = rec.get('build') if isinstance(rec, dict) else None
    if not isinstance(b, dict):
        return {}
    base = rec.get('base')
    if not (b.get('inherit_base') and isinstance(base, str) and base not in seen):
        return b
    return dict(record_inherited_build(lookup(base), lookup, seen + (base,)), **b)


def record_texts(rec, lookup, every_base=False, rid=None):
    """
    Текст записи `rec` с текстом основы — одно правило для строки снаряжения (`gearrow.magic_item_text`) и показа
    записи (`chargen.shown`): [(id основы или None у самой записи, текст), …] — свой текст, затем текст основы (поле
    `base`), вглубь — так же, пока звено наследует основу (`build.inherit_base`, как у `record_inherited_build`): свой
    текст разновидности называет только отличие, правила — у основы. `every_base` — по всем `base`, и без
    наследования (подсказка конструктора). `rid` — id самой записи (нет — её ключ `id`, если есть): ссылка на себя и
    цикл не печатают её текст основой. Звенья — `_base_texts`.
    """
    rec = rec if isinstance(rec, dict) else {}
    rid = rec.get('id') if rid is None else rid
    return _base_texts(rec, None, lookup, every_base, (rid,) if isinstance(rid, str) else ())


def _base_texts(rec, name, lookup, every_base, seen):
    """
    Звено цепочки `record_texts`: текст записи `rec` под id `name` (у самой записи — None), затем звенья её основы.
    Пустой текст пропускается; основы нет (`lookup(id)` — не запись) или она уже пройдена (`seen`) — цепочка кончается.
    """
    own = str(rec.get('text') or '').strip()
    out = [(name, own)] if own else []
    base = rec.get('base')
    if (every_base or (rec.get('build') or {}).get('inherit_base')) and isinstance(base, str) and base not in seen:
        found = lookup(base)
        if isinstance(found, dict):
            out += _base_texts(found, base, lookup, every_base, seen + (base,))
    return out


def inherited_build(rid, lookup):
    """`build` записи `rid` с наследованием основы (`record_inherited_build`); `lookup(id)` — запись или None."""
    return record_inherited_build(lookup(rid), lookup, (rid,))


def build_path(*steps):
    """
    Путь внутри `build` записи — одна запись для проверки и читателей: ключ через точку, номер в списке в скобках
    («build.mark_value[0].die_of» — `build_path('mark_value', 0, 'die_of')`).
    """
    return 'build' + ''.join('[%d]' % s if isinstance(s, int) else '.%s' % s for s in steps)


def regain_words(amount, set_to=False, up_to=False):
    """
    Сколько восполняет событие (`build.regain`) словами подписи: `set` — «становится 1», `up_to` (2024: восполнить до
    числа, если меньше) — «до 2», иначе «+4». Одна подпись у замены (`restore_fields`) и добавки
    (`chargen/sheet_resources._regain_entry`).
    """
    return 'становится %s' % amount if set_to else 'до %s' % amount if up_to else '+%s' % amount


# Подписи долей восполнения, которых ещё нет в форме `form.fraction`: долгий отдых 2024 — все кости (`fraction: full`,
# черновик `form.fraction.full`; `Refs.regain_amount_words`). Уходит, когда Е6 поставит `full` в форму с подписью.
DRAFT_FRACTIONS = {'full': 'все'}


def short_title(title):
    """
    Короткое имя по заголовку — до скобки и до второго названия через « / »: «Уклонение (Dodge)» → «Уклонение», «Засада /
    Спрятаться (Hide)» → «Засада», «Полуогр (Огрильон (Ogrillon))» → «Полуогр»; «Глухота/слепота» — одно название. Одно
    правило у листа (`Refs.short`) и боя (`dmlib.mechanics.short_name`).
    """
    return str(title).split(' (')[0].split(' / ')[0].strip()


def restore_fields(labels, code, regain=None, set_to=False):
    """
    Поля листа «когда восстанавливается» у ресурса и ячеек: {'restore': код формы `RESTORE_FORM`, 'restoreLabel': его
    подпись} — по коду решают отдых и рассвет движка, подпись показывают стол и `dm sheet`. `labels` — {код: подпись}
    формы; подписи нет — сам код. `regain` — замена (бросок или число: сколько возвращает это событие, а не всё): список
    `regain` строки с элементом `{when: <код>, amount[, set]}` (форма `build.regain`) и подпись — «1к6+1 на рассвете»,
    с `set_to` (остаток становится `amount`) — «длинный отдых: становится 1», иначе «длинный отдых: +2»; сколько словами
    — ещё и отдельно, `restoreAmount` («1к6+1», «становится 1», «+2»: стол пишет его рядом со значком срока). Одна
    функция у листа конструктора (`Refs.restore_fields`) и движка (`dmlib.mechanics.restore_fields`: `dm char res
    --add`). Кода нет (`None`: заряды магического предмета без восстановления) — {}: у строки нет ни кода, ни подписи,
    отдых и рассвет её не возвращают, как у ресурса `dm char res --add` без `--restore-on`.
    """
    if code is None:
        return {}
    label = labels.get(code, code)
    if regain is None:
        return {'restore': code, 'restoreLabel': label}
    entry = dict({'when': code, 'amount': regain}, **({'set': True} if set_to else {}))
    amount = str(regain) if code == REGAIN_RESTORE else regain_words(regain, set_to)
    shown = '%s %s' % (amount, label) if code == REGAIN_RESTORE else '%s: %s' % (label, amount)
    return {'restore': code, 'restoreLabel': shown, 'restoreAmount': amount, 'regain': [entry]}


class Refs:
    """
    Записи общих справочников по id, с тем, из какого файла каждая. Повтор id — в другом
    справочнике или в другом разделе того же — отказ `RefError` с обоими местами: молча
    взятая первая запись прятала бы вторую от сборки.
    """

    def __init__(self, root=None, blank=None, terms=None, dictionaries=None, *, edition=DEFAULT_EDITION, legacy=None):
        """`edition` — редакция справочников (`EDITIONS`): её папка, книги рецепта по умолчанию и на выбор, справочники
        по книгам. `legacy` — записи наследия прежней редакции (`chargen.legacy.Legacy`: книги 2014 у героя 2024; строит
        `legacy.legacy_refs`) — под своими файлом и разделом, id наследия — `self.legacy`, его книги —
        `self.legacy_books`, выборы рас, снятые сборкой вида, — `self.species_dropped`. `root` — папка справочников (данные; файлы словарей `DICTIONARIES` в ней не читаются), `dictionaries` —
        папка словарей, `blank` — папка бланка листа, `terms` — справочник «что это» листа; не даны — общие
        (`reference_dir(edition)`, `dictionary_dir`, `sheet_blank_dir`, `sheet_terms_file`). Порядок файлов — по имени,
        словари среди данных: у справочников 2014 (папка данных и словарей одна) — тот же, что у папки целиком.
        `edition` — только по имени, последним: движок зовёт `Refs(root, blank, …)` позиционно (`mechanics.chargen_builder`)."""
        self.edition = edition
        self.edition_rules = EDITIONS[edition]
        root = reference_dir(edition) if root is None else root
        dictionaries = dictionary_dir() if dictionaries is None else dictionaries
        blank = sheet_blank_dir() if blank is None else blank
        terms = sheet_terms_file() if terms is None else terms
        self.records = {}      # id → запись
        self.file = {}         # id → имя справочника без .json
        self.section = {}      # id → раздел
        self.codes = {}        # пометка `code` → id (`by_code`)
        self.titles = {}       # (справочник, раздел) → заголовок раздела
        self.members = {}      # (справочник, category) → [id] по порядку файла
        self.fields = {}       # справочник → его словарь полей `fields` (подписи — `shown.labels`)
        data = [name for name in os.listdir(root) if name.endswith('.json') and name not in DICTIONARIES]
        files = [os.path.join(dictionaries if name in DICTIONARIES else root, name)
                 for name in sorted(data + list(DICTIONARIES))] + [terms]
        for path in files:
            name = os.path.basename(path)
            ref = name[:-5]
            doc = load_json(path)
            if not isinstance(doc.get('sections'), dict):
                raise RefError('справочник %s: нет разделов `sections`' % name)
            self.fields[ref] = doc.get('fields') or {}
            for sid, sec in doc['sections'].items():
                self.titles[ref, sid] = sec.get('title') or sid
                for rid, rec in (sec.get('records') or {}).items():
                    if isinstance(rec, dict):
                        self._take(ref, sid, rid, rec)
        self.legacy = set()        # id записей наследия (`legacy`)
        self.legacy_books = legacy.books if legacy else ()
        self.species_dropped = dict(legacy.dropped) if legacy else {}   # id расы наследия → снятые выборы вида
        for ref, sid, rid, rec in legacy.records if legacy else ():
            self.titles.setdefault((ref, sid), legacy.titles.get((ref, sid)) or sid)
            self._take(ref, sid, rid, rec)
            self.legacy.add(rid)
        # Словарь — со списками значений общих форм уже на месте: его читают по `dictionary(field)`
        # и `label(…, field)`.
        self.records.update(unfolded_dictionary({rid: rec for rid, rec in self.records.items()
                                             if self.file[rid] == 'mechanics'}))
        self.blank = {b: load_json(os.path.join(blank, b + '.json')) for b in BLOCKS}
        overlay = sheet_overlay_file(edition)
        if overlay:
            _overlaid(self.blank, load_json(overlay))
        self._dictionaries = {}
        self._givers = None    # вариант выбора умения → [(запись, уровень класса)] (`feature_givers`)

    def _take(self, ref, sid, rid, rec):
        """Запись `rec` с id `rid` справочника `ref`, раздела `sid` — в указатели; повтор id или кода — `RefError`."""
        if rid in self.records:
            raise RefError('id «%s» дважды: %s (раздел «%s») и %s (раздел «%s»)'
                           % (rid, self.file[rid], self.section[rid], ref, sid))
        self.records[rid] = rec
        self.file[rid] = ref
        self.section[rid] = sid
        if rec.get('code'):
            if rec['code'] in self.codes:
                raise RefError('код «%s» дважды: %s и %s' % (rec['code'], self.codes[rec['code']], rid))
            self.codes[rec['code']] = rid
        cat = rec.get('category')
        if cat:
            self.members.setdefault((ref, cat), []).append(rid)

    def by_code(self, code):
        """Id записи с пометкой `code` (`coded`); нет — `RefError`."""
        if code not in self.codes:
            raise RefError('записи с кодом «%s» нет' % code)
        return self.codes[code]

    def section_title(self, rid):
        """Заголовок раздела записи `rid` (`title`; нет — id раздела); id раздела — код, его не показывают."""
        return self.titles.get((self.file.get(rid), self.section.get(rid)))

    def get(self, rid, ref=None):
        """Запись по id; с `ref` — только из этого справочника."""
        if rid not in self.records or (ref and self.file[rid] != ref):
            raise RefError('нет записи «%s»%s' % (rid, ' в справочнике %s' % ref if ref else ''))
        return self.records[rid]

    def field(self, rid, key, keys=()):
        """Поле `key` (путь через точку) записи `rid` — числа правила, которые код берёт из данных (курс монет,
        грузоподъёмность); у объекта — с ключами `keys`. Читает `record_field` по сырой записи общих справочников:
        без наследования основы (`build` — тоже как записан) и без слоя приключения. Нет записи, поля или ключа —
        `RefError` с id записи и путём."""
        return record_field(rid, self.get(rid), key, keys)

    @property
    def default_books(self):
        """Книги рецепта своей редакции без поля `books` (`Edition.default_books`), списком."""
        return list(self.edition_rules.default_books)

    @property
    def selectable(self):
        """Книги своей редакции, которые можно выбрать в конструкторе: {код: название} (`Edition.books`, `TITLES`)."""
        return {k: TITLES[k] for k in self.edition_rules.books}

    def books(self, rid):
        """
        Книги записи из её `source` («TTP, XGE» — две; разрезка — `books.split`); у записи справочника не из
        `by_book` своей редакции (`Edition.by_book`) — пусто: книга не проверяется. У записи наследия (`legacy`) книга
        проверяется всегда, и у существа: она видна только с открытой книгой.
        """
        if self.file.get(rid) not in self.edition_rules.by_book and rid not in self.legacy:
            return []
        return source_books(self.records[rid].get('source'))

    def hidden(self, rid, books):
        """
        Почему запись не видна при книгах рецепта `books` — ни одна её книга не включена;
        видна — ''. Текст — продолжение ошибки сборки: «раса: «Табакси» — запись из книги VGM, …».
        """
        own = self.books(rid)
        if not own or any(x in books for x in own):
            return ''
        return 'запись из книги %s, книга не включена в рецепт' % ', '.join(own)

    def build(self, rid):
        """
        Поле `build` записи с наследованием основы (`inherited_build`: разновидность с
        `build.inherit_base` — поля основы, свои вместо них; без него — своя сборка).
        """
        return inherited_build(rid, self.records.get)

    def tables_owner(self, rid):
        """
        Id записи, чьи таблицы у записи `rid`: у разновидности без своих — основа (`base`): гладиатор — таблицы артиста;
        иначе сама. Разновидность справочника `VARIANT_ROW_FILES` таблиц основы не берёт: у «Зелья большого лечения»
        таблицы «Зелья лечения» нет, его строка — в тексте.
        """
        rec = self.records.get(rid) or {}
        from_base = not rec.get('tables') and rec.get('base') and self.file.get(rid) not in VARIANT_ROW_FILES
        return rec['base'] if from_base else rid

    def tables(self, rid):
        """
        Таблицы записи (`tables` её или основы — `tables_owner`), копией: лист не делит данные со справочником. Нет
        таблиц — пустой список.
        """
        rec = self.records.get(self.tables_owner(rid)) or {}
        return copy.deepcopy(rec.get('tables') or [])

    def tables_field(self, rid):
        """Поле строки листа: {'tables': таблицы записи (`tables`)}; таблиц нет — пусто, поля в строке нет."""
        tables = self.tables(rid)
        return {'tables': tables} if tables else {}

    def expand(self, ref, ids):
        """Категория («Инструменты ремесленников») раскрывается в свои записи."""
        out = []
        for rid in ids:
            for x in self.members.get((ref, rid)) or [rid]:
                if x not in out:
                    out.append(x)
        return out

    def proficiency_ids(self, rid, rec=None):
        """
        Id, владение любым из которых — владение вещью `rid`: она сама и её категория
        (`category` записи: «Длинный меч» — и «Воинским рукопашным оружием»). `rec` — запись вещи, когда её нет в
        справочниках (своя вещь листа, `itemrecord.counted_record`: владение — по группе); без неё — запись `rid`.
        Одно правило для листа (`_is_proficient`), требований (`_was_proficient`) и выбора оружия.
        """
        cat = (rec if rec is not None else self.records.get(rid) or {}).get('category')
        return [rid, cat] if cat else [rid]

    def where(self, ref, fields=None):
        """[(id, запись)] справочника, у которых поля равны словарю `fields` {ключ: значение},
        по порядку файла. Без словаря — все записи справочника."""
        fields = fields or {}
        return [(rid, rec) for rid, rec in self.records.items()
                if self.file[rid] == ref and all(rec.get(k) == v for k, v in fields.items())]

    def alignments(self):
        """[(id, запись)] мировоззрений справочника предысторий (`is_alignment`), по порядку файла. Одно правило
        на сборку (`_alignment_ok`, ошибка рецепта в `_check_ideal`) и список страницы конструктора."""
        return [(rid, rec) for rid, rec in self.where('backgrounds') if is_alignment(rec)]

    def title(self, rid):
        rec = self.records.get(rid) or {}
        return rec.get('title') or rid

    def short(self, rid):
        """Короткое имя записи (`short_title` заголовка): «Атлетика (Сила)» → «Атлетика»."""
        return short_title(self.title(rid))

    def dictionary(self, field='build'):
        """
        {поле: описание} — словарь поля записи `field` (`DICTIONARY_FIELDS`, `dictionary_of`): записи `build.*` и
        `mech.*` справочника mechanics; общие формы в описаниях раскрыты. Один раз на
        поле, как `dmlib.mechanics.dictionary`.
        """
        if field not in self._dictionaries:
            self._dictionaries[field] = dictionary_of({rid: rec for rid, rec in self.records.items()
                                                       if self.file[rid] == 'mechanics'}, field)
        return self._dictionaries[field]

    def feature_givers(self, rid):
        """
        [(запись, уровень класса)] — чьим выбором умения (`build.choices[].classes`) записи класса дан вариант `rid`
        и с какого уровня её класса: `level` выбора (строки «с уровня N» — `level` строки), без него — `level`
        записи («Договор цепи» — выбор «Предмета договора», 3-й). Записи без класса (черта «Адепт таинств») и без
        уровня не в счёт. Указатель строится при первом обращении, один раз на справочники.
        """
        if self._givers is None:
            self._givers = {}
            for giver, rec in self.records.items():
                if not rec.get('class'):
                    continue
                for ch in self.build(giver).get('choices') or []:
                    level = ch.get('level') or rec.get('level')
                    if level is None:
                        continue
                    for x in ch.get('classes') or []:
                        ids, n = (x['items'], max(level, x['level'])) if isinstance(x, dict) else ([x], level)
                        for y in self.expand('classes', ids):
                            self._givers.setdefault(y, []).append((giver, int(n)))
        return self._givers.get(rid, [])

    def if_words(self, cond):
        """Подпись условия `if` записи (`ifform.words`): признаки — подписями формы `form.if`
        словаря, id в значении — заголовком записи, `text` — дословно."""
        return ifform.words(cond, self.records.get)

    def restore_fields(self, code, regain=None, set_to=False):
        """
        Поля листа «когда восстанавливается» по коду формы `RESTORE_FORM` и замене `regain` (`set_to` — становится
        равным; `restore_fields`): {'restore', 'restoreLabel'[, 'restoreAmount', 'regain': [{'when', 'amount'
        [, 'set']}]]}; кода нет (`None`: заряды вещи без восстановления) — {}.
        """
        return restore_fields((self.records.get(RESTORE_FORM) or {}).get('values') or {}, code, regain, set_to)

    def regain_amount_words(self, x):
        """
        Сколько восполняет событие `x` (`build.regain`) словами подписи: доля всего запаса (`fraction`, не меньше `min`)
        — «половина, с округлением вниз, не меньше 1» (подписи словаря; доля черновика — `DRAFT_FRACTIONS`: «все»);
        иначе `regain_words` («+4», «становится 1», «до 2»). Одна подпись у строки костей хитов (`hitdice.hit_dice_row`) и
        добавки (`chargen/sheet_resources._regain_entry`).
        """
        if not x.get('fraction'):
            return regain_words(x['amount'], x.get('set'), x.get('up_to'))
        if x['fraction'] in DRAFT_FRACTIONS:
            return DRAFT_FRACTIONS[x['fraction']]
        return ', '.join([self.label('regain', ['fraction'], x['fraction'])] + (
            ['%s %s' % (self.field_key_label('regain', ['min']), x['min'])] if 'min' in x else []))

    def label(self, dict_key, path, value, field='build'):
        """
        Подпись значения ключа `path` поля `dict_key` словаря `field` (`dictionary`):
        label('weapon', ['damage', 'type'], 'slashing') → «рубящий», label('cost', ['type'], 'bonus',
        field='mech') → «бонусное действие»; подписи нет — само значение.
        """
        return (self._spec(dict_key, path, field).get('values') or {}).get(value, value)

    def field_key_label(self, dict_key, path, field='build'):
        """
        Подпись ключа `path` поля `dict_key` словаря `field` (`dictionary`): field_key_label('regain', ['empty']) → «если не
        осталось»; подписи нет — последний ключ пути. Не `shown.key_label`: та — подпись ключа записи справочника для
        показа (общие ключи и `fields` файла), эта — ключа внутри поля механики или сборки.
        """
        return self._spec(dict_key, path, field).get('label') or path[-1]

    def _spec(self, dict_key, path, field):
        """Описание ключа `path` поля `dict_key` словаря `field` (по `keys`); нет такого — {}."""
        spec = self.dictionary(field).get(dict_key) or {}
        for k in path:
            spec = (spec.get('keys') or {}).get(k) or {}
        return spec

    def measure(self, n, dict_key, path):
        """
        Число (или готовая строка чисел «80/320») с мерой `unit` ключа `path` поля `dict_key`:
        measure(60, 'senses', ['darkvision']) → «60 фт» (словарь сборки `build`); значение ключа «число или значение»
        (`number|value`) — его подписью: measure('walk', 'speed', ['climb']) → «равна ходьбе».
        Меры нет — `RefError`: путь неверен или мера не размечена.
        """
        spec = self._spec(dict_key, path, 'build')
        unit = spec.get('unit')
        if not unit:
            raise RefError('у ключа %s.%s сборки нет меры `unit`' % (dict_key, '.'.join(path)))
        if isinstance(n, str) and n in (spec.get('values') or {}):
            return spec['values'][n]
        return '%s %s' % (n, unit)
