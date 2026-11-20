# -*- coding: utf-8 -*-
"""
Свойства карточки заклинания — одни у листа (`sheet_spells`, `sheet_spell_cards`: карточка и блоки источников) и у
каталога шага «Заклинания» конструктора (`book_view`: книжная часть, без героя).

- Ключи свойств `props` и их подписи (`PROPS`), строки `props` (`prop_row`, `prop_rows`: {id, k, v}) — и у строк атаки
  оружия и заговоров (`sheet_attacks`, `sheet_cantrips`: «Атака», «Спасбросок», «Урон»): страница и печать
  конструктора берут свойство по ключу, подпись `k` — для слов и для боя (`sheetfight.prop`, `casting.prop`,
  `sheetauthor`).
- Метки и значения: время (`cast_label`), концентрация (`conc_label`), буквы компонентов (`COMPONENT_LETTERS`), «когда»
  реакции (`reaction_when`), материал (`material`), дистанция (`range_words`), атака и спасбросок (`strike_props`),
  цели (`targets_words`), урон (`damage_words`), лечение (`heal_words`). Лист подставляет числа героя (ячейка
  особенности, модификатор, умения дистанции и урона), каталог — книгу.

Хозяин книжных форм, которые сверяет разработка (`check_spell_fields.py`): `BOOK_COST`, `BOOK_REACTION`,
`COMPONENT_LETTERS`, `CONCENTRATION`.
"""
import re

from .abilities import спасброски
from .common import знак, слово
from .damage import MOD_WORD, spell_line, spell_parts
from .dice import add_dice
from .refs import cost_types, cost_words, costs
from .sheet_html import to_html
from .spellrange import spell_range
from .upcast import GROWTH_KEY, STEPS, concentration_at, growth_words, part_at, steps_at

# Книжная строка времени накладывания пишет затрату-действие числом и подписью затраты словаря: «1 действие»,
# «1 бонусное действие»; у реакции после неё — повод: «1 реакция, совершаемая вами, когда…». Её берёт сверка
# разработки `casting_time` ↔ `mech.cost` (`check_spell_fields.py`).
BOOK_COST = '1 %s'
BOOK_REACTION = BOOK_COST + ', '
# Затраты, которые лист метит «⚡» (легенда стола: «⚡ реакция или бонусное действие»).
FAST_COSTS = ('bonus', 'reaction')
# Компоненты заклинания: буква книжной строки `components.raw` и флаг записи, в порядке книги («В, С, М (…)»). Метки
# листа и сверка разработки `raw` ↔ флаги (`check_spell_fields.py`).
COMPONENT_LETTERS = (('В', 'verbal'), ('С', 'somatic'), ('М', 'material'))
# Книжная длительность заклинания с концентрацией начинается с этого слова; метка `conc` листа — его сокращение. Его
# берёт сверка разработки `concentration` ↔ `duration` (`check_spell_fields.py`).
CONCENTRATION = 'Концентрация'
# Метка ритуала среди меток (`tags`) карточки.
RITUAL = 'Ритуал'
# Формы словаря для «Целей» (`targets_words`): слова и формы числа — `words` формы целей, кто цель — `values`,
# `genitive`, `genitive_plural` перечня, вид существа — подписи перечня видов.
TARGETING = 'form.targeting'
TARGET_KINDS = 'form.target_kinds'
CREATURE_TYPES = 'form.creature_types'
# Свойства карточки (`props`): ключ → подпись. Подписи читают бой и печать — слово в слово.
PROPS = {'casts': 'Наложение', 'reaction': 'Реакция', 'attack': 'Атака', 'save': 'Спасбросок', 'range': 'Дистанция',
         'duration': 'Длительность', 'material': 'Материал', 'targets': 'Цели', 'damage': 'Урон', 'heals': 'Лечение'}


def prop_row(key, v):
    """
    Строка `props` свойства `key` (`PROPS`): {id, k — подпись, v — значение как есть, уже разметкой листа}. Одна форма у
    карточки заклинания и у строк атаки оружия и заговоров («Атака», «Спасбросок», «Урон»).
    """
    return {'id': key, 'k': PROPS[key], 'v': v}


def prop_rows(props):
    """Строки `props` карточки из [(ключ `PROPS`, значение)]: {id, k — подпись, v — значение разметкой листа}."""
    return [prop_row(key, to_html(v)) for key, v in props]


def conc_label(rec):
    """
    Метка концентрации карточки заклинания (`conc` листа): нужна ли концентрация, решает форма длительности
    (`upcast.concentration_at` без ячейки; лист показывает заклинание на его уровне — основа формы), текст —
    книжная строка `duration` с «Конц.» вместо `CONCENTRATION`: «Конц., вплоть до 1 минуты». Без концентрации — None.
    """
    if not concentration_at(rec, None):
        return None
    return re.sub('^' + CONCENTRATION, 'Конц.', rec.get('duration') or '')


def cast_label(refs, cs):
    """
    Метка времени накладывания (`cast`) — по затратам `cs` (затраты `mech.cost` записи или своя затрата способа): у
    затраты `time` — её `time` («10 минут»), у прочих — подпись `mech.cost.type` словаря; несколько — через «или»
    («Действие или 8 часов»), первая буква заглавная; «⚡ » впереди, если среди затрат есть бонусное действие или
    реакция (`FAST_COSTS`). Книжную `casting_time` не читает; затрат нет — пустая метка.
    """
    text = cost_words(cs, lambda key, value: refs.label('cost', [key], value, field='mech'))
    return ('⚡ ' if any(c.get('type') in FAST_COSTS for c in cs) else '') + text[:1].upper() + text[1:]


def material(rec):
    """
    Текст материального компонента — свойство `material`: `components.material_text` записи, только при `material`;
    книжную строку `raw` не читает. Нет — None.
    """
    c = rec.get('components') or {}
    return c.get('material_text') if c.get('material') else None


def reaction_when(refs, rec):
    """
    «Когда» реакции — свойство `reaction`, только у записи с затратой `reaction` в `mech.cost`. Текст — показ: хвост
    книжной `casting_time` после «1 реакция, » (`BOOK_REACTION` с подписью затраты) и «совершаемая (вами),»: «когда вы
    видите…». Книжная строка не этой формы — None: свойства нет, а не книжная строка целиком.
    """
    if 'reaction' not in cost_types(rec.get('mech')):
        return None
    prefix = BOOK_REACTION % refs.label('cost', ['type'], 'reaction', field='mech')
    m = re.match(re.escape(prefix) + r'(?:совершаемая(?: вами)?,?\s*)?(.+)', rec.get('casting_time') or '', re.S)
    return m.group(1) if m else None


def range_words(refs, rec, rules=(), x=None, d=None):
    """
    Дистанция заклинания `x` (запись `rec`) с умениями героя `rules` (`build.spell_range`; без героя — ()) — текстом:
    правило — `spellrange.spell_range` (одно на лист и бой), здесь только показ. «Меткие заклинания» — «240 футов
    (Меткие заклинания)»; своя дистанция умения без числа — подписью формы `distance`; умения дистанцию не меняют или
    она не числом — книжная `range` как есть («1 миля», «На себя (30-футовый радиус)»). `d` — дистанция атаки
    (`mech.strike.range`, футы числом), если она не дистанция заклинания.
    """
    дист, кто = spell_range(rec, rules, x, d)
    if дист is None:
        return rec.get('range') or '—'
    if isinstance(дист, str):
        return refs.label('spell_range', ['range'], дист)
    return '%d футов' % дист + (' (%s)' % ', '.join(refs.title(rid) for rid in кто) if кто else '')


def strike_props(refs, б, число):
    """
    Как заклинание достаёт цель (`mech.strike`) — свойствами `attack` и `save`: «оружием, рукопашная» (заговор-клинок:
    бросок — оружия, число — в его строке атаки), «дальнобойная, +5, до 30 футов, при промахе половина урона»,
    «Ловкости, СЛ 13, при успехе половина урона». `б` — {weapon, attack, bonus, reach, half, save, dc} (`_боевое` листа,
    `_book_strike` каталога); `число` — с числом атаки и СЛ (кому его ставить, решает лист).
    """
    out = []
    if б['weapon']:
        out.append(('attack', 'оружием, ' + refs.label('strike', ['weapon'], б['weapon'], field='mech')))
    if б['attack']:
        v = refs.label('strike', ['attack'], б['attack'], field='mech')
        if число:
            v += ', ' + знак(б['bonus'])
        if б['reach']:
            v += ', до ' + б['reach']
        if б['half'] and not б['save']:
            v += ', при промахе половина урона'
        out.append(('attack', v))
    if б['save']:
        out.append(('save', спасброски(refs, б['save'], dc=б['dc'] if число else None, half=б['half'])))
    return out


def targets_words(refs, targets):
    """
    Цели заклинания (`mech.targets`, уже на нужной ячейке) словами для игрока: «1 существо», «до 6 согласных существ»,
    «до 4 существ или предметов», «1 существо (гуманоиды)», «сколько угодно существ», «…, не дальше 30 фт друг от
    друга». Слова — `words` формы `targeting`, формы числа кто цель — `form.target_kinds` (`values`, `genitive`,
    `genitive_plural`), вид существа — подписью `form.creature_types`. Рост от ячейки — словами формы (`upcast.growth_words`:
    «число целей: +1 за уровень ячейки выше»), ступени — словами `slot_steps` с целями на ячейке строки (`upcast.steps_at`).
    """
    words = refs.records[TARGETING]['words']
    line = _targets_line(refs, words, targets)
    growth = growth_words({GROWTH_KEY: targets[GROWTH_KEY]}, refs.records.get,
                          refs.records[TARGETING]['keys']) if targets.get(GROWTH_KEY) else ''
    steps = refs.records[STEPS]['words']
    steps_line = ', '.join(steps['step' if i else 'step_first'] % (slot, _targets_line(refs, words, at))
                           for i, (slot, at) in enumerate(steps_at(targets)))
    return '; '.join(x for x in (line, growth, steps_line) if x)


def _targets_line(refs, words, t):
    """
    Сколько и кто — без роста: число (`count`) с формой кто цель по числу (`common.слово`: именительный; «до N» —
    родительный), «сколько угодно» — родительный множественного; «согласные» (`willing`) — прилагательным той же формы;
    виды существ в скобках, разлёт — после запятой.
    """
    kinds = refs.records[TARGET_KINDS]
    n, unlimited = t.get('count'), t.get('unlimited')
    # форма по числу: «сколько угодно» — родительный множественного (третья форма), иначе — по `count`
    pick = (lambda forms: forms[2]) if unlimited else (lambda forms: слово(n, forms))
    genitive = bool(t.get('up_to') or unlimited)
    who = words['or'].join(
        pick((kinds['genitive'][k], kinds['genitive_plural'][k], kinds['genitive_plural'][k]) if genitive
             else (kinds['values'][k], kinds['genitive'][k], kinds['genitive_plural'][k]))
        for k in t.get('kind') or [])
    if who and t.get('willing'):
        who = pick(words['willing_up_to' if genitive else 'willing']) + ' ' + who
    if who and t.get('creature_types'):
        types = refs.records[CREATURE_TYPES]['values']
        who = words['types'] % (who, ', '.join(types[c] for c in t['creature_types']))
    if unlimited:
        out = (words['unlimited'] % who).strip()
    else:
        out = ' '.join(x for x in ('' if n is None else str(n), who) if x)
        out = words['up_to'] % out if t.get('up_to') else out
    return out + (', ' + words['apart'] % t['apart'] if t.get('apart') else '')


def damage_words(lookup, deals, mod, level, slot, base):
    """
    Урон заклинания строкой и его части: (`spell_line` — «2к10 огонь (+1к10 за уровень ячейки выше)», части
    `spell_parts`). `mod` — модификатор у частей с `mod` (None — без героя: словом), `level` — уровень героя (рост
    заговора), `slot` — ячейка особенности или None, `base` — уровень заклинания.
    """
    parts = spell_parts(lookup, deals, mod, level, slot, base)
    return spell_line(lookup, parts, slot), parts


def heal_words(lookup, rec, slot, mod):
    """
    Лечение заклинания (`mech.heals`) строкой: кости на ячейке `slot` (`upcast.part_at`; None — своего уровня, рост —
    в скобках словами) и модификатор у лечения с `mod`: число `mod` героя, без героя (`mod` None) — словом
    (`damage.MOD_WORD`, как у урона). Прибавки умений героя (`_к_урону`) ставит лист.
    """
    h = rec['mech']['heals']
    кости = part_at(h, slot, int(rec.get('spell_level') or 0), lookup)[0]
    if h.get('mod') and mod is None:
        s = add_dice(кости, 0) + ' + ' + MOD_WORD
    else:
        s = add_dice(кости, mod if h.get('mod') else 0)
    рост = growth_words(h, lookup, lookup('mech.heals')['keys'])
    return s + (' (%s)' % рост if рост and slot is None else '')


def letters(rec, без=()):
    """Буквы компонентов записи (`COMPONENT_LETTERS`) по её флагам, кроме `без` (способ снимает компоненты: лист)."""
    c = rec.get('components') or {}
    return [t for t, k in COMPONENT_LETTERS if c.get(k) and t not in без]


def _book_strike(refs, rec):
    """`б` для `strike_props` по записи, без героя: как достаёт цель (`mech.strike`), без чисел атаки и СЛ."""
    st = (rec.get('mech') or {}).get('strike') or {}
    return {'weapon': st.get('weapon'), 'attack': st.get('attack'), 'bonus': None, 'dc': None, 'save': st.get('save'),
            'half': bool(st.get('half')), 'reach': range_words(refs, rec, d=st['range']) if st.get('range') else None}


def book_view(refs, rec):
    """
    Книжная часть карточки заклинания `rec` — для каталога шага «Заклинания», где героя нет: {cast, tags, conc,
    props} той же формы, что у карточки листа (`sheet_spells._заклинание`), теми же функциями: время по `mech.cost`,
    буквы компонентов и «Ритуал», концентрация, «когда» реакции, атака и спасбросок без чисел, дистанция и
    длительность книги, материал, цели, урон на уровне героя 1 (рост от ячейки — в скобках; рост заговора по уровню
    героя не пишется — у заговора кости первого уровня) и лечение — модификатор словом.
    """
    m, lookup = rec.get('mech') or {}, refs.records.get
    level = int(rec.get('spell_level') or 0)
    when = reaction_when(refs, rec)
    props = ([('reaction', when)] if when else []) + strike_props(refs, _book_strike(refs, rec), False)
    props += [('range', range_words(refs, rec)), ('duration', rec.get('duration') or '—')]
    if material(rec):
        props.append(('material', material(rec)))
    if isinstance(m.get('targets'), dict):
        props.append(('targets', targets_words(refs, m['targets'])))
    if m.get('deals'):
        line, _parts = damage_words(lookup, m['deals'], None, 1, None, level)
        if line:
            props.append(('damage', line))
    if m.get('heals'):
        props.append(('heals', heal_words(lookup, rec, None, None)))
    out = {'cast': cast_label(refs, costs(m)), 'tags': letters(rec) + ([RITUAL] if rec.get('ritual') else []),
           'props': prop_rows(props)}
    conc = conc_label(rec)
    if conc:
        out['conc'] = conc
    return out
