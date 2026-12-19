# -*- coding: utf-8 -*-
"""
Поля своей вещи словами — в запись строки листа (поле `itemrecord.RECORD`, план «Одежда и свои вещи», Ш5). Один разбор
у окна «Своя вещь» конструктора (тело операции `add`, `server.inventory._add`) и `dm char item --add` (флаги тех же
имён): поле `OWN_FIELDS` — строка, как её набрал игрок, или да/нет у отметок. Разбор переводит только запись слов
(кость и вид урона, «20/60», числа, место словом словаря, список свойств через запятую); запись идёт в новую строку
(`itemref.new_items`, `record`), годна ли она по сути — там (`ownform.own_faults`). Вида вещи в записи нет: его даёт
группа (`category`), как у записи справочника. У вещи со ссылкой на запись — только добавка (`itemrecord.ADDED`:
место и фокусировка, Ш6). Слова — без учёта регистра: группа, вид урона, место, свойства, боеприпасы, фокусировка, вид
приёма. Правка внесённой вещи (`dm char item "<вещь>"` с теми же флагами, Ш7б) — `edited_record`: названное меняется,
пустое снимается, прочее остаётся.
"""
import copy
import re

from .itemrecord import ADDED
from .itemref import ItemRefError
from .ownform import AC_KEYS, OWN_WEAPON, mastery_kinds, mundane_foci, own_categories, weapon_terms

# поля своей вещи по порядку: группа, оружие (ключи `ownform.OWN_WEAPON`), доспех и щит, место, фокусировка, отметка
# «магическая»
OWN_FIELDS = ('category', 'damage', 'properties', 'versatile', 'range', 'ammo', 'mastery_as', 'ac', 'strength',
              'stealth', 'slot', 'focus', 'magic')
FIELD_WORDS = {'category': 'группа', 'damage': 'урон', 'properties': 'свойства', 'versatile': 'урон двумя руками',
               'range': 'дистанция', 'ammo': 'боеприпасы', 'mastery_as': 'приём как', 'ac': 'КД', 'strength': 'Сила',
               'stealth': 'Скрытность', 'slot': 'место', 'focus': 'фокусировка',
               'magic': 'магическая'}    # поле словами отказа
FLAGS = ('stealth', 'magic')    # отметки: да/нет
# где поле своей вещи лежит в своей записи — ключи по вложению (правка внесённой, `edited_record`)
FIELD_PATHS = {'category': ('category',), 'magic': ('magic',), 'ac': ('build', 'ac'), 'strength': ('build', 'strength'),
               'stealth': ('build', 'stealth'), 'slot': ('build', 'slot'), 'focus': ('build', 'focus'),
               **{k: ('build', 'weapon', k) for k in OWN_WEAPON}}
MERGED = ('build', 'weapon')    # объекты записи, что правка дополняет по ключам; прочие поля — заменой


def said_fields(fields):
    """
    Названные поля своей вещи из `fields` ({поле: значение}) → {поле: значение}: строка не пустая, список — с непустым
    словом, отметка (`FLAGS`) — да (`True`); отметка не да/нет — отказ: «магическая» строкой молча не терять.
    """
    out = {}
    for k in OWN_FIELDS:
        v = fields.get(k)
        if k in FLAGS:
            if v not in (None, True, False):
                raise ItemRefError('%s — да или нет, а не «%s»' % (FIELD_WORDS[k], v))
            if v:
                out[k] = True
        elif isinstance(v, list):
            if any(str(x).strip() for x in v):
                out[k] = v
        elif v is not None and str(v).strip():
            out[k] = str(v).strip()
    return out


def cleared_fields(fields):
    """
    Снятые поля своей вещи из `fields` ({поле: значение}) у правки внесённой → [поле] по порядку `OWN_FIELDS`: пустая
    строка, список без слов, отметка «нет» (`False`); не названное (`None`, нет ключа) не снято.
    """
    said = said_fields(fields)
    return [k for k in OWN_FIELDS if fields.get(k) is not None and k not in said]


def _known(values, word):
    """Значение из `values` под словом `word` без учёта регистра («священный символ» — «Священный символ»); нет — как
    есть: годность назовёт `ownform.own_faults`."""
    return next((x for x in values if x.lower() == word.lower()), word)


def _whole(k, v):
    """Целое поля `k` словами («15») или отказ с названием поля."""
    if not re.fullmatch(r'\d+', v, re.ASCII):
        raise ItemRefError('%s — целое число, а не «%s»' % (FIELD_WORDS[k], v))
    return int(v)


def _by_word(values, word, k):
    """Код словаря `values` ({код: подпись}) по коду или подписи `word` (регистр не важен); нет — отказ с перечнем."""
    low = word.lower()
    found = next((code for code, label in values.items() if low in (code.lower(), str(label).lower())), None)
    if found is None:
        raise ItemRefError('%s — нет такого: «%s» (есть: %s)' % (FIELD_WORDS[k], word, ', '.join(values.values())))
    return found


def _damage(refs, v):
    """Урон «1к8 рубящий» — {dice, type}: кость — первым словом, вид — подписью или кодом словаря урона."""
    dice, _sp, kind = v.partition(' ')
    if not kind.strip():
        raise ItemRefError('урон — кость и вид: «1к8 рубящий», а не «%s»' % v)
    types = refs.dictionary()['weapon']['keys']['damage']['keys']['type'].get('values') or {}
    return {'dice': dice, 'type': _by_word(types, kind.strip(), 'damage')}


def _range(v):
    """Дистанция «20/60» (футы, обычная и наибольшая) — {normal, long}."""
    m = re.fullmatch(r'([0-9]+)\s*/\s*([0-9]+)(\s*фт\.?)?', v)
    if not m:
        raise ItemRefError('дистанция — «обычная/наибольшая» в футах: «20/60», а не «%s»' % v)
    return {'normal': int(m.group(1)), 'long': int(m.group(2))}


def _properties(refs, v):
    """Свойства оружия: список или строка через запятую — [свойство справочника, регистр не важен]."""
    items = v if isinstance(v, list) else str(v).split(',')
    return [_known(weapon_terms(refs)['properties'], str(x).strip()) for x in items if str(x).strip()]


def _weapon(refs, said):
    """Поле `build.weapon` из названных полей оружия `said` (ключи `ownform.OWN_WEAPON`); нет ни одного — None."""
    w = {}
    if 'damage' in said:
        w['damage'] = _damage(refs, said['damage'])
    if 'properties' in said:
        w['properties'] = _properties(refs, said['properties'])
    if 'versatile' in said:
        w['versatile'] = said['versatile']
    if 'range' in said:
        w['range'] = _range(said['range'])
    if 'ammo' in said:
        w['ammo'] = _known(weapon_terms(refs)['ammo'], said['ammo'])
    if 'mastery_as' in said:
        w['mastery_as'] = _known(mastery_kinds(refs), said['mastery_as'])
    return w or None


def _ac(refs, said):
    """КД — ключом вида группы (`ownform.AC_KEYS`: у щита прибавка, у доспеха основа); без группы доспеха и щита —
    основа (отказ даст `own_faults`: КД только у доспеха и щита)."""
    return {_ac_key(refs, _category(refs, said.get('category', ''))): _whole('ac', said['ac'])}


def _ac_key(refs, category):
    """Ключ КД `build.ac` по группе `category` (`ownform.AC_KEYS`): у щита прибавка, у доспеха и без группы — основа."""
    kind = next((k for k, cc in own_categories(refs).items() if category in cc), 'armor')
    return AC_KEYS.get(kind, AC_KEYS['armor'])


def _category(refs, word):
    """Группа справочника редакции по названию (регистр не важен): вид оружия, доспеха, щит; нет — как есть."""
    return next((c for cc in own_categories(refs).values() for c in cc if c.lower() == word.lower()), word)


def _build(refs, said):
    """Поле `build` своей записи из названных полей `said`: оружие, КД, Сила, Скрытность, место, фокусировка."""
    b = {}
    weapon = _weapon(refs, said)
    if weapon:
        b['weapon'] = weapon
    if 'ac' in said:
        b['ac'] = _ac(refs, said)
    if 'strength' in said:
        b['strength'] = _whole('strength', said['strength'])
    if said.get('stealth'):
        b['stealth'] = next(iter(refs.dictionary()['stealth'].get('values') or {'disadvantage': ''}))
    if 'slot' in said:
        b['slot'] = _by_word(refs.dictionary()['slot'].get('values') or {}, said['slot'], 'slot')
    if 'focus' in said:
        b['focus'] = {'as': _known(mundane_foci(refs), said['focus'])}
    return b


WORN_SLOTS_OFF = ('armor', 'shield', 'ammo', 'none')    # мест нет у «носимой вещи» окна: доспех и щит — свои виды


def own_options(refs):
    """
    Варианты полей окна «Своя вещь» конструктора по справочнику редакции — то, что разбор (`own_record_from`) и
    проверка (`ownform.own_faults`) примут: `groups` — группы по виду {weapon, armor, shield} (`ownform.own_categories`),
    `damage` — виды урона оружия [{id, label}], `properties` и `ammo` — свойства и боеприпасы оружия справочника по
    алфавиту, `mastery` — виды оружия с приёмом (2024; в 2014 — пусто), `slots` — места носимой вещи [{id, label}]
    (словарь без `WORN_SLOTS_OFF`), `foci` — мирские фокусировки «как …». Едет в текстах окна вещей (`catalog.texts`).
    """
    d = refs.dictionary()
    types = d['weapon']['keys']['damage']['keys']['type'].get('values') or {}
    terms = weapon_terms(refs)
    return {'groups': own_categories(refs), 'damage': [{'id': k, 'label': v} for k, v in types.items()],
            'properties': sorted(terms['properties']), 'ammo': sorted(terms['ammo']), 'mastery': mastery_kinds(refs),
            'slots': [{'id': k, 'label': v} for k, v in (d['slot'].get('values') or {}).items() if k not in WORN_SLOTS_OFF],
            'foci': mundane_foci(refs)}


def own_record_from(refs, fields, ref=None):
    """
    Своя запись строки листа (`itemrecord.RECORD`) из полей `fields` ({поле `OWN_FIELDS`: значение}) или None — ни
    одно не названо. У вещи со ссылкой на запись `ref` — только добавка (`itemrecord.ADDED`), прочее — отказ: число и
    вид готовой вещи даёт её запись. Отказ записи слов — `ItemRefError`; годность записи — `ownform.own_faults`.
    """
    said = said_fields(fields)
    if not said:
        return None
    if ref:
        _added_only(ref, said)
        return {'build': _build(refs, said)}
    out = {'category': _category(refs, said['category'])} if 'category' in said else {}
    build = _build(refs, said)
    if build:
        out['build'] = build
    if said.get('magic'):
        out['magic'] = True
    return out


def _added_only(ref, fields):
    """У вещи по записи `ref` поля `fields` — только добавка (`itemrecord.ADDED`); иное — отказ: число и вид готовой
    вещи даёт её запись."""
    extra = [FIELD_WORDS[k] for k in fields if k not in ADDED]
    if extra:
        raise ItemRefError('у вещи по записи «%s» %s — от записи; добавить можно только место и фокусировку, '
                           'своё — своей вещью без записи' % (ref, ', '.join(extra)))


def edited_record(refs, rec, fields, ref=None):
    """
    Своя запись внесённой вещи `rec` (поле `itemrecord.RECORD` строки, нет — None) после правки полями `fields`
    ({поле `OWN_FIELDS`: значение}): названные (`said_fields`) — разбором `own_record_from` поверх прежних, снятые
    (`cleared_fields`: пустая строка, отметка «нет») — убраны, прочие — как были (слово игрока 18.12.2026). КД без
    группы в правке — по группе записи; новая группа без КД в правке — прежнее число ключом её вида (`_ac_key`: доспех
    стал щитом — прибавка). Не осталось ничего — None: вещь без своей механики. У вещи по записи `ref` — только добавка
    (место, фокусировка; `_added_only`). Годность итога — `ownform.own_faults`.
    """
    said, gone = said_fields(fields), cleared_fields(fields)
    if ref:
        _added_only(ref, gone)
    out = copy.deepcopy(rec) if isinstance(rec, dict) else {}
    words = dict(said)
    if 'ac' in said and 'category' not in said and isinstance(out.get('category'), str):
        words['category'] = out['category']
    for k in gone:
        _drop(out, FIELD_PATHS[k])
    _put(out, own_record_from(refs, words, ref) or {})
    ac = (out.get('build') or {}).get('ac')
    if 'category' in said and 'ac' not in said and isinstance(ac, dict) and len(ac) == 1:
        out['build']['ac'] = {_ac_key(refs, out.get('category', '')): next(iter(ac.values()))}
    return out or None


def _drop(rec, path):
    """Убрать из записи `rec` поле по пути ключей `path` (`FIELD_PATHS`); опустевшие объекты пути — тоже."""
    parents = [rec]
    for k in path[:-1]:
        if not isinstance(parents[-1].get(k), dict):
            return
        parents.append(parents[-1][k])
    parents[-1].pop(path[-1], None)
    for parent, k in zip(reversed(parents[:-1]), reversed(path[:-1])):
        if not parent[k]:
            del parent[k]


def _put(rec, new):
    """Названное `new` (запись `own_record_from`) — в запись `rec` поверх прежнего: объекты `MERGED` — по ключам,
    прочее (группа, урон, КД, фокусировка, списки) — заменой."""
    for k, v in new.items():
        if k in MERGED and isinstance(rec.get(k), dict):
            _put(rec[k], v)
        else:
            rec[k] = v
