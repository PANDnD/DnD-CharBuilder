# -*- coding: utf-8 -*-
"""
Лист героя, строки атаки: пометки к строке оружия — пометки героя по строке (`_own_row_marks`: переброс промаха,
▲▼ по характеристике или своей строке, переброс урона и кости только крита по режиму) и «от чего» атаки
(`_weapon_attack_mark`), броски строки
(`_weapon_rolls`: помеха «Тяжёлого»), props после режимов (`_weapon_marks`: описание оружия — и свойство мастерства
2024, `_mastery`, — укрытие, которое
атаки игнорируют, — `_cover_ignore_words` листа, «Магическое» —
`_magical`, заклинания, меняющие оружие, — `_weapon_spells`, `_spell_mark`, оружие умения, фокусировка,
крит — `_crit_threshold`, владение). Эти методы зовут через `self` строки оружия (`Attacks._weapons`, `_weapon_row`),
строки заговоров-клинков (`sheet_cantrips`) и лист (`sheet.Sheet`: заклинания, меняющие оружие).
Сами они берут через `self`: из `Атаки` — `_attack_damage`; из `WeaponFilter` — `_row_fits`,
`_row_ability`; из `sheet_cantrips.Cantrips` — `_cantrips`; из `sheet_spell_numbers` — `_spell_ability`; из `given`
— `_granted`, `granted`; поля сборки `refs`, `size`. Константы строки атаки — у `sheet_attacks`.
"""
from .abilities import ABILITIES, ABILITY_FORM, ability_captions
from .damage import KINDS
from .sheet import CRIT_EXTRA
from .gearrow import heavy_ability_hinders, heavy_hinders, magic_item_of
from .refs import CRIT_RULE
from .refbuild import crit_threshold
from .sheet_attacks import MAGIC, ONE_HAND, TWO_HANDS, mode_kinds, mode_prop, weapon_range, proficiency_mark
from .sheet_html import to_html
from .sheet_terms import term_text
from .spellprops import ATTACK_PROPS, prop_row


# Что строка оружия знает о себе по «от чего» условия (`if.from`, коды движка `source.WEAPON_ATTACK`, `ITEM_WEAPON`) —
# {безоружная: {код: да/нет}}: строка оружия и заговора-клинка — атака оружием и оружием-предметом; безоружный удар и
# природное оружие — атака оружием, но не оружием-предметом. Решение — `WeaponMarks._weapon_attack_mark`, у боя — `attackwith`.
ROW_FROM_FACTS = {False: {'weapon_attack': True, 'item_weapon_attack': True},
                  True: {'weapon_attack': True, 'item_weapon_attack': False}}
# Код вида атаки «дальнобойная атака оружием» (`build.cover_ignore.from`, код движка `source.RANGED_WEAPON`): строка
# оружия с дальностью называет укрытие, которое такие атаки игнорируют («Меткий стрелок»).
RANGED_WEAPON_ATTACK = 'ranged_weapon_attack'


class WeaponMarks:
    def _weapon_rolls(self, wpn, row_marks=()):
        """
        `rolls` атаки этим оружием: у свойства с флагом `heavy` («Тяжёлое») — помеха у размеров его `build.heavy.sizes`
        (`gearrow.heavy_hinders`, то же правило у боя); у «Тяжёлого» 2024 (`build.heavy_abilities`) — помеха при
        значении характеристики вида атаки ниже порога (`gearrow.heavy_ability_hinders`); пометки героя по строке
        (`_own_row_marks`).
        """
        out = []
        if heavy_hinders(wpn.properties, self.size, self.refs.records.get):
            out.append({'effect': 'disadvantage', 'text': 'тяжёлое оружие (%s размер)'
                        % self.refs.label('size', [], self.size)})
        low = heavy_ability_hinders(wpn.properties, wpn.ranged, self._values, self.refs.records.get)
        if low:
            out.append({'effect': 'disadvantage', 'text': 'тяжёлое оружие (%s ниже %d)'
                        % (self.refs.records[ABILITY_FORM]['values'][low[0]], low[1])})
        return out + self._own_row_marks(wpn, row_marks)

    def _own_row_marks(self, wpn, marks_list):
        """
        Пометки героя, что ставятся по строке оружия `wpn` (`SheetRolls._row_mark`). Атака (переброс промаха; ▲▼ с
        `attack_ability` — «Доспех без владения», с `own_row` — «Меч мести») — у строки целиком; с `own_row` — по своей
        строке записи-владельца (`of`: да — только у строки, чей `from` — она, нет — у всех прочих; режим «Двумя
        руками» — та же строка); «от чего» — по тому, что строка знает о себе (`_weapon_attack_mark`: атака оружием —
        да, оружием-предметом — да, у безоружного удара и природного оружия — нет, пометки нет); с `monk_weapon` —
        только у монашеского оружия, с
        `attack_ability` — по характеристикам атаки строки (`wpn.abilities`): все из названных — безусловно, часть
        (ничья с другой) — условной, ни одной — нет. Урон (`reroll_below` — «Сражение большим оружием», `crit_extra` —
        кости только крита) — по `mode` пометки, отбором прибавок (`mode_kinds`): вид основной строки — строке целиком
        (двуручное — `melee_two_hands`; `melee` — у рукопашного, у дальнобойного нет), вид режима «Двумя руками»
        универсального — с `prop: «Двумя руками»`; без `mode` — строке целиком; у костей только крита `mode` остаётся
        в пометке (бросок метательного рукопашного — не рукопашная, решает бой); «от чего» — тоже по строке
        (`_weapon_attack_mark`: вид урона — «Пронзатель»); без урона у строки — нет.
        """
        out = []
        for mark_entry in marks_list:
            if mark_entry.get('roll') == 'attack':
                if mark_entry.get('monk_weapon') and not wpn.monk_weapon:
                    continue
                if 'own_row' in mark_entry and (wpn.origin == mark_entry['of']) != mark_entry['own_row']:
                    continue
                mark = {k: v for k, v in mark_entry.items() if k not in ('monk_weapon', 'attack_ability', 'own_row', 'of')}
                named_abils = set(mark_entry.get('attack_ability') or wpn.abilities)
                if not named_abils & wpn.abilities:
                    continue
                if not wpn.abilities <= named_abils:
                    # можно бить и другой — пометка, только если атака названной из годных строке (условие словами)
                    cond = dict(mark_entry.get('if') or {}, attack_ability=[a for a in ABILITIES
                                                                  if a in named_abils & wpn.abilities])
                    mark.update({'if': cond, 'conditional': True,
                                    'text': '%s (%s)' % (self.refs.if_words(cond), mark_entry['name'])})
                mark = self._weapon_attack_mark(mark, wpn)
                if mark:
                    out.append(mark)
                continue
            if not wpn.d:
                continue
            mode = mark_entry.get('mode')
            # кости только крита рукопашной (`mode: melee`) — режим остаётся в пометке: строка метательного рукопашного
            # (ручной топор) несёт её целиком, а бросок — дальнобойная атака, решает бой
            keep = mark_entry['effect'] == CRIT_EXTRA
            mark = self._weapon_attack_mark({k: v for k, v in mark_entry.items() if k != 'mode' or keep}, wpn)
            if not mark:
                continue
            if not mode or mode in mode_kinds(ONE_HAND, wpn.ranged, wpn.thrown, wpn.one_handed,
                                                 wpn.two_handed):
                out.append(mark)
            elif wpn.w.get('versatile') and mode in mode_kinds(TWO_HANDS, wpn.ranged, wpn.thrown,
                                                                wpn.one_handed, wpn.two_handed):
                out.append(dict(mark, prop=ATTACK_PROPS['versatile']))
        return out

    def _weapon_attack_mark(self, mark, wpn):
        """
        Пометка у строки оружия или заговора-клинка `wpn` по «от чего» (`if.from` — «или») — тем, что строка знает о
        себе (`ROW_FROM_FACTS`; и вид урона строки — код словаря `damage.KINDS`: её — да, прочие — нет): хоть одно
        значение строка выполняет — признак снят («Меч мести»: помеха другим оружием у строки топора; «Пронзатель» —
        у строки колющего), опустело условие — пометка безусловная; все значения строка опровергает — пометки нет
        (безоружный удар и природное оружие — не оружие-предмет; «Пронзатель» у строки рубящего); иначе — как есть.
        → пометка или None.
        """
        cond = mark.get('if') or {}
        knows = dict(ROW_FROM_FACTS[bool(wpn.unarmed)])
        own = wpn.d and wpn.d.get('type')
        if own:
            knows.update({k: k == own for k in (self.refs.records.get(KINDS) or {}).get('values') or {}})
        got = [knows.get(x) for x in cond.get('from') or []]
        if got and all(x is False for x in got):
            return None
        if not any(got):
            return mark
        cond = {k: v for k, v in cond.items() if k != 'from'}
        out = {k: v for k, v in mark.items() if k not in ('if', 'conditional')}
        if not cond:
            return dict(out, text=mark['name'])
        return dict(out, **{'if': cond, 'conditional': True,
                            'text': '%s (%s)' % (self.refs.if_words(cond), mark['name'])})

    def _weapon_marks(self, wpn, modifier, pb, describe=True, spells=(), extra_=()):
        """
        props после режимов: описание оружия — дальность (с ней — укрытие, которое дальнобойные атаки оружием
        игнорируют: `_cover_ignore_words`), свойства, вид урона импровизированного
        (`описание=False` — без него: строка заговора-клинка; свойство мастерства — и у неё), пометка строки умения,
        «Магическое», заклинания, меняющие это оружие (`_spell_mark`: с атакой и уроном —
        отсюда `modifier`, `pb`; у строки клинка — с его костями `extra_`), оружие умения,
        фокусировка (`weapon_bonus.focus`, тоже описание оружия), крит, владение.
        """
        props = []
        if describe and wpn.w.get('range'):
            props.append(prop_row('range', weapon_range(self.refs, wpn.w['range']), ATTACK_PROPS))
            # укрытие, которое дальнобойные атаки оружием игнорируют («Меткий стрелок»), — у оружия с дальностью
            # (дальнобойное и метательное), с видом атаки в скобках: метательным бьют и в рукопашную
            props += [{'k': 'Укрытие', 'v': x} for x in self._cover_ignore_words(RANGED_WEAPON_ATTACK, shown=False)]
        if describe and wpn.properties:
            props.append(self._with_parts(prop_row('properties', ', '.join(p.lower() for p in wpn.properties),
                                                   ATTACK_PROPS), wpn.properties))
        # свойство мастерства (2024) — у оружия, чей вид герой выбрал, и у строки умения со своим (`_mastery`); у строки
        # заговора-клинка тоже: это атака оружием
        mastery = self._mastery(wpn)
        if mastery:
            about = term_text(self.refs, mastery)
            props.append(dict(prop_row('mastery', mastery.lower(), ATTACK_PROPS), **({'about': about} if about else {})))
        if describe and wpn.improvised:
            props.append({'k': 'Вид урона', 'v': 'по предмету — решает мастер'})
        if wpn.from_feature.get('note'):
            props.append({'k': 'Пометка', 'v': to_html(wpn.from_feature['note'])})
        if wpn.ability:
            # характеристика умения больше своей: «ХАР («Проклятый воитель»)»
            props.append({'k': 'Характеристика', 'v': wpn.ability})
        magical = self._magical(wpn)
        if magical:
            props.append(prop_row(MAGIC, magical, ATTACK_PROPS))
        props += [self._spell_mark(wpn, modifier, pb, src, wm, extra_) for _x, src, wm in spells
                  if self._row_fits(wpn.base_id, wpn.category, wpn.properties, wpn.magic, wpn.from_feature, wm['weapons'],
                                           wpn.unarmed, magic_item_of(wpn.v))]
        if wpn.from_feature.get('bound'):
            # привязанная вещь — оружие умения: «Оружие договора: да»
            props.append({'k': wpn.from_feature['name'], 'v': 'да'})
        for _rid, wb in wpn.bonuses:
            # оружие — фокусировка («Улучшенное оружие договора»); у строки заговора-клинка — нет
            if describe and wb.get('focus'):
                props.append({'k': 'Фокусировка', 'v': 'для заклинаний: %s' % ', '.join(wb['focus']['classes'])})
        # крит 19–20 Чемпиона — пометкой у атак оружием (слово игрока 21.10.2026); безоружный
        # удар — тоже атака оружием
        crit = self._crit_threshold()
        if crit < self.refs.field(CRIT_RULE, 'build.crit'):
            props.append({'k': 'Крит', 'v': '%d–20' % crit})
        return props + proficiency_mark(wpn.is_proficient)

    def _with_parts(self, row, ids):
        """
        Строка свойств оружия `row` с окном «что это» у каждого свойства (`sheet_terms.term_text`, как у навыков; у
        мастерства — `about` самой строки): `parts` [{v — слово строчными, about — текст записи}] по записям `ids`.
        `v` строки остаётся как был: печать и бой читают его. Записи нет — слово без окна; ни одной — строка как была.
        """
        abouts = [term_text(self.refs, x) for x in ids]
        if not any(abouts):
            return row
        return dict(row, parts=[dict({'v': x.lower()}, **({'about': a} if a else {})) for x, a in zip(ids, abouts)])

    def _mastery(self, wpn):
        """
        Свойство мастерства строки оружия (2024) — id записи раздела `weapon_mastery` или None: строки умения со своим
        (`attack_row.mastery`: «Психический клинок» — Отвлекающее, вне счёта Оружейного мастерства) — всегда; оружия
        (`build.weapon.mastery`, у магического — основы) — если вид основы герой выбрал выбором мастерства
        (`Granted.mastered`); своего (`build.weapon.mastery_as` своей записи: «как Длинный меч», слово игрока
        17.12.2026) — приём названного вида, если его выбрал герой.
        """
        if wpn.from_feature.get('mastery'):
            return wpn.from_feature['mastery']
        like = wpn.w.get('mastery_as')
        if like:
            return (self.refs.build(like).get('weapon') or {}).get('mastery') if like in self.mastered else None
        return wpn.w.get('mastery') if wpn.base_id in self.mastered else None

    def _weapon_spells(self):
        """
        Заклинания героя любого уровня, которые меняют атаку оружием самого заклинателя, пока действуют
        (`mech.weapon_mode` без `targets`: «Дубинка», «Потусторонний облик Таши»; решения чата 2, п. 103):
        [(заклинание, источник, `weapon_mode`)]. Режим с `targets` (касанием на чужое оружие: «Магическое оружие»)
        лист не показывает — его ведёт бой. Лист считает их один раз и отдаёт строкам оружия (`_weapons` →
        `_weapon_row` → `_weapon_marks`); бонус режима (`attack`, `damage`) пометка не прибавляет — его считает бой.
        """
        return [(x, src, m['weapon_mode'])
                for x, src, m in self._cantrips(lambda m: m.get('weapon_mode') and not m.get('targets'), any_level=True)]

    def _spell_mark(self, wpn, modifier, pb, src, wm, extra_=()):
        """
        Пометка строки оружия от заклинания, пока оно действует (слово игрока 21.10.2026: «пока
        действует» — пометкой в основной строке): «С «Дубинкой»: +4, 1к8+2 дробящий, МДР,
        магическое» — ключ `label`, атака и урон в этом режиме, характеристика, от которой они
        посчитаны (`ability: spell`), `magic`. Атака и урон — той же функцией, что основная строка
        «одной рукой» (`_attack_damage`): модификатор — базовой характеристики заклинания из
        источника `src`, если он не меньше модификатора оружия («можете использовать» её вместо
        Силы; у вещи героя без заклинательства её нет), иначе модификатор оружия (`_row_ability`); кость — `dice`; `extra_`
        — как у `_attack_and_damage` (строка заговора-клинка). Способ атаки (`mode_prop`): характеристика и `magic` —
        дополнением.
        """
        caption = None
        if wm.get('ability') == 'spell':
            own_ = self._spell_ability(src)
            if own_ and modifier[own_] >= wpn.ab_mod:
                wpn, caption = wpn._replace(ab_mod=modifier[own_]), ability_captions(self.refs)[own_]
            else:
                caption = self._row_ability(wpn, modifier)
        if wm.get('dice') and wpn.d:
            wpn = wpn._replace(d=dict(wpn.d, dice=wm['dice']))
        # урон — уже разметка (пометка прибавки — `_weapon_mode_bonuses`); подписи записей — здесь
        return mode_prop(to_html(wm['label']), *(self._attack_damage(wpn, pb, extra_=extra_) if wpn.d else ()),
                         note=', '.join(to_html(x) for x in (caption, wm.get('magic')) if x))

    def _magical(self, wpn):
        """
        Пометка «Магическое» строки оружия или None — одна на строку, первая из: магическое оружие
        (правка предмета действует: её `note` или «да»), строка умения с `magic` (оружие договора),
        умение `magic_attacks`, под чей фильтр подходит строка (`_row_fits`): природное
        оружие «Формы зверя» со «Звериной душой», лук «Зачарованной стрелы».
        """
        if wpn.magic is not None:
            return to_html(wpn.magic.get('note')) or 'да'
        if wpn.from_feature.get('magic'):
            return to_html(wpn.from_feature['magic'])
        return next((to_html(x['note']) for _rid, x in self.granted.get('magic_attacks') or []
                     if self._row_fits(wpn.base_id, wpn.category, wpn.properties, wpn.magic, wpn.from_feature, x['weapons'],
                                              wpn.unarmed, magic_item_of(wpn.v))), None)

    def _crit_threshold(self):
        """
        Порог крита атак оружием героя: наименьший `build.crit` его умений (Чемпион — 19, 18), иначе книга — правило
        `CRIT_RULE` (`atk.nat-1-20`: 20). Пометка «Крит» строки оружия и поле `crit` строки — от него.
        """
        return crit_threshold(self._granted('crit'), self.refs.field(CRIT_RULE, 'build.crit'))
