# -*- coding: utf-8 -*-
"""
Запись вещи листа: по чему лист считает вещь снаряжения. Один доступ для читателей строки листа (место на теле, руки,
группы и фокусировка — `slots`, `castparts`, `attach`; движок — `dm char item`, бой) и сборки листа (атаки, КД,
безоружный бой — `counted_record`): у вещи со ссылкой на запись справочника — эта запись и основа магической вещи
(`item_base`), поле — записи, основы или их категории (`gear_field`). У своей вещи (без ссылки) — своя запись в строке
(`record`, `own_record`; форма — `ownform.own_faults`); у вещи без ссылки и без своей записи — запись её названия, если
есть. У готовой вещи (со ссылкой) то же поле — добавка к записи (`added_record`): фокусировка и место, которых у записи
нет; читается после записи.
Импортирует только правило рук (`gearrow.hands_of`) и ссылку строки (`stackcount.sheet_item`): `slots` зовёт его, а не
наоборот.
"""
from .gearrow import hands_of
from .stackcount import sheet_item

# Поле строки листа: своя запись вещи без ссылки на справочник — `category` (группа снаряжения: вид оружия, доспеха,
# щит), `build` (поля сборки своей вещи, `ownform.OWN_BUILD`) и отметка `magic` (магическая вещь). Лист самодостаточен:
# запись едет со строкой (слово игрока 15.12.2026). У вещи со ссылкой — добавка `{build: {ADDED}}` (`added_record`).
RECORD = 'record'
# поля сборки добавки к записи готовой вещи: только то, чего у записи, основы и группы нет (слово игрока 15.12.2026)
ADDED = ('focus', 'slot')


class ItemRecord:
    """
    Запись справочника, по которой лист считает вещь: id (`id`), сама запись (`record`) и её сборка с наследованием
    основы (`build()`, `Refs.build`).
    """

    def __init__(self, refs, rid):
        self.refs, self.id, self.record = refs, rid, refs.records[rid]

    def build(self):
        """Поле `build` записи с наследованием основы разновидности (`Refs.build`)."""
        return self.refs.build(self.id)


class OwnRecord(ItemRecord):
    """Своя запись вещи листа (`own_record`) под id-названием вещи: сборка — её `build` как есть (основы у неё нет)."""

    def __init__(self, refs, rid, record):
        self.refs, self.id, self.record = refs, rid, record

    def build(self):
        """Поле `build` своей записи (`own_record` — объект); нет — пусто."""
        return self.record.get('build') or {}


def own_record(x):
    """
    Своя запись вещи листа `x` (поле `RECORD`) — у вещи без ссылки на справочник (`ref`), в форме, которую читатели
    строки прочтут не падая: объект, группа — строка, `build` и его `weapon`, `focus`, `ac` — объекты, свойства оружия —
    список строк. Нет, не такая или у вещи со ссылкой — None. Годна ли запись по сути, решает `ownform.own_faults`:
    сборка считает только годную (`items._from_sheet`), негодная — ошибка сборки.
    """
    rec = x.get(RECORD)
    if not isinstance(rec, dict) or x.get('ref'):
        return None
    build = rec.get('build', {})
    readable = (isinstance(build, dict) and isinstance(rec.get('category', ''), str)
                and all(isinstance(build.get(k, {}), dict) for k in ('weapon', 'focus', 'ac'))
                and isinstance((build.get('weapon') or {}).get('properties', []), list)
                and all(isinstance(p, str) for p in (build.get('weapon') or {}).get('properties', [])))
    return rec if readable else None


def added_record(x):
    """
    Добавка к записи готовой вещи листа `x` (поле `RECORD` у вещи со ссылкой `ref`) — только поля `ADDED` её `build`, в
    форме, которую читатели прочтут не падая (`focus` — объект): {build: {focus, slot}}. Нет полей, не такая или вещь
    без ссылки — None. Годна ли добавка (поле, которого у записи нет), решает `ownform.own_faults`.
    """
    rec = x.get(RECORD)
    build = rec.get('build') if isinstance(rec, dict) and x.get('ref') else None
    if not isinstance(build, dict) or not isinstance(build.get('focus', {}), dict):
        return None
    added = {k: build[k] for k in ADDED if k in build}
    return {'build': added} if added else None


def magic_row(refs, x):
    """
    Вещь листа `x` — магическая: своя вещь — по отметке `magic` своей записи (`own_record`), иначе — запись её ссылки
    или названия из справочника магических предметов. Читатель — предел места на теле (`slots.limited`).
    """
    own = own_record(x)
    return bool(own.get('magic')) if own is not None else refs.file.get(sheet_item(x)[0]) == 'magic-items'


def item_base(refs, rid, of=None):
    """
    Основа магической вещи `rid` — запись снаряжения, по которой она считается: `of` (`ref.of` вещи листа: «Доспех, +1»
    на латах), без него — основа, записанная в предмете (`base_item`: «Эльфийская кольчуга» — кольчужная рубаха, «Щит,
    +1» — щит); нет — None. Разойтись им не даёт `itemref.item_ref`: у предмета с `base_item` другой `of` — отказ.
    Одна на место и руки вещи, описание по записи, сборку и подсказки окна.
    """
    return of or refs.build(rid).get('base_item')


def item_record(refs, x):
    """
    Записи вещи листа `x` по порядку, в котором читается её поле: своя вещь — только своя запись (`own_record`, id —
    название); иначе запись по ссылке `ref.id`, без ссылки — по названию (`stackcount.sheet_item`), затем основа
    магической вещи (`item_base`: `ref.of`, без него `base_item` записи), последней — добавка к записи (`added_record`:
    заданное записью она не меняет). У вещи без записи и добавки — []. → [ItemRecord].
    """
    rid, _n = sheet_item(x)
    own = own_record(x)
    if own is not None:
        return [OwnRecord(refs, rid, own)]
    ids = (rid, item_base(refs, rid, (x.get('ref') or {}).get('of')))
    added = added_record(x)
    return ([ItemRecord(refs, r) for r in ids if r and r in refs.records]
            + ([OwnRecord(refs, rid, added)] if added else []))


def gear_field(refs, x, field):
    """
    Поле `build` `field` вещи листа `x` или None: её записи; у магической вещи на основе (`item_base`: «Доспех, +1» на
    латах, «Эльфийская кольчуга» — кольчужная рубаха) — основы; у доспеха из справочника снаряжения — его категории
    («Средний доспех») — по записям `item_record`. Место на теле (`slot`, `slots.place_of`), время надевания и снятия
    доспеха (`donning`, `doffing` — `dm char item`).
    """
    for r in item_record(refs, x):
        value = r.build().get(field) or refs.build(r.record.get('category') or '').get(field)
        if value:
            return value
    return None


def hands_needed(refs, x):
    """
    Сколько рук занимает вещь листа в руках: наибольшее `hands` свойств оружия первой её записи `item_record` со
    свойствами (у магической — основы: «Двуручное» — 2), без такой — одна.
    """
    for r in item_record(refs, x):
        properties = (r.build().get('weapon') or {}).get('properties') or []
        if properties:
            return hands_of(properties, refs.records.get)
    return 1


def counted_id(refs, v):
    """
    Id записи снаряжения, по которой сборка листа считает вещь `v` (`items._from_sheet`, строка умения, запись общего
    владения: `{id, ref, of}`): сама она (`ref` — снаряжение; своя вещь — её название) или основа магической
    (`item_base`: `of` вещи листа, у стартовой — `base_item` записи). Магическая без основы — None.
    """
    return v['id'] if v['ref'] == 'equipment' else item_base(refs, v['id'], v.get('of'))


def counted_record(refs, v):
    """
    Запись снаряжения, по которой сборка листа считает вещь `v` (`counted_id`): своя запись своей вещи (`own` —
    `items._from_sheet`), иначе запись справочника; её `build.weapon` — строка атаки, `build.ac` — КД доспеха и щита,
    `category` — вид оружия и доспеха, владение; нет — None.
    """
    return v['own'] if v.get('own') else refs.records.get(counted_id(refs, v))


def entry_row(v):
    """
    Строка листа вещи сборки `v` для читателей строки (`slots.place_of`, `hands_needed`): своя вещь — название и своя
    запись, иначе — ссылка на запись и основу (`of`) и добавка к записи (`added`: место, что задал игрок).
    """
    if v.get('own'):
        return {'name': v['id'], RECORD: v['own']}
    return {'name': v['id'], 'ref': {'id': v['id'], 'of': v.get('of')},
            **({RECORD: v['added']} if v.get('added') else {})}
