# -*- coding: utf-8 -*-
"""
Лист героя, строки атаки заговоров (блок «Оружие» вкладки заклинаний, `spells.weapons`): заговоры с уроном — строкой
своей атаки (`_cantrip_attacks`), заговоры-клинки (`mech.strike.weapon`: «Громовой клинок», «Клинок зелёного пламени»)
— строкой с атакой лучшего рукопашного оружия листа (`_blades`): бросок и урон оружия той же формулой, что строка
оружия (`sheet_attacks.Attacks`), кости заговора к попаданию; урон по условию — «По ходу атаки или перемещения»
(`sheet_on_hit`). Примесь сборки, как `Attacks`: строки оружия зовут её через `self`.
"""

from .abilities import row_abilities, save_words
from .common import signed, key
from .dice import average
from .sheet_attacks import ONE_HAND, TWO_HANDS
from .sheet_html import name_html, to_html
from .spellprops import ATTACK_PROPS, prop_row
from .spellrange import spell_range


class Cantrips:
    def _cantrip_attacks(self, modifier, pb, blades=(), weapon_spells=(), row_marks=()):
        """
        Строки атаки заговоров с уроном (`mech.strike`), как у оружия: «Огненный снаряд —
        Атака +5, Урон 1к10 огонь, Дальность 120 футов», «Священное пламя — Спасбросок
        Ловкости, СЛ 13». Кости растут с уровнем персонажа (`by_level`); модификатор к урону —
        у заговоров класса, если умение даёт (`cantrip_mod`: Могущественное колдовство).
        Заговор-клинок (`strike.weapon`) — строкой с атакой оружия (`_blade_row`) из `blades`
        (`_blades`), с пометками заговоров, меняющих оружие (`weapon_spells`), и пометками строк оружия
        (`row_marks`); нет рукопашного оружия — нет и строки. Поле `abilities` (`row_abilities`): у клинка — характеристики
        строки его оружия, у атаки заклинанием — характеристика заклинаний источника (у заговора вещи — нет: её бонус
        бывает своим числом), у спасброска — нет. `cantrip` — машинной пометкой, что строка заговора (имя у заговора и
        вещи бывает одно: «Дубинка»).
        """
        out = []
        level = self.sheet_axis_level()
        blades = {x: (src, bb, wpn) for x, src, bb, wpn in blades}
        for x, src, m in self._cantrips(lambda m: m.get('strike') and m.get('deals')):
            if m['strike'].get('weapon'):
                if x in blades:
                    out.append(self._blade_row(x, *blades[x], modifier, pb, weapon_spells, row_marks))
                continue
            bb = self._fight_props(x, src, modifier, pb, level)
            props = []
            class_ = self._source_class(src)
            if bb['attack']:
                props.append(prop_row('attack', signed(bb['bonus'])))
                window = self._spells_window(bb['bonus'], 'attack', class_, signed)
            else:
                props.append(prop_row('save', save_words(self.refs, bb['save'], dc=bb['dc'], half=bb['half'])))
                window = self._spells_window(bb['dc'], 'dc_bonus', class_)
            # прибавки умений к урону в строке атаки нет: её выбирает игрок — она на карточке заклинания, бой напоминает
            # о ней по полю листа `spellDamage`; кости строки бой берёт для `--rolls` как есть
            props.append(prop_row('damage', to_html(bb['damage'])))
            # докуда достаёт атака, иначе дистанция заклинания
            props.append(prop_row('range', to_html(bb['reach'] or bb['range']), ATTACK_PROPS))
            line = dict({'name': self.refs.title(x), 'from': x, 'cantrip': True, 'props': props}, **window)
            # характеристика атаки — та, от которой бонус: заклинаний источника; у вещи бонус бывает своим числом —
            # там поля нет (бой: «не знает»)
            if bb['attack'] and bb['ability'] and src not in self.item_spells:
                line['abilities'] = row_abilities([bb['ability']])
            out.append(line)
        return out

    def _cantrips(self, predicate, any_level=False):
        """
        [(заговор, источник, его `mech`)] — заговоры героя (`_available`, по имени), у которых `mech`
        с признаком (`predicate(mech)`): заговоры-атаки, клинки. `any_level` — заклинания героя любого уровня, не только
        заговоры (меняющие оружие, `_weapon_spells`).
        """
        out = []
        for x, src in sorted(self._available().items(), key=lambda p: key(p[0])):
            rec = self.refs.records[x]
            m = rec.get('mech') or {}
            if (any_level or not int(rec.get('spell_level') or 0)) and predicate(m):
                out.append((x, src, m))
        return out

    def _blades(self, modifier, pb):
        """
        Заговоры-клинки героя (`mech.strike.weapon`: «Громовой клинок», «Клинок зелёного пламени»)
        с оружием, которым они бьют: [(заклинание, источник, `_fight_props`, `_Weapon` оружия)]. Лист
        считает их один раз и отдаёт строкам атаки (`_weapons` → `_cantrip_attacks`) и пунктам «При
        атаке» (`sheet_on_hit._on_attack`). Нет клинков — оружие не выбирается; нет оружия (`_blade_weapon`) —
        клинков нет.
        """
        own = [(x, src) for x, src, _m in self._cantrips(lambda m: (m.get('strike') or {}).get('weapon'))]
        if not own:
            return []
        wpn = self._blade_weapon(modifier)
        if wpn is None:
            return []
        return [(x, src, self._fight_props(x, src, modifier, pb, self.sheet_axis_level()), wpn) for x, src in own]

    def _blade_weapon(self, modifier):
        """
        `_Weapon`, которым бьёт заговор-клинок: по книге — оружие ближнего боя стоимостью от 1 см,
        то есть вещь (или призванное оружие договора — оно в руке, и без вещи листа). Лучшее по
        полному среднему урону основной строки — кости, модификатор с прибавками (`_weapon_mode_bonuses`),
        кости сверх — среди того, чем герой владеет; без владения — только если другого нет; при
        равенстве — первое по листу. Не берутся безоружный удар и природное оружие (не оружие),
        дальнобойное, импровизированное и строки умений-оружия («Луч сияющего солнца»,
        «Психический клинок»: у них нет цены). Оружие в руках (руки размечены) — шаг 8.2в.
        """
        candidates = []
        for v, rec in self._attack_sources():
            if not rec.get('category') or rec['build'].get('unarmed') or rec['build'].get('improvised'):
                continue
            wpn = self._weapon_context(v, rec, modifier)
            if wpn.ranged or not wpn.d:
                continue
            _a, damage_bonus, beyond = self._weapon_mode_bonuses(wpn, ONE_HAND)
            candidates.append((wpn, average(wpn.d['dice'], strict=True) + damage_bonus
                              + sum(average(x.split()[0], strict=True) for x in beyond)))
        own = [x for x in candidates if x[0].is_proficient] or candidates
        # max — первый из равных: первое по листу
        return max(own, key=lambda x: x[1])[0] if own else None

    def _blade_row(self, x, src, bb, wpn, modifier, pb, weapon_spells=(), row_marks=()):
        """
        Строка атаки заговора-клинка: бросок и урон оружия `wpn` той же формулой, что строка оружия
        (`_attack_and_damage`, из режимов — только «Двумя руками»), к урону — кости заговора к попаданию
        (части `deals` с `extra` на уровне героя); прибавки умений к урону заклинания в строке нет — она на карточке
        заклинания («Прибавка к урону»), её решает игрок. «Громовой клинок — Атака +6, Урон 1к4+3 колющий + 1к8 звук,
        Оружие: Кинжал»;
        пометки оружия (магическое, «С «Дубинкой»», крит, владение) — как в его строке, без описания
        оружия (`_weapon_marks`); помеха «Тяжёлого» и порог крита `crit` (атака оружием: Чемпион — 19) — тоже. Урон по условию — пунктом `on_attack`
        (`sheet_on_hit._blade_item`). `reach` — докуда достаёт сам заговор (`mech.strike.range` с умениями дистанции,
        `spellrange`), а не оружие; футов у него нет — поля нет. Пометки урона — оружия (`_weapon_rolls`): кость заговора не их.
        """
        on_hit_extras = [s for d, s in bb['parts'] if d.get('extra') and s]
        props = self._attack_and_damage(wpn, pb, on_hit_extras, modes={TWO_HANDS})
        props.append(prop_row('weapon', name_html(wpn.name), ATTACK_PROPS))
        props += self._weapon_marks(wpn, modifier, pb, describe=False, spells=weapon_spells,
                                      extra_=on_hit_extras)
        line = dict({'name': self.refs.title(x), 'from': x, 'cantrip': True, 'props': props,
                     'abilities': row_abilities(wpn.abilities), 'crit': self._crit_threshold()},
                    **self._weapon_window(wpn, pb))
        rec = self.refs.records[x]
        feet = spell_range(rec, self.spell_ranges, own=rec['mech']['strike'].get('range'))[0]
        if isinstance(feet, int):
            line['reach'] = feet
        rolls = self._weapon_rolls(wpn, row_marks)
        if rolls:
            line['rolls'] = rolls
        return line
