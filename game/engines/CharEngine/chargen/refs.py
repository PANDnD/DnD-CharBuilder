# -*- coding: utf-8 -*-
"""
Справочники для сборки: общие `system/reference/*.json` и бланк листа
`system/templates/sheet/`, прочитанные один раз.

Ядро не знает правил — только где они лежат. Что даёт раса, класс или
предыстория, записано полем `build` в их записях; словарь этого поля —
раздел «сборка» справочника `mechanics`. Кампании ядру не нужно.
"""
import copy
import functools
import io
import json
import os
import re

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


def reference_dir():
    """Папка общих справочников `system/reference`."""
    return installed('system', 'reference')


def sheet_blank_dir():
    """Папка бланка листа `system/templates/sheet`."""
    return installed('system', 'templates', 'sheet')


БЛОКИ = ('meta', 'sheet', 'spells', 'traits', 'notes')
# Книги рецепта без поля `books`.
DEFAULT_BOOKS = ('PHB',)
# Книги, которые можно выбрать в конструкторе, по году выхода: книга попадает сюда, когда
# сделаны все её шаги (`PLAN.md`). Подмножество кодов хозяина `books.TITLES` с их названиями.
BOOKS = {k: TITLES[k] for k in ('PHB', 'VGM', 'TTP', 'XGE', 'TCE', 'MToF')}
# Справочники, записи которых видны по книгам рецепта; у остальных книга не проверяется.
BY_BOOK = ('classes', 'feats', 'races', 'spells')
# Справочники, где таблица основы — таблица её разновидностей (строка на разновидность, бросок выбора),
# а своя строка уже в тексте разновидности («Зелье большого лечения»: 4к4 + 4): разновидность таблиц
# основы не берёт (`Refs.tables`). Хозяин — этот модуль.
VARIANT_ROW_FILES = ('magic-items',)
# Раздел справочных статей `tools.json`: это не инструменты, а ключа у статей нет.
TOOLS_GENERAL = 'общее'
# Виды ключа словаря со списком значений (`values`): перечень общей формы (`of`) раскрывается в
# них. Хозяин — этот модуль: раскрытие, подписи для показа (`shown`) и проверки словаря движка.
VALUE_KINDS = ('value', 'values', 'values|ids', 'number|value')
# Виды ключа словаря, у которых бывает мера числа (`unit`: «фт»): показ пишет её после числа; место
# этого вида получает меру своей формы-перечня, если своей нет. Хозяин — этот модуль.
UNIT_KINDS = ('number', 'number|value')
# Правила объекта на его ключи: `one_of` — из этих ключей хотя бы один, `exclusive` — из этих не больше
# одного. Своё правило описания, без него — его основы `of` (формы или поля, `inherited_rule`). Хозяин —
# этот модуль: его берут раскрытие форм (`развернуть`) и проверка словаря движка (`dmlib.mechanics`).
OBJECT_RULES = ('one_of', 'exclusive')
# Словари полей записи в справочнике mechanics — по тегу записи: `mech` — раздел «поля» (что применяет
# бой), `build` — раздел «сборка» (что даёт сборка героя). Хозяин — этот модуль: его берут `Refs.dictionary`
# и словари движка (`dmlib.mechanics.dictionary`).
DICTIONARY_TAGS = {'mech': 'поле механики', 'build': 'поле сборки'}
# Форма «когда восстанавливается» (`short`, `long`, `dawn`) в справочнике mechanics. Лист пишет код формы ключом
# `restore` ресурса и ячеек, подпись для показа — `restoreLabel`, при рассвете — и сколько восстанавливается
# (элемент `regain` с `when: dawn`; `restore_fields`). Хозяин — этот модуль.
RESTORE_FORM = 'form.restore'
REST_LONG = 'rest.long'           # длинный отдых: сколько костей хитов он возвращает (`build.regain`, `hit_dice_row`)
REST_SHORT = 'rest.short'         # короткий отдых; у обоих — нижняя граница срока `min_duration` (`dm time`, `worldtime`)
CRIT_RULE = 'atk.nat-1-20'        # порог крита по книге — умолчание `build.crit` (лист `sheet_attacks`, бой `fight`)
# Рассвет — код формы, у которого восполнение бывает только заменой (`build.regain` своей записи с этим `when`,
# `regain_replaces`; сверка `formcheck.regain_faults`): рассвет движка читает только её, бросок бросает он же; и только
# ему `dm char res --add --regain`.
REGAIN_RESTORE = 'dawn'


class RefError(ValueError):
    """
    Справочники не читаются или в них нет нужного (повтор id, нет записи, поля, меры). Ошибка данных, как у соседей
    (`ItemRefError`, `StackError`): движок ловит её своим `store.DATA_ERRORS`, не импортируя ядро; сервер
    конструктора отвечает на неё 400 с текстом.
    """


# Записи правил, чьи числа читают и конструктор, и движок: id — здесь, рядом с их читателем `record_field`; движок берёт
# их через `dmlib.mechanics.chargen_module('refs')`.
COINS = 'Монеты'            # курс монет (equipment.json, поле `coins`): порядок, подписи, `in_change`
SIZES = 'size.categories'   # категории размера по порядку (rules-core.json, `mech.levels`): сторона, порядок
# основа свитков заклинаний (magic-items.json, `build.scroll_copy`): правило переписывания в книгу у строки снаряжения
# без своей записи — читает движок (`dm char spellbook --scroll`)
SPELL_SCROLL = 'Свиток заклинания'


def record_field(rid, rec, path, keys=()):
    """
    Числа правила из данных — одно чтение для конструктора и движка: значение по пути `path` (ключи через точку:
    «coins», «mech.levels») записи `rec` с id `rid`; у объекта — с ключами `keys`. Нет записи (`rec` None), шага пути,
    значения (пусто — то же) или ключа — `RefError` с id записи и путём: правило без своих чисел молча не считается.
    Запись даёт читатель, и какая она — его дело: `Refs.field` — сырая запись общих справочников (без
    `inherited_build` и без слоя кампании), кошелёк движка (`dmlib.sheet.coin_rates`) — запись своего файла канона.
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
        raise RefError('монеты %s нет в записи «%s»' % (', '.join(unknown), COINS))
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


def load_json(path):
    with io.open(path, encoding='utf-8') as f:
        return json.load(f)


def словарь_раскрыт(records):
    """
    {id: запись} справочника mechanics → те же записи с общими формами на месте: формы —
    записи раздела «формы» (ключ `form`). Ключ со списком значений (`VALUE_KINDS`) с
    `of: "<форма>"` или списком форм получает их значения подряд (с `only` — только эти, с `plus` —
    свои после них, свой `values` — подписи поверх подписей формы; ключ вида `UNIT_KINDS` без своей меры
    числа `unit` — меру формы); ключ
    вида object или list с `of`, называющим форму, — её `keys` и свои поверх (`развернуть`), а `of` в
    копии уходит (иначе его искали бы среди полей). Запись, где раскрывать нечего, — та же; где есть — копия: сами
    записи не меняются. Одна функция на всех читателей словаря: конструктор (`Refs`), движок
    (`mechanics.dictionary`), проверка снаряжения и тесты движка.
    """
    формы_ = формы(records)
    return {rid: развернуть(rec, формы_) for rid, rec in records.items()}


def dictionary_of(records, field):
    """
    {поле: описание} словаря поля записи `field` (`mech`, `build`) среди записей словаря механики `records`
    ({id: запись}, формы раскрыты — `словарь_раскрыт`): записи с тегом `DICTIONARY_TAGS[field]` и ключом
    `field`, каждая — копией с `id` записи. Одна выборка и одна форма на всех: конструктор (`Refs.dictionary`),
    движок (`mechanics.dictionary`), `lore`.
    """
    tag = DICTIONARY_TAGS[field]
    return {rec['field']: dict(rec, id=rid) for rid, rec in records.items()
            if tag in (rec.get('tags') or []) and rec.get('field')}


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


PACT_SLOT = 'pact'    # ячейка договора колдуна у затраты с ячейкой без заклинания (`mech.cost.slot`, форма `turn_cost`)


def pact_table(build):
    """
    Таблица ячеек заклинателя (`build` записи `slots`) — ячейки договора колдуна: у неё свой срок восстановления
    (`slots_restore`; она одна — «Магия договора»). Одно правило у названия и отдыха ячеек листа и круга договора
    (`spells.pact_level`).
    """
    return bool((build or {}).get('slots_restore'))


def cost_alternatives(costs_):
    """
    Затраты, из которых выбирают (`costs` по порядку): реакции подряд — поводы одной реакции («Падение пёрышком»: я
    падаю, падает другое существо; «Рунический щит»: попадание по союзнику, по мне), одна затрата — первая из них.
    Одно правило у подписи затрат листа и боя (`cost_words`) и сверки книжного времени накладывания
    (`check_spell_fields.cost_faults`, через `dmlib.mechanics.chargen_module`).
    """
    return [c for i, c in enumerate(costs_)
            if not (i and c.get('type') == 'reaction' and costs_[i - 1].get('type') == 'reaction')]


def cost_words(costs_, label, if_words=None, sep=' или '):
    """
    Затраты словами — одна сборка у листа и боя: затраты выбора (`cost_alternatives`: поводы одной реакции — одна
    «реакция»), подпись вида (`label(ключ, значение)` — словарь `mech.cost`), у `time`
    — сколько («10 минут»), ячейка без заклинания (`slot`) — «и <подпись>» («бонусное действие и ячейка любого
    класса»: «Лечение ячейкой» — не «бонусное или бонусное»), условие (`if`) — в скобках, если дан `if_words`
    («действие (скрутить схваченное существо)»). Через `sep`.
    """
    out = []
    for c in cost_alternatives(costs_):
        word = c['time'] if c.get('type') == 'time' and c.get('time') else label('type', c.get('type'))
        if c.get('slot'):
            word += ' и %s' % label('slot', c['slot'])
        if c.get('if') and if_words:
            word += ' (%s)' % if_words(c['if'])
        out.append(word)
    return sep.join(out)


def cost_types(mech):
    """Виды затрат поля `mech` (`type`) списком по порядку."""
    return [c.get('type') for c in costs(mech)]


# Значение вида скорости `build.speed` «равна ходьбе» (`walk`): со всеми прибавками и штрафами ходьбы, своя скорость
# вида числом, если больше, остаётся (`sheet._скорости`).
SPEED_AS_WALK = 'walk'


def speed_kinds(spec):
    """
    Виды скорости по порядку — {код: подпись}: ключи общей формы `form.speeds` — самой формы или раскрытой
    записи словаря `build.speed`, кроме её условия `if` (условие скорости вещи — не вид). Все читатели видов
    скорости — отсюда.
    """
    return {k: s.get('label', k) for k, s in (spec.get('keys') or {}).items() if s.get('kind') != 'if'}


def формы(records):
    """{имя формы: запись формы} — записи раздела «формы» среди `records` ({id: запись}), ключ `form`."""
    return {rec['form']: rec for rec in records.values() if isinstance(rec, dict) and rec.get('form')}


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
    по тому же правилу (`развернуть`).
    """
    if spec.get('of'):
        return dict((dictionary_.get(spec['of']) or {}).get('keys') or {}, **(spec.get('keys') or {}))
    return spec.get('keys') or {}


def of_names(spec):
    """Имена форм, на которые ссылается `of` описания ключа: одно имя или список; `of` нет — []."""
    of = spec.get('of')
    return list(of) if isinstance(of, list) else [of] if of else []


def form_labels(form, spec):
    """
    {код: подпись} формы-перечня `form` для места `spec`: `values` формы, а при `labels_key` места — строки ключа формы
    с этим именем («СИЛ» из `abbr` у `form.abilities`); кода без строки там нет или `labels_key` не строка — подпись
    из `values` (такое место называет проверка словаря, `mechcheck._labels_key_malformed`). Порядок и набор кодов —
    `values`.
    """
    key = spec.get('labels_key')
    labels = form.get(key) if isinstance(key, str) else None
    labels = labels if isinstance(labels, dict) else {}
    return {code: labels.get(code, label) for code, label in form['values'].items()}


def развернуть(spec, формы, _раскрываются=()):
    """
    Описание ключа с раскрытым `of` формы, вглубь по `keys`; нечего раскрыть — то же описание.
    `формы` — {имя формы: запись формы}, сырые или уже раскрытые: раскрытое раскрывается в то же; годится и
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
    форма, иначе замечание проверки) — она раскрывается первой; круг форм (`_раскрываются` — имена на пути) не раскрывается, его называет
    проверка словаря (`mechcheck`). Одна функция раскрытия: словарь (`словарь_раскрыт`) и подписи
    ключей записи для показа (`chargen.shown.labels`).
    """
    if not isinstance(spec, dict):
        return spec
    out = spec
    names = of_names(spec)
    value_forms = [формы.get(n) for n in names]
    форма = value_forms[0] if len(value_forms) == 1 else None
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
    elif форма is not None and spec.get('kind') == 'object' and spec.get('labels_key') and 'values' in форма:
        # ключи объекта — коды формы-перечня, подписи — `labels_key`, вид у всех — `keys_kind`
        out = {k: v for k, v in spec.items() if k not in ('of', 'labels_key', 'keys_kind')}
        out['keys'] = dict({code: {'label': label, 'kind': spec.get('keys_kind')}
                            for code, label in form_labels(форма, spec).items()},
                           **{k: развернуть(ks, формы, _раскрываются) for k, ks in (spec.get('keys') or {}).items()})
        return out
    elif форма is not None and spec.get('kind') in ('object', 'list', 'object|list') \
            and names[0] not in _раскрываются and ('keys' in форма or форма.get('of')):
        # ключи формы раскрыты вместе с ней (имя формы — на пути), свои — здесь
        форма = развернуть(форма, формы, _раскрываются + (names[0],))
        out = {k: v for k, v in spec.items() if k != 'of'}
        out['keys'] = dict(форма.get('keys') or {}, **{k: развернуть(ks, формы, _раскрываются)
                                                      for k, ks in (spec.get('keys') or {}).items()})
        for rule in OBJECT_RULES:
            keys_ = inherited_rule(spec, форма, rule)
            if keys_:
                out[rule] = keys_
        return out
    keys = out.get('keys')
    if isinstance(keys, dict):
        новые = {k: развернуть(ks, формы, _раскрываются) for k, ks in keys.items()}
        if any(новые[k] is not keys[k] for k in keys):
            out = dict(out, keys=новые)
    return out


def record_inherited_build(rec, lookup, seen=()):
    """
    Поле `build` записи `rec` с наследованием основы — одно правило для конструктора (`Refs.build`), боя и сверок
    (`dmlib.recordmerge.record_build` по записи, `dmlib.mechanics.record_build` по id — тонкая над ней; здесь по id —
    `inherited_build`): разновидность с `build.inherit_base` (предыстория «Гладиатор» — «Артист»,
    «Меч ответа (Возразитель)» — «Меч ответа») берёт поля сборки основы (поле `base` записи, вглубь — так же),
    свои — вместо них. Без `inherit_base` основа не наследуется: `base` разновидности расы и прочих магических
    предметов только называет основу. Сборка — из самой записи: у записей справочников конструктора и тестовых `id`
    нет. `lookup(id)` — запись основы или None (бой — с записями кампании). Записи нет или `build` не словарь — пусто;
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


def crit_threshold(crits, book):
    """
    Порог крита атак оружием по `build.crit` умений героя (`crits`; пустые — мимо): наименьший («Улучшенные
    критические попадания» Чемпиона — 19, «Превосходные» — 18), нет — книга `book` (правило `CRIT_RULE`). Одно правило
    у строк листа конструктора (`sheet_weapon_marks._порог_крита`) и листа спутника из карточки в бою
    (`dmlib.commands.attackwith._sheet_crit`: его строки собраны не конструктором).
    """
    return min([x for x in crits if x] or [book])


def regain_replaces(build, x):
    """
    Событие `x` восполнения (`build.regain`) записи со сборкой `build` — «замена»: восполняет свой ресурс записи
    (`build.resource.id`; у списка — первый) в событие его кода восстановления (`build.resource.restore`) — ресурс
    восстанавливается на `amount`, а не целиком («Волшебная палочка снарядов»: на рассвете 1к6+1). Иначе — «добавка»:
    событие сверх восстановления («Совершенство» — 4 ци при броске инициативы). Одно правило у листа
    (`sheet_resources._resource_row`, `_regain_rows`), сверки формы (`dmlib.formcheck.regain_faults`) и набора справочников
    (`refcheck_resources.item_build_read`).
    """
    own = build.get('resource') if isinstance(build, dict) and isinstance(build.get('resource'), dict) else {}
    res = x.get('resource') if isinstance(x, dict) else None
    first = res[0] if isinstance(res, list) and res else res
    return first is not None and first == own.get('id') and x.get('when') == own.get('restore')


def build_items(build):
    """
    [(шаги пути, ключ, значение)] каждого ключа объектов сборки `build` вглубь — и в выборах `choices`; путь ключа —
    `build_path(*шаги, ключ)`. Один обход для проверок ссылок и форм внутри `build` (`die_of_faults`,
    `dmlib.mechcheck.die_steps_faults`).
    """
    out = []

    def walk(x, steps):
        if isinstance(x, dict):
            for k, v in x.items():
                out.append((steps, k, v))
                walk(v, steps + (k,))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, steps + (i,))
    walk(build, ())
    return out


def regain_words(amount, set_to=False):
    """
    Сколько восполняет событие (`build.regain`) словами подписи: `set` — «становится 1», иначе «+4». Одна подпись у
    замены (`restore_fields`) и добавки (`chargen/sheet_resources._regain_entry`).
    """
    return 'становится %s' % amount if set_to else '+%s' % amount


def restore_fields(labels, code, regain=None, set_to=False):
    """
    Поля листа «когда восстанавливается» у ресурса и ячеек: {'restore': код формы `RESTORE_FORM`, 'restoreLabel': его
    подпись} — по коду решают отдых и рассвет движка, подпись показывают стол и `dm sheet`. `labels` — {код: подпись}
    формы; подписи нет — сам код. `regain` — замена (бросок или число: сколько возвращает это событие, а не всё): список
    `regain` строки с элементом `{when: <код>, amount[, set]}` (форма `build.regain`) и подпись — «1к6+1 на рассвете»,
    с `set_to` (остаток становится `amount`) — «длинный отдых: становится 1», иначе «длинный отдых: +2». Одна функция у
    листа конструктора (`Refs.restore_fields`) и движка (`dmlib.mechanics.restore_fields`: `dm char res --add`).
    Кода нет (`None`: заряды магического предмета без восстановления) — {}: у строки нет ни кода, ни подписи, отдых и
    рассвет её не возвращают, как у ресурса `dm char res --add` без `--restore-on`.
    """
    if code is None:
        return {}
    label = labels.get(code, code)
    if regain is None:
        return {'restore': code, 'restoreLabel': label}
    entry = dict({'when': code, 'amount': regain}, **({'set': True} if set_to else {}))
    shown = '%s %s' % (regain, label) if code == REGAIN_RESTORE else '%s: %s' % (label, regain_words(regain, set_to))
    return {'restore': code, 'restoreLabel': shown, 'regain': [entry]}


def resource_title(res, whose, copy=None):
    """
    Название своего ресурса записи (`build.resource` — `res`): своё `name`, иначе `whose` — название того, что ресурс
    даёт (заголовок умения, вещь листа, как её назвал герой), с подписью ограниченного свойства `label` через
    двоеточие: «Клинок удачи: исполнение желаний», «Меч деда: исполнение желаний». `copy` — номер копии вещи в стопке: в скобках
    сразу после названия, до подписи («Посох деда (2): удар», как у отделённой «Посох ударов №2: удар»). Одно правило
    у листа (`SheetResources._resource_name`, строки зарядов вещей `items._item_resources`) и ответа боя
    (`fight_costs._resource_title`); ресурс способа и выбора заклинаний называет себя сам (`name`, `part_resource`),
    кроме ресурса заклинания вещи с подписью `label` (вид бусины: «Ожерелье молитвенных чёток: Лечения») — он
    называется вещью и подписью, как свой ресурс записи.
    """
    number = ' (%d)' % copy if copy else ''
    if res.get('name'):
        return res['name'] + number
    return '%s%s: %s' % (whose, number, res['label']) if res.get('label') else whose + number


def spell_resource_name(spell_title, whose):
    """
    Название ресурса «раз в отдых» заклинания: «Заклинание (источник)» — «Щит (Псионика гитцераев)», «Изготовление
    (Лира строительства)». Одна формула у листа (особенность и выбор — `spells._имя_ресурса`, вещь — `part_resource`)
    и ответа боя (`fight_costs._resource_title` через `part_resource`).
    """
    return '%s (%s)' % (spell_title, whose)


def part_resource(build, res, whose, title=lambda spell: spell):
    """
    Свой счётчик свойства записи со сборкой `build` (`res` из `resources_made`, не свой ресурс записи) — для названия
    строки `resource_title`, одно правило листа (`items._item_part_resources`) и ответа боя
    (`fight_costs._resource_title`): у заклинания (`spells.spells[].resource`) — своё имя «Заклинание (источник)»
    (`spell_resource_name`; `whose` — вещь листа или умение, `title` — заголовок заклинания по id) и всего 1 («раз в
    отдых»), с подписью `label` — подпись после вещи, одна на все заклинания этого ресурса (вид бусины: «Ожерелье
    молитвенных чёток: Лечения»; «всего» запаса при находке ставит лист, `items._stocked`); у варианта
    (`options[].resource`) — подпись «Вариант» после вещи, с `label` данных через запятую: «Посох грома и молнии: Удар
    молнии», «Костяные козлы: Козёл путешествия, часы в облике». Иначе — `res` как есть.
    """
    for x in (build.get('spells') or {}).get('spells') or []:
        if (x.get('resource') or {}).get('id') == res['id']:
            if res.get('label'):
                return dict(res, total=1)
            return dict(res, name=spell_resource_name(title(x['spell']), whose), total=1)
    for x in build.get('options') or []:
        if (x.get('resource') or {}).get('id') == res['id']:
            return dict(res, label=', '.join([x['name']] + ([res['label']] if res.get('label') else [])))
    return res


def numbered_ids(rid, n):
    """
    Id ресурса листа для `n` его копий: одна — сам `rid`, больше — `<rid>_1` … `<rid>_n`. Одно правило у ресурса выбора
    двух и больше (`resources_made`) и копий магической вещи (`items._item_resources`); обратно — `numbered_base`.
    """
    return [rid] if n == 1 else ['%s_%d' % (rid, k) for k in range(1, n + 1)]


def numbered_base(sid):
    """Id ресурса, копией которого может быть `sid` листа (`numbered_ids`): «staff_2» → «staff»; без номера — сам."""
    return re.sub(r'_\d+$', '', sid)


def resources_made(build):
    """
    Ресурсы героя, которые заводит сборка `build` записи, — под теми id, под какими их заводит лист: объекты под ключом
    `resource` с `id` вглубь (`build_items`) — ресурс записи, ресурс способа заклинания (`build.spells.spells[].resource`:
    «Восставший труп» у «Воззвание: Бессмертный раб») и ресурс выбора (`choices[].resource`): при выборе одного — свой
    id («Тайный арканум» — `arcanum_6`), двух и больше — `<id>_1`, `<id>_2` по числу `pick`, голого id в листе нет
    (`sources`, заклинание выбора). Один и тот же ресурс (равный объект) в двух местах сборки — один: бусина «Лечения»
    Ожерелья молитвенных чёток — ресурс двух заклинаний, строка одна; разные объекты под одним id остаются оба (их
    называет сверка, `dmlib.spellsourcecheck.item_faults`). Одно правило «кто заводит ресурс» — для `resource_makers`,
    обновления листа (`update`), боя (`dmlib.mechanics.resource_owner`) и сверок набора справочников.
    """
    out = []
    for steps, k, v in build_items(build):
        if k != 'resource' or not isinstance(v, dict) or not isinstance(v.get('id'), str):
            continue
        pick = _at(build, steps).get('pick', 1) if 'choices' in steps else 1
        made = [v] if pick == 1 else [dict(v, id=x) for x in numbered_ids(v['id'], pick)]
        out += [x for x in made if x not in out]
    return out


def _at(build, steps):
    """Объект сборки `build` по шагам пути (`build_items`): ключи и номера."""
    for s in steps:
        build = build[s]
    return build


def resource_makers(records):
    """{id ресурса: [(id записи, объект ресурса)]} — кто заводит каждый ресурс (`resources_made`) среди `records`."""
    out = {}
    for rid, rec in records.items():
        for res in resources_made((rec or {}).get('build')):
            out.setdefault(res['id'], []).append((rid, res))
    return out


# Ключи кости формы `build.die`: бросок или вид кости; ступени `progression` — тем же ключом. Хозяин — этот модуль.
DIE_KEYS = ('dice', 'die')


def die_key(d, keys=DIE_KEYS):
    """
    Ключ кости верхнего уровня записи `d` (форма `build.die`) — первый из `keys`, что есть, или None. Пометка числом
    (`mark_value`) — только бросок: `keys` ('dice',). Читают лист (`sheet._die_at_level`) и проверка ступеней
    (`dmlib.mechcheck.die_steps_faults`).
    """
    return next((k for k in keys if isinstance(d, dict) and d.get(k)), None)


def die_of_faults(rid, build, records, missing=True):
    """
    Битые ссылки `die_of` в сборке `build` записи `rid` (вглубь, и в выборах `choices`: `build_items`): [(путь,
    текст)], путь — от `build` до самого `die_of` («build.mark_value[0].die_of», `build_path`). Запись, чей бросок
    умения берётся на уровне класса (урон строки атаки `attack_row.damage`, пометка числом `mark_value`), — без
    броска `die.dice`: вид кости (`die.die`) и кость ресурса (`die.resource`) броском не станут; `missing` — и
    записи нет в `records` ({id: запись}; у `dm validate` её называет вид `id` словаря, там `missing` False). Одна
    проверка на двоих: ошибка сборки при приёме записи (`sources.Источники.источник`) и замечание `dm validate`
    (`mechcheck.check_record`). `build` записи не объект (кандидат `dm validate`) — тоже без броска, а не трасса.
    """
    out = []
    for steps, k, v in build_items(build):
        if k != 'die_of' or not isinstance(v, str):
            continue
        here = build_path(*steps, k)
        if v not in records:
            if missing:
                out.append((here, '%s: %s — записи «%s» нет' % (rid, here, v)))
            continue
        its = records[v].get('build')
        if die_key(its.get('die') if isinstance(its, dict) else None, ('dice',)) is None:
            out.append((here, '%s: %s — у записи «%s» нет броска умения (die.dice)' % (rid, here, v)))
    return out


class Refs:
    """
    Записи общих справочников по id, с тем, из какого файла каждая. Повтор id — в другом
    справочнике или в другом разделе того же — отказ `RefError` с обоими местами: молча
    взятая первая запись прятала бы вторую от сборки.
    """

    def __init__(self, root=None, blank=None):
        """`root` — папка справочников, `blank` — папка бланка листа; не даны — общие (`reference_dir`, `sheet_blank_dir`)."""
        root = reference_dir() if root is None else root
        blank = sheet_blank_dir() if blank is None else blank
        self.records = {}      # id → запись
        self.file = {}         # id → имя справочника без .json
        self.section = {}      # id → раздел
        self.members = {}      # (справочник, category) → [id] по порядку файла
        self.fields = {}       # справочник → его словарь полей `fields` (подписи — `shown.labels`)
        for name in sorted(os.listdir(root)):
            if not name.endswith('.json'):
                continue
            ref = name[:-5]
            doc = load_json(os.path.join(root, name))
            if not isinstance(doc.get('sections'), dict):
                raise RefError('справочник %s: нет разделов `sections`' % name)
            self.fields[ref] = doc.get('fields') or {}
            for sid, sec in doc['sections'].items():
                for rid, rec in (sec.get('records') or {}).items():
                    if not isinstance(rec, dict):
                        continue
                    if rid in self.records:
                        raise RefError('id «%s» дважды: %s (раздел «%s») и %s (раздел «%s»)'
                                       % (rid, self.file[rid], self.section[rid], ref, sid))
                    self.records[rid] = rec
                    self.file[rid] = ref
                    self.section[rid] = sid
                    кат = rec.get('category')
                    if кат:
                        self.members.setdefault((ref, кат), []).append(rid)
        # Словарь — со списками значений общих форм уже на месте: его читают по `dictionary(field)`
        # и `label(…, field)`.
        self.records.update(словарь_раскрыт({rid: rec for rid, rec in self.records.items()
                                             if self.file[rid] == 'mechanics'}))
        self.blank = {b: load_json(os.path.join(blank, b + '.json')) for b in БЛОКИ}
        self._dictionaries = {}

    def get(self, rid, ref=None):
        """Запись по id; с `ref` — только из этого справочника."""
        if rid not in self.records or (ref and self.file[rid] != ref):
            raise RefError('нет записи «%s»%s' % (rid, ' в справочнике %s' % ref if ref else ''))
        return self.records[rid]

    def field(self, rid, key, keys=()):
        """Поле `key` (путь через точку) записи `rid` — числа правила, которые код берёт из данных (курс монет,
        грузоподъёмность); у объекта — с ключами `keys`. Читает `record_field` по сырой записи общих справочников:
        без наследования основы (`build` — тоже как записан) и без слоя кампании. Нет записи, поля или ключа —
        `RefError` с id записи и путём."""
        return record_field(rid, self.get(rid), key, keys)

    def books(self, rid):
        """
        Книги записи из её `source` («TTP, XGE» — две; разрезка — `books.split`); у записи справочника не из
        `BY_BOOK` — пусто: книга не проверяется.
        """
        if self.file.get(rid) not in BY_BOOK:
            return []
        return source_books(self.records[rid].get('source'))

    def hidden(self, rid, books):
        """
        Почему запись не видна при книгах рецепта `books` — ни одна её книга не включена;
        видна — ''. Текст — продолжение ошибки сборки: «раса «Табакси»: запись из книги VGM, …».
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

    def tables(self, rid):
        """
        Таблицы записи (`tables`), копией: лист не делит данные со справочником. У разновидности
        без своих — таблицы основы (`base`): гладиатор — таблицы артиста. Разновидность
        справочника `VARIANT_ROW_FILES` таблиц основы не берёт: у «Зелья большого лечения»
        таблицы «Зелья лечения» нет, его строка — в тексте. Нет таблиц — пустой список.
        """
        rec = self.records.get(rid) or {}
        if not rec.get('tables') and rec.get('base') and self.file.get(rid) not in VARIANT_ROW_FILES:
            rec = self.records.get(rec['base']) or {}
        return copy.deepcopy(rec.get('tables') or [])

    def tables_field(self, rid):
        """Поле строки листа: {'tables': таблицы записи (`tables`)}; таблиц нет — пусто, поля в строке нет."""
        таблицы = self.tables(rid)
        return {'tables': таблицы} if таблицы else {}

    def expand(self, ref, ids):
        """Категория («Инструменты ремесленников») раскрывается в свои записи."""
        out = []
        for rid in ids:
            for x in self.members.get((ref, rid)) or [rid]:
                if x not in out:
                    out.append(x)
        return out

    def proficiency_ids(self, rid):
        """
        Id, владение любым из которых — владение вещью `rid`: она сама и её категория
        (`category` записи: «Длинный меч» — и «Воинским рукопашным оружием»). Одно правило для
        листа (`_владеет`), требований (`_владел`) и выбора оружия.
        """
        кат = (self.records.get(rid) or {}).get('category')
        return [rid, кат] if кат else [rid]

    def where(self, ref, поля=None):
        """[(id, запись)] справочника, у которых поля равны словарю `поля` {ключ: значение},
        по порядку файла. Без словаря — все записи справочника."""
        поля = поля or {}
        return [(rid, rec) for rid, rec in self.records.items()
                if self.file[rid] == ref and all(rec.get(k) == v for k, v in поля.items())]

    def alignments(self):
        """[(id, запись)] мировоззрений справочника предысторий (`is_alignment`), по порядку файла. Одно правило
        на сборку (`_мировоззрение`, ошибка рецепта в `_сверка_идеала`) и список страницы конструктора."""
        return [(rid, rec) for rid, rec in self.where('backgrounds') if is_alignment(rec)]

    def title(self, rid):
        rec = self.records.get(rid) or {}
        return rec.get('title') or rid

    def short(self, rid):
        """Заголовок без уточнения в скобках: «Атлетика (Сила)» → «Атлетика»."""
        return self.title(rid).split(' (')[0]

    def dictionary(self, field='build'):
        """
        {поле: описание} — словарь поля записи `field` (`DICTIONARY_TAGS`): `build` — раздел «сборка»
        справочника mechanics, `mech` — раздел «поля»; общие формы в описаниях раскрыты. Один раз на
        поле, как `dmlib.mechanics.dictionary`.
        """
        if field not in self._dictionaries:
            self._dictionaries[field] = dictionary_of({rid: rec for rid, rec in self.records.items()
                                                       if self.file[rid] == 'mechanics'}, field)
        return self._dictionaries[field]

    def if_words(self, cond):
        """Подпись условия `if` записи (`ifform.words`): признаки — подписями формы `form.if`
        словаря, id в значении — заголовком записи, `text` — дословно."""
        return ifform.words(cond, self.records.get)

    def restore_fields(self, code, regain=None, set_to=False):
        """
        Поля листа «когда восстанавливается» по коду формы `RESTORE_FORM` и замене `regain` (`set_to` — становится
        равным; `restore_fields`): {'restore', 'restoreLabel'[, 'regain': [{'when', 'amount'[, 'set']}]]}; кода нет
        (`None`: заряды вещи без восстановления) — {}.
        """
        return restore_fields((self.records.get(RESTORE_FORM) or {}).get('values') or {}, code, regain, set_to)

    def hit_dice_row(self, blank, die, level):
        """
        Строка костей хитов листа: бланк `blank` (ресурс `hitdice`), кость `die`, всего и осталось — уровень;
        восполнение — по правилу длинного отдыха `REST_LONG` (`build.regain` с этим ресурсом: доля всего запаса
        `fraction`, не меньше `min`) элементом `regain` и подписью «длинный отдых: половина, с округлением вниз, не
        меньше 1»; отдых движка считает его общим путём (`dmlib.sheetrest._regained`). Правила нет — `RefError`.
        """
        x = next((x for x in self.field(REST_LONG, 'build.regain') if x.get('resource') == blank['id']), None)
        if x is None or not x.get('fraction'):
            raise RefError('у записи «%s» нет build.regain ресурса «%s» с долей `fraction`' % (REST_LONG, blank['id']))
        row = dict(blank, name='Кости хитов (1к%d)' % die, left=level, total=level, **self.restore_fields(x['when']))
        row['restoreLabel'] = '%s: %s' % (row['restoreLabel'], self.regain_amount_words(x))
        row['regain'] = [{k: x[k] for k in ('when', 'fraction', 'min') if k in x}]
        return row

    def regain_amount_words(self, x):
        """
        Сколько восполняет событие `x` (`build.regain`) словами подписи: доля всего запаса (`fraction`, не меньше `min`)
        — «половина, с округлением вниз, не меньше 1» (подписи словаря); иначе `regain_words` («+4», «становится 1»).
        Одна подпись у строки костей хитов (`hit_dice_row`) и добавки (`chargen/sheet_resources._regain_entry`).
        """
        if not x.get('fraction'):
            return regain_words(x['amount'], x.get('set'))
        return ', '.join([self.label('regain', ['fraction'], x['fraction'])] + (
            ['%s %s' % (self.field_key_label('regain', ['min']), x['min'])] if 'min' in x else []))

    def label(self, поле, путь, значение, field='build'):
        """
        Подпись значения ключа `путь` поля `поле` словаря `field` (`dictionary`):
        label('weapon', ['damage', 'type'], 'slashing') → «рубящий», label('cost', ['type'], 'bonus',
        field='mech') → «бонусное действие»; подписи нет — само значение.
        """
        return (self._spec(поле, путь, field).get('values') or {}).get(значение, значение)

    def field_key_label(self, поле, путь, field='build'):
        """
        Подпись ключа `путь` поля `поле` словаря `field` (`dictionary`): field_key_label('regain', ['empty']) → «если не
        осталось»; подписи нет — последний ключ пути. Не `shown.key_label`: та — подпись ключа записи справочника для
        показа (общие ключи и `fields` файла), эта — ключа внутри поля механики или сборки.
        """
        return self._spec(поле, путь, field).get('label') or путь[-1]

    def _spec(self, поле, путь, field):
        """Описание ключа `путь` поля `поле` словаря `field` (по `keys`); нет такого — {}."""
        spec = self.dictionary(field).get(поле) or {}
        for k in путь:
            spec = (spec.get('keys') or {}).get(k) or {}
        return spec

    def measure(self, n, поле, путь):
        """
        Число (или готовая строка чисел «80/320») с мерой `unit` ключа `путь` поля `поле`:
        measure(60, 'senses', ['darkvision']) → «60 фт» (словарь сборки `build`); значение ключа «число или значение»
        (`number|value`) — его подписью: measure('walk', 'speed', ['climb']) → «равна ходьбе».
        Меры нет — `RefError`: путь неверен или мера не размечена.
        """
        spec = self._spec(поле, путь, 'build')
        unit = spec.get('unit')
        if not unit:
            raise RefError('у ключа %s.%s сборки нет меры `unit`' % (поле, '.'.join(путь)))
        if isinstance(n, str) and n in (spec.get('values') or {}):
            return spec['values'][n]
        return '%s %s' % (n, unit)
