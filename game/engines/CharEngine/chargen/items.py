# -*- coding: utf-8 -*-
"""
Лист героя, вещи: какие вещи листа знает справочник (снаряжение и магические предметы), что
из них действует (надето или по условию `build.if` `item` — при себе; у требующих настройки — ещё и
настроено), предел настройки, условие настройки (`build.requires` предмета: «требуется настройка
бардом» — `_attune_condition`) и действие магических предметов — белым списком полей: прибавка к КД и КД без
доспеха (`ac`, с условием `ac.if`), скорость (`speed`, с условием `speed.if` — строкой) и прочие — с читателем каждого в
`GEAR_BUILD_READ` (поля `build` вещей обоих справочников — снаряжения и магических предметов — по файлам); заряды
магических предметов — ресурсы листа (`_item_resources`). Сопротивления
предмета — `mech`, не `build` (читает `_standing_mech`). Новое поле `build` у вещи само в героя не попадает —
его надо прочесть и назвать в `GEAR_BUILD_READ`; поле не из него — нарушение набора справочников
(`refcheck_resources.item_build_read`).
"""
from .faults import Fault
from .gearrow import inactive_reason, magic_works, needs_attunement
from .itemrecord import entry_row, item_base
from .ownedline import line_marks
from .ownform import good_added, good_own, own_faults
from .refbuild import numbered_ids, part_resource, resource_title
from .slots import (GEAR_FILES, attack_groups, attunement_limit, base_name, counted_attuned, found_resources,
                    item_charges, item_part_resources, item_spell_build, magic_build,
                    refused_attuned, stock_flag, overflow, over_attunement, place_of, attuned_of, dons_itself, has_room)
from .stackcount import sheet_item, title_

# Место ошибки вещей (надето или настроено больше положенного, условие настройки) — список вещей героя.
ITEMS_PATH = ('items',)

# Поля `build` вещей, которые кто-то читает, по справочникам: {файл: {поле: читатель}}. Читатель — модуль chargen,
# через точку функция («items._magic_items_in_play»; у функции с именем поля аргументом — и её вызовы с ним в chargen:
# `gearrow.property_flag`, `sheet_rolls._bonus_rows`), или путь движка («engine/dmlib/…»). Одна копия списка: белый список
# действия магического предмета (`_magic_items_in_play`) и поля других модулей. Поле не отсюда — никто не читает
# (`refcheck_resources.item_build_read`); честность списка (имя поля — ключом `.get`/`[]` у каждого читателя, разбор
# `ast`) — тест форм трат движка (`t_spend_forms.py`).
GEAR_BUILD_READ = {
    'magic-items': {
        'slot': 'slots.place_of (место на теле)',
        'focus': 'slots.focus_for (заклинательная фокусировка: для заклинаний каких классов)',
        'requires': 'items._attune_condition, items._attune_conditions (условие настройки)',
        'inherit_base': 'refs.record_inherited_build (разновидность берёт сборку основы: Refs.build, бой и сверки — '
                        'recordmerge.record_build, formcheck.with_base), '
                        'refs._base_texts (и текст основы — refs.record_texts: gearrow.magic_item_text, показ записи), '
                        'shown._base_keys (показ записи: сборка с основой и текст основы)',
        'if': 'gearrow.inactive_reason (признак item: ITEM_CHECKED; его зовёт items._active)',
        'base_item': 'itemrecord.item_base (основа вещи листа)',
        'base_armors': 'itemref (основа вещи: dm char item --of)',
        'magic_weapon': 'sheet_attacks, sheet_unarmed, gearrow.weapon_magic (правка строки атаки; кости при попадании — '
                        'пункт `on_attack` sheet_on_hit, их цена — «Кто тратит» и бой через spending.hit_prices; '
                        'возврат в руку `returns` — бой, thrown.thrown_off)',
        'ac': 'items._magic_items_in_play (не доспех и не щит), sheet_gear (доспех и щит)',
        'proficient': 'sheet_gear (владение доспехом)',
        'armor_no_drawbacks': 'sheet_gear (без недостатков доспеха)',
        'asi': 'abilities._item_parts (с вещами)',
        'asi_max': 'abilities._item_parts (с вещами)',
        'ability_set': 'abilities._item_parts (с вещами)',
        'asi_max_raise': 'sources',
        'proficiency_plus': 'abilities._proficiency',
        'save_bonus': 'sheet_rolls._bonus_rows (через _standing_mech)',
        'check_bonus': 'sheet_rolls._bonus_rows (через _standing_mech)',
        'speed': 'items._magic_items_in_play (_give_speed)',
        'senses': 'items._magic_items_in_play',
        'senses_add': 'items._magic_items_in_play',
        'weapons': 'items._magic_items_in_play (владение — только в листе)',
        'tools': 'items._magic_items_in_play (владение инструментом — только в листе, как оружие)',
        'heavy_armor_speed': 'items._magic_items_in_play (штраф скорости тяжёлого доспеха — как у умения, '
                             'given.heavy_armor_given)',
        'languages': 'items._magic_items_in_play (языки вещей)',
        'marks': 'items._magic_items_in_play (пометки к языку, который дала вещь, и к её скорости: ownedline.line_marks; '
                 'скорость — окно «Скорости», sheet._provisos)',
        'weapon_bonus': 'items._magic_items_in_play (прибавки строки атаки)',
        'spell_bonus': 'items._magic_items_in_play (числа листа заклинаний)',
        'cover_ignore': 'items._magic_items_in_play (поле листа coverIgnore и строки окна — sheet_hints; бой — '
                        'engine/dmlib/commands/coverignore.py)',
        'own_use': 'spending.own_use (отметка: своё применение вещи заряда не тратит)',
        'spells': 'slots.item_spell_build (вещь — источник заклинаний, items._item_spell_sources: способ `item` карточки, '
                  'sheet_spells; строки ресурсов заклинаний по копиям — items._item_part_resources; бой — '
                  'engine/dmlib/commands/castway.py)',
        'hp_plus': 'items._magic_items_in_play',
        'resource': 'slots.item_charges (заряды вещи: строка ресурса листа — items._item_resources, подпись свойства '
                    '`label` — refbuild.resource_title, resourceIds строки '
                    'атаки — sheet_attacks через него; пересчёт листа `dm char item` — inventory.named_in_sheet через '
                    'slots.item_resources)',
        'found': 'itemref.stock_roll (бросок запаса при находке: пределы `--stock`, `itemref.item_stock`; «всего» '
                 'ресурса с меткой found — из ref.stock копии, items._copy_rows)',
        'regain': 'sheet_resources._resource_row (только замена — сколько зарядов в событие кода `restore` ресурса вещи; '
                  'добавка у вещи — нарушение набора справочников)',
        'spend': 'sheet_spent._item_spends (цена применения вещи своими зарядами — «Кто тратит»; бой — '
                 'fight_costs._resource_bill через spending.bill)',
        'options': 'sheet_spent._item_spends (свойства вещи со своей ценой — «Кто тратит»; бой — '
                   '`combat use --option`, spending.bill; цена варианта — spending.option_price), refbuild.part_resource '
                   '(свой счётчик варианта `resource`: название строки листа по копиям — items._item_part_resources), '
                   'slots.row_option (строка счётчика варианта: «Кто тратит» и бой — namedspend._charged_item)',
        'scroll_copy': 'engine/dmlib/commands/char_spellbook.py (переписать со свитка в книгу: свиток ли строка '
                       'снаряжения и проверка — `dm char spellbook --scroll`)',
        'scroll_cast': 'engine/dmlib/commands/castnumbers.py (СЛ и атака заклинания со свитка по кругу — бой)',
    },
    'equipment': {
        'weapon': 'sheet_attacks, gearrow (оружие: урон, свойства, дистанция)',
        'ac': 'sheet_gear, gearrow (доспех и щит)',
        'stealth': 'sheet_gear, gearrow (помеха Скрытности)',
        'strength': 'sheet_gear, gearrow (требование Силы)',
        'armor_kind': 'sheet_gear; itemref (вид доспеха)',
        'heavy_armor_speed': 'sheet_gear (штраф скорости при нехватке Силы — у группы тяжёлого доспеха)',
        'heavy': 'gearrow.property_flag (флаг свойства оружия «Тяжёлое»), gearrow.heavy_hinders (размеры с помехой — '
                 'sizes; лист и бой)',
        'heavy_abilities': 'gearrow.heavy_ability_hinders («Тяжёлое» 2024: помеха по порогу характеристики)',
        'marks': 'gearrow.item_text (пометки вещи к себе — строкой вещи листа; у свойств и мастерства оружия строка '
                 'атаки их пока не показывает)',
        'proficient': 'sheet_attacks (владение без выбора: безоружный удар)',
        'attack_ability': 'sheet_weapon_filter (характеристика атаки)',
        'unarmed': 'sheet_attacks, sheet_unarmed (безоружный удар)',
        'dual_wield': 'gearrow.property_flag (флаг свойства «Лёгкое» — бой двумя)',
        'improvised': 'sheet_attacks (импровизированное)',
        'ranged': 'sheet_attacks (дальнобойное; ещё gearrow.weapon_kinds — сборка группы параметром)',
        'thrown': 'gearrow.property_flag (флаг свойства «Метательное»)',
        'reach_bonus': 'gearrow.reach_feet (прибавка свойства «Досягаемость» к досягаемости атаки — лист и бой)',
        'hands': 'gearrow (двуручное)',
        'contents': 'slots.kit_contents (набор — вещами в лист; через него — info.item и info.contents, плашки варианта)',
        'slot': 'slots.place_of (место на теле)',
        'focus': 'slots.focus_for (заклинательная фокусировка: для заклинаний каких классов)',
        'attach': 'itemrecord.gear_field; attach.attach_place (крепится на вещь листа: эмблема — на щит)',
        'pouch': 'itemrecord.gear_field; castparts.pouch_of (мешочек с компонентами: материал заклинания)',
        'donning': 'itemrecord.gear_field; engine/dmlib/commands/armortime.py (время надевания доспеха: отказ в бою, '
                   'строка вне боя — `armor_time`)',
        'doffing': 'itemrecord.gear_field; engine/dmlib/commands/armortime.py (время снятия доспеха — `armor_time`)',
    },
}
# Строки раздела, к которым сборка берёт пометки вещи (`build.marks` с `field`, `_magic_items_in_play`): язык, который дала
# вещь, и её скорость. Пометку вещи к другой строке (доспехи, оружие, инструменты, чувства) сборка не читает — сверка
# данных отказывает ей (`dmlib.markcheck.line_mark_faults`).
ITEM_LINE_MARKS = ('languages', 'speed')


def weapon_fits(refs, weapon, row_filter, properties=None, category=None):
    """
    Подходит ли оружие (id записи снаряжения — основа вещи) под фильтр оружия (форма
    `weapon_filter` словаря): `ids` — одно из них (категории раскрываются), `properties` — все
    эти свойства, `except` — ни одного. Без фильтра — подходит. `properties` — свойства строки
    атаки (у магического — с его свойствами сверх основы); без них — `weapon.properties`
    записи, у записи без `weapon` (боеприпасы) — никаких. `category` — категория снаряжения
    строки умения-оружия («Психический клинок» — простое рукопашное): её `основа` — id умения,
    под `ids` она подходит по категории. Все проверки «к какому оружию» —
    здесь: строки атаки, выбор оружия, основа магического оружия и доспеха в движке (`dm char item --of`).
    """
    if not row_filter:
        return True
    if properties is None:
        properties = (refs.build(weapon).get('weapon') or {}).get('properties') or []
    if row_filter.get('ids') and weapon not in refs.expand('equipment', row_filter['ids']) \
            and category not in row_filter['ids']:
        return False
    if not set(row_filter.get('properties') or []) <= set(properties):
        return False
    return not set(row_filter.get('except') or []) & set(properties)


class MagicItems:
    def _from_sheet(self, gear_items):
        """
        Вещи снаряжения листа (`{name, worn, attuned, bound, ref, counter}`; `bound` — умения, к которым
        вещь привязана: оружие договора; `counter` — ссылка на чужой счётчик зарядов; `stock` — запас, заданный мастером
        при находке, `ref.stock`), которые знает справочник
        снаряжения или магических предметов, — с отметками листа; у магической — основа (`of`:
        `itemrecord.item_base`: ссылка листа или `base_item` записи, «Эльфийская кольчуга» — кольчужная рубаха); `sheet_row` — сама
        строка листа (`row` вещи — строка атаки умения, `sheet_attacks`); `item`, `first`, `spare` — её
        вещь для строки атаки (`slots.attack_groups`: стопка, отделённый и надетый экземпляр — одна вещь). Своя вещь
        с годной своей записью (`ownform.good_own`) — как снаряжение (`ref`
        'equipment') под id-названием, запись — `own` (её читает `itemrecord.counted_record`); у готовой — годная
        добавка к записи (`added`, `ownform.good_added`: место, что задал игрок, — `itemrecord.entry_row`). Прочие
        (найденные, без записи; своя с негодной записью — ошибка `_own_faults`) в расчёт не идут — их строки атаки
        обновление листа оставляет.
        """
        out, groups = [], {id(x): g for g in attack_groups(self.refs, gear_items) for x in g['rows']}
        for x in gear_items:
            rid, n = sheet_item(x)
            own = good_own(self.refs, x)
            file_ = 'equipment' if own is not None else self.refs.file.get(rid)
            if file_ not in GEAR_FILES:
                continue
            # название листа (ключ строки, без числа): им названы окна КД («Кольчуга отца») и надетое; строка атаки — вещью (`item`)
            name = title_(x) or rid
            g = groups[id(x)]
            out.append({'id': rid, 'ref': file_, 'name': name, 'sheet_row': x, 'item': g['name'], 'first': g['first'],
                        'spare': g['spare'], 'count': n, 'stock': (x.get('ref') or {}).get('stock'),
                        'worn': x.get('worn'), 'attuned': x.get('attuned'), 'bound': x.get('bound') or [],
                        'counter': x.get('counter'),
                        **({'own': own, 'of': None} if own is not None else
                           {'of': item_base(self.refs, rid, (x.get('ref') or {}).get('of')),
                            'added': good_added(self.refs, x)})})
        return out

    def _active(self, v):
        """
        Магический предмет действует: по условию записи (`build.if`, признак `item` —
        `gearrow.ITEM_CHECKED`) — надет (без признака), при себе (`carried`: в снаряжении листа) или настроен
        (`attuned`: где бы ни был); требующий настройки — ещё и настроен (`_настроен`).
        """
        return v['ref'] == 'magic-items' and self._inactive_reason(v) is None

    def _inactive_reason(self, v):
        """
        Почему магический предмет `v` при себе не действует (`_active`) — код `chargen.gearrow.INACTIVE` правилом
        `gearrow.inactive_reason`. Действует — None.
        """
        return inactive_reason(self.refs.records.get(v['id']) or {}, self.refs.build(v['id']), v)

    def _place_of(self, v):
        """Место вещи сборки на теле (`slots.place_of` по её строке — `itemrecord.entry_row`) или None."""
        return place_of(self.refs, entry_row(v))

    def _armor_or_shield(self, v):
        """Место вещи — доспех или щит: её КД считает `_ac` (бонус магической — к своему варианту)."""
        return self._place_of(v) in ('armor', 'shield')

    def _items_in_play(self):
        """
        Вещи героя — в сборке до листа: снаряжение листа или стартовое, копии изобретателя у
        нового героя, действие магических предметов. Надето больше, чем можно (два доспеха,
        «Щит ×2»), лишняя настройка и негодная своя запись вещи — ошибки: лист с ними не сохранить.
        """
        self.combat_items = self.gear_items if self.on_hand is None else self._from_sheet(self.on_hand)
        if self.on_hand is None:
            self._wear_copies()
        self._attune_conditions()
        self._magic_items_in_play()
        self._item_spell_sources()
        self._worn_faults()
        self._own_faults()

    def _item_spell_sources(self):
        """
        Магические вещи с заклинаниями (`build.spells`: палочки, посохи) — источники заклинаний, как особенность
        (`innate`, `_innate_spell`): вещь при себе, действует она или нет. Вещь одной записи — один источник:
        копии — один способ (`_item_spell_source`). Копия, у которой нет ни одного заклинания (все платят зарядами с
        запасом при находке, а их у неё нет — `_unpaid_spell`: «Клинок удачи» с запасом 0), — не источник: её
        настройка и название способу не идут; нет таких копий — нет и источника. Заклинателем вещь героя не делает
        (`sources_requires._met`).
        """
        by_record = {}
        for v in self.combat_items:
            spells = (item_spell_build(self.refs, v['id']) or {}).get('spells')
            if spells and not all(self._unpaid_spell(v, x) for x in spells):
                by_record.setdefault(v['id'], []).append(v)
        for rid, rows in by_record.items():
            self.item_spells[rid] = self._item_spell_source(rid, rows)
            self.innate[rid] = sp = dict(item_spell_build(self.refs, rid))
            sp['spells'] = self._held_spells(sp['spells'], rows)
            for x in sp['spells']:
                self._innate_spell(rid, x)

    @staticmethod
    def _held_spells(spells, rows):
        """
        Заклинания вещи (`build.spells.spells[]`) с записанным в копию при создании (`held_spell`: «Зачарованное
        оружие» 2024 — заклинания в записи нет): строка `held_spell` — по одной на заклинание, названное строками
        снаряжения этой вещи (`ref.spell`, `dm char item --spell`, окно «Добавить вещь»); не названо — заклинания нет.
        """
        if not any(x.get('held_spell') for x in spells):
            return spells
        # строка листа вещи (`sheet_row`) есть только у вещей из листа и снаряжения; у прочих заклинание не названо
        named = list(dict.fromkeys(s for v in rows if (s := ((v.get('sheet_row') or {}).get('ref') or {}).get('spell'))))
        out = []
        for x in spells:
            out += [dict(x, spell=s) for s in named] if x.get('held_spell') else [x]
        return out

    def _item_spell_source(self, rid, rows):
        """
        Источник заклинаний вещи `rid` (её строки снаряжения `rows`): `title` — название вещи в листе (им её зовёт
        `dm char item`), `resource` — чем платят её заклинания: строки ресурса копий, что действуют (копия — `<id>_N`,
        `_item_resources`; вещь со ссылкой на чужой счётчик — id строки хозяина, `counter`), ни одна не действует — всех,
        зарядов нет — None; `spell_resources` — {id ресурса заклинания: строки его копий тем же правилом}
        (`_item_part_resources`, только ресурсы заклинаний: раз до рассвета на заклинание у каждой копии); `inactive` —
        почему не действует ни одна (`_inactive_reason` первой), иначе None.
        """
        acting = [v for v in rows if self._active(v)]

        def paid(copies):
            ids = [sid for sid, v in copies if any(v is x for x in acting)] or [sid for sid, _v in copies]
            return (ids[0] if len(ids) == 1 else ids) or None
        charges = [(sid, v) for sid, _n, _res, _item, own, v in self._item_resources() if own == rid] + [
            (v['counter']['id'], v) for v in rows if (v.get('counter') or {}).get('id')]
        own_ids = {(x.get('resource') or {}).get('id') for x in item_spell_build(self.refs, rid)['spells']}
        spells = {}
        for sid, _n, res, _item, own, v in self._item_part_resources():
            if own == rid and res['id'] in own_ids:
                spells.setdefault(res['id'], []).append((sid, v))
        v = (acting or rows)[0]
        return {'title': v.get('item', v['name']), 'resource': paid(charges),
                'spell_resources': {res: paid(copies) for res, copies in spells.items()},
                'inactive': None if acting else self._inactive_reason(v)}

    def _magic_items_in_play(self):
        """
        Действие магических предметов, которые действуют (`_active`), — белым списком полей
        (`GEAR_BUILD_READ`: здесь — те, у кого читатель `items._magic_items_in_play`). Прибавка к КД доспеха и щита — не
        здесь: она к их варианту в `_ac`.
        Скорость своего вида от вещей — наибольшая (`_speeds`).
        """
        self.magic_items, self.worn_ids = [], []
        for v in self.combat_items:
            if not self._active(v):
                continue
            rid, b = v['id'], self.refs.build(v['id'])
            self.magic_items.append(rid)
            if v.get('worn'):
                self.worn_ids.append(rid)
            if b.get('ac') and not self._armor_or_shield(v):
                self.ac.append((rid, b['ac']))
            self._give_speed(rid, b.get('speed'))
            for field, senses in (('senses', b.get('senses')), ('senses_add', b.get('senses_add'))):
                for k, n in (senses or {}).items():
                    self._grant(field, rid, (k, n))
            # владение от вещи — только в листе и строке атаки: без `origin`, иначе надетая вещь
            # меняла бы выборы владения рецепта («есть и без этого выбора»)
            for kind, given_ in (('weapons', b.get('weapons')), ('tools', b.get('tools'))):
                for x in given_ or []:
                    if x not in self.proficiencies[kind]:
                        self.proficiencies[kind].append(x)
            # штраф скорости тяжёлого доспеха (2024: «Сапоги ходьбы и прыжков» — 0) — как от умения (`heavy_armor_given`)
            if 'heavy_armor_speed' in b:
                self._grant('heavy_armor_speed', rid, b['heavy_armor_speed'])
            # язык от вещи («Пояс дварфов» — дварфский) — только во «Владении снаряжением», не во
            # владениях героя: строку «Языки» черт `update` сверяет со сборкой без вещей листа, и
            # язык снятой вещи остался бы там навсегда
            foreign = [x for x in b.get('languages') or [] if x not in self.proficiencies['languages']]
            self.item_languages += [x for x in foreign if x not in self.item_languages]
            # пометка вещи к языку («Первичный (Акван, без чтения и письма)» кольца) — только к тому, что дала она:
            # язык, которым герой владеет и без вещей, вещь не ограничивает; тот же язык от двух вещей — пометки обеих.
            # К скорости вещи («Крылатые сапоги» — часы полёта) — к строке её скорости в окне «Скорости». Других строк
            # у вещи нет (`ITEM_LINE_MARKS`)
            for kind, name, texts in line_marks(b.get('marks')):
                if kind in ITEM_LINE_MARKS and (kind != 'languages' or name in foreign):
                    self._grant('line_marks', rid, (kind, name, texts))
            if b.get('weapon_bonus'):
                self.bonuses.append((rid, b['weapon_bonus']))
            # бонус к атаке и СЛ заклинаний — под названием вещи в листе («Указка»): им
            # подписано число «Заклинательства»
            if b.get('spell_bonus'):
                self.spell_bonuses.append((v['name'].split(' — ')[0], b['spell_bonus']))
            # укрытие, которое атаки игнорируют («Волшебная палочка боевого мага»), — тем же названием вещи
            if b.get('cover_ignore'):
                self._grant('cover_ignore', rid, (v['name'].split(' — ')[0], b['cover_ignore']))
            if b.get('hp_plus'):
                self._grant('hp_plus', rid, b['hp_plus'])

    def _item_resources(self):
        """
        Ресурсы магических вещей снаряжения (`build.resource` записи: заряды палочки, посоха) — [(id в листе, название,
        `build.resource`, вещь — первая строка снаряжения её вещи `first`, id записи вещи, строка сборки этой копии)] по
        порядку снаряжения. Ресурс даёт всякая
        магическая вещь в снаряжении, надета она, настроена или нет: заряды — состояние вещи, снятие и повторная
        настройка их не возвращают (слово ведущего чата 3 по совету Р3). Одна копия записи — id ресурса записи,
        несколько (стопка «×2», отделённая «№2») — `<id>_1`, `<id>_2` по порядку (одно правило с ресурсом выбора двух и
        больше — `refbuild.numbered_ids`). Название — `refbuild.resource_title`: ресурса (`name`), иначе вещи (имя строки
        атаки `item`: без пометки места, с «№N» отделённой) с подписью свойства (`label`: «Клинок удачи:
        исполнение желаний»); у нескольких копий одной вещи (стопка) — с номером копии в скобках перед подписью. Вещь со ссылкой
        на чужой счётчик (`counter`: «Камни послания» — пара, счёт у другого листа, движок — `commands.gearcounter`)
        своей строки ресурса не даёт.
        """
        return self._copy_rows([(v, item_charges(self.refs, v['id'])) for v in self.combat_items if not v.get('counter')])

    def _item_part_resources(self):
        """
        Свои счётчики свойств магических вещей снаряжения (`slots.item_part_resources`: ресурс заклинания
        `build.spells.spells[].resource` — «Лира строительства», каждое заклинание раз до рассвета; свой счётчик варианта
        `build.options[].resource` — «Посох грома и молнии», каждое свойство раз до рассвета) — строки того же вида, что
        заряды (`_item_resources`): у каждой копии вещи своя (`<id>_N`), по одной на свойство. Название —
        `refbuild.part_resource` и `refbuild.resource_title`: заклинание и вещь листа в скобках («Изготовление (Лира
        строительства)»), у варианта — вещь и вариант («Посох грома и молнии: Удар молнии»); у нескольких копий — с
        номером копии. Счётчик заклинания, которого у копии нет (`_unpaid_spell`), строки не даёт.
        """
        return self._copy_rows([
            (v, part_resource(self.refs.build(v['id']), res, v.get('item', v['name']), self.refs.title))
            for v in self.combat_items for res in item_part_resources(self.refs, v['id']) if not self._part_unpaid(v, res)])

    def _part_unpaid(self, v, res):
        """
        Свой счётчик `res` копии вещи `v` — у заклинаний, которых у неё нет (`_unpaid_spell`: все строки заклинаний с
        этим ресурсом платят зарядами, которых у копии нет). Счётчик варианта и заклинания с зарядами — False.
        """
        rows = [x for x in (item_spell_build(self.refs, v['id']) or {}).get('spells') or []
                if (x.get('resource') or {}).get('id') == res['id']]
        return bool(rows) and all(self._unpaid_spell(v, x) for x in rows)

    @staticmethod
    def _copy_rows(pairs):
        """
        Строки ресурса копий вещей `pairs` — [(строка снаряжения, ресурс или None)] по порядку снаряжения → [(id в листе,
        название, ресурс, вещь — `first`, id записи, строка сборки этой копии)]: одна копия ресурса — его id, несколько
        (стопка «×2», отделённая «№2», вещи одного ресурса) — `<id>_1`, `<id>_2` по порядку (`refbuild.numbered_ids`);
        название — `refbuild.resource_title`, у нескольких копий одной вещи — с номером копии. Общее у зарядов
        (`_item_resources`) и своих счётчиков свойств вещей (`_item_part_resources`). Ресурс с запасом при находке
        (`found`) — «всего» из запаса этой вещи (`stock`, `_stocked`; после названия свойства `refbuild.part_resource`,
        которое ставит своё «всего»), запаса нет — строки нет (`_stock_notes`).
        """
        pairs = [(v, MagicItems._stocked(v, res)) for v, res in pairs if res]
        pairs = [(v, res) for v, res in pairs if res]
        copies, in_item = {}, {}
        for v, res in pairs:
            n, key = v.get('count') or 1, (v.get('first', v['name']), res['id'])
            copies[res['id']] = copies.get(res['id'], 0) + n
            in_item[key] = in_item.get(key, 0) + n
        ids = {rid: iter(numbered_ids(rid, n)) for rid, n in copies.items()}
        out, nth = [], {}
        for v, res in pairs:
            item = v.get('first', v['name'])
            key = (item, res['id'])
            for _ in range(v.get('count') or 1):
                nth[key] = nth.get(key, 0) + 1
                name = resource_title(res, v.get('item', v['name']), None if in_item[key] == 1 else nth[key])
                out.append((next(ids[res['id']]), name, res, item, v['id'], v))
        return out

    @staticmethod
    def _stocked(v, res):
        """
        Ресурс `res` вещи сборки `v` с запасом при находке: без метки `found` — как есть; с ней — «всего» из запаса
        этой вещи (`stock` — `ref.stock` строки снаряжения, `itemref.item_stock`), запаса нет или он 0 («Клинок удачи»
        с 1к4 − 1 = 0 зарядов) — None (строки нет; заклинания, которые платят только ею, тоже нет — `_unpaid_spell`).
        """
        if not res.get('found'):
            return res
        n = (v.get('stock') or {}).get(res['id'])
        return dict(res, total=n) if n else None

    def _unpaid_spell(self, v, x):
        """
        Заклинание `x` (`build.spells.spells[]`) копии вещи `v` платит зарядами с запасом при находке (`spend` в её
        `build.resource` с `found`), а у копии их нет (`_stocked`: запас не задан или 0) — заклинания у неё нет, и его
        своего счётчика (`resource`: раз до рассвета «Исполнения желаний» Клинка удачи) тоже. То же правило, что «вида
        бусин нет» у чёток.
        """
        own = item_charges(self.refs, v['id'])
        return bool(own and own.get('found') and (x.get('spend') or {}).get('resource') == own['id']
                    and MagicItems._stocked(v, own) is None)

    def _stock_notes(self):
        """
        Заметки листа о вещах с запасом при находке (`slots.found_resources`), у которых он не задан (лист из игры
        до запаса, вещь без `--stock`): строки ресурса у них нет — честно пусто, а не наибольшее и не среднее; как
        задать — `dm char item … --stock` (`slots.stock_flag`: у запаса по видам — по видам). Запас задан, а одного
        вида в нём нет (бусин «Призыва» у чёток не нашли) — не заметка: вида нет у вещи. Заметка, а не ошибка: лист с
        ней сохраняется и пересчитывается.
        """
        for v in self.combat_items:
            build = magic_build(self.refs, v['id'])
            if found_resources(build) and not v.get('stock'):
                self.remarks.append('«%s»: запас задаёт мастер при находке (%s) — не задан, строки ресурса нет: %s'
                                    % (v['name'], build.get('found'),
                                       stock_flag(build, 'dm char item "%s" ' % v['name'])))

    def _item_resource(self, v):
        """
        Id ресурса листа для строки атаки вещи `v` (группа `slots.attack_groups`: `first` — первая строка снаряжения
        вещи) — первой копии своей вещи (`_item_resources`), если вещь действует как магическая (`magic_works`:
        требующая настройки — настроена): заряды ненастроенной у строки атаки не тратятся. Иначе None.
        """
        if not magic_works(self.refs.records.get(v['id']) or {}, v):
            return None
        item = v.get('first', v['name'])
        return next((sid for sid, _name, _res, own, _rid, _v in self._item_resources() if own == item), None)

    def _wear_copies(self):
        """
        Новый герой: магические предметы стартовых вещей («Копия магического предмета»
        изобретателя) надеваются, если место на теле свободно, и настраиваются, если требуют, в
        пределах настройки и не вторая копия того же предмета (DMG). Мирская вещь места — тоже надевается на свободное
        место: амулет символа набора — на шею, первая одежда набора; что надевается само — `slots.dons_itself`. Доспех и
        щит выбирает `_ac`; в руки (палочка, посох, фокусировка) вещь сама не идёт — руки заняты
        щитом или оружием, это слово игрока. Из стопки («Амулет» набора класса и предыстории) надевается одна — своей
        строкой, остальные лежат стопкой (`_worn_one`). У листа из игры — никогда: надеть и настроиться — слово игрока
        (`dm char item`).
        """
        attuned_list, limit = [], self._attunement()['total']
        for v in list(self.combat_items):
            item_place = self._place_of(v)
            if not dons_itself(item_place, v['ref'] == 'magic-items'):
                continue
            # место свободно — тем же правилом, что у списка страницы (`slots.has_room`: мирская в месте не для всех
            # вещей предела не занимает)
            worn_rows = [dict(entry_row(y), worn=True) for y in self.combat_items if y.get('worn')]
            v['worn'] = bool(item_place) and has_room(self.refs, worn_rows, entry_row(v), item_place)
            if v['worn']:
                self._worn_one(v)
            if needs_attunement(self.refs.records.get(v['id']) or {}):
                v['attuned'] = len(attuned_list) < limit and v['id'] not in attuned_list \
                    and not self._attune_condition(v['id'])['refused']
                if v['attuned']:
                    attuned_list.append(v['id'])

    def _worn_one(self, v):
        """Надетая вещь набора `v` в нескольких штуках — надета одна: остальные отдельной ненадетой строкой сразу за ней
        (правило стопки `slots`: надетая стопка — отказ листа)."""
        if (v.get('count') or 1) > 1:
            rest = dict(v, count=v['count'] - 1, worn=False)
            v['count'] = 1
            self.combat_items.insert(self.combat_items.index(v) + 1, rest)

    def _attunement(self):
        """
        {'used', 'total'} листа: настроено вещей и предел — правила настройки (DMG,
        `item.attunement`, `slots.attunement_limit`) или наибольший `attunement_max` умений героя
        (изобретатель: 4 с 10 уровня, 5 с 14, 6 с 18).
        """
        total = max([attunement_limit(self.refs)] + [self.refs.build(u[0]).get('attunement_max') or 0 for u in self.features_])
        return {'used': len(attuned_of(self._hero_items())), 'total': total}

    def _hero_items(self):
        """
        Вещи героя для настройки: листа (`items`) или, у нового героя, стартовые; настроенная, на
        которую не настроиться (`_attune_conditions`), — ненастроенной: её нет в числе настроенных
        (`used`, «Душа изобретения») и в пределе.
        """
        gear_items = self.on_hand if self.on_hand is not None else [
            {'name': v['name'], 'attuned': v.get('attuned'), 'ref': {'id': v['id']}} for v in self.gear_items]
        return counted_attuned(gear_items, refused_attuned(self.attune_conditions))

    def _attune_condition(self, rid):
        """
        Условие настройки предмета `rid` (`build.requires`: класс, раса, мировоззрение, «заклинателем»)
        для героя: {'refused': фраза книги `attunement`, если не выполнено, иначе None; 'unchecked':
        [что не проверено — строками]; 'lifted': [какие требования сняли умения героя — строками]}.
        Требования, которые снимает умение героя (`build.ignore_requires`: «Учёный по магическим
        предметам», вор с «Использованием магических предметов»), не проверяются; `text` — мастеру;
        мировоззрение не указано — не знает (не из справочника — ошибка сборки, `_check_ideal`). Остальное —
        `_met` на нынешнем уровне класса: заклинание, добавленное игрой (свиток, предмет), в
        рецепте не известно — «заклинателем» не делает.
        """
        req = dict(self.refs.build(rid).get('requires') or {})
        out = {'refused': None, 'unchecked': [], 'lifted': []}
        if not req:
            return out
        captions = (self.refs.dictionary().get('ignore_requires') or {}).get('values') or {}
        for u in self.features_:
            removed = [k for k in self.refs.build(u[0]).get('ignore_requires') or [] if k in req]
            if removed:
                out['lifted'].append('не действует: %s («%s»)' % (', '.join(captions.get(k, k) for k in removed), u[1]))
                req = {k: v for k, v in req.items() if k not in removed}
        phrase = (self.refs.records.get(rid) or {}).get('attunement') or 'условие настройки'
        if req.get('text'):
            out['unchecked'].append('проверь сам: %s' % req['text'])
        if req.get('alignment') and not self.r.get('alignment'):
            out['unchecked'].append('мировоззрение героя не указано: «%s» не проверено' % phrase)
        if not self._met(req, rid, self.hero_level()):
            out['refused'] = phrase
        return out

    def _attune_conditions(self):
        """
        Условие настройки магических вещей героя (`_attune_condition`): у каждой с `build.requires`
        — запись в `attune_conditions` (её читает движок, `dm char item --attune`: `error` — ошибка
        сборки, та же запись `Fault`); настроенная, а условие не выполнено, — ошибка (причина книгой, без
        команды: выход `--unattune` дописывает движок, страница конструктора показывает как есть) и вещь не действует
        (`refused`).
        """
        for v in self.combat_items:
            if v['ref'] != 'magic-items' or not self.refs.build(v['id']).get('requires'):
                continue
            uu = self._attune_condition(v['id'])
            error = None
            if v.get('attuned') and uu['refused']:
                v['refused'] = uu['refused']
                plain = base_name(self.refs, v['sheet_row'], self.on_hand) if 'sheet_row' in v else v['name']
                words = '«%s» — так не настроиться: %s'
                error = Fault(words % (v['name'], uu['refused']), ITEMS_PATH, where='',
                              same=words % (plain, uu['refused']))
                self.put_faults([error])
            self.attune_conditions.append(dict(uu, name=v['name'], id=v['id'], attuned=bool(v.get('attuned')),
                                               error=error))

    def _worn_faults(self):
        """
        Надето больше, чем можно (`slots.overflow`), и лишняя настройка (`_over_attunement`) по вещам листа — ошибками
        сборки; `same` — те же слова с названиями без пометок места и номеров (`slots.base_name`).
        """
        rows = self.on_hand or []
        texts = overflow(self.refs, rows)
        same = overflow(self.refs, rows, lambda x: base_name(self.refs, x, rows)) if texts else []
        self.put_faults(Fault(text, ITEMS_PATH, where='', same=plain) for text, plain in zip(texts, same))
        self.put_faults(Fault(text, ITEMS_PATH, where='') for text in self._over_attunement())

    def _own_faults(self):
        """Негодные свои записи вещей листа (`ownform.own_faults`) — ошибками сборки: такая вещь в расчёт не идёт
        (`_from_sheet`), лист с ней не сохранить."""
        self.put_faults(Fault(text, ITEMS_PATH, where='') for x in self.on_hand or [] for text in own_faults(self.refs, x))

    def _over_attunement(self):
        """[почему так не настроиться] — `slots.over_attunement` с пределом героя."""
        return over_attunement(self._hero_items(), self._attunement()['total'])
