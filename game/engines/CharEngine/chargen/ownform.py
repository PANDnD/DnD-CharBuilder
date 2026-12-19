# -*- coding: utf-8 -*-
"""
Форма своей записи вещи листа (поле строки `itemrecord.RECORD`, план «Одежда и свои вещи», Ш4): что в ней бывает и
согласуется ли оно с группой. Своя запись — подмножество записи снаряжения: группа `category` (вид оружия, доспеха,
щит — группы справочника редакции, `own_categories`), сборка `build` (`OWN_BUILD`) и отметка `magic`. Место на теле,
вид доспеха, время надевания, характеристика атаки — от группы, как у записи справочника; своё место — только у вещи
без группы. Значения — словами словарей и справочника редакции: виды урона и Скрытности — словарь сборки, свойства
и боеприпасы оружия — те, что есть у оружия справочника, фокусировка «как …» — мирская фокусировка с классами.
У готовой вещи (со ссылкой на справочник) то же поле — добавка к записи (`itemrecord.added_record`, Ш6): фокусировка
и место, которых у записи, основы и группы нет (`_added_faults`).
Негодную запись сборка не считает и называет ошибкой (`items._own_faults`).
"""
from .dice import roll_valid
from .itemrecord import ADDED, RECORD, added_record, gear_field, own_record
from .slots import base_name
from .stackcount import sheet_item, title_

OWN_KEYS = ('category', 'build', 'magic')    # ключи своей записи
OWN_BUILD = ('slot', 'focus', 'weapon', 'ac', 'strength', 'stealth')    # поля сборки своей записи
# ключи `weapon` своего оружия; своего приёма (`mastery`) нет: приём действует по выбору мастерства вида оружия, а своя
# вещь видом оружия не бывает — `mastery_as` называет вид, чей приём она берёт (2024, слово игрока 17.12.2026;
# `sheet_weapon_marks._mastery`)
OWN_WEAPON = ('damage', 'properties', 'versatile', 'range', 'ammo', 'mastery_as')
FOCUS_FILES = ('equipment', 'tools')    # справочники мирских фокусировок (`focus.as`)
NO_CATEGORY_SLOTS = ('armor', 'shield')    # места, что даёт только группа: доспех и щит — со своей группой
AC_KEYS = {'armor': 'base', 'shield': 'bonus'}    # ключ КД `build.ac` по виду группы: основа доспеха, прибавка щита


def own_categories(refs):
    """
    Группы снаряжения редакции по виду своей вещи — {'weapon', 'armor', 'shield': [группа]}: группы записей с оружием
    (`build.weapon`), с КД доспеха (`ac.base`) и с прибавкой щита (`ac.bonus`), по порядку справочника.
    """
    out = {'weapon': {}, 'armor': {}, 'shield': {}}
    for rid, rec in refs.records.items():
        if refs.file[rid] != 'equipment' or not rec.get('category'):
            continue
        b = rec.get('build') or {}
        ac = b.get('ac') or {}
        for kind, has in (('weapon', b.get('weapon')), ('armor', 'base' in ac), ('shield', 'bonus' in ac)):
            if has:
                out[kind][rec['category']] = True
    return {k: list(v) for k, v in out.items()}


def mundane_foci(refs):
    """Мирские фокусировки справочника редакции с классами (`FOCUS_FILES`, `build.focus.classes`) — [id] по порядку:
    чем может быть фокусировка «как …» своей вещи и добавки."""
    return [rid for rid, rec in refs.records.items() if refs.file[rid] in FOCUS_FILES
            and (((rec.get('build') or {}).get('focus') or {}).get('classes'))]


def weapon_terms(refs):
    """Свойства и боеприпасы оружия справочника редакции — {ключ `weapon`: {значение}}."""
    out = {'properties': set(), 'ammo': set()}
    for rid, rec in refs.records.items():
        w = (rec.get('build') or {}).get('weapon') if refs.file[rid] == 'equipment' else None
        if isinstance(w, dict):
            out['properties'] |= set(w.get('properties') or [])
            out['ammo'] |= {w['ammo']} if w.get('ammo') else set()
    return out


def mastery_kinds(refs):
    """Виды оружия справочника редакции с приёмом (`build.weapon.mastery`, 2024) — [id] по порядку; в 2014 — []."""
    return [rid for rid, rec in refs.records.items() if refs.file[rid] == 'equipment'
            and isinstance((rec.get('build') or {}).get('weapon'), dict) and rec['build']['weapon'].get('mastery')]


def _whole(n):
    """Целое больше 0 (не да/нет)."""
    return type(n) is int and n > 0


def _listed(allowed):
    """Перечень допустимого для замечания: «a, b, c»."""
    return ', '.join(sorted(allowed)) if allowed else 'нет'


def _weapon_faults(refs, w):
    """[почему `build.weapon` своей записи негодно]: ключи `OWN_WEAPON`, урон (обязателен: без него строки атаки нет —
    оружие было бы молча пустым), кости, дистанция, приём «как вид» (`mastery_as` — вид оружия с приёмом, `mastery_kinds`;
    в 2014 приёмов нет), значения оружия."""
    if not isinstance(w, dict):
        return ['weapon — объект {%s}' % ', '.join(OWN_WEAPON)]
    out = ['weapon.%s — такого ключа у своего оружия нет (есть: %s)' % (k, ', '.join(OWN_WEAPON)) for k in w
           if k not in OWN_WEAPON]
    damage = w.get('damage')
    types = refs.dictionary()['weapon']['keys']['damage']['keys']['type'].get('values') or {}
    if not (isinstance(damage, dict) and isinstance(damage.get('dice'), str) and roll_valid(damage['dice'])
            and damage.get('type') in types and set(damage) == {'dice', 'type'}):
        out.append('weapon.damage — урон оружия {dice: кость «1к8», type: вид урона (%s)}: у оружия обязателен'
                   % ', '.join('%s — %s' % (k, v) for k, v in sorted(types.items())))
    if 'versatile' in w and not (isinstance(w['versatile'], str) and roll_valid(w['versatile'])):
        out.append('weapon.versatile — кости урона двумя руками («1к10»)')
    r = w.get('range')
    if r is not None and not (isinstance(r, dict) and set(r) == {'normal', 'long'} and _whole(r['normal'])
                              and _whole(r['long']) and r['long'] >= r['normal']):
        out.append('weapon.range — {normal, long}: целые футы больше 0, long не меньше normal')
    kinds = mastery_kinds(refs)
    if 'mastery_as' in w and w['mastery_as'] not in kinds:
        out.append('weapon.mastery_as — вид оружия с приёмом: %s' % _listed(kinds) if kinds else
                   'weapon.mastery_as — у оружия этой редакции приёмов нет')
    terms = weapon_terms(refs)
    for k in ('properties', 'ammo'):
        values = w.get(k, [])
        values = values if k == 'properties' else [values]
        if k in w and not (isinstance(w[k], list if k == 'properties' else str)
                           and all(isinstance(x, str) and x in terms[k] for x in values)):
            out.append('weapon.%s — из оружия справочника: %s' % (k, _listed(terms[k])))
    return out


def _kind_faults(refs, rec, build):
    """
    [почему поля своей записи не сходятся с её группой]: оружие — только у группы оружия и обязательно у неё; КД — у
    доспеха `{base}`, у щита `{bonus}`; Сила и Скрытность — только у доспеха; своё место — только без группы.
    """
    groups = own_categories(refs)
    category = rec.get('category')
    kind = next((k for k, cc in groups.items() if category in cc), None)
    if 'category' in rec and kind is None:
        return ['category — группа оружия, доспеха или щита: %s' % ', '.join(c for cc in groups.values() for c in cc)]
    out = []
    if kind == 'weapon' and 'weapon' not in build:
        out.append('weapon — у группы оружия «%s» обязательно' % category)
    if 'weapon' in build and kind != 'weapon':
        out.append('weapon — только у группы оружия')
    need = AC_KEYS.get(kind)
    ac = build.get('ac')
    if need and not (isinstance(ac, dict) and set(ac) == {need} and _whole(ac[need])):
        out.append('ac — {%s: целое больше 0} у группы «%s»' % (need, category))
    elif not need and ac is not None:
        out.append('ac — только у доспеха и щита (с группой)')
    for k in ('strength', 'stealth'):
        if k in build and kind != 'armor':
            out.append('%s — только у доспеха' % k)
    if 'strength' in build and not _whole(build['strength']):
        out.append('strength — целое больше 0')
    stealth = refs.dictionary()['stealth'].get('values') or {}
    if 'stealth' in build and build['stealth'] not in stealth:
        out.append('stealth — %s' % _listed(stealth))
    if 'slot' in build and kind is not None:
        out.append('slot — место даёт группа «%s», своего нет' % category)
    return out


def _slot_focus_faults(refs, build):
    """[почему место и фокусировка своей записи негодны]: место — из словаря, кроме доспеха и щита; фокусировка —
    `{as: мирская фокусировка с классами}` (`FOCUS_FILES`)."""
    out = []
    slots = [k for k in (refs.dictionary()['slot'].get('values') or {}) if k not in NO_CATEGORY_SLOTS]
    if 'slot' in build and build['slot'] not in slots:
        out.append('slot — место из словаря: %s' % ', '.join(slots))
    if 'focus' in build:
        foci = mundane_foci(refs)
        focus = build['focus']
        if not (isinstance(focus, dict) and set(focus) == {'as'} and focus['as'] in foci):
            out.append('focus — {as: мирская фокусировка}: %s' % ', '.join(foci))
    return out


def good_own(refs, x):
    """
    Своя запись вещи листа `x` (`itemrecord.own_record`), если она годна (`own_faults` пусто), со сборкой объектом; не
    своя вещь или запись негодна — None. Одно правило у сборки листа (`items._from_sheet`), боя (`gearweapons.own_record_of`)
    и подсказки строки окна конструктора (`server.inventory.tips`).
    """
    own = own_record(x)
    return dict(own, build=own.get('build') or {}) if own is not None and not own_faults(refs, x) else None


def own_magic(own):
    """
    Правка магического оружия годной своей записи `own` (`good_own`): «магическая» (`magic`) — {} (магическое оружие
    без прибавок: атака магическая, чисел не меняет, слово игрока 17.12.2026), иначе None. Одно правило у листа
    (`sheet_attacks.Attacks._magic`: пометка «Магическое») и боя (`attackwith._row_magic`, `gearweapons.magic_thing`).
    """
    return {} if own and own.get('magic') else None


def good_added(refs, x):
    """
    Добавка к записи готовой вещи листа `x` (`itemrecord.added_record`), если она годна (`own_faults` пусто); нет или
    негодна — None. Сборка листа кладёт её вещи сборки (`items._from_sheet`: `added`, место — `itemrecord.entry_row`).
    """
    added = added_record(x)
    return added if added is not None and not own_faults(refs, x) else None


def _added_faults(refs, x, rec):
    """
    [почему добавка к записи готовой вещи листа `x` негодна]: объект {build: {поля `ADDED`}}, не пустой; поле — только
    то, чего у записи, основы и группы нет (`itemrecord.gear_field` строки без добавки): заданное записью не меняется
    (слово игрока 15.12.2026); место и фокусировка — `_slot_focus_faults`.
    """
    build = rec.get('build') if isinstance(rec, dict) else None
    if not (isinstance(rec, dict) and set(rec) == {'build'} and isinstance(build, dict) and build
            and set(build) <= set(ADDED)):
        return ['своя запись (%s) — у вещи со ссылкой на справочник только добавка {build: {%s}}'
                % (RECORD, ', '.join(ADDED))]
    free = addable_fields(refs, x)
    out = ['build.%s — у записи «%s» уже есть: заданное записью не меняется' % (k, sheet_item(x)[0])
           for k in build if k not in free]
    return out + _slot_focus_faults(refs, build)


def addable_fields(refs, x):
    """
    Что готовой вещи листа `x` можно добавить (`itemrecord.ADDED`, по порядку): поле, которого нет у записи, основы и
    группы (`itemrecord.gear_field` строки без добавки); заданное записью не меняется (слово игрока 15.12.2026). Одно
    правило у проверки добавки (`_added_faults`) и окна «Изменить» конструктора (`server.inventory.page_rows`).
    """
    bare = {k: v for k, v in x.items() if k != RECORD}
    return [k for k in ADDED if not gear_field(refs, bare, k)]


def own_faults(refs, x):
    """
    [почему своя запись вещи листа `x` негодна] словами отказа: «своя вещь «Топор деда»: weapon.damage — …»; у вещи
    без поля `RECORD` — []. У вещи со ссылкой (`ref`) — добавка к записи (`_added_faults`); своя запись — объект
    `OWN_KEYS`; `magic` — да/нет; `build` — объект `OWN_BUILD`; название без пометки места (`slots.base_name`) — не id
    записи справочника (своё название на записи — ссылкой, id своей вещи не совпадает ни с одной записью: строка атаки,
    хоумбрю кампании); пустой записи (без группы, полей и отметки) нет; поля согласуются с группой (`_kind_faults`),
    место и фокусировка — `_slot_focus_faults`, оружие — `_weapon_faults`.
    """
    if RECORD not in x:
        return []
    head, rec = 'своя вещь «%s»: ' % title_(x), x[RECORD]
    if x.get('ref'):
        return ['вещь «%s»: %s' % (title_(x), why) for why in _added_faults(refs, x, rec)]
    if not isinstance(rec, dict):
        return [head + 'своя запись (%s) — объект {%s}' % (RECORD, ', '.join(OWN_KEYS))]
    build = rec.get('build', {})
    out = ['%s — такого ключа у своей записи нет (есть: %s)' % (k, ', '.join(OWN_KEYS)) for k in rec if k not in OWN_KEYS]
    if 'magic' in rec and not isinstance(rec['magic'], bool):
        out.append('magic — да или нет (true, false)')
    if not isinstance(build, dict):
        return [head + x for x in out + ['build — объект {%s}' % ', '.join(OWN_BUILD)]]
    out += ['build.%s — такого поля у своей вещи нет (есть: %s)' % (k, ', '.join(OWN_BUILD)) for k in build
            if k not in OWN_BUILD]
    if base_name(refs, x) in refs.records:
        out.append('название — запись справочника: своей вещи — своё название, вещь по записи — ссылкой (ref)')
    if not (rec.get('category') or build or rec.get('magic')):
        out.append('пустая — нужна группа, поле сборки или отметка «магическая»')
    out += _kind_faults(refs, rec, build) + _slot_focus_faults(refs, build)
    if 'weapon' in build:
        out += _weapon_faults(refs, build['weapon'])
    return [head + x for x in out]
