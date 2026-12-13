# -*- coding: utf-8 -*-
"""
Лист героя, основа: характеристики и навыки, хиты, табло, ресурсы и ячейки, умения с
костью и пометками, устойчивость, снаряжение и шапка.
"""
import copy

from . import sheetthemes
from .attach import settle
from .auraform import carrier_mech
from .common import MINUS, signed, key, at_level, attacks_word, check_bonuses, timed
from .dice import die_faces
from .gearrow import needs_attunement
from .ifform import worn_rules
from .inventory import with_tables
from .ownedline import LINE_TITLES, OWNED_BLOCK_ID, OWNED_BLOCK_TITLE, OWNED_LINES
from .refs import COINS, SPEED_AS_WALK, costs, sheet_coins, speed_kinds
from .refcosts import block_costs
from .abilities import INITIATIVE_ABILITY, ABILITIES, skills as all_skills, ability_captions, ability_titles, skill_suffix
from .personality import GENDERS, gender_code
from .recipe import classes_line, hp_rolls
from .sheet_html import to_html
from .sheet_terms import add_terms, term_text
from .stackcount import with_count


PASSIVE_SKILL = 'skill.perception'
# Плитки табло, которые есть у каждого героя: `id` плитки → подпись (`_sheet_board`). По `id` плитку берут окно
# «Экипировка» (`equip.board`), бой и `dm char stat` движка, стол и печать.
TILES = {'ac': 'КД', 'initiative': 'Инициатива', 'speed': 'Скорость', 'proficiency': 'Мастерство'}
CLIMB_SWIM = 'move.climb-swim'   # обычное правило лазания и плавания: `build.climb_swim` — цена фута и виды
# Блок листа «Устойчивость и уязвимости» (`defenses`): строки по порядку — урон
# (`mech.damage`), иммунитеты (`mech.immune`), проверки (`mech.rolls` без характеристики и
# навыка — прочие пиктограммами по месту, `_rolls`; спасброски — блоком «Спасброски»).
DEFENSES = (('immune', 'Иммунитет к урону'), ('resist', 'Сопротивление урону'),
                ('vulnerable', 'Уязвимость к урону'), ('effects', 'Иммунитет'),
                ('check_advantage', 'Преимущество на проверки'), ('check_disadvantage', 'Помеха на проверки'))


# Пометки `mech.rolls` строк листа: преимущество, помеха и нижние границы проверки (`FLOOR_EFFECTS`: число — `min`;
# хозяин — этот модуль, сверка формы `dmlib.rollscheck.rolls_effect_faults` и `dm check` берут отсюда). Порядок
# `FLOOR_EFFECTS` — порядок применения в `dm check resolve`: сначала кость, потом итог.
FLOOR_EFFECTS = ('d20_min', 'total_min')
# Компетентность по условию (`mech.rolls` `effect`: «Знание камня») — бонус мастерства удвоен; хозяин — этот модуль,
# сверка формы (`dmlib.rollscheck._expertise_faults`), `dm check` и `dm sheet` берут отсюда. Пометка только у навыка, с
# прибавкой `add` к итогу (`Sheet._expertise_bonus`).
EXPERTISE = 'expertise'
# Кости только крита (`mech.rolls` `effect`: «Свирепые атаки», «Сильный критический удар», «Пронзатель») — пометка
# строки оружия с числом костей `count` (`SheetRolls._row_mark`); хозяин — этот модуль, сверка формы
# (`dmlib.rollscheck._crit_extra_faults`; таблицы эффектов `EFFECT_ROLLS` — литералом, как у `EXPERTISE`: импорт chargen
# при импорте модуля движка нельзя) и `dm sheet` берут отсюда.
CRIT_EXTRA = 'crit_extra'
# «кость» при числе — у подписи умения (`SheetRolls.crit_labels`) и `dm sheet` (`dmlib.sheetview.crit_extra_words`)
DICE_FORMS = ('кость', 'кости', 'костей')
# Признаки условия, которые решает строка оружия: атака монашеским оружием — пометка только у таких строк; атака этой
# характеристикой — у строк, где характеристика атаки из названных; атака своей строкой записи-владельца (`own_row`:
# да — только её строки, нет — все, кроме них; строка — по своему `from`) (`sheet_weapon_marks._own_row_marks`).
MONK_WEAPON_CHECKED = {'monk_weapon': (True,)}
ATTACK_ABILITY_CHECKED = {'attack_ability': ABILITIES}
OWN_ROW_CHECKED = {'own_row': (True, False)}
# Признак условия, который решает сборка листа сама: проверка с владением — пометка только у строк с владением.
PROFICIENT_CHECKED = {'proficient': (True,)}


class Sheet:
    def sheet_doc(self):
        """
        Лист героя из рецепта — бланк (`refs.blank`), заполненный по фазам в порядке листа:
        характеристики и спасброски, навыки, хиты, табло, ресурсы и ячейки, «что это» у подписей (`about`,
        `sheet_terms`), умения и пункты `on_attack`, блоки
        затрат (`costBlocks`), устойчивость, id записей с механикой (`mechRefs`), прибавки к урону заклинаний
        (`spellDamage`), укрытие, которое атаки игнорируют (`coverIgnore`), снаряжение, вкладка заклинаний и
        владений, кто тратит ресурсы (`spentBy`), шапка, биография.
        """
        refs = self.refs
        bl = copy.deepcopy(refs.blank)
        s = bl['sheet']
        # предел значения характеристики сверяется на месте прибавки: у выбора (`Sources._over_max`), у записи — срезом
        # `asi_max` (`_add_bonus`)
        val, own = self._values(), self._values(with_items=False)
        captions = ability_captions(refs)
        modifier = self._mod()
        pb, pb_window = self._proficiency()
        half_pb = self._half_proficiency(pb)
        # В листе нет умений `hidden` (Увеличение характеристик — его выборы видны сами) и
        # умений, которые заменило более позднее (`supersedes`: криты 19–20 → 18–20).
        superseded = {x for rid, *_ in self.features_ for x in refs.build(rid).get('supersedes') or []}
        # КД и что надето (`self.worn_state`) — первыми, до пометок
        armor_ac = self._ac(modifier, val)
        # постоянные преимущество и помеха — пометками у строк (`rolls`), стол рисует пиктограммы
        rolls = self._rolls(superseded, val)
        checks = self._check_bonuses(superseded, modifier)
        self._sheet_abilities(s, captions, val, own, modifier, half_pb, rolls, checks)
        self._saves(s, captions, modifier, pb, rolls, superseded)
        passives = self._sheet_skills(s, modifier, pb, half_pb, rolls, checks, superseded)
        # инструменты, которыми владеет герой, — списком, как навыки: бонус мастерства и пометки проверок с владением
        s['tools'] = self.tool_rows(pb, rolls['proficient'])
        s['hp'] = self._sheet_hp(modifier)
        s['stats'] = self._sheet_board(armor_ac, modifier, pb, pb_window, half_pb, passives, rolls, checks)
        # помеха Скрытности надетого доспеха (`_ac`) — к готовому навыку
        self._armor_disadvantage(s)
        slots = self._sheet_resources(s, modifier, pb)
        # «что это» у подписей характеристик, плиток, хитов, костей хитов и «Вдохновения» (`sheet_terms`)
        add_terms(refs, s)
        s['features'] = self._sheet_features(superseded, modifier, pb)
        # блоки затрат вкладки «Умения и действия» по порядку и с подписями словаря (`mech.cost`: `blocks`, подписи
        # `type`): стол наружу не смотрит — набор приносит лист, у умения в `cost` только коды
        s['costBlocks'] = [{'id': k, 'name': refs.label('cost', ['type'], k, field='mech')}
                           for k in refs.dictionary('mech')['cost']['blocks']]
        # заговоры-клинки с их оружием и заговоры, меняющие оружие («Дубинка»), — один раз на лист:
        # строки атаки, их пометки и пункты `on_attack`
        blades = self._blades(modifier, pb)
        weapon_spells = self._weapon_spells()
        # кости по условию от магического оружия и урон по условию заговоров-клинков — только в
        # блоке «По ходу атаки или перемещения» (`sheet_on_hit._on_attack`)
        s['features'] += self._on_attack(blades)
        s['defenses'] = self._defenses(superseded, rolls)
        if not s['defenses']:
            del s['defenses']
        # id записей с механикой — для боя движка; поле есть всегда, нет поля — лист собран раньше
        s['mechRefs'] = list(dict.fromkeys(rid for rid, _name, m in self._standing_mech(superseded) if m))
        # прибавки умений к урону заклинаний — для боя (напоминание на любом способе наложения); поле есть всегда: нет
        # поля — лист собран до него (`sheetfight.snapshot_lines` просит пересобрать)
        s['spellDamage'] = self._spell_damage_rules(modifier)
        # укрытие, которое атаки героя игнорируют («Указка», «Меткий стрелок»), — для боя; поле есть всегда: нет поля —
        # лист собран до него, бой укрытия не снимет
        s['coverIgnore'] = self._cover_ignore_rows()
        self._sheet_items(s, val)
        bl['spells'] = self._sheet_spells(bl['spells'], modifier, pb, self.sheet_axis_level(), slots, blades,
                                             weapon_spells, rolls, s['equipment'])
        # метка фокусировок в снаряжении — по строкам оружия вкладки (вещь оружия договора)
        self._mark_foci(s['equipment'], bl['spells']['weapons'])
        self._sheet_spent(s, bl['spells'], superseded)
        self._regain_rows(s)
        self._sheet_header(bl['meta'])
        self._biography(bl)
        return bl

    def _half_proficiency(self, pb):
        """{характеристика: прибавка} — половина бонуса мастерства к проверкам без владения
        («Выдающийся атлет»; вверх или вниз — `round`)."""
        half_pb = {}
        for x in self.half_proficiency:
            n = self._half(x, pb)
            for a in x['abilities']:
                half_pb[a] = max(n, half_pb.get(a, 0))
        return half_pb

    @staticmethod
    def _half(x, pb):
        """Половина бонуса мастерства одной записи `half_proficiency`: вверх (`round: up`) или вниз."""
        return (pb + 1) // 2 if x['round'] == 'up' else pb // 2

    @staticmethod
    def _check_row(a, modifier, half_pb, checks, proficiency_bonus=None):
        """
        Число проверки характеристики `a` — одно место для навыков, проверки без навыка
        (`checkMod`) и инициативы: модификатор, бонус мастерства навыка (`proficiency_bonus`; без
        владения — половина, `_half_proficiency`: «Мастер на все руки», «Выдающийся атлет») и бонус
        ко всем проверкам (`_check_bonuses`: «Камень удачи»).
        """
        return modifier[a] + (half_pb.get(a, 0) if proficiency_bonus is None else proficiency_bonus) + checks[0]

    def _check_bonuses(self, superseded, modifier):
        """
        Бонус ко всем проверкам характеристик (`build.check_bonus`, `_bonus_rows`) — (сумма,
        [(число, название)] без бонусов в ноль: окну они не нужны).
        """
        bonus_rows = self._bonus_rows('check_bonus', superseded, modifier)
        return sum(n for n, _name in bonus_rows), [(n, name) for n, name in bonus_rows if n]

    def _sheet_abilities(self, s, captions, val, own, modifier, half_pb, rolls, checks):
        """Строки характеристик по порядку бланка: код (`id`, `ABILITIES`), подпись словаря (`k`, `captions`), полное название (`title`,
        `ability_titles`: заголовок блока характеристики на столе), значение, модификатор, проверка без навыка
        (`checkMod` — только если отличается от модификатора, `_check_row`), владение спасброском
        (`save`), окно — откуда значение (`hint`), пометки проверки и спасброска (`rolls`)."""
        titles = ability_titles(self.refs)
        for a, row in zip(ABILITIES, s['abilities']):
            row.update(id=a, k=captions[a], title=titles[a], score=val[a], mod=signed(modifier[a]), save=a in self.saves)
            check = self._check_row(a, modifier, half_pb, checks)
            if check != modifier[a]:
                row['checkMod'] = signed(check)
            window = self._ability_window(a, captions[a], val[a], own[a])
            if window:
                row['hint'] = window
            marks_list = [dict(p, roll=b) for b in ('check', 'save') for p in rolls[b].get(a) or []]
            if marks_list:
                row['rolls'] = marks_list

    def _sheet_skills(self, s, modifier, pb, half_pb, rolls, checks, superseded):
        """
        Навыки — из справочника навыков, книжными именами; `ability` — код характеристики навыка, как `id` строки
        `abilities` (стол и печать группируют навыки под характеристиками); «что это» — текст записи навыка (`about`,
        `sheet_terms.term_text`); число проверки (`_check_row`:
        мастерство дважды при компетентности, половина — `_half_proficiency`, бонус ко всем
        проверкам), пометки (`rolls`: свои, проверки характеристики навыка, с владением; компетентность по условию — с
        прибавкой `add`, `_expertise_bonus`); пассивная
        Внимательность — своим полем листа (`id` — id её навыка, по нему движок кладёт эффекты; `ability` — код
        характеристики её навыка); окно блока (`checksHint`, `_checks_window`) — половина
        мастерства без владения, бонусы ко всем проверкам и что можно включить («Ярость»); окно пассивной Внимательности (`passive.hint`,
        `_passive_window`). Число строки — одно из трёх чисел навыка (`skill_checks` ответа сборки: без владения, с
        владением, с компетентностью) — по тому, чем герой владеет. → {навык: пассивное значение} для табло.
        """
        refs = self.refs
        caption = ability_captions(refs)
        abbrs = {a: skill_suffix(k) for a, k in caption.items()}
        skills = []
        bonuses = dict(check_bonuses(pb), none=None)
        for rid in all_skills(refs):
            a = refs.records[rid]['ability']
            present = rid in self.proficiencies['skills']
            expert = rid in self.with_expertise
            mods = {k: signed(self._check_row(a, modifier, half_pb, checks, n)) for k, n in bonuses.items()}
            self.skill_checks[rid] = {'mods': mods, 'expert_from': self.expert_from('skills', rid)}
            state = ('expert' if expert else 'proficient') if present else 'none'
            proficiency_bonus = bonuses[state]
            skill = {'name': '%s (%s)' % (refs.short(rid), abbrs[a]), 'ability': a,
                     'mod': mods[state], 'prof': present, '_id': rid}
            about = term_text(refs, rid)
            if about:
                skill['about'] = about
            if expert:
                skill['exp'] = True
            # Пометки навыка: свои, проверки его характеристики («Неукротимая мощь» — и у Атлетики), с владением.
            marks_list = (rolls['skill'].get(rid) or []) + (rolls['check'].get(a) or [])
            if present:
                marks_list += ((rolls['skill_proficient'].get(rid) or []) + (rolls['check_proficient'].get(a) or [])
                            + rolls['proficient'])
            marks_list = self._expertise_bonus(marks_list, pb, proficiency_bonus if present else half_pb.get(a, 0))
            if marks_list:
                skill['rolls'] = marks_list
            skills.append(skill)
        skills.sort(key=lambda x: key(x['name']))
        # Пассивная проверка — основа правила (`_passive_base`: 10) + навык + прибавка (`passive`); Внимательность —
        # своим полем листа, прочие — строками «Пассивный Анализ».
        passive_base = self._passive_base()
        passives = {x['_id']: passive_base + int(x['mod'].replace(MINUS, '-')) + self.passives.get(x['_id'], 0)
                     for x in skills}
        for x in skills:
            del x['_id']
        s['skills'] = skills
        if PASSIVE_SKILL in passives:
            s['passive']['v'] = str(passives[PASSIVE_SKILL])
            s['passive']['id'] = PASSIVE_SKILL
            s['passive']['ability'] = refs.records[PASSIVE_SKILL]['ability']
            window = self._passive_window(PASSIVE_SKILL, passives[PASSIVE_SKILL], pb, checks)
            if window:
                s['passive']['hint'] = window
        window = self._checks_window(pb, checks, superseded)
        if window:
            s['checksHint'] = window
        return passives

    @staticmethod
    def _expertise_bonus(marks_list, pb, counted):
        """
        Пометки навыка с прибавкой компетентности по условию (`EXPERTISE`): копия пометки с `add` — сколько прибавить к
        итогу, если условие выполнено: удвоенный бонус мастерства `pb` вместо того, что уже в числе навыка `counted`
        (бонус мастерства, половина без владения — «Мастер на все руки»); удвоение уже в числе (●●) — пометки нет.
        Удвоение одно (PHB, гл. 1): несколько таких пометок на навыке (дварф-следопыт у Истории: «Знание камня» и
        «Исследователь природы») — одной, на месте первой, условия через « или »; условие у таких пометок всегда
        (`dmlib.rollscheck._expertise_faults`), слитая — тоже условная.
        """
        out, one = [], None
        for mark_entry in marks_list:
            if mark_entry['effect'] != EXPERTISE:
                out.append(mark_entry)
            elif 2 * pb > counted and one is None:
                one = dict(mark_entry, add=2 * pb - counted)
                out.append(one)
            elif 2 * pb > counted:
                one['text'] += ' или ' + mark_entry['text']
        return out

    def _level_rows(self):
        """
        Уровни героя по рецепту (`recipe_levels`) — ответ `levels` сборки (`build`), ещё без отвергнутых бросков: класс
        без записи или вне книг (`built` — нет) уровень занимает, а кости и числа не даёт.
        """
        die, built, rows = dict(self.granted.get('hit_die', [])), set(self.level_places), []
        for i, cls in enumerate(self.recipe_levels):
            faces = die_faces(die[cls]) if cls in die else 0
            rows.append({'class': cls, 'built': i in built, 'die': die.get(cls), 'refused': None,
                         'base': None if i not in built else faces if i == 0 else faces // 2 + 1})
        return rows

    def _level_rolls(self, levels):
        """
        Выброшенное на кости хитов каждого уровня `levels` (`_level_rows`; поле рецепта `hp_rolls`, `recipe.hp_rolls`)
        или None — уровень средним. Ядро сверяет только границы, честность броска — нет: на 1 уровне броска нет
        (максимум кости), бросок — не выше уровня героя, на уровне с костью хитов, целое от 1 до её граней; неверное —
        ошибка сборки (`hp_rolls/<i>`), `refused` строки и уровень средним. Бросок уровня несобранного класса не
        сверяется: кости нет, пока класс не собран, а ошибка о нём уже есть. Кость к броску не пишется: класс уровня
        сменили — бросок снимает сервер (`recipe.without_changed_rolls`).
        """
        out = hp_rolls(self.r, len(levels))
        for i, x in enumerate(self.r.get('hp_rolls') or []):
            if x is None:
                continue
            if i == 0:
                why = 'на 1 уровне хиты — максимум кости, броска нет'
            elif i >= len(levels):
                why = 'у героя %d ур., а бросок — на %d ур.' % (len(levels), i + 1)
            elif not levels[i]['built']:
                continue
            elif not levels[i]['die']:
                why = 'у класса %d уровня героя нет кости хитов' % (i + 1)
            elif isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= die_faces(levels[i]['die']):
                why = 'на кости %s выпадает от 1 до %d, а не %r' % (levels[i]['die'], die_faces(levels[i]['die']), x)
            else:
                continue
            self.fault(why, 'hp_rolls/%d' % i)
            if i < len(levels):
                levels[i]['refused'], out[i] = x, None
        return out

    def _sheet_hp(self, modifier):
        """
        Хиты (PHB, гл. 1 и 6): на 1 уровне героя — максимум кости хитов первого класса, на каждом следующем —
        выброшенное на кости класса, взятого на этом уровне (`_level_rolls`), а без броска — её среднее (половина граней
        + 1); модификатор Телосложения — за каждый уровень героя, но уровень даёт не меньше 1 хита (слово игрока
        20.11.2026: бросок 1 или среднее при отрицательном Телосложении); поверх — прибавка к хитам (`hp_plus`).
        Уровни — по рецепту (`levels`, `_level_rows`), несобранные классы не в счёт. Без класса (кости нет) — 0; броски
        сверяются и тогда (ошибки `hp_rolls…`).
        Из чего число — в `self.level_hp` («Хиты героя» страницы): `dice` — кости с бросками, `con` — Телосложение за
        все уровни, `floor` — добор до 1 хита за уровень, `plus` — прибавка `hp_plus`; вместе — максимум хитов. Без
        класса — None.
        """
        self.levels = self._level_rows()
        rolls = self._level_rolls(self.levels)
        if not next((x['die'] for x in self.levels if x['built']), None):
            self.level_hp = None
            return {'current': 0, 'max': 0, 'temp': 0}
        taken = [r or x['base'] for x, r in zip(self.levels, rolls) if x['built']]
        raw, con = sum(taken), modifier['con'] * len(taken)
        hp = sum(max(1, n + modifier['con']) for n in taken) + self.hp_plus
        self.level_hp = {'dice': raw, 'con': con, 'floor': hp - self.hp_plus - raw - con, 'plus': self.hp_plus}
        return {'current': hp, 'max': hp, 'temp': 0}

    def _sheet_board(self, armor_ac, modifier, pb, pb_window, half_pb, passives, rolls, checks):
        """
        Плитки табло (`stats`: {id, k, v}) в порядке листа: скорость, мастерство, КД, инициатива (`id` — ключ `TILES`),
        чувства (`id` — код `build.senses`), СЛ умений (`id` — id записи, что даёт СЛ), пассивные проверки кроме
        Внимательности (`id` — id навыка); у скорости — футы ходьбы числом (`feet`: бой, клетки стола); окна у плиток
        (`hint`: как считается КД и другие варианты, все скорости, откуда мастерство, у инициативы и пассивных — из чего
        число: `sheet_hints`; у чувства с оговоркой — все его источники, `_sense_hints`) и пометки инициативы (`rolls`).
        `armor_ac` — (КД, окно КД, штраф скорости, части КД `sheet_gear.AC_PARTS` — у плитки КД) от `_ac`.
        """
        refs = self.refs
        # окна у плиток (`hint`): окно КД готово; все скорости
        armor_class, ac_window, penalty, ac_parts = armor_ac
        walk, speed_window = self._speeds(penalty)
        initiative = self._check_row(INITIATIVE_ABILITY, modifier, half_pb, checks) + self.initiative(modifier, pb)
        # значение и подпись плитки — по её `id`: постоянные плитки (`TILES`), СЛ — id записи, что её даёт, пассивная —
        # id навыка, чувство — его код (`build.senses`)
        # порядок плиток — порядок на листе (слово игрока 23.11): скорость, мастерство, КД, инициатива, чувства, затем СЛ
        # умений и пассивные
        stats = {'speed': self.refs.measure(walk, 'speed', ['walk']), 'proficiency': signed(pb),
                 'ac': str(armor_class), 'initiative': signed(initiative)}
        labels = dict(TILES)
        # преимущество к инициативе («Дикий инстинкт») — пометкой `rolls`, как у навыков; инициатива — проверка
        # Ловкости (PHB, гл. 9), её пометки и пометки проверок любой характеристики (`check_all`) — и здесь: отсюда их
        # берёт бой (`sheetfight.initiative_marks`); у мастерства — откуда прибавка («Камень Йоун (Мастерство)»)
        extra_ = {'ac': {'hint': ac_window, **ac_parts}, 'speed': {'feet': walk, 'hint': speed_window},
                  'initiative': {'rolls': rolls['initiative'] + (rolls['check'].get(INITIATIVE_ABILITY) or [])
                                 + rolls['check_all'],
                                 'hint': self._initiative_window(modifier, pb, checks)},
                  'proficiency': {'hint': pb_window}}
        # Сколько атак за действие «Атака» — не в шапке, а умением «Атака» блока «Действие»
        # (слово игрока 15.10.2026, `_sheet_features`); кости хитов — в расходуемых ресурсах.
        for k, n in self.senses.items():
            stats[k], labels[k] = self.refs.measure(n, 'senses', [k]), self._caption('senses', k)
        for rid, dc in self.save_dc:
            # СЛ умения — основа + бонус мастерства + лучший модификатор (словарь `save_dc`, `_dc_formula`)
            stats[rid], labels[rid] = str(self._number(self._dc_formula(rid, dc), modifier, pb, rid)), dc['name']
        for k in self.passives:
            if k != PASSIVE_SKILL and k in passives:
                stats[k], labels[k] = str(passives[k]), 'Пассивный %s' % refs.short(k)
                extra_[k] = {'hint': self._passive_window(k, passives[k], pb, checks)}
        extra_.update(self._sense_hints())
        # пустых окон и пометок у плитки нет; 0 футов — число, остаётся
        return [dict({'id': i, 'k': labels[i], 'v': v},
                     **{field: x for field, x in (extra_.get(i) or {}).items() if x not in (None, [], {}, '')})
                for i, v in stats.items()]

    def _sheet_features(self, superseded, modifier, pb):
        """
        Умения листа (`features`): умение «Атака» с числом атак за действие, умения героя и
        стандартные действия бонусным действием (`bonus_actions`). Пункты `on_attack` — после,
        `_on_attack`. У умения героя — id записи (`ref`), её справочник (`source_ref`) и таблицы записи (`tables`), у
        «Атаки» и стандартных действий — нет.
        """
        refs = self.refs
        attack_count, origin, conditional = self._attacks_per_action()
        # Умения без `hidden` и незаменённые (`superseded`); кость умения (`die`) — в скобках
        # у названия. `cost` — список затрат умения (из `mech.cost` записи): стол показывает все умения в
        # «Умения класса» и каждое ещё в блоке своей затраты (`блоки` — набор словаря `mech.cost`:
        # `blocks`, по порядку). Первой в «Действии» — сама атака: у всех, со
        # числом атак за действие; она не умение (`basic`), в «Умения класса» её нет. Больше атак
        # только некоторым оружием («Жаждущий клинок») — в тексте и пометкой у строк этого оружия.
        # Число атак — ещё и полем `attacks`: его читает бой (строка хода героя).
        features_ = [{'name': 'Атака (%d %s за действие)' % (attack_count, attacks_word(attack_count)),
                   'attacks': attack_count,
                   'text': 'Действием «Атака» — %s оружием или безоружным ударом%s.%s Захват и '
                           'толчок заменяют одну из атак.'
                           % ('%s %s' % ('одна' if attack_count == 1 else attack_count, attacks_word(attack_count)),
                              ' (%s)' % refs.title(origin) if origin else '',
                              ''.join(' «%s» — %d %s только оружием с пометкой «Атак за действие».'
                                      % (refs.title(rid), n, attacks_word(n)) for n, rid, _f in conditional)),
                   'star': False, 'cost': ['action'], 'basic': True}]
        for rid, n, t, parens, _lvl in self.features_:
            if rid in superseded or refs.build(rid).get('hidden'):
                continue
            # ауры паладина: радиус — в скобках у названия и полем `aura`
            aura = self._aura(rid, modifier)
            f = {'name': self._with_die(rid, n, parens, modifier, pb, aura), 'text': to_html(t), 'star': False}
            f.update({'dc': save_dc} if (save_dc := self._feature_dc(rid, modifier, pb)) else {})   # бой читает поле, не имя
            # затраты со своим блоком листа (словарь `mech.cost`: `blocks`) — стол показывает умение ещё и там
            in_blocks = block_costs(refs, costs((refs.records.get(rid) or {}).get('mech')))
            if in_blocks:
                f['cost'] = in_blocks
            f['ref'] = {'id': rid}
            # справочник записи (classes, races, feats, backgrounds…): печать раскладывает умения по блокам бланка
            f['source_ref'] = refs.file.get(rid)
            f.update(refs.tables_field(rid))
            if aura:
                f['aura'] = aura
            features_.append(f)
        # Стандартные действия бонусным действием (`bonus_actions`): «Рывок (Хитрое действие)»,
        # «Отход (Поступь ветра, 1 ци)» — только в блоке «Бонусное действие», не в «Умения класса».
        for x, name, source in self._bonus_action_rows(superseded):
            act = refs.records.get(x['action']) or {}
            features_.append({'name': self._bonus_action_name(x, name, source), 'text': to_html(act.get('text')),
                           'star': False, 'cost': ['bonus'], 'basic': True})
        return features_

    def _bonus_action_name(self, x, name, source):
        """
        Название умения листа стандартного действия бонусным действием `x` (`bonus_actions`): «Отход (Поступь ветра,
        1 ци)» — действие, источник, цена и условие. По нему ссылку на ресурс находит «Кто тратит» (`_sheet_spent`).
        """
        whose_parts = [source] + ([self._spend(x['spend'])] if x.get('spend') else []) + \
            ([self.refs.if_words(x['if'])] if x.get('if') else [])
        return '%s (%s)' % (name, ', '.join(whose_parts))

    def _bonus_action_rows(self, superseded):
        """Стандартные действия бонусным действием (`bonus_actions`) незаменённых умений: (строка
        `bonus_actions`, имя действия «Рывок», источник «Хитрое действие»)."""
        for rid, x in self.bonus_actions:
            if rid not in superseded:
                yield x, self.refs.short(x['action']), self.refs.title(rid)

    def _sheet_items(self, s, val):
        """Снаряжение листа (`equipment`: вещи листа, по которым шла сборка, или стартовый набор) с отметками «надето»,
        «настроено» и ссылкой на запись,
        настройка предметов (`attunement`), монеты (`coins`, по записи «Монеты»), грузоподъёмность
        (`carry`)."""
        # вещь листа: отметка «надето» (`worn`) — у каждой, «настроено» (`attuned`) — у требующей
        # настройки, ссылка на запись (`ref`) и таблицы записи (`tables`) — у вещи с записью. Сборка по вещам листа
        # (`build(..., items=)`) кладёт в лист их (таблицы — из записей): список вещей — одна истина (шаг 7.9б)
        if self.on_hand is not None:
            # копии: лист не делит словари со списком вызывающего
            s['equipment'] = [with_tables(x, self.refs) for x in copy.deepcopy(self.on_hand)]
        else:
            s['equipment'] = [with_count(dict({'text': v['text'] or self._item_about(v), 'quest': False,
                                               'worn': bool(v.get('worn'))},
                                   **({'attuned': bool(v.get('attuned'))} if v['id'] and needs_attunement(self.refs.records.get(v['id']) or {}) else {}),
                                   **({'infusion': True} if v.get('copy') else {}),
                                   **({'ref': {'id': v['id']}} if v['id'] else {}),
                                   **self.refs.tables_field(v['id'])), v['name'], v['count']) for v in self.gear_items]
            # эмблема набора — на щите набора (`attach.settle`): строкой листа она не остаётся
            s['equipment'] = settle(self.refs, s['equipment'])[0]
        s['attunement'] = self._attunement()
        s['coins'] = sheet_coins(self._held_coins(), self.refs.field(self.refs.by_code(COINS), 'coins'))
        # подпись блока «Снаряжение и ресурсы»: грузоподъёмность, расчёт — в окне
        s['carry'] = self._carry(val)

    def _held_coins(self):
        """
        Монеты листа {код: сколько}: заданные в рецепте (поле `coins`, окно «Монеты» конструктора) — вместо монет
        стартового набора (`self.coins`), вещи набора остаются; нет поля — монеты набора. Код не из курса (`COINS`) —
        ошибка `coins/<код>`, в лист эта монета не идёт.
        """
        own = self.r.get('coins')
        if own is None:
            return self.coins
        known = [c['id'] for c in self.refs.field(self.refs.by_code(COINS), 'coins')]
        for code in own:
            if code not in known:
                self.fault('монеты «%s» нет в курсе (есть: %s)' % (code, ', '.join(known)), 'coins/%s' % code)
        return {k: n for k, n in own.items() if k in known}

    def kit_coins(self):
        """Монеты стартового набора строками листа (`refs.sheet_coins`) — и когда рецепт задал свои (`_held_coins`):
        окно «Монеты» конструктора называет их и возвращает к ним."""
        return sheet_coins(self.coins, self.refs.field(self.refs.by_code(COINS), 'coins'))

    def _sheet_spells(self, blank, modifier, pb, level, slots, blades, weapon_spells, rolls, equipment):
        """
        Вкладка заклинаний (`spells`): заклинательство (фокусировка — по вещам листа `equipment` и строкам оружия),
        строки оружия, заклинания по уровням,
        владение снаряжением, легенда бланка (`blank` — блок `spells` бланка), сколько можно
        подготовить; без заклинаний — только оружие и владения. Пометки атаки (`rolls`) — у
        каждой строки оружия (пометки проверок с владением — у инструментов списка `tools`, `tool_rows`). `level` — уровень героя
        (`sheet_axis_level`): по нему ячейки карточек и рост заговоров.
        """
        # строки владения с пометками в скобках — `ownedline.OwnedLines.owned_text`; инструменты — не строкой, а списком
        # `tools` блока листа (`OwnedLines.tool_rows`)
        proficiency_block = {'id': OWNED_BLOCK_ID, 'title': OWNED_BLOCK_TITLE,
                             'items': [{'id': k, 'name': LINE_TITLES[k], 'text': self.owned_text(k)}
                                       for k in OWNED_LINES]}
        if self.spellcasting or self.innate or self.known_ones:
            # Порядок — как в бланке: заклинательство, оружие, уровни, прочее, легенда.
            # Только заклинания расы (воин-тифлинг) или выученные выбором умения (заговор
            # «Мистического лучника») — та же вкладка, без ячеек; у выученного выбором без
            # заклинательства класса и особенностей нет и строк «Заклинательства».
            weapons = self._weapons(modifier, pb, blades, weapon_spells, rolls['row'])
            rows = self._spellcasting_rows(modifier, pb, equipment, weapons)
            tab = {'casting': rows, 'weapons': weapons,
                       'levels': self._by_levels(slots, modifier, level, rows), 'extra': [proficiency_block],
                       'legend': blank.get('legend', '')}
            # Кто готовит — по классу (PHB, гл. 6: у каждого готовящего класса свой счёт): сколько можно
            # подготовить и как стол назовёт блок неподготовленных (карточки без подготовки ни одним классом);
            # «Подготовлено X / Y» стол и движок считают сами по `prepare` карточек. Ритуал из книги (`spellbook` и
            # `ritual` заклинательства: волшебник) — без подготовки (`unprepared_rituals`, PHB): бой пускает
            # `--from ритуал` мимо неё у карточки этого класса.
            prepare_rows = [self._prepare_row(rid, sc) for rid, sc in self._preparers()]
            if prepare_rows:
                tab['prepare'] = prepare_rows
        else:
            tab = {'weapons': self._weapons(modifier, pb, blades, weapon_spells, rolls['row']),
                       'extra': [proficiency_block]}
        # преимущество и помеха на атаку («Тактика стаи», солнечный свет) — у каждой строки атаки
        if rolls['attack']:
            for w in tab['weapons']:
                # к своим пометкам строки (тяжёлое оружие Маленького), не вместо них
                w['rolls'] = list(rolls['attack']) + (w.get('rolls') or [])
        return tab

    def _prepare_row(self, rid, sc):
        """
        Строка `prepare` листа готовящего класса записи `rid`: {class, max, title — подпись блока неподготовленных,
        spellbook? — готовит из книги заклинаний, unprepared_rituals?}.
        """
        out = {'class': self.record_class(rid), 'max': self._prepare_count(rid, sc),
               'title': 'Книга заклинаний' if sc.get('spellbook') else 'Можно подготовить'}
        if sc.get('spellbook'):
            out['spellbook'] = True
            if sc.get('ritual'):
                out['unprepared_rituals'] = True
        return out

    def _sheet_header(self, m):
        """Шапка листа (`meta`): имя и подзаголовок — раса с полом в скобках («Полуорк (Мужчина)», `GENDERS`),
        классы с уровнями (`recipe.classes_line`), предыстория, мировоззрение; тема листа (`_sheet_theme`). Строки
        рецепта — разметкой (почему — `sheet_html`)."""
        who = self.r.get('subrace') or self.r.get('race') or ''
        gender = gender_code((self.r.get('bio') or {}).get('gender'))
        if who and gender:
            who = '%s (%s)' % (who, GENDERS[gender][1])
        m['name'] = to_html(self.r.get('name')) or 'Безымянный'
        m['subtitle'] = to_html(' · '.join(x for x in (who, classes_line(self.refs, self.r), self.r.get('background'),
                                                       self.r.get('alignment')) if x))
        m['campaign'] = ''
        self._sheet_theme(m)

    def _sheet_theme(self, m):
        """Тема листа (`meta.theme`) — тёмный вариант темы рецепта (`theme`, `sheetthemes`); нет поля — тема бланка;
        темы нет в наборе — ошибка `theme`, тема бланка."""
        theme_id = self.r.get('theme')
        if theme_id is None:
            return
        colors = sheetthemes.dark(self.refs, theme_id)
        if colors is None:
            self.fault('темы листа «%s» нет (есть: %s)' % (theme_id, ', '.join(
                t['id'] for t in sheetthemes.themes(self.refs))), 'theme')
        else:
            m['theme'] = dict(colors)

    def _caption(self, field, k):
        """Подпись ключа поля `build` из словаря сборки с большой буквы: speed.swim → «Плавание»."""
        x = self.refs.dictionary()[field]['keys'][k]['label']
        return x[0].upper() + x[1:]

    def _source_line(self, field, k, n, rid, condition=(), bonuses=()):
        """
        Строка окна плитки — значение вида `k` поля сборки `field` из одного источника `rid`: «Лазание 20 фт (Табакси)»;
        записи, что прибавили к нему (`bonuses`: `speed_bonus_kinds`), — за источником через запятую: «Лазание 30 фт
        (Табакси, Превосходная мобильность)»; условие и оговорки источника (`condition` — тексты по порядку: условие
        первым, затем оговорки `_provisos`) — после них через тире, между собой через запятую: «Полёт 40 фт (Плащ
        летучей мыши — в тусклом свете или темноте, …)», «Тёмное зрение 120 фт (Каменная руна — пока несёт или носит
        предмет с руной)». Источник — заголовком записи, как везде в листе; заголовок, равный подписи плитки (расовая
        черта «Тёмное зрение»), — id: «Тёмное зрение 60 фт (Дварф: Тёмное зрение)». Одна для окна «Скорости»
        (`_speeds`) и окон чувств (`_sense_hints`).
        """
        caption = self._caption(field, k)
        origin = [r if self.refs.title(r) == caption else self.refs.title(r) for r in [rid, *bonuses]]
        condition = ', '.join(x for x in condition if x)
        return '%s %s (%s%s)' % (caption, self.refs.measure(n, field, [k]), ', '.join(origin),
                                 ' — %s' % condition if condition else '')

    def _provisos(self, field):
        """
        Оговорки записей к видам плитки поля `field` (`build.marks` с `field`: `senses` — «если может слышать» у
        «Слепого зрения» плута, `speed` — часы полёта «Крылатых сапог»; `ownedline.TILE_MARKS`) —
        {(запись, вид): [оговорки]}; та же оговорка дважды — один раз. Одна для окон чувств и «Скорости».
        """
        out = {}
        for rid, (kind, k, texts) in self.granted.get('line_marks', []):
            if kind == field:
                got = out.setdefault((rid, k), [])
                got += [x for x in texts if x not in got]
        return out

    def _sense_hints(self):
        """
        Окна плиток чувств (`hint`) — у чувства, к которому запись дала оговорку (`_provisos`: «Слепое зрение» плута —
        «если может слышать»): все источники чувства с их дальностью (`sense_sources`, у `senses_add` — с прибавкой),
        источник с оговоркой — с ней (`_source_line`). Значение плитки — прежнее, его разбирает зрение токена
        (`dmlib.commands.tokenvision`). Чувство без оговорок — без окна.
        → {код чувства — `id` плитки: {'hint': [строки]}}.
        """
        provisos = self._provisos('senses')
        out = {}
        for k, by in self.sense_sources.items():
            if any((rid, k) in provisos for rid in by):
                out[k] = {'hint': [
                    self._source_line('senses', k, n, rid, provisos.get((rid, k), [])) for rid, n in by.items()]}
        return out

    def _speeds(self, penalty):
        """
        Скорости героя — одна функция для плитки «Скорость» и её окна: (ходьба, [строки
        окна]). Ходьба — с прибавками (`speed_bonus`, по условию и уровню своей записи — `speed_if`) и
        штрафом доспеха. В окне все скорости: ходьба, лазание и плавание всегда, полёт и
        копание — если есть. Свой вид — скоростью (`speed` числом, без прибавок к ходьбе, но с прибавкой к виду —
        `speed_bonus_kinds`, `speed_bonus_kinds`: «Лазание 30 фт (Табакси, Превосходная мобильность)»; позднее поверх, у
        вещей — наибольшая) или равной ходьбе (`speed` со значением `refs.SPEED_AS_WALK`: «Атлетичный» — лазание) — что
        больше, отдельно от перекрытия чисел:
        строка {'text': «Плавание 30 фт (Тритон)», 'differs': True, 'kind': 'swim', 'feet': 30} — отличается от
        обычного правила, стол показывает её ещё строкой «Передвижение» в умениях; `kind` — вид скорости (по нему ход по
        карте узнаёт свою скорость лазания, не по подписи), `feet` — её футы числом (по ним движок считает скорость вида
        с эффектами: «Ускорение» — вдвое). Без своего —
        виды обычного правила (`build.climb_swim` записи `move.climb-swim`: `speeds` — лазание и
        плавание) по его цене фута (`foot_cost`): каждый фут за 2 фута ходьбы. Виды и их порядок — ключи
        словаря `build.speed` (`refs.speed_kinds`). Скорость по
        условию (`speed.if`, `_give_speed`) — ещё строкой с условием: «Полёт 40 фт (Плащ летучей мыши — в
        тусклом свете или темноте, …)», ничего не перекрывает; «равна ходьбе» в ней — ходьба, число — с прибавкой к
        виду; строка с `conditional: True` — в «Передвижение» стола и в числа ответа `dm char` не идёт. Строка
        источника — `_source_line` (с оговорками записи к своему виду, `_provisos`: «Полёт 30 фт (Крылатые сапоги — до
        4 часов …)»; оговорка к ходьбе — строкой ходьбы с источником-записью).
        """
        refs = self.refs
        walk = self.speed.get('walk', 0) + self.speed_bonuses - penalty + sum(
            at_level(t, self.sheet_axis_level(rid)).get('bonus', 0) for rid, cond, t in self.speed_if
            if self._worn_met(cond))
        kind_bonuses = self.speed_bonus_kinds
        own, as_walk = {}, []
        # разновидность перекрывает расу: позднее данное поверх; от магических предметов — наибольшая (две вещи с
        # плаванием числом — большее); скорость по условию («Плащ ската» — капюшон накинут) сюда не идёт: она своей
        # строкой ниже
        for rid, (k, n) in self.granted.get('speed', []):
            if k == 'walk':
                continue
            if n == SPEED_AS_WALK:
                as_walk.append((rid, k))
            elif not (refs.file.get(rid) == 'magic-items' and n <= own.get(k, (0, None))[0]):
                own[k] = (n, rid)
        # своя скорость вида числом — с прибавками к виду (`speed_bonus_kinds`); источники прибавок — в строку окна
        own = {k: (n + sum(m for m, _r in kind_bonuses.get(k, [])), rid, [r for _m, r in kind_bonuses.get(k, [])])
                for k, (n, rid) in own.items()}
        # равная ходьбе — наибольшее из ходьбы и своей скорости вида; ходьба уже с прибавкой
        for rid, k in as_walk:
            if walk > own.get(k, (0, None, []))[0]:
                own[k] = (walk, rid, [])
        rule = refs.field(CLIMB_SWIM, 'build.climb_swim', ('foot_cost', 'speeds'))
        provisos = self._provisos('speed')
        # ходьба — без источника; с оговоркой записи, что её даёт, — строкой источника (первой из помеченных)
        walk_bonuses = [r for r, (k, _n) in self.granted.get('speed', []) if k == 'walk' and (r, k) in provisos]
        lines = [{'text': self._source_line('speed', 'walk', walk, walk_bonuses[0],
                                             [x for r in dict.fromkeys(walk_bonuses) for x in provisos[(r, 'walk')]])
                   if walk_bonuses else '%s %s' % (self._caption('speed', 'walk'), refs.measure(walk, 'speed', ['walk']))}]
        for k in [k for k in speed_kinds(refs.dictionary()['speed']) if k != 'walk']:
            if k in own:
                n, rid, bonuses = own[k]
                lines.append({'text': self._source_line('speed', k, n, rid, provisos.get((rid, k), []), bonuses),
                               'differs': True, 'kind': k, 'feet': n})
            elif k in rule['speeds']:
                share = ('%g' % (walk / rule['foot_cost'])).replace('.', ',')
                lines.append({'text': '%s %s — каждый фут за %d фута ходьбы'
                                       % (self._caption('speed', k), refs.measure(share, 'speed', [k]), rule['foot_cost'])})
        # скорость по условию (`speed.if`) — своей строкой после прочих, ничего не перекрывает и не идёт в «Передвижение»
        for rid, (k, n, condition) in self.granted.get('speed_shown_if', []):
            bonuses = [] if n == SPEED_AS_WALK else kind_bonuses.get(k, [])
            n = walk if n == SPEED_AS_WALK else n + sum(m for m, _r in bonuses)
            lines.append({'text': self._source_line('speed', k, n, rid, [condition, *provisos.get((rid, k), [])],
                                                     [r for _m, r in bonuses]),
                           'differs': True, 'conditional': True, 'kind': k, 'feet': n})
        return walk, lines

    def _ability_window(self, a, caption, value, own_one):
        """
        Окно у строки характеристики (`hint`) — откуда значение, если его дали не только
        рецепт и умения: тома и руководства («+2 — Том понимания, 7 уровень»), надетые вещи
        («19 — Амулет здоровья; без вещей 14»). Иначе — пусто.
        """
        refs = self.refs
        out = ['%s %+d — %s, %d уровень' % (caption, n, refs.title(rid), l)
               for l, rid, aa, n in self.journal_ if aa == a and refs.file.get(rid) == 'magic-items']
        if value != own_one:
            gear_items = [refs.title(r) for r in self.magic_items
                    if a in (refs.build(r).get('asi') or {}) or a in (refs.build(r).get('ability_set') or {})]
            out.append('%s %d — %s; без вещей %d' % (caption, value, ', '.join(gear_items), own_one))
        return out

    def _standing_mech(self, superseded, temporary=False):
        """
        (id, название, mech) постоянной механики героя: умения, раса и разновидность
        (сопротивление наследия драконов — у разновидности); без умений, которые заменило
        позднее, и без срока — события `until` или длительности `duration`: это действие после использования
        (сопротивление «Ярости» — только пока она идёт, минуту; «Зелье неуязвимости» — минута после того, как выпито, а
        не пока «надето»). Затрата (`cost`) не мешает: иммунитет «Чарующей защиты» постоянен, её реакция — другое
        (слово игрока). `temporary` — наоборот, только механика со сроком: то, что герой включает («Ярость»). И правила
        от надетого (`_worn_rules`: доспех без владения) — после `_ac`. Правило вещи «только надетой»
        (`if.item: worn`: сопротивление «Доспеха уязвимости») — по отметке вещи (`ifform.worn_rules`). Часть-аура
        «союзник и носитель» («Аура отваги») — и у носителя (`auraform.carrier_mech`).
        """
        refs = self.refs
        races = [x for x in (self.r.get('race'), self.r.get('subrace')) if x in refs.records]
        # и магические предметы, которые действуют (сопротивление «Кольца тепла»), и правила от надетого
        for rid in [u[0] for u in self.features_] + races + self.magic_items + self._worn_rules():
            if rid in superseded:
                continue
            m = carrier_mech((refs.records.get(rid) or {}).get('mech') or {}, refs.build(rid))
            if rid in self.magic_items:
                m = worn_rules(m, rid in self.worn_ids)
            if timed(m) == temporary:
                yield rid, refs.title(rid), m

    def _saves(self, s, captions, modifier, pb, rolls, superseded):
        """
        Блок листа «Спасброски»: у строки характеристики — готовое число спасброска (`saveMod`:
        модификатор, бонус мастерства при владении и бонусы ко всем спасброскам — `_bonus_rows`);
        его пометки (`rolls` с `roll: save`) уже в строке. У заголовка блока — преимущество и
        помеха без характеристики (`savesRolls`: «от яда») и окно (`savesHint`): откуда
        бонусы ко всем («+1 ко всем — Плащ защиты») и что герой может включить (`_can_include`): «Можно включить:
        преимущество СИЛ — Ярость (бонусное действие)». Бонус постоянной механики с условием (`rolls` `bonus` с `if`: «Стойкая магия» — пока
        концентрируется) в число не идёт — строкой окна: «+2 ко всем — Стойкая магия, пока концентрируется на
        заклинании».
        """
        bonus_rows = self._bonus_rows('save_bonus', superseded, modifier)
        to_all = sum(n for n, _name in bonus_rows)
        for a, row in zip(ABILITIES, s['abilities']):
            row['saveMod'] = signed(modifier[a] + (pb if a in self.saves else 0) + to_all)
        if rolls['saves']:
            s['savesRolls'] = rolls['saves']
        window = self._all_window(bonus_rows)
        window += ['%s %s — %s, %s' % (signed(r['value']), 'к спасброскам ' + ', '.join(captions[a] for a in r['ability'])
                                    if r.get('ability') else 'ко всем', name, self.refs.if_words(r['if']))
                 for _rid, name, m in self._standing_mech(superseded) for r in m.get('rolls') or []
                 if r.get('roll') == 'save' and r.get('whose') == 'self' and r.get('effect') == 'bonus' and r.get('if')]
        window += self._can_include(superseded, 'save')
        if window:
            s['savesHint'] = window

    def _defenses(self, superseded, rolls):
        """
        Блок «Устойчивость и уязвимости»: постоянная механика героя (`_standing_mech`) —
        сопротивления, иммунитеты, уязвимости — и Устойчивость к виду урона, выбранному чертой (`chosen_resist`); преимущество и помеха на проверки без названной
        характеристики и навыка (`_rolls`, прочие — пиктограммами по месту). Бонус ко всем
        проверкам характеристик («Камень удачи») — в числах проверок (`_check_row`), спасброски —
        блоком «Спасброски». [{'k': 'Сопротивление урону', 'v': 'яд (Дварфийская устойчивость)'},
        …]; несколько умений с одним ключом — через «; », одно условие от нескольких — одной
        записью («яд (Дварфийская устойчивость, Пояс дварфов)»).
        """
        refs = self.refs
        what = {k: list(v) for k, v in rolls['block'].items()}
        for rid, name, m in self._standing_mech(superseded):
            for d in m.get('damage') or []:
                if d.get('effect') in ('immune', 'resist', 'vulnerable'):
                    t = ', '.join(refs.label('damage', ['types'], x, field='mech') for x in d.get('types') or ['all'])
                    what.setdefault(d['effect'], []).append(
                        (t + (' ' + refs.if_words(d['if']) if d.get('if') else ''), name))
            for x in m.get('immune') or []:
                # состояние — без английского названия справочника: «Очарован (Charmed)» → «очарован»
                t = ('состояние «%s»' % refs.short(x['condition']).lower() if x.get('condition')
                     else x.get('what') or '')
                what.setdefault('effects', []).append((t + (' ' + refs.if_words(x['if']) if x.get('if') else ''),
                                                     name))
        # Устойчивость к виду урона, выбранному чертой (`chosen_resist`: Эпический дар 2024)
        for rid, x in self.chosen_resist:
            what.setdefault('resist', []).append((refs.label('damage', ['types'], x, field='mech'), refs.title(rid)))
        return [{'k': caption, 'v': self._by_conditions(what[k])}
                for k, caption in DEFENSES if what.get(k)]

    @staticmethod
    def _by_conditions(pairs):
        """
        Значение строки блока «Устойчивость и уязвимости» из пар (условие, источник):
        «яд (Дварфийская устойчивость, Пояс дварфов); холод (Кольцо тепла)» — одно условие от
        нескольких источников одной записью, по первому появлению.
        """
        sources = {}
        for condition, name in pairs:
            names = sources.setdefault(condition, [])
            if name not in names:
                names.append(name)
        return '; '.join('%s (%s)' % (condition, ', '.join(names)) for condition, names in sources.items())
