# -*- coding: utf-8 -*-
"""
Лист героя, снаряжение: КД по доспехам и умениям, описание вещей, грузоподъёмность. Строки
атаки — `sheet_attacks.py`, пометки к ним — `sheet_weapon_marks.py`, пункты `on_attack` — `sheet_on_hit.py`. Связь
миксинов в обе стороны: атаки читают отсюда, что надето и что в руках (`_worn_met`, `_held_items`), а КД и его окно зовут из
`Attacks` оружие в руках (`_held_weapons`, `_is_melee`: условие `two_melee`) и немонашеское в
руках (`_non_monk_held` из `sheet_unarmed.py`: строка окна).
"""
from .common import signed
from .ifform import unchecked
from .itemrecord import counted_id, counted_record, entry_row
from .refs import SIZES, RefError
from .sheet_html import name_html, to_html
from .slots import TOOLS_FILE, held_hands, record_text, sheet_item, worn_marked


# Правило КД без доспехов (PHB, гл. 1; пометка записи `code`): `build.ac` — основа и характеристики (10 + ЛОВ), обе
# обязательны.
NO_ARMOR = 'unarmored'
# Признаки условия `if` сборки (`build.if`, `ac.if`, `martial_arts.if`) и их значения, которые
# сборка проверяет (`_worn_met`): что надето и два рукопашных в руках. Прочие признаки и значения
# условие не гасят.
WORN_CHECKED = {'wearing': ('none', 'not_heavy', 'heavy'), 'wields': ('two_melee',)}
# Грузоподъёмность (PHB, гл. 7): числа — `build.carry` правила, порядок размеров — категории
# размера по порядку (`mech.levels` записи общих правил).
CARRY = 'move.carry'
# Навык, проверке которого доспех с `stealth` даёт помеху (PHB, гл. 5) — пометкой у его строки (`_armor_disadvantage`).
STEALTH = 'skill.stealth'
# Правило «доспех без владения» (PHB, гл. 5): ▼ бросков Силы и Ловкости — его `mech.rolls`; действует на героя, пока
# надет доспех или щит без владения (`_ac`: `self.worn_state['unproficient']`, `_worn_rules`).
UNPROFICIENT = 'armor.unproficient'
# Строка окна КД о щите без обучения у редакции, где он КД не даёт (`Edition.shield_needs_training`, 2024).
UNTRAINED_SHIELD = 'Нет обучения обращению со щитом — бонуса КД нет.'
# Части КД листа у плитки `ac` (`_ac`), по ним бой считает базовый КД по формуле эффекта (`mech.ac_base`: «Доспехи
# мага» — 13 + Ловкость, `dmlib.armorclass.armor_class`): `variant_ac` — КД выбранного варианта (без доспехов, «Защита
# без доспехов», доспех) без щита и прибавок; `wearing` — категория надетого доспеха, как условие `if.wearing`
# (`worn_state`); без доспеха ключа нет. Для печатного листа: `no_shield` — КД того же варианта без надетого щита (щита
# не надето — ключа нет), `shield` — прибавка лучшего щита инвентаря, которым герой владеет (магическая — если действует;
# такого щита нет — ключа нет). Правка числа плитки рукой (`dm char stat`) снимает их все, как окно `hint`.
AC_PARTS = ('variant_ac', 'wearing', 'no_shield', 'shield')
# О вещи, которой нет (`_ac_options`: о вещах): строк окна нет, штрафа скорости нет, помехи Скрытности нет, владеть нечем.
NOTHING = ([], 0, False, True)


def ac_conditional(ac):
    """
    Прибавка КД `ac` (`build.ac` с `bonus`), чьё условие сборка не решает: признаки сверх `WORN_CHECKED`
    («Стойкая магия» — пока концентрируется) → они {признак: значение}; прибавки нет или условие сборки — None. Одно
    правило «прибавка не в КД листа»: лист пишет её строкой окна КД (`_ac`), бой прибавляет, решив условие
    (`dmlib.sheetfight.ac_rules`, `dmlib.armorclass.armor_class`).
    """
    return unchecked(ac.get('if'), WORN_CHECKED) if 'bonus' in ac else None


def build_conditions(b):
    """Условия `if` сборки записи `b`: всей записи (`build.if`) и ключей, которые условие гасит
    (`ac.if`, `martial_arts.if`); нет — пусто."""
    return [x['if'] for x in (b, b.get('ac') or {}, b.get('martial_arts') or {}) if x.get('if')]


class Gear:
    def _ac_options(self, modifier, val, by_worn_marks):
        """
        Из чего выбирается КД: (варианты, щиты, о вещах, надетый доспех без КД). Вариант — (КД, в доспехе,
        что, щит к нему можно, категория доспеха, вещь): без доспехов, умения с `ac.base`
        («Защита без доспехов»), доспехи снаряжения. Без отметок `worn` — доспехи и щиты,
        которыми герой владеет; с отметками надетые идут и без владения (КД дают; PHB: помеха — правилом
        `UNPROFICIENT`, его текст — в окне). С `ac.no_armor` («Природный доспех» тортла) доспехи КД не
        дают и в варианты не идут; надетый — «без КД» (вещь, категория доспеха, вариант самой записи: КД тогда только
        от него), с заметкой, недостатками носящего и прибавками «в доспехе», что не действуют (`_armored_bonuses`:
        «Оборона» — тортл выгоды от ношения доспеха не получает).
        Щиты — (бонус, вещь); надетый щит без владения у редакции с `Edition.shield_needs_training` (2024) — с бонусом 0,
        строкой окна `UNTRAINED_SHIELD` и без правила `UNPROFICIENT` (в «о вещах» — как с владением: штрафов нет).
        О вещах — по названию вещи (строки окна, штраф скорости, есть ли
        помеха Скрытности, владеет ли): нет владения и недостатки ношения (`_armor_drawbacks`).
        """
        refs = self.refs
        options, shields, item_notes, no_ac, shell = [], [], {}, None, None
        b = refs.field(refs.by_code(NO_ARMOR), 'build.ac', ('base', 'abilities'))
        options.append((b['base'] + sum(modifier[a] for a in b['abilities']),
                         False, 'без доспехов', True, None, None))
        no_armor = next((rid for rid, ac in self.ac if ac.get('no_armor')), None)
        for rid, ac in self.ac:
            if 'base' in ac:
                # «Защита без доспехов» монаха (`if: {wearing: none}`) — без щита
                options.append((ac['base'] + sum(modifier[a] for a in ac.get('abilities') or []),
                                 False, refs.title(rid).lower(), (ac.get('if') or {}).get('wearing') != 'none', None, None))
                shell = options[-1] if rid == no_armor else shell
        for v in self.combat_items:
            # магический доспех и щит — по основе (`of`), с бонусом предмета, если он действует
            base_id, rec = counted_id(refs, v), counted_record(refs, v) or {}
            ac = (rec.get('build') or {}).get('ac') or {}
            magic = refs.build(v['id']) if v['ref'] == 'magic-items' else {}
            plus = (magic.get('ac') or {}).get('bonus', 0) if self._active(v) else 0
            is_proficient = self.proficient_armor(base_id, magic, rec)
            # КД даёт доспех (основа) или щит (бонус); категория («Тяжёлый доспех») — нет
            if not ('base' in ac or 'bonus' in ac) or not (is_proficient or (by_worn_marks and v.get('worn'))):
                continue
            # без владения — текст правила (`UNPROFICIENT`), его ▼ — пометками бросков (`_worn_rules`)
            oo, penalty, disadvantage = ([] if is_proficient else ['Нет владения. ' + to_html(refs.records[UNPROFICIENT]['text'])]), 0, False
            if 'bonus' in ac and not is_proficient and refs.edition_rules.shield_needs_training:
                # щит без обучения (2024): КД не даёт, штрафов брони нет — правило `UNPROFICIENT` его не касается
                shields.append((0, v))
                oo, is_proficient = [UNTRAINED_SHIELD], True
            elif 'bonus' in ac:
                shields.append((ac['bonus'] + plus, v))
            elif no_armor:
                if not v.get('worn'):
                    continue
                # КД не даёт, а недостатки носящего — есть (PHB, гл. 5: помеха и Сила — «носящему»); надетых
                # два (ошибка сборки) — первый, как у доспеха с КД
                no_ac = no_ac or (v, rec.get('category'), shell)
                oo, penalty, disadvantage = self._armor_drawbacks(rec, magic, val['str'], oo)
                dropped = self._armored_bonuses(rec.get('category'))
                oo.insert(0, 'Надет доспех «%s», но КД не даёт (%s)%s.' % (
                    name_html(v['name']), refs.title(no_armor).lower(),
                    '; прибавки в доспехе не действуют: %s' % ', '.join(dropped) if dropped else ''))
            else:
                cat = refs.build(rec.get('category')).get('ac') or {}
                dex = sum(modifier[a] for a in cat.get('abilities') or [])
                # Предел Ловкости категории; черта поднимает его (`armor_dex_max`).
                limit = self.armor_dex_max.get(rec.get('category'), cat.get('max'))
                if limit is not None:
                    dex = min(dex, limit)
                options.append((ac['base'] + plus + dex, True, name_html(v['name']).lower(), True,
                                 rec.get('category'), v))
                oo, penalty, disadvantage = self._armor_drawbacks(rec, magic, val['str'], oo)
            item_notes[v['name'].lower()] = (oo, penalty, disadvantage, is_proficient)
        return options, shields, item_notes, no_ac

    def _ac_bonuses(self, armored, worn_state, conditional=False):
        """
        Прибавки КД умений и вещей (`build.ac` с `bonus`), что идут к варианту КД, — [(запись, ac)] по порядку: «в
        доспехе» (`armored`) — только если доспех варианта даёт КД (`armored`), условие `ac.if` выполнено при надетом
        `worn_state` (`_worn_met`: «Душа кузницы» — в тяжёлом, «Наручи защиты» — без доспеха). `conditional` — те, чьё условие
        решает бой (`ac_conditional`: строки окна КД), иначе — те, что в КД листа. Одно правило у КД варианта
        (`_ac`), строк окна с условием (`_conditional_ac`) и выпавших у доспеха без выгоды (`_armored_bonuses`).
        """
        return [(rid, ac) for rid, ac in self.ac
                if 'bonus' in ac and bool(ac_conditional(ac)) == conditional and (armored or not ac.get('armored'))
                and self._worn_met(ac.get('if'), worn_state)]

    def _armored_bonuses(self, category):
        """
        Названия прибавок КД, что действовали бы, если бы доспех категории `category` давал КД (`_ac_bonuses` «в
        доспехе» без тех, что идут и так), — у надетого доспеха «без КД» (`ac.no_armor`) их нет: выгоды от ношения
        доспеха тортл не получает (TTP, XGE). «Оборона», «Душа кузницы» — в тяжёлом.
        """
        worn_state = {'armor': category, 'shield': False}
        already_on = {rid for rid, _ac in self._ac_bonuses(False, worn_state)}
        return [self.refs.title(rid) for rid, _ac in self._ac_bonuses(True, worn_state) if rid not in already_on]

    def _armor_drawbacks(self, rec, magic, strength, oo):
        """
        Недостатки ношения доспеха с записью `rec` (снаряжения или своей вещи; `magic` — `build` магического предмета на
        ней) при Силе
        `strength` — к строкам окна `oo` (там уже «Нет владения», если его нет) → (строки, штраф скорости, есть ли помеха
        Скрытности): помеха Скрытности первой строкой (её снимают категория `armor_no_stealth` — «Мастер средних
        доспехов» — и флаг `armor_no_drawbacks`: «Мифрильный доспех»), нехватка Силы со штрафом (`strength_note`)
        последней. Одно правило для доспеха с КД и для надетого без выгоды (`ac.no_armor`).
        """
        no_drawbacks = magic.get('armor_no_drawbacks')
        disadvantage = (bool((rec.get('build') or {}).get('stealth')) and not no_drawbacks
                  and rec.get('category') not in self.no_disadvantage)
        too_weak, penalty = self.strength_note(rec, magic, strength)
        return (['Скрытность с помехой.'] if disadvantage else []) + oo + ([too_weak] if too_weak else []), penalty, disadvantage

    def _ac(self, modifier, val):
        """
        (КД, [строки окна у плитки КД], штраф скорости, части КД `AC_PARTS` для плитки). С отметками листа (`worn`) — по
        надетому: надетый доспех, а без него лучший из вариантов без доспехов, и надетый щит,
        где он к варианту идёт (монах со щитом теряет «Защиту без доспехов»). Без отметок
        (новый герой, старый лист) — лучший из всего, что есть и чем владеет: щит — лучший, при
        равенстве КД — без щита; выбранные доспех и щит отмечаются надетыми. Окно: как считается
        КД, о надетом доспехе (и о надетом без выгоды у `ac.no_armor`: его недостатки — те же) и щите,
        другие варианты с их КД. Надетый доспех без выгоды (тортл в латах) — надетый: КД только от варианта самой
        записи (не «Защита без доспехов» монаха), для условий `wearing` он — доспех своей категории (`self.worn_state`:
        нет «Боевых искусств», «Движения без доспехов», «Быстрого передвижения» в тяжёлом, «Наручей защиты»), а
        прибавки «в доспехе» (`armored`: «Оборона») — нет: выгоды от ношения тортл не получает.
        """
        refs = self.refs
        by_worn_marks = self.on_hand is not None and worn_marked(self.on_hand)
        options, shields, item_notes, no_ac = self._ac_options(modifier, val, by_worn_marks)
        no_ac_item, no_ac_category, shell = no_ac or (None, None, None)
        if by_worn_marks:
            shield = next(((n, v) for n, v in shields if v.get('worn')), None)
            worn_one = next((x for x in options if x[5] and x[5].get('worn')), None)
            allowed = [worn_one or shell] if worn_one or shell else [x for x in options
                                                                if not x[1] and (x[3] or not shield)]
        else:
            shield = max(shields, key=lambda x: x[0], default=None)
            allowed = options

        def variant_total(option, shield=shield):
            """
            (КД, что его даёт) варианта: со щитом `shield` (по умолчанию — выбранный), где он к варианту идёт, и с
            прибавками умений, чьё условие `ac.if` выполнено в этом варианте («Душа кузницы» — в тяжёлом).
            """
            armor_class, armored, what, shield_ok, cat, _v = option
            # надетый доспех без выгоды — надет только у варианта-панциря; другие варианты — как без него
            worn_state = {'armor': cat or (no_ac_category if option is shell else None), 'shield': bool(shield) and shield_ok}
            # щит без обучения (бонус 0, `UNTRAINED_SHIELD`) надет, но источником КД не назван
            if shield and shield_ok and shield[0]:
                armor_class += shield[0]
                what += ' и ' + name_html(shield[1]['name']).lower()
            for rid, ac in self._ac_bonuses(armored, worn_state):
                armor_class += ac['bonus']
                what += ', ' + refs.title(rid).lower()
            return armor_class, what

        chosen = max(allowed, key=lambda x: (x[0] + (shield[0] if shield and x[3] else 0), not (shield and x[3])))
        with_shield = bool(shield) and chosen[3]
        if not by_worn_marks:
            # новый герой и лист до отметок: надеваются выбранные доспех и щит, прочие доспехи и
            # щиты — нет; остальные вещи — как отмечены раньше (копии изобретателя), иначе нет
            for v in self.combat_items:
                if any(v is x[5] for x in options) or any(v is x[1] for x in shields):
                    v['worn'] = v is chosen[5] or (with_shield and v is shield[1])
                v.setdefault('worn', False)
        # надетый доспех: дающий КД (вариант) или без выгоды (`ac.no_armor`) — недостатки носящего у обоих
        wearing = chosen[5] or no_ac_item
        armor_notes, penalty, disadvantage, is_proficient = (item_notes.get(wearing['name'].lower()) if wearing else None) or NOTHING
        shield_notes, _sh, _p, shield_proficient = (item_notes.get(shield[1]['name'].lower()) if with_shield else None) or NOTHING
        # `stealth` — надетый доспех с помехой Скрытности: пометкой у навыка (`_armor_disadvantage`); `unproficient` —
        # надетые доспех и щит без владения: правило `UNPROFICIENT` в механике героя (`_worn_rules`)
        self.worn_state = {'armor': chosen[4] or no_ac_category, 'shield': with_shield, 'stealth': wearing['name'] if disadvantage else None,
                       'unproficient': [v['name'] for v, present in ((wearing, is_proficient), (with_shield and shield[1], shield_proficient))
                                        if v and not present]}
        armor_class, what = variant_total(chosen)
        window = ['КД %d — %s.' % (armor_class, what)] + self._conditional_ac(chosen) + armor_notes
        window += [x for x in shield_notes if x not in armor_notes]
        # прямо — что теряет герой в доспехе или со щитом (монах: защита, искусства, движение)
        missing = [refs.title(u[0]) for u in self.features_
               if any(x.get('wearing') == 'none' for x in build_conditions(refs.build(u[0])))]
        # надет доспех или щит (и доспех без выгоды — тортл в латах)
        armor_or_shield_worn = bool(chosen[1] or with_shield or no_ac_item)
        if armor_or_shield_worn and missing:
            window.append('Надеты доспех или щит — не действуют: %s.' % ', '.join(dict.fromkeys(missing)))
        # монах с немонашеским оружием в руках (`_non_monk_held`) — без боевых искусств
        foreign_ = self._non_monk_held()
        # в доспехе или со щитом «Боевые искусства» уже в строке выше — второй раз не писать
        if foreign_ and not (armor_or_shield_worn and refs.title(self.martial_arts[0]) in missing):
            window.append('В руках не монашеское оружие (%s) — не действуют: %s.'
                        % (', '.join(map(name_html, foreign_)), refs.title(self.martial_arts[0])))
        others = sorted((variant_total(x) for x in options if x is not chosen), key=lambda x: -x[0])
        if others:
            window.append('Другие варианты: %s.' % '; '.join('%s — %d' % (chunk, n) for n, chunk in others))
        parts = {'variant_ac': chosen[0], **({'wearing': self.worn_state['armor']} if self.worn_state['armor'] else {})}
        if with_shield:
            parts['no_shield'] = variant_total(chosen, None)[0]
        # щит для печати — лучший из тех, которыми герой владеет (надетый без владения сюда не идёт)
        owned = [n for n, v in shields if (item_notes.get(v['name'].lower()) or NOTHING)[3]]
        if owned:
            parts['shield'] = max(owned)
        return armor_class, window, penalty, parts

    def _worn_rules(self):
        """
        Id правил, что действуют на героя от надетого (`_ac`, зовётся после него): доспех или щит без владения —
        `UNPROFICIENT` (его ▼ — пометками бросков, `SheetRolls._rolls`, и в бою через `mechRefs`). Ничего — [].
        """
        return [UNPROFICIENT] if self.worn_state['unproficient'] else []

    def _armor_disadvantage(self, s):
        """
        Помеха Скрытности надетого доспеха (`_ac`: `self.worn_state['stealth']`, то же условие, что строка окна КД
        «Скрытность с помехой.») — пометкой ▼ у навыка «Скрытность» листа `s` (`rolls`: {effect, text — название
        доспеха}); `dm check` берёт её из строки навыка. Нет помехи — навык как есть.
        """
        armor = self.worn_state['stealth']
        if not armor:
            return
        name = self.refs.short(STEALTH) + ' ('
        skill = next(x for x in s['skills'] if x['name'].startswith(name))
        skill.setdefault('rolls', []).append({'effect': 'disadvantage', 'text': armor})

    def _conditional_ac(self, chosen):
        """
        Строки окна КД о прибавках, которых нет в КД листа (`ac_conditional`: условие решает бой) и чья часть, что
        решает сборка, в выбранном варианте `chosen` (надето — `self.worn_state`) выполнена: «+2 — Стойкая магия, пока
        концентрируется на заклинании.».
        """
        return ['%s — %s, %s.' % (signed(ac['bonus']), self.refs.title(rid), self.refs.if_words(ac_conditional(ac)))
                for rid, ac in self._ac_bonuses(chosen[1], self.worn_state, conditional=True)]

    def _held_items(self):
        """
        Что у героя в руках (по выбору щита в `_ac`: зовётся после него): [вещи места `held` с
        отметкой «в руках»]; [] — руки пусты. Отметки — истина (разбор Ep6, Р6-6): оружие без отметки
        не в руках, и у нового героя тоже (оружие в руки он не берёт — выбор игрока). Щит — не здесь:
        `worn_state['shield']`. Читатели: вторая рука и «Дуэлянт» (оружие в руках), +1 КД черты
        (`two_melee`), голые руки 1к8 (в руках
        нет оружия и щита — палочка не мешает), монах (немонашеское оружие в руках).
        """
        return [v for v in self.combat_items if self._place_of(v) == 'held' and v.get('worn')]

    def _busy_hands(self):
        """
        Сколько рук занято (зовётся после `_ac`): сумма `slots.held_hands` по вещам листа — оружие в руках по своим
        рукам (двуручное — две), щит — одна, фокусировка, факел — одна; инструменты (лютня, воровские — фокусировка
        барда и изобретателя) в вещах боя не идут (`GEAR_FILES`), их строки листа — тоже здесь, как у окна «Экипировка»;
        щит, который сборка выбрала листу без отметок, — тоже одна. Читатели: оружие умения в свободной руке
        («Психический клинок», `build.attack_row.free_hand`) — строка и её бонусный режим; хват универсального оружия
        (`hands` строки, `sheet_attacks`).
        """
        rows = [v.get('sheet_row') or dict(entry_row(v), worn=v.get('worn')) for v in self.combat_items]
        rows += [x for x in self.on_hand or [] if self.refs.file.get(sheet_item(x)[0]) == TOOLS_FILE]
        return max(sum(n for _name, n in held_hands(self.refs, rows)), int(bool(self.worn_state['shield'])))

    def _carry(self, val):
        """
        Подпись блока «Снаряжение и ресурсы» (`carry`): {'k', 'v': «255 фунтов», 'hint': [как
        посчитано; толкать, тянуть, поднимать]}. Числа — `build.carry` правила `move.carry`: Сила ×
        `per_str` фунтов, толкать, тянуть и поднимать — в `push_lift` раз больше; множитель
        размера (`size_mult`), с `carry_size_up` («Мощное телосложение») — как у размера на один
        больше по порядку категорий `size.categories`. Размера нет в `size_mult` — `RefError`.
        """
        carry = self.refs.field(CARRY, 'build.carry', ('per_str', 'push_lift', 'size_mult'))
        sizes = [x['id'] for x in self.refs.field(SIZES, 'mech.levels', ('list',))['list']]
        i = sizes.index(self.size) if self.size in sizes else sizes.index('medium')
        size_up = [rid for rid, _v in self.granted.get('carry_size_up', [])]
        if size_up:
            i = min(i + 1, len(sizes) - 1)
        if sizes[i] not in carry['size_mult']:
            raise RefError('%s: в build.carry.size_mult нет размера «%s»' % (CARRY, sizes[i]))
        factor = carry['size_mult'][sizes[i]]
        weight = int(val['str'] * carry['per_str'] * factor)
        window = ['Сила %d × %d%s = %d фунтов' % (val['str'], carry['per_str'],
                                                (' × %g' % factor).replace('.', ',') if factor != 1 else '',
                                                weight)]
        if size_up:
            window.append('Как у существа на размер больше (%s)' % self.refs.title(size_up[0]))
        window.append('Толкать, тянуть, поднимать — %d фунтов' % (weight * carry['push_lift']))
        return {'k': 'Грузоподъёмность', 'v': '%d фунтов' % weight, 'hint': window}

    def _worn_met(self, cond, worn_state=None):
        """
        Выполнено ли условие `if` сборки по тому, что герой носит и держит (`_ac` — лучший КД;
        `worn_state` — другой вариант того же вида): признак, все значения которого сборка проверяет
        (`WORN_CHECKED`, как в `ifform.unchecked`), выполнен хотя бы одним значением («или»); прочие
        признаки условие не гасят. `wearing`: `none` — ни доспеха, ни щита; `not_heavy` — не
        тяжёлый доспех; `heavy` — тяжёлый (`armor_kind` группы); `wields: two_melee` — в руках два рукопашных
        оружия (что в руках — `_held_items`, во всех вариантах доспеха одно). Без условия — всегда.
        """
        worn_state = worn_state or self.worn_state
        for key, value in (cond or {}).items():
            values = value if isinstance(value, list) else [value]
            if all(x in WORN_CHECKED.get(key, ()) for x in values) \
                    and not any(self._build_feature_met(key, x, worn_state) for x in values):
                return False
        return True

    def _build_feature_met(self, key, value, worn_state):
        """Значение `value` признака `key` условия сборки (`WORN_CHECKED`) — по надетому `worn_state`
        и оружию в руках (`_worn_met`)."""
        if key == 'wields':
            weapon = self._held_weapons()
            return len(weapon) == 2 and all(self._is_melee(v) for v in weapon)
        if value == 'none':
            return not worn_state['armor'] and not worn_state['shield']
        heavy = self.refs.build(worn_state['armor']).get('armor_kind') == 'heavy'
        return heavy == (value == 'heavy')

    def _is_proficient(self, kind, rid, rec=None):
        """Владеет ли герой вещью `rid` вида `kind` — ею или её группой (`Refs.proficiency_ids`; `rec` — запись вещи
        вне справочников: своя вещь листа)."""
        return any(x in self.proficiencies[kind] for x in self.refs.proficiency_ids(rid, rec))

    def proficient_armor(self, base_id, magic, rec=None):
        """Владеет ли герой доспехом или щитом `base_id` (запись снаряжения; `rec` — запись своей вещи: владение по её
        группе); `magic` — `build` магического предмета на ней (флаг `proficient`: владение не нужно) или пусто. Одно
        правило для КД листа и окна «Добавить вещь»."""
        return self._is_proficient('armor', base_id, rec) or bool(magic.get('proficient'))

    def strength_note(self, rec, magic, strength):
        """
        Нехватка Силы для доспеха с записью `rec` (её `build.strength`; своя вещь — своя запись) при Силе `strength` →
        (строка окна КД или None, штраф скорости). Флаг магического доспеха `armor_no_drawbacks` (`magic` — `build`
        предмета) снимает требование. Штраф — `build.heavy_armor_speed` группы доспеха (`category` записи: «Тяжёлый
        доспех»; нет ключа — `RefError`), у умений героя с тем же ключом — наименьший из их (`heavy_armor_given`; 0 —
        строка остаётся, скорость не снижается). Одно правило для КД листа и окна «Добавить вещь».
        """
        need = (rec.get('build') or {}).get('strength')
        if not need or magic.get('armor_no_drawbacks') or strength >= need:
            return None, 0
        feature = self.heavy_armor_given
        penalty = feature[1] if feature else self.refs.field(rec.get('category'), 'build.heavy_armor_speed')
        if feature and not penalty:
            return 'Сила ниже %d, но скорость не снижается (%s).' % (need, self.refs.title(feature[0]).lower()), 0
        return 'Сила ниже %d — скорость %s.' % (need, self.refs.measure('−%d' % penalty, 'speed', ['walk'])), penalty

    def _item_about(self, v):
        return record_text(self.refs, v['id'], v.get('of'))
