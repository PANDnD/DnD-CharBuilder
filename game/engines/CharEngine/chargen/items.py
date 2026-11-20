# -*- coding: utf-8 -*-
"""
Лист героя, вещи: какие вещи листа знает справочник (снаряжение и магические предметы), что
из них действует (надето или по условию `build.if` `item` — при себе; у требующих настройки — ещё и
настроено), предел настройки, условие настройки (`build.requires` предмета: «требуется настройка
бардом» — `_условие_настройки`) и действие магических предметов — белым списком полей: прибавка к КД и КД без
доспеха (`ac`, с условием `ac.if`), скорость (`speed`, с условием `speed.if` — строкой) и прочие — с читателем каждого в
`GEAR_BUILD_READ` (поля `build` вещей обоих справочников — снаряжения и магических предметов — по файлам); заряды
магических предметов — ресурсы листа (`_item_resources`). Сопротивления
предмета — `mech`, не `build` (читает `_постоянная_механика`). Новое поле `build` у вещи само в героя не попадает —
его надо прочесть и назвать в `GEAR_BUILD_READ`; поле не из него — нарушение набора справочников
(`refcheck_resources.item_build_read`).
"""
from .gearrow import magic_works, needs_attunement
from .ownedline import line_marks
from .refs import numbered_ids, part_resource, resource_title
from .slots import (GEAR_FILES, attack_groups, attunement_limit, counted_attuned, found_resources, item_base,
                    item_charges, item_part_resources, item_spell_build, magic_build,
                    refused_attuned, stock_flag, лишнее, лишняя_настройка, место,
                    название, настроено, вещь_листа)

# Признак условия `if` сборки магического предмета (`build.if`) и его значения, которые сборка
# проверяет (`_действует`): при себе и настроен. Без него предмет действует надетым.
ITEM_CHECKED = {'item': ('carried', 'attuned')}

# Поля `build` вещей, которые кто-то читает, по справочникам: {файл: {поле: читатель}}. Читатель — модуль chargen,
# через точку функция («items._предметы_в_деле»; у функции с именем поля аргументом — и её вызовы с ним в chargen:
# `gearrow.property_flag`, `sheet._бонусы`), или путь движка («engine/dmlib/…»). Одна копия списка: белый список
# действия магического предмета (`_предметы_в_деле`) и поля других модулей. Поле не отсюда — никто не читает
# (`refcheck_resources.item_build_read`); честность списка (имя поля — ключом `.get`/`[]` у каждого читателя, разбор
# `ast`) — тест форм трат движка (`t_spend_forms.py`).
GEAR_BUILD_READ = {
    'magic-items': {
        'slot': 'slots.место (место на теле)',
        'requires': 'items._условие_настройки, items._условия_настройки (условие настройки)',
        'inherit_base': 'refs.record_inherited_build (разновидность берёт сборку основы: Refs.build, бой и сверки — '
                        'recordmerge.record_build, formcheck.with_base), '
                        'refs._base_texts (и текст основы — refs.record_texts: gearrow.magic_item_text, показ записи), '
                        'shown._base_keys (показ записи: сборка с основой и текст основы)',
        'if': 'items._inactive_reason (признак item: ITEM_CHECKED; его зовёт items._действует)',
        'base_item': 'slots.item_base (основа вещи листа)',
        'base_armors': 'itemref (основа вещи: dm char item --of)',
        'magic_weapon': 'sheet_attacks, sheet_unarmed, gearrow.weapon_magic (правка строки атаки; кости при попадании — '
                        'пункт `on_attack` sheet_on_hit, их цена — «Кто тратит» и бой через spending.hit_prices)',
        'ac': 'items._предметы_в_деле (не доспех и не щит), sheet_gear (доспех и щит)',
        'proficient': 'sheet_gear (владение доспехом)',
        'armor_no_drawbacks': 'sheet_gear (без недостатков доспеха)',
        'asi': 'abilities._значения (с вещами)',
        'asi_max': 'abilities._значения (с вещами)',
        'ability_set': 'abilities._значения (с вещами)',
        'asi_max_raise': 'recipe (тома), sources',
        'proficiency_plus': 'abilities._мастерство',
        'save_bonus': 'sheet._бонусы (через _постоянная_механика)',
        'check_bonus': 'sheet._бонусы (через _постоянная_механика)',
        'speed': 'items._предметы_в_деле (_give_speed)',
        'senses': 'items._предметы_в_деле',
        'senses_add': 'items._предметы_в_деле',
        'weapons': 'items._предметы_в_деле (владение — только в листе)',
        'languages': 'items._предметы_в_деле (языки вещей)',
        'marks': 'items._предметы_в_деле (пометки к языку, который дала вещь, и к её скорости: ownedline.line_marks; '
                 'скорость — окно «Скорости», sheet._оговорки)',
        'weapon_bonus': 'items._предметы_в_деле (прибавки строки атаки)',
        'spell_bonus': 'items._предметы_в_деле (числа листа заклинаний)',
        'own_use': 'spending.own_use (отметка: своё применение вещи заряда не тратит)',
        'spells': 'slots.item_spell_build (вещь — источник заклинаний, items._item_spell_sources: способ `item` карточки, '
                  'sheet_spells; строки ресурсов заклинаний по копиям — items._item_part_resources; бой — '
                  'engine/dmlib/commands/castway.py)',
        'hp_plus': 'items._предметы_в_деле',
        'resource': 'slots.item_charges (заряды вещи: строка ресурса листа — items._item_resources, подпись свойства '
                    '`label` — refs.resource_title, resourceId строки '
                    'атаки — sheet_attacks через него; пересчёт листа `dm char item` — inventory.named_in_sheet через '
                    'slots.item_resources)',
        'found': 'itemref.stock_roll (бросок запаса при находке: пределы `--stock`, `itemref.item_stock`; «всего» '
                 'ресурса с меткой found — из ref.stock копии, items._copy_rows)',
        'regain': 'sheet_resources._resource_row (только замена — сколько зарядов в событие кода `restore` ресурса вещи; '
                  'добавка у вещи — нарушение набора справочников)',
        'spend': 'sheet_spent._траты_вещей (цена применения вещи своими зарядами — «Кто тратит»; бой — '
                 'fight_costs._resource_bill через spending.bill)',
        'options': 'sheet_spent._траты_вещей (свойства вещи со своей ценой — «Кто тратит»; бой — '
                   '`combat use --option`, spending.bill; цена варианта — spending.option_price), refs.part_resource '
                   '(свой счётчик варианта `resource`: название строки листа по копиям — items._item_part_resources), '
                   'slots.row_option (строка счётчика варианта: «Кто тратит» и бой — fight_costs._charged_item)',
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
        'proficient': 'sheet_attacks (владение без выбора: безоружный удар)',
        'attack_ability': 'sheet_weapon_filter (характеристика атаки)',
        'unarmed': 'sheet_attacks, sheet_unarmed (безоружный удар)',
        'dual_wield': 'gearrow.property_flag (флаг свойства «Лёгкое» — бой двумя)',
        'improvised': 'sheet_attacks (импровизированное)',
        'ranged': 'sheet_attacks (дальнобойное; ещё gearrow.weapon_kinds — сборка группы параметром)',
        'thrown': 'gearrow.property_flag (флаг свойства «Метательное»)',
        'reach_bonus': 'engine/dmlib/commands/attackwith.py (прибавка свойства «Досягаемость» к досягаемости атаки — '
                       'бой: weapon_reach_feet)',
        'hands': 'gearrow (двуручное)',
        'contents': 'slots.kit_contents (набор — вещами в лист; через него — info.item и info.contents, плашки варианта)',
        'slot': 'slots.место (место на теле)',
    },
}
# Строки раздела, к которым сборка берёт пометки вещи (`build.marks` с `field`, `_предметы_в_деле`): язык, который дала
# вещь, и её скорость. Пометку вещи к другой строке (доспехи, оружие, инструменты, чувства) сборка не читает — сверка
# данных отказывает ей (`dmlib.markcheck.line_mark_faults`).
ITEM_LINE_MARKS = ('languages', 'speed')


def оружие_подходит(refs, оружие, фильтр, свойства=None, категория=None):
    """
    Подходит ли оружие (id записи снаряжения — основа вещи) под фильтр оружия (форма
    `weapon_filter` словаря): `ids` — одно из них (категории раскрываются), `properties` — все
    эти свойства, `except` — ни одного. Без фильтра — подходит. `свойства` — свойства строки
    атаки (у магического — с его свойствами сверх основы); без них — `weapon.properties`
    записи, у записи без `weapon` (боеприпасы) — никаких. `категория` — категория снаряжения
    строки умения-оружия («Психический клинок» — простое рукопашное): её `основа` — id умения,
    под `ids` она подходит по категории. Все проверки «к какому оружию» —
    здесь: строки атаки, выбор оружия, основа магического оружия и доспеха в движке (`dm char item --of`).
    """
    if not фильтр:
        return True
    if свойства is None:
        свойства = (refs.build(оружие).get('weapon') or {}).get('properties') or []
    if фильтр.get('ids') and оружие not in refs.expand('equipment', фильтр['ids']) \
            and категория not in фильтр['ids']:
        return False
    if not set(фильтр.get('properties') or []) <= set(свойства):
        return False
    return not set(фильтр.get('except') or []) & set(свойства)


class Предметы:
    def _из_листа(self, вещи):
        """
        Вещи снаряжения листа (`{name, worn, attuned, bound, ref, counter}`; `bound` — умения, к которым
        вещь привязана: оружие договора; `counter` — ссылка на чужой счётчик зарядов; `stock` — запас, заданный мастером
        при находке, `ref.stock`), которые знает справочник
        снаряжения или магических предметов, — с отметками листа; у магической — основа (`of`:
        `slots.item_base`: ссылка листа или `base_item` записи, «Эльфийская кольчуга» — кольчужная рубаха); `item`, `first`, `spare` — её
        вещь для строки атаки (`slots.attack_groups`: стопка, отделённый и надетый экземпляр — одна вещь). Прочие
        (найденные, без записи) в расчёт не идут — их строки атаки обновление листа оставляет.
        """
        out, groups = [], {id(x): g for g in attack_groups(self.refs, вещи) for x in g['rows']}
        for x in вещи:
            rid, n = вещь_листа(x)
            файл = self.refs.file.get(rid)
            if файл not in GEAR_FILES:
                continue
            # название листа без «×N»: им названы окна КД («Кольчуга отца») и надетое; строка атаки — вещью (`item`)
            имя = название(x) or rid
            g = groups[id(x)]
            out.append({'id': rid, 'ref': файл, 'name': имя, 'item': g['name'], 'first': g['first'],
                        'spare': g['spare'], 'count': n, 'stock': (x.get('ref') or {}).get('stock'),
                        'worn': x.get('worn'), 'attuned': x.get('attuned'), 'bound': x.get('bound') or [],
                        'counter': x.get('counter'),
                        'of': item_base(self.refs, rid, (x.get('ref') or {}).get('of'))})
        return out

    def _основа(self, v):
        """
        Запись снаряжения, по которой считается вещь: сама она или основа магической (`of`
        вещи листа, у стартовой — `base_item` записи).
        """
        return v['id'] if v['ref'] == 'equipment' else item_base(self.refs, v['id'], v.get('of'))

    def _действует(self, v):
        """
        Магический предмет действует: по условию записи (`build.if`, признак `item` —
        `ITEM_CHECKED`) — надет (без признака), при себе (`carried`: в снаряжении листа) или настроен
        (`attuned`: где бы ни был); требующий настройки — ещё и настроен (`_настроен`).
        """
        return v['ref'] == 'magic-items' and self._inactive_reason(v) is None

    def _inactive_reason(self, v):
        """
        Почему магический предмет `v` при себе не действует (`_действует`) — код `chargen.gearrow.INACTIVE`: требует
        настройки и не настроен — `attuned`; не надет и не в руках, а условие записи этого требует — `worn`. Действует —
        None.
        """
        if not magic_works(self.refs.records.get(v['id']) or {}, v):
            return 'attuned'
        if v.get('worn') or (self.refs.build(v['id']).get('if') or {}).get('item') in ITEM_CHECKED['item']:
            return None
        return 'worn'

    def _место(self, v):
        """Место вещи сборки на теле (`slots.место` по записи и основе) или None."""
        return место(self.refs, {'name': v['id'], 'ref': {'id': v['id'], 'of': v.get('of')}})

    def _доспех_или_щит(self, v):
        """Место вещи — доспех или щит: её КД считает `_кд` (бонус магической — к своему варианту)."""
        return self._место(v) in ('armor', 'shield')

    def _вещи_в_деле(self):
        """
        Вещи героя — в сборке до листа: снаряжение листа или стартовое, копии изобретателя у
        нового героя, действие магических предметов. Надето больше, чем можно (два доспеха,
        «Щит ×2»), и лишняя настройка — ошибки: лист с ними не сохранить.
        """
        self.боевые = self.вещи if self.в_руках is None else self._из_листа(self.в_руках)
        if self.в_руках is None:
            self._надеть_копии()
        self._условия_настройки()
        self._предметы_в_деле()
        self._item_spell_sources()
        self.ошибки += лишнее(self.refs, self.в_руках or []) + self._лишняя_настройка()

    def _item_spell_sources(self):
        """
        Магические вещи с заклинаниями (`build.spells`: палочки, посохи) — источники заклинаний, как особенность
        (`врождённые`, `_innate_spell`): вещь при себе, действует она или нет. Вещь одной записи — один источник:
        копии — один способ (`_item_spell_source`). Копия, у которой нет ни одного заклинания (все платят зарядами с
        запасом при находке, а их у неё нет — `_unpaid_spell`: «Клинок удачи» с запасом 0), — не источник: её
        настройка и название способу не идут; нет таких копий — нет и источника. Заклинателем вещь героя не делает
        (`sources_requires._выполнено`).
        """
        by_record = {}
        for v in self.боевые:
            spells = (item_spell_build(self.refs, v['id']) or {}).get('spells')
            if spells and not all(self._unpaid_spell(v, x) for x in spells):
                by_record.setdefault(v['id'], []).append(v)
        for rid, rows in by_record.items():
            self.item_spells[rid] = self._item_spell_source(rid, rows)
            self.врождённые[rid] = sp = dict(item_spell_build(self.refs, rid))
            for x in sp['spells']:
                self._innate_spell(rid, x)

    def _item_spell_source(self, rid, rows):
        """
        Источник заклинаний вещи `rid` (её строки снаряжения `rows`): `title` — название вещи в листе (им её зовёт
        `dm char item`), `resource` — чем платят её заклинания: строки ресурса копий, что действуют (копия — `<id>_N`,
        `_item_resources`; вещь со ссылкой на чужой счётчик — id строки хозяина, `counter`), ни одна не действует — всех,
        зарядов нет — None; `spell_resources` — {id ресурса заклинания: строки его копий тем же правилом}
        (`_item_part_resources`, только ресурсы заклинаний: раз до рассвета на заклинание у каждой копии); `inactive` —
        почему не действует ни одна (`_inactive_reason` первой), иначе None.
        """
        acting = [v for v in rows if self._действует(v)]

        def paid(copies):
            ids = [sid for sid, v in copies if any(v is x for x in acting)] or [sid for sid, _v in copies]
            return (ids[0] if len(ids) == 1 else ids) or None
        charges = [(sid, v) for sid, _n, _res, _item, own, v in self._item_resources() if own == rid] + [
            (v['counter']['id'], v) for v in rows if (v.get('counter') or {}).get('id')]
        своих = {(x.get('resource') or {}).get('id') for x in item_spell_build(self.refs, rid)['spells']}
        spells = {}
        for sid, _n, res, _item, own, v in self._item_part_resources():
            if own == rid and res['id'] in своих:
                spells.setdefault(res['id'], []).append((sid, v))
        v = (acting or rows)[0]
        return {'title': v.get('item', v['name']), 'resource': paid(charges),
                'spell_resources': {res: paid(copies) for res, copies in spells.items()},
                'inactive': None if acting else self._inactive_reason(v)}

    def _предметы_в_деле(self):
        """
        Действие магических предметов, которые действуют (`_действует`), — белым списком полей
        (`GEAR_BUILD_READ`: здесь — те, у кого читатель `items._предметы_в_деле`). Прибавка к КД доспеха и щита — не
        здесь: она к их варианту в `_кд`.
        Скорость своего вида от вещей — наибольшая (`_скорости`).
        """
        self.предметы, self.надетые = [], []
        for v in self.боевые:
            if not self._действует(v):
                continue
            rid, b = v['id'], self.refs.build(v['id'])
            self.предметы.append(rid)
            if v.get('worn'):
                self.надетые.append(rid)
            if b.get('ac') and not self._доспех_или_щит(v):
                self.ac.append((rid, b['ac']))
            self._give_speed(rid, b.get('speed'))
            for поле, чувства in (('senses', b.get('senses')), ('senses_add', b.get('senses_add'))):
                for k, n in (чувства or {}).items():
                    self._дать(поле, rid, (k, n))
            # владение от вещи — только в листе и строке атаки: без `откуда`, иначе надетая вещь
            # меняла бы выборы владения рецепта («есть и без этого выбора»)
            for x in b.get('weapons') or []:
                if x not in self.владения['weapons']:
                    self.владения['weapons'].append(x)
            # язык от вещи («Пояс дварфов» — дварфский) — только во «Владении снаряжением», не во
            # владениях героя: строку «Языки» черт `update` сверяет со сборкой без вещей листа, и
            # язык снятой вещи остался бы там навсегда
            чужие = [x for x in b.get('languages') or [] if x not in self.владения['languages']]
            self.языки_вещей += [x for x in чужие if x not in self.языки_вещей]
            # пометка вещи к языку («Первичный (Акван, без чтения и письма)» кольца) — только к тому, что дала она:
            # язык, которым герой владеет и без вещей, вещь не ограничивает; тот же язык от двух вещей — пометки обеих.
            # К скорости вещи («Крылатые сапоги» — часы полёта) — к строке её скорости в окне «Скорости». Других строк
            # у вещи нет (`ITEM_LINE_MARKS`)
            for kind, name, texts in line_marks(b.get('marks')):
                if kind in ITEM_LINE_MARKS and (kind != 'languages' or name in чужие):
                    self._дать('line_marks', rid, (kind, name, texts))
            if b.get('weapon_bonus'):
                self.прибавки.append((rid, b['weapon_bonus']))
            # бонус к атаке и СЛ заклинаний — под названием вещи в листе («Указка»): им
            # подписано число «Заклинательства»
            if b.get('spell_bonus'):
                self.к_заклинаниям.append((v['name'].split(' — ')[0], b['spell_bonus']))
            if b.get('hp_plus'):
                self._дать('hp_plus', rid, b['hp_plus'])

    def _item_resources(self):
        """
        Ресурсы магических вещей снаряжения (`build.resource` записи: заряды палочки, посоха) — [(id в листе, название,
        `build.resource`, вещь — первая строка снаряжения её вещи `first`, id записи вещи, строка сборки этой копии)] по
        порядку снаряжения. Ресурс даёт всякая
        магическая вещь в снаряжении, надета она, настроена или нет: заряды — состояние вещи, снятие и повторная
        настройка их не возвращают (слово ведущего чата 3 по совету Р3). Одна копия записи — id ресурса записи,
        несколько (стопка «×2», отделённая «№2») — `<id>_1`, `<id>_2` по порядку (одно правило с ресурсом выбора двух и
        больше — `refs.numbered_ids`). Название — `refs.resource_title`: ресурса (`name`), иначе вещи (имя строки
        атаки `item`: без «×N» и пометки места, с «№N» отделённой) с подписью свойства (`label`: «Клинок удачи:
        исполнение желаний»); у нескольких копий одной вещи (стопка) — с номером копии в скобках перед подписью. Вещь со ссылкой
        на чужой счётчик (`counter`: «Камни послания» — пара, счёт у другого листа, движок — `commands.gearcounter`)
        своей строки ресурса не даёт.
        """
        return self._copy_rows([(v, item_charges(self.refs, v['id'])) for v in self.боевые if not v.get('counter')])

    def _item_part_resources(self):
        """
        Свои счётчики свойств магических вещей снаряжения (`slots.item_part_resources`: ресурс заклинания
        `build.spells.spells[].resource` — «Лира строительства», каждое заклинание раз до рассвета; свой счётчик варианта
        `build.options[].resource` — «Посох грома и молнии», каждое свойство раз до рассвета) — строки того же вида, что
        заряды (`_item_resources`): у каждой копии вещи своя (`<id>_N`), по одной на свойство. Название —
        `refs.part_resource` и `refs.resource_title`: заклинание и вещь листа в скобках («Изготовление (Лира
        строительства)»), у варианта — вещь и вариант («Посох грома и молнии: Удар молнии»); у нескольких копий — с
        номером копии. Счётчик заклинания, которого у копии нет (`_unpaid_spell`), строки не даёт.
        """
        return self._copy_rows([
            (v, part_resource(self.refs.build(v['id']), res, v.get('item', v['name']), self.refs.title))
            for v in self.боевые for res in item_part_resources(self.refs, v['id']) if not self._part_unpaid(v, res)])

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
        (стопка «×2», отделённая «№2», вещи одного ресурса) — `<id>_1`, `<id>_2` по порядку (`refs.numbered_ids`);
        название — `refs.resource_title`, у нескольких копий одной вещи — с номером копии. Общее у зарядов
        (`_item_resources`) и своих счётчиков свойств вещей (`_item_part_resources`). Ресурс с запасом при находке
        (`found`) — «всего» из запаса этой вещи (`stock`, `_stocked`; после названия свойства `refs.part_resource`,
        которое ставит своё «всего»), запаса нет — строки нет (`_stock_notes`).
        """
        pairs = [(v, Предметы._stocked(v, res)) for v, res in pairs if res]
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
                    and Предметы._stocked(v, own) is None)

    def _stock_notes(self):
        """
        Заметки листа о вещах с запасом при находке (`slots.found_resources`), у которых он не задан (лист из игры
        до запаса, вещь без `--stock`): строки ресурса у них нет — честно пусто, а не наибольшее и не среднее; как
        задать — `dm char item … --stock` (`slots.stock_flag`: у запаса по видам — по видам). Запас задан, а одного
        вида в нём нет (бусин «Призыва» у чёток не нашли) — не заметка: вида нет у вещи. Заметка, а не ошибка: лист с
        ней сохраняется и пересчитывается.
        """
        for v in self.боевые:
            build = magic_build(self.refs, v['id'])
            if found_resources(build) and not v.get('stock'):
                self.заметки.append('«%s»: запас задаёт мастер при находке (%s) — не задан, строки ресурса нет: %s'
                                    % (v['name'], build.get('found'),
                                       stock_flag(build, 'dm char item "%s" ' % v['name'])))

    def _item_resource(self, v):
        """
        Id ресурса листа для строки атаки вещи `v` (группа `slots.attack_groups`: `first` — первая строка снаряжения
        вещи) — первой копии своей вещи (`_item_resources`), если вещь действует как магическая (`magic_works`:
        требующая настройки — настроена): заряды ненастроенной на карточке атаки не тратятся. Иначе None.
        """
        if not magic_works(self.refs.records.get(v['id']) or {}, v):
            return None
        item = v.get('first', v['name'])
        return next((sid for sid, _name, _res, own, _rid, _v in self._item_resources() if own == item), None)

    def _надеть_копии(self):
        """
        Новый герой: магические предметы стартовых вещей («Копия магического предмета»
        изобретателя) надеваются, если место на теле свободно, и настраиваются, если требуют, в
        пределах настройки и не вторая копия того же предмета (DMG). Доспех и щит выбирает
        `_кд`; в руки (палочка, посох) копия сама не идёт — руки заняты щитом или оружием, это
        слово игрока. У листа из игры — никогда: надеть и настроиться — слово игрока (`dm char item`).
        """
        пределы = (self.refs.dictionary().get('slot') or {}).get('limits') or {}
        занято, настроены, предел = {}, [], self._настройка()['total']
        for v in self.боевые:
            if v['ref'] != 'magic-items':
                continue
            слот = self._место(v)
            if слот in ('armor', 'shield', 'held'):
                continue
            v['worn'] = bool(слот) and (слот not in пределы or занято.get(слот, 0) < пределы[слот])
            if v['worn']:
                занято[слот] = занято.get(слот, 0) + 1
            if needs_attunement(self.refs.records.get(v['id']) or {}):
                v['attuned'] = len(настроены) < предел and v['id'] not in настроены \
                    and not self._условие_настройки(v['id'])['refused']
                if v['attuned']:
                    настроены.append(v['id'])

    def _настройка(self):
        """
        {'used', 'total'} листа: настроено вещей и предел — правила настройки (DMG,
        `item.attunement`, `slots.attunement_limit`) или наибольший `attunement_max` умений героя
        (изобретатель: 4 с 10 уровня, 5 с 14, 6 с 18).
        """
        total = max([attunement_limit(self.refs)] + [self.refs.build(u[0]).get('attunement_max') or 0 for u in self.умения])
        return {'used': len(настроено(self._вещи_героя())), 'total': total}

    def _вещи_героя(self):
        """
        Вещи героя для настройки: листа (`items`) или, у нового героя, стартовые; настроенная, на
        которую не настроиться (`_условия_настройки`), — ненастроенной: её нет в числе настроенных
        (`used`, «Душа изобретения») и в пределе.
        """
        вещи = self.в_руках if self.в_руках is not None else [
            {'name': v['name'], 'attuned': v.get('attuned'), 'ref': {'id': v['id']}} for v in self.вещи]
        return counted_attuned(вещи, refused_attuned(self.условия_настройки))

    def _условие_настройки(self, rid):
        """
        Условие настройки предмета `rid` (`build.requires`: класс, раса, мировоззрение, «заклинателем»)
        для героя: {'refused': фраза книги `attunement`, если не выполнено, иначе None; 'unchecked':
        [что не проверено — строками]; 'lifted': [какие требования сняли умения героя — строками]}.
        Требования, которые снимает умение героя (`build.ignore_requires`: «Учёный по магическим
        предметам», вор с «Использованием магических предметов»), не проверяются; `text` — мастеру;
        мировоззрение не указано — не знает (не из справочника — ошибка сборки, `_сверка_идеала`). Остальное —
        `_выполнено` на нынешнем уровне класса: заклинание, добавленное игрой (свиток, предмет), в
        рецепте не известно — «заклинателем» не делает.
        """
        req = dict(self.refs.build(rid).get('requires') or {})
        out = {'refused': None, 'unchecked': [], 'lifted': []}
        if not req:
            return out
        подписи = (self.refs.dictionary().get('ignore_requires') or {}).get('values') or {}
        for u in self.умения:
            снято = [k for k in self.refs.build(u[0]).get('ignore_requires') or [] if k in req]
            if снято:
                out['lifted'].append('не действует: %s («%s»)' % (', '.join(подписи.get(k, k) for k in снято), u[1]))
                req = {k: v for k, v in req.items() if k not in снято}
        фраза = (self.refs.records.get(rid) or {}).get('attunement') or 'условие настройки'
        if req.get('text'):
            out['unchecked'].append('проверь сам: %s' % req['text'])
        if req.get('alignment') and not self.r.get('alignment'):
            out['unchecked'].append('мировоззрение героя не указано: «%s» не проверено' % фраза)
        if not self._выполнено(req, rid, self.hero_level()):
            out['refused'] = фраза
        return out

    def _условия_настройки(self):
        """
        Условие настройки магических вещей героя (`_условие_настройки`): у каждой с `build.requires`
        — запись в `условия_настройки` (её читает движок, `dm char item --attune`: `error` — строка
        отказа, та же, что в ошибках сборки); настроенная, а условие не выполнено, — ошибка (причина книгой, без
        команды: выход `--unattune` дописывает движок, страница конструктора показывает как есть) и вещь не действует
        (`refused`).
        """
        for v in self.боевые:
            if v['ref'] != 'magic-items' or not self.refs.build(v['id']).get('requires'):
                continue
            у = self._условие_настройки(v['id'])
            ошибка = None
            if v.get('attuned') and у['refused']:
                v['refused'] = у['refused']
                ошибка = '«%s» — так не настроиться: %s' % (v['name'], у['refused'])
                self.ошибки.append(ошибка)
            self.условия_настройки.append(dict(у, name=v['name'], id=v['id'], attuned=bool(v.get('attuned')),
                                               error=ошибка))

    def _лишняя_настройка(self):
        """[почему так не настроиться] — `slots.лишняя_настройка` с пределом героя."""
        return лишняя_настройка(self._вещи_героя(), self._настройка()['total'])
