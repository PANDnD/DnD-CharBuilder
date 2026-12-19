# -*- coding: utf-8 -*-
"""
Лист героя, строки атаки (блок «Оружие» вкладки заклинаний, `spells.weapons`): оружие
снаряжения, атаки, которыми владеют все (безоружный удар, природное оружие расы), боевые
искусства монаха, свои строки умений (`build.attack_row`: «Луч сияющего солнца») и заговоры с
уроном. Строка — {'name', 'from', 'props': [{'id', 'k', 'v'}], 'abilities'}: имя, откуда
она (`from` — id записи снаряжения, расы, умения, заклинания: по нему обновление листа
пересобирает строки конструктора, строки без `from` — ручные), атака, урон, «Двумя руками»,
«Метнуть», дальность, свойства (с ключом `id` — `spellprops.ATTACK_PROPS`; прочие пометки — без него), владение;
у способа атаки («Двумя руками», «Метнуть», «С «Стрелы +1»», «Бонусным действием», «Второй рукой…», пометка заклинания) —
ещё `mode`: {attack, damage, note, range} — попадание, урон, дополнение и дальность броска, для столбцов таблицы (`mode_prop`);
`reach` — досягаемость рукопашной строки в футах (`_weapon_row`; у заговора-клинка — самого заговора); `cantrip` —
строка заговора;
коды характеристик, которыми строка посчитана (`row_abilities`; у строки,
чьё число не от характеристики, — нет). Оружие снаряжения — одна строка на вещь (шаг 7.11,
`_attack_items`): имя — название вещи без пометки места и номера стопки («Кинжал» с `count` 2 и «Кинжал
(правая рука)» — одна строка «Кинжал»), своя строка — у вещи с другими числами или своим названием
(`slots.attack_names`); `item` — название строки листа этой вещи (по нему движок её находит), `held` — хоть одна
её копия в руках (отметка `worn` строки листа; по ней бой отказывает атаке оружием не в руках).

Магическое оружие (`build.magic_weapon`) — строка основы с правкой предмета (`gearrow.merged_weapon`): бонус,
урон, свойства, дальность, кости сверх, владение; пометка — prop «Магическое» (`WeaponMarks._magical`: та же
у оружия договора и у атак под фильтр умения `magic_attacks`). Магические
боеприпасы наготове (`_ammo`) своей строки не дают: у оружия, что ими стреляет
(`weapon.ammo`), — prop «С «Стрелы +1»» с их бонусом сверх основной строки; `on_hit` — «По ходу атаки или перемещения».
Пункты блока «По ходу атаки или перемещения» (кости по условию) — `sheet_on_hit.py`.

Строки заговоров с уроном и заговоров-клинков (`mech.strike.weapon`: «Громовой клинок», «Клинок зелёного пламени»;
`_blades`) — `sheet_cantrips.py`; урон клинка по условию (звук при уходе цели, огонь второй цели) — «По ходу атаки
или перемещения».

Режим атаки — какие прибавки умений (`weapon_bonus`) к ней идут: `ONE_HAND` (основная строка:
по виду оружия), `TWO_HANDS` (универсальное оружие), `THROW` (рукопашное метательное),
`OFFHAND` и `OFFHAND_THROW` (бонусным действием — только по тому, что в
руках, — `_held_items`). Урон любого режима собирает одна функция (`chargen.damage.damage`).

Какие прибавки умений и предметов идут строке и какой характеристикой она бьёт — фильтр оружия
(`_row_fits`), `_row_bonuses`, `_mode_bonuses`, `_attack_modifier`, `_feature_abilities`,
`_row_ability` — примесь `WeaponFilter` (`sheet_weapon_filter.py`); строки оружия (`Attacks`) и окно строки
(`sheet_hints._weapon_window`) зовут их через `self`. Бьёт ли вещь как магическое оружие и магический ли она предмет —
`gearrow.weapon_magic`, `gearrow.magic_item_of`.

Пометки к строке оружия — пометки героя по строке, броски строки, props после режимов (описание, «Магическое»,
заклинания, меняющие оружие, оружие умения, крит, владение) — примесь `WeaponMarks` (`sheet_weapon_marks.py`); она
берёт константы строки атаки отсюда, отсюда её методы зовут через `self`.

Безоружный удар (запись, предмет, что его правит, кость урона строки) и боевые искусства монаха (`_martial_art`,
`_is_monk_weapon`, `_non_monk_held`) — примесь `Unarmed` (`sheet_unarmed.py`): связь с `Attacks` в обе стороны через `self`.
"""
from collections import namedtuple

from .abilities import row_abilities
from .common import signed, at_level, attacks_word
from .damage import damage_kind, part, damage
from .gearrow import hands_of, magic_item_of, merged_weapon, property_flag, reach_feet, weapon_kinds, weapon_magic
from .itemrecord import counted_id, counted_record, entry_row, hands_needed
from .ownform import own_magic
from .refs import CRIT_RULE, REACH_RULE
from .sheet_html import name_html, to_html
from .spellprops import ATTACK_PROPS, prop_row


# Режим атаки строки оружия (`mode_kinds`, `_attack_damage`): одной рукой (основная строка), двумя руками
# (универсальное), бросок (рукопашное метательное), второй рукой и второй рукой броском.
ONE_HAND = 'one_hand'
TWO_HANDS = 'two_hands'
THROW = 'throw'
OFFHAND = 'offhand'
OFFHAND_THROW = 'offhand_throw'


def mode_kinds(mode_, ranged, thrown, one_handed, two_handed=False):
    """
    Какие значения `mode` (`weapon_bonus.mode`, `magic_weapon.extra.mode`, `mech.rolls` урона) идут к атаке в этом
    режиме: `ONE_HAND` (основная строка) — по виду оружия (`ranged` — дальнобойное, `thrown` — метательное
    дальнобойное (дротик), `melee_one_hand` — рукопашное в одной руке без второго оружия в руках, `melee` —
    рукопашное, `melee_two_hands` — рукопашное двуручное: его основная строка — хват двумя руками); `TWO_HANDS`
    (универсальное) — `melee` и `melee_two_hands`; `OFFHAND` — `melee`, у дальнобойного («Лёгкое» 2024: «Ручной
    арбалет») — `ranged`; `THROW` рукопашного метательного и
    `OFFHAND_THROW` — `thrown` (бросок — не рукопашная атака: «Дуэлянт» и кости `melee` к нему не идут).
    """
    if mode_ in (THROW, OFFHAND_THROW):
        return {'thrown'}
    if mode_ == TWO_HANDS:
        return {'melee', 'melee_two_hands'}
    if mode_ == OFFHAND:
        return {'ranged'} if ranged else {'melee'}
    return {k for k, yes in (('ranged', ranged), ('thrown', thrown and ranged),
                            ('melee_one_hand', one_handed), ('melee', not ranged),
                            ('melee_two_hands', two_handed and not ranged)) if yes}


# Пометка строки атаки «оружие магическое» (prop, `_magical`): по ней бой знает, что атака
# магическая (`dmlib/commands/attackwith.attack_magic`).
MAGIC = 'magic'
MAGIC_PROP = ATTACK_PROPS[MAGIC]

# пометка строки без владения — у оружия и у строки умения
NO_PROFICIENCY = 'нет — бонус мастерства не прибавлен'


def proficiency_bonus(is_proficient, pb):
    """Бонус мастерства `pb` к атаке строки — при владении, иначе 0. Строка оружия, строка умения, окно строки."""
    return pb if is_proficient else 0


def proficiency_mark(is_proficient):
    """props «Владение: нет — …» строки без владения (`NO_PROFICIENCY`), с владением — пусто. Строка оружия и умения."""
    return [] if is_proficient else [{'k': 'Владение', 'v': NO_PROFICIENCY}]


def mode_prop(caption, attack=None, damage=None, note=None, key=None, distance=None):
    """
    Строка `props` способа атаки: подпись `caption` (у способа с ключом `key` — подпись `ATTACK_PROPS`), `v` — части через
    «, » («+6, 1к4+3 колющий»; его читают бой и печать) и `mode` — те же части по отдельности: {attack — попадание,
    damage — урон, note — дополнение: «МДР, магическое», «1 ци», «ещё 2 атаки»}, только что есть; у броска ещё range —
    дальность `distance` («20/60 фт», в `v` её нет). Наличие `mode` и есть признак способа: таблица атак ставит его
    подстрокой под столбцами.
    """
    parts = {k: v for k, v in (('attack', attack), ('damage', damage), ('note', note)) if v}
    text = ', '.join(parts.values())
    row = prop_row(key, text, ATTACK_PROPS) if key else {'k': caption, 'v': text}
    return dict(row, mode=dict(parts, **({'range': distance} if distance else {})))


def weapon_range(refs, r):
    """Дальность строкой: «30 фт», с максимальной (`long`) — «80/320 фт»; мера — словаря (`build.weapon.range`)."""
    return refs.measure('%d/%d' % (r['normal'], r['long']) if r.get('long') else r['normal'], 'weapon', ['range', 'normal'])


def is_weapon_row(row):
    """Строка умения считается оружием: категория снаряжения (`category`) или безоружный удар."""
    return bool(row.get('category') or row.get('unarmed'))


# Режимы строки оружия сверх основной — `_attack_and_damage` показывает те, что в наборе: «Двумя руками»,
# «Метнуть», «С «Стрелы +1»» (`AMMO`), «Бонусным действием» (`BONUS`), «Второй рукой»
AMMO = 'ammo'
BONUS = 'bonus'
MODES = frozenset({TWO_HANDS, THROW, AMMO, BONUS, OFFHAND})


_Weapon = namedtuple('_Weapon', 'v magic w properties base_id category ab_mod ability abilities from_feature '
                                'is_proficient ranged one_handed two_handed monk_weapon thrown improvised unarmed '
                                'bonuses d name origin')
_Weapon.__doc__ = """
Контекст строки оружия (`Attacks._weapon_context`): `v` — вещь листа; `magic` — правка магического
оружия или None; `w` — `build.weapon` вещи с правкой; `properties` — её свойства; `base_id` — id записи
основы (у своей вещи — её название); `category` — группа строки для фильтров оружия: строки умения, иначе записи
основы (`_row_fits`); `ab_mod` — модификатор атаки; `ability` — пометка «ХАР («Проклятый воитель»)», если `ab_mod` — от
характеристики умения (`attack_ability_add`), иначе None; `abilities` — коды годных строке характеристик с
модификатором `ab_mod` (бить можно любой: ничья ЛОВ и ХАР у «Проклятого воителя»); `from_feature` — строка умения (`row`) или
{}; `is_proficient` — владение; `ranged`, `one_handed` (рукопашное не двуручное, и в руках нет второго оружия:
«Дуэлянт»), `two_handed` (занимает две руки — `hands_of`), `monk_weapon` (оружие, которое берут боевые искусства героя,
или оружие кенсэя; не безоружный удар — `_is_monk_weapon`), `thrown`, `improvised` — виды оружия; `unarmed`
— безоружный удар (запись строки с `build.unarmed`: и природное оружие расы, и «Руки астрального тела»); `bonuses` —
прибавки умений (`weapon_bonus`), под чей фильтр `weapons` подходит строка (`_row_bonuses`; у безоружного удара
пусты), по режиму их отбирает `_mode_bonuses`; `d` — урон {dice, type} или None; `name`, `origin` — `name` и `from`.
"""


class Attacks:
    def _weapons(self, modifier, pb, blades=(), weapon_spells=(), row_marks=()):
        """
        Строки атаки: оружие из снаряжения героя, потом атаки, которыми владеют
        все (`proficient` — безоружный удар; природное оружие расы, `natural_weapon`, — его строкой),
        потом свои строки умений (`attack_row` записи), потом заговоры с уроном. `row_marks` — пометки героя,
        которые ставятся по строке оружия (`SheetRolls._rolls`, 'row'): урон — по режиму, атака — по оружию (`_own_row_marks`).
        """
        out = [self._weapon_row(v, rec, modifier, pb, weapon_spells, row_marks)
               for v, rec in self._attack_sources()]
        # строка умения, которая считается оружием (`category`, `unarmed`), — строкой оружия
        out += [self._weapon_row(*self._feature_item(rid, row), modifier, pb, weapon_spells, row_marks)
                if is_weapon_row(row) else self._feature_row(rid, row, modifier, pb) for rid, row in self.feature_rows]
        out += self._cantrip_attacks(modifier, pb, blades, weapon_spells, row_marks)
        # порог крита — полем `crit` каждой строки (бой читает его, `dmlib.sheetfight.row_crit`): у оружия и заговора-клинка
        # (атака оружием) — свой (`_crit_threshold`), у строк умений и прочих заговоров — книга (`CRIT_RULE`)
        return [dict(w, crit=w.get('crit', self.refs.field(CRIT_RULE, 'build.crit'))) for w in out]

    def _feature_weapons(self):
        """[(вещь, запись)] строк умений, которые считаются оружием (`_feature_item`), по порядку."""
        return [self._feature_item(rid, row) for rid, row in self.feature_rows if is_weapon_row(row)]

    def _feature_item(self, rid, row):
        """
        (вещь листа, запись снаряжения) строки умения-оружия — без записи справочника: id вещи —
        id умения (`from` и `feature` строки), запись — категория (`category`) и `build.weapon` из
        строки: урон, свойства, дальность. Безоружный удар (`unarmed`: «Руки астрального тела») —
        запись безоружного удара (`_unarmed_record`) с видом и костью урона строки поверх и её
        владением; кость боевых искусств, если больше, — как у безоружного (`_weapon_dice`).
        """
        unarmed = self.refs.build(self._unarmed_record()) if row.get('unarmed') else {}
        if unarmed:
            w = dict(unarmed['weapon'])
            d = row.get('damage') or {}
            w['damage'] = dict(w['damage'], **({'type': d['type']} if d.get('type') else {}),
                               **({'dice': self._row_die(d)} if d.get('dice') or d.get('die_of') else {}))
        else:
            w = {'damage': dict({'dice': self._row_die(row['damage'])},
                                **({'type': row['damage']['type']} if row['damage'].get('type') else {}))}
        if row.get('properties'):
            w['properties'] = list(dict.fromkeys(list(w.get('properties') or []) + row['properties']))
        if row.get('range'):
            w['range'] = row['range']
        rec = {'build': {'weapon': w, 'proficient': row.get('proficient') or unarmed.get('proficient'),
                         'unarmed': row.get('unarmed')}}
        if row.get('category'):
            rec['category'] = row['category']
        v = {'id': rid, 'ref': 'equipment', 'name': row['name'], 'row': dict(row, source=rid, feature=rid)}
        return v, rec

    def _row_die(self, d):
        """Кость урона строки умения: `dice` или бросок умения `die_of` (`die.dice`) на уровне класса той записи («1к6»)."""
        return d.get('dice') or self._die(d['die_of'])

    def _attack_sources(self):
        """
        [(вещь, запись снаряжения)] — то, у чего есть строка атаки (`build.weapon`): оружие
        снаряжения героя (магическое — запись его основы, `itemrecord.counted_record`; без основы — строки нет),
        потом записи, которыми владеют все (безоружный удар; природное оружие расы — своей
        строкой перед ним, отметка `природное`), и импровизированное оружие у владеющего им
        («Драчун», `improvised`). Магический предмет, которого без
        настройки нет («Солнечный клинок» — рукоять: `note` у `magic_weapon`), ненастроенным
        строки не даёт.
        """
        refs = self.refs
        common_ids = [rid for rid, rec in refs.records.items() if refs.file[rid] == 'equipment'
                  and (rec.get('build') or {}).get('weapon')
                  and (rec['build'].get('proficient') or (rec['build'].get('improvised') and self._is_proficient('weapons', rid)))]
        # природное оружие (укус, когти) — строкой перед безоружным ударом, не вместо него
        unarmed = self._unarmed_record()
        common_ids = [x for rid in common_ids for x in ([{'id': rid, 'ref': 'equipment', 'natural': True}]
                                              if self.natural_weapon and rid == unarmed else [])
                  + [{'id': rid, 'ref': 'equipment'}]]
        # строка от умения — выбранное им оружие, не вещь («Оружие договора (длинный меч)»: `row`);
        # магическое оружие листа, привязанное к умению (`bound`, `attack_row.bind`), — вместо неё:
        # строка этой вещи с владением и пометками умения
        # вещь, которая сама строки не даёт (рукоять «Солнечного клинка» без настройки), строку
        # умения не забирает
        items = self._attack_items()
        bound_to = {rid: v['name'] for v in items if self._gives_attack(v) for rid in v.get('bound') or []}
        from_features, item_feature = [], {}
        for rid, (x, row) in self.granted.get('attack_row', []):
            if row.get('bind') and rid in bound_to:
                item_feature[bound_to[rid]] = dict(row, feature=rid, bound=True)
                continue
            from_features.append({'id': x, 'ref': 'equipment', 'name': '%s (%s)' % (row['name'], refs.title(x).lower()),
                              'row': dict(row, source=rid, feature=rid)})
        combat_items = [dict(v, row=item_feature[v['name']]) if v['name'] in item_feature else v for v in items]
        return [(v, counted_record(refs, v)) for v in combat_items + from_features + common_ids if self._gives_attack(v)]

    def _attack_items(self):
        """
        Вещи снаряжения для строк атаки — по одной на вещь (шаг 7.11): строки листа с одним `item`
        (`slots.attack_groups`: стопка, отделённый «№2», надетая копия «(правая рука)») — одна вещь под этим
        именем, `first` (название первой строки листа: `item` строки атаки, по нему движок находит вещь) и `spare`
        (копий вне рук: `_offhand_props`) — её группы; у нового героя (стартовый набор, уже сложен, оружие в руки он не
        берёт) — по названию, все копии вне рук. `count` — копий всего, `worn` — хоть одна в руках. Порядок — по
        первой строке вещи; руки, КД и действие предметов читают строки листа (`combat_items`), а не это.
        """
        out = {}
        for v in self.combat_items:
            name, n = v.get('item') or v['name'], v.get('count') or 1
            if name not in out:
                out[name] = dict(v, name=name, count=0, worn=False, first=v.get('first', v['name']),
                                 spare=v.get('spare', n))
            out[name]['count'] += n
            out[name]['worn'] = out[name]['worn'] or bool(v.get('worn'))
        return list(out.values())

    def _gives_attack(self, v):
        """
        Вещь даёт строку атаки: её запись (у магической — основа) — оружие; магический предмет,
        которого без настройки нет («Солнечный клинок» — рукоять: `note` у `magic_weapon`),
        ненастроенным — нет.
        """
        rec = counted_record(self.refs, v)
        if not ((rec or {}).get('build') or {}).get('weapon'):
            return False
        return not (magic_item_of(v) and self._magic(v, rec) is None
                    and (self.refs.build(v['id']).get('magic_weapon') or {}).get('note'))

    def _ammo(self, base_id=None):
        """
        Магические боеприпасы наготове (место `ammo`, действуют — `_active`): [(вещь,
        `build.magic_weapon`)]; с `base_id` — только этой основы (`weapon.ammo` строки: «Стрелы (20)»).
        """
        out = []
        for v in self.combat_items:
            weapon_edit = self.refs.build(v['id']).get('magic_weapon') if magic_item_of(v) else None
            if weapon_edit is None or not self._active(v) or self._place_of(v) != 'ammo':
                continue
            if base_id is None or counted_id(self.refs, v) == base_id:
                out.append((v, weapon_edit))
        return out

    def _magic(self, v, rec):
        """
        `build.magic_weapon` вещи, если она бьёт как магическое оружие (`{}` — без прибавок), или
        None: не магическая или требует настройки и не настроена — тогда это оружие основы.
        Безоружный удар — правка действующего предмета с `unarmed` («Демонический доспех»:
        надет и настроен); природное оружие она не трогает. Своя вещь — по отметке «магическая» своей записи
        (`ownform.own_magic`: {} — магическое без прибавок).
        """
        if v.get('own'):
            return own_magic(v['own'])
        if rec['build'].get('unarmed'):
            if v.get('natural'):
                return None
            gear_item = self._unarmed_item()
            return self.refs.build(gear_item)['magic_weapon'] if gear_item else None
        return weapon_magic(self.refs.build(v['id']), self.refs.records.get(v['id']) or {}, v, magic_item_of(v))

    def _weapon_row(self, v, rec, modifier, pb, weapon_spells=(), row_marks=()):
        """
        Строка атаки одной вещи: контекст (`_weapon_context`), атака и урон по режимам
        (`_attack_and_damage`), пометки (`_weapon_marks`), оружие умения, помеха тяжёлого оружия и пометки урона
        (`_weapon_rolls`). `reach` — досягаемость удара в футах у всех строк, кроме дальнобойных (`gearrow.reach_feet`;
        у метательного — досягаемость удара, бросок — «Дальность»).
        """
        wpn = self._weapon_context(v, rec, modifier)
        line = {'name': wpn.name, 'from': wpn.origin,
                  'props': (self._attack_and_damage(wpn, pb) + self._weapon_marks(wpn, modifier, pb, spells=weapon_spells)
                            + self._weapon_attacks(wpn)), 'crit': self._crit_threshold(),
                  'abilities': row_abilities(wpn.abilities)}
        if not wpn.ranged:
            line['reach'] = reach_feet(wpn.properties, self.refs.field(REACH_RULE, 'build.reach'), self.refs.records.get)
        if 'first' in wpn.v:
            # строка вещи снаряжения — машинной пометкой, какая строка листа её вещь (`_attack_items`), и в руках ли
            # хоть одна её копия: по `held` бой отказывает атаке оружием не в руках, стол помечает строку
            line['item'] = wpn.v['first']
            line['held'] = bool(wpn.v['worn'])
            # универсальное оружие в руках — каким хватом бьёт (слово игрока 11.12): в руках только оно — двумя
            # (`hands: 2`), во второй руке что-то есть (оружие, щит, фокусировка, факел, инструмент — `_busy_hands`) — одной; бой
            # берёт по нему кости и переброс режима «Двумя руками», `--one-hand` — одной
            if wpn.v['worn'] and wpn.w.get('versatile'):
                line['hands'] = 2 if self._busy_hands() == 1 else 1
        # заряды вещи (посох) — ссылкой на её ресурс (`resourceIds`, то же поле, что у умения листа): стол рисует остаток
        # строкой под оружием таблицы атак, `dm sheet` — «заряды», бой списывает с этой строки бросок за заряд
        charges = self._item_resource(wpn.v) if magic_item_of(wpn.v) else None
        if charges:
            line['resourceIds'] = [charges]
        if wpn.from_feature.get('free_hand'):
            # оружие умения в свободной руке («Психический клинок», TCE) — сколько рук свободно (`_busy_hands`): бой
            # отказывает атаке без свободной руки и бонусной без обеих (`attackchecks.no_free_hand`), стол помечает
            line['free_hand'] = max(0, 2 - self._busy_hands())
        if wpn.from_feature.get('feature'):
            # оружие умения (договора) — машинной пометкой: его ищут умения шага 8.3 (+1, «Жаждущий клинок»)
            line['feature'] = wpn.from_feature['feature']
        focus = list(dict.fromkeys(c for _rid, wb in wpn.bonuses for c in (wb.get('focus') or {}).get('classes') or ()))
        if focus:
            # оружие — заклинательная фокусировка этих классов (`weapon_bonus.focus`: оружие договора) — машинной
            # пометкой: бой по ней и отметке `held` знает фокусировку в руке (`castparts.parts`)
            line['focus'] = focus
        if wpn.unarmed:
            # безоружный удар и природное оружие — машинной пометкой: бой по ней знает, что это не оружие-предмет
            # (`attackwith._item_weapon`: «Меч мести» — помеха другим оружием)
            line['unarmed'] = True
        rolls = self._weapon_rolls(wpn, row_marks)
        if rolls:
            line['rolls'] = rolls
        # прибавки к атаке и урону (вещи и умения) — окном (`sheet_hints`): числа строки полные
        line.update(self._weapon_window(wpn, pb))
        return line

    def _attacks_per_action(self):
        """
        (атак действием «Атака», откуда, [(атак, умение, фильтр)]) — `attacks` умений на уровне
        класса своей записи (`sheet_axis_level`): число — наибольшее без фильтра `weapons` (без умений — 1, откуда — None;
        «Дополнительная атака» не складывается), условные — с фильтром и числом больше него
        («Жаждущий клинок» — 2 атаки только оружием договора). Одно место для умения «Атака»
        листа и пометки строк оружия (`_weapon_attacks`).
        """
        attack_count, origin, conditional = 1, None, []
        for rid, t in self.attacks:
            x = at_level(t, self.sheet_axis_level(rid))
            if x.get('weapons'):
                conditional.append((x.get('count', 1), rid, x['weapons']))
            elif x.get('count', 1) > attack_count:
                attack_count, origin = x['count'], rid
        return attack_count, origin, [uu for uu in conditional if uu[0] > attack_count]

    def _weapon_attacks(self, wpn):
        """
        prop «Атак за действие: 2 («Жаждущий клинок»)» — у строки оружия под фильтр условного
        числа атак (`_attacks_per_action`, `_row_fits`); у строки заговора-клинка нет.
        """
        _attack_count, _origin, conditional = self._attacks_per_action()
        return [{'k': 'Атак за действие', 'v': '%d («%s»)' % (n, self.refs.title(rid))}
                for n, rid, row_filter in conditional
                if self._row_fits(wpn.base_id, wpn.category, wpn.properties, wpn.magic, wpn.from_feature, row_filter,
                                         wpn.unarmed, magic_item_of(wpn.v))]

    def _weapon_context(self, v, rec, modifier):
        """
        `_Weapon` строки: магия и `build.weapon` вещи, характеристика атаки (с боевыми искусствами),
        владение, виды оружия (дальнобойное, «одной рукой», метательное), прибавки умений
        (без категории — не оружие: прибавки «к оружию» не идут), кости, имя и `from`.
        """
        refs = self.refs
        magic = self._magic(v, rec)
        w = merged_weapon(rec, magic)
        if (v.get('row') or {}).get('unarmed'):
            w = self._feature_unarmed(rec, w)
        properties = w.get('properties') or []
        weapon = bool(rec.get('category'))
        cat = refs.build(rec['category']) if weapon else {}
        base_id = counted_id(refs, v)
        martial_art = self._martial_art(base_id, rec, w)
        from_feature = v.get('row') or {}
        # группа строки для фильтров оружия: строки умения-оружия (её основа — умение), иначе записи основы
        category = from_feature.get('category') or rec.get('category')
        is_proficient = self.proficient_weapon(rec, base_id, magic, from_feature)
        ranged, thrown = weapon_kinds(cat, w, refs.records.get)
        d, name, origin = self._weapon_dice(v, rec, w, martial_art)
        unarmed = bool(rec['build'].get('unarmed'))
        gear_item = magic_item_of(v)
        feature_abils = self._feature_abilities(base_id, category, properties, magic, from_feature, unarmed,
                                                gear_item) if weapon else []
        ab_mod, ability, abilities = self._attack_modifier(cat, properties, martial_art, modifier,
                                                                  from_feature.get('abilities'), feature_abils)
        return _Weapon(
            v=v, magic=magic, w=w, properties=properties, base_id=base_id, category=category, ab_mod=ab_mod,
            ability=ability,
            abilities=abilities,
            from_feature=from_feature, is_proficient=is_proficient, ranged=ranged,
            # «Дуэлянт» («не используете другого оружия»): в руках два оружия — у всех строк без него
            one_handed=not ranged and hands_of(properties, refs.records.get) == 1
            and len(self._held_weapons()) < 2,
            two_handed=hands_of(properties, refs.records.get) == 2,
            monk_weapon=bool(self.martial_arts) and not unarmed and self._is_monk_weapon(base_id, rec, w),
            thrown=thrown,
            improvised=bool(rec['build'].get('improvised')),
            unarmed=unarmed,
            bonuses=self._row_bonuses(base_id, category, properties, magic, from_feature, modifier, unarmed,
                                      gear_item) if weapon else [],
            d=d, name=name, origin=origin)

    def proficient_weapon(self, rec, base_id, magic, from_feature=None):
        """
        Владеет ли герой оружием строки: запись `rec` (основа `base_id`) владения не требует (`proficient`: безоружный
        удар), строка умения его даёт или её категория (`category` — у класса «Простое рукопашное оружие»; по id
        умения владения нет), владение основой или группой её записи (`_is_proficient` с `rec`: у своей вещи — группой
        своей записи), или магическое (`magic` — `magic_weapon`) идёт за одно из
        `proficient_as`. Одно правило для строки атаки и окна «Добавить вещь».
        """
        from_feature = from_feature or {}
        return bool(rec['build'].get('proficient') or from_feature.get('proficient')
                    or self._is_proficient('weapons', base_id, rec)
                    or (from_feature.get('category') and self._is_proficient('weapons', from_feature['category']))
                    or any(self._is_proficient('weapons', x) for x in (magic or {}).get('proficient_as') or []))

    def _weapon_mode_bonuses(self, wpn, mode_):
        """
        (к атаке без мастерства, к урону, [кости сверх]) — модификатор атаки, прибавки умений,
        которые идут в этом режиме, бонус магического оружия и его кости сверх (`extra` с
        `mode` — только в нём). Второй рукой модификатор к урону не идёт, кроме отрицательного
        (PHB «Сражение двумя оружиями») и умения с `offhand: mod`.
        """
        kinds = mode_kinds(mode_, wpn.ranged, wpn.thrown, wpn.one_handed, wpn.two_handed)
        plus = (wpn.magic or {}).get('bonus') or 0
        aa, uu, beyond = self._mode_bonuses(wpn.bonuses, kinds, bool(plus))
        beyond += [part(self.refs.records.get, x, of_weapon=wpn.d and wpn.d.get('type'))
                  + (' (%s)' % to_html(x['note']) if x.get('note') else '')
                  for x in (wpn.magic or {}).get('extra') or [] if not x.get('mode') or x['mode'] in kinds]
        damage_mod = wpn.ab_mod if mode_ not in (OFFHAND, OFFHAND_THROW) or wpn.ab_mod < 0 or 'mod' in self.offhand else 0
        return wpn.ab_mod + aa + plus, damage_mod + uu + plus, beyond

    def _attack_damage(self, wpn, pb, mode_=ONE_HAND, die=None, plus=0, extra_=()):
        """
        (атака, урон) строкой в режиме `mode_` (`_weapon_mode_bonuses`): атака — мастерство при владении и прибавки режима,
        урон — кость `die` (нет — кость строки) с прибавками режима, кости сверх и `extra_`; `plus` —
        к атаке и урону сверх режима (бонус магических боеприпасов). Без урона у строки (`wpn.d`) — со своей костью
        урон без вида («Двумя руками» универсального без `damage`), без неё — None. Урон строки без вида (импровизированное
        оружие 2024: вид решает мастер) — тоже без слова вида.
        """
        attack_bonus, damage_bonus, beyond = self._weapon_mode_bonuses(wpn, mode_)
        attack = signed(proficiency_bonus(wpn.is_proficient, pb) + attack_bonus + plus)
        if not (die or wpn.d):
            return attack, None
        kind = damage_kind(self.refs.records.get, wpn.d['type']) if wpn.d and wpn.d.get('type') else ''
        return attack, damage(die or wpn.d['dice'], damage_bonus + plus, kind, beyond + list(extra_))

    def _attack_and_damage(self, wpn, pb, extra_=(), modes=MODES):
        """
        props «Атака», «Урон» и режимы из `modes`: «Двумя руками», «Метнуть», «С «Стрелы +1»»
        (магические боеприпасы наготове), «Бонусным действием» строки умения (`bonus_attacks`; с
        `free_hand` — только когда другая рука может быть свободна), «Второй рукой» (`_offhand_props`).
        `extra_` — кости сверх к урону «Урон» и «Двумя руками» (заговор-клинок: кости заговора к попаданию,
        `_blade_row`).
        """
        d, w = wpn.d, wpn.w
        attack, row_damage = self._attack_damage(wpn, pb, extra_=extra_)
        props = [prop_row('attack', attack), prop_row('damage', row_damage if d else '—')]
        if w.get('versatile') and TWO_HANDS in modes:
            hit, two_hands = self._attack_damage(wpn, pb, TWO_HANDS, die=w['versatile'], extra_=extra_)
            # `v` — только урон (его читают бой и печать): попадание — в `mode`
            props.append(dict(mode_prop(None, hit, two_hands, key='versatile'), v=two_hands))
        # «Метнуть» — у всякого рукопашного метательного (шаг 8.1б) и у импровизированного (20/60):
        # бросок — не рукопашная атака, «Дуэлянт» и кара к нему не идут (`mode_kinds`)
        if (wpn.thrown or wpn.improvised) and d and not wpn.ranged and THROW in modes:
            props.append(mode_prop(None, *self._attack_damage(wpn, pb, THROW), key='thrown', distance=self._throw_range(wpn)))
        # магические боеприпасы наготове — режимом «С «Стрелы +1»» у оружия, что ими стреляет
        # (шаг 8.1ж): прибавки основной строки и бонус боеприпаса сверх (с магическим луком — складываются)
        for bb, weapon_edit in self._ammo(w.get('ammo')) if d and w.get('ammo') and AMMO in modes else []:
            props.append(mode_prop('С «%s»' % name_html(bb['name']),
                                   *self._attack_damage(wpn, pb, plus=weapon_edit.get('bonus') or 0), note='магическое'))
        more = wpn.from_feature.get('bonus_attacks')
        # вторая атака в свободной руке (`free_hand`: второй «Психический клинок») — нет, если занята хоть одна рука
        # (`_busy_hands`: первый клинок исчез, «другая рука свободна» — свободны обе)
        if more and d and BONUS in modes and not (more.get('free_hand') and self._busy_hands()):
            # вторая атака своей костью («Психический клинок»: 1к4) — с прибавками основной строки
            props.append(self._extra_attacks(more, self._attack_damage(wpn, pb, die=more['dice'])
                                         if more.get('dice') else None))
        if OFFHAND in modes:
            props += self._offhand_props(wpn, pb)
        return props

    def _offhand_props(self, wpn, pb):
        """
        props атаки второй рукой (бонусным действием, PHB «Сражение двумя оружиями») — только у
        оружия в руках и у вещи снаряжения (`_attack_items`), годной во вторую руку (`_offhand_ok`):
        в руках два таких оружия — у строк вещей, что в руках; в руках одно такое, вторая рука свободна
        (`_busy_hands`: ни щита, ни фокусировки, факела, инструмента) — у таких вещей, у которых есть копия вне рук (её можно взять в ход: «Кинжал ×3»,
        один в руке, — и у него), не у вещи, чья единственная копия в руке.
        «Второй рукой (бонусное действие)» — атака и урон режима `OFFHAND` (`_weapon_mode_bonuses`:
        модификатор к урону — по правилу), у рукопашного метательного — ещё «Метнуть второй рукой», у дальнобойного
        («Лёгкое» 2024) — с дальностью.
        """
        hands_needed, weapon = self._held_items(), self._held_weapons()
        if not hands_needed or not wpn.d or 'spare' not in wpn.v or not self._offhand_ok(wpn.v):
            return []
        if len(hands_needed) == 2 and len(weapon) == 2:
            show = bool(wpn.v.get('worn')) and all(self._offhand_ok(x) for x in weapon)
        else:
            show = (self._busy_hands() == 1 and len(weapon) == 1 and wpn.v['spare'] > 0
                    and self._offhand_ok(weapon[0]))
        if not show:
            return []
        props = []
        for mode_, k in ((OFFHAND, 'Второй рукой (бонусное действие)'),
                         (OFFHAND_THROW, 'Метнуть второй рукой')):
            throw = mode_ == OFFHAND_THROW
            if throw and not (wpn.thrown and not wpn.ranged):
                continue
            props.append(mode_prop(k, *self._attack_damage(wpn, pb, mode_),
                                   distance=self._throw_range(wpn) if throw or wpn.ranged else None))
        return props

    def _throw_range(self, wpn):
        """Дальность броска оружия строки («20/60 фт») — та же, что «Дальность» строки; нет — None."""
        return weapon_range(self.refs, wpn.w['range']) if wpn.w.get('range') else None

    def _held_weapons(self):
        """Вещи в руках (`_held_items`), что дают строку атаки; руки пусты — []."""
        return [v for v in self._held_items() if self._gives_attack(v)]

    def _offhand_ok(self, v):
        """
        Вещь годится для атаки второй рукой: рукопашное оружие (по категории основы) в одну руку
        (`itemrecord.hands_needed`), со свойством `dual_wield` («Лёгкое»; у магического — и свойства предмета),
        а с умением `offhand: one_handed` («Использование двух оружий») — любое одноручное. У редакции с
        `Edition.light_any_weapon` (2024) «Лёгкое» — любое оружие, и дальнобойное («Ручной арбалет»); «любое
        одноручное» умения — по-прежнему рукопашное.
        """
        rec = counted_record(self.refs, v) or {}
        melee = self._is_melee(v)
        if not (melee or (rec.get('category') and self.refs.edition_rules.light_any_weapon)):
            return False
        if hands_needed(self.refs, entry_row(v)) > 1:
            return False
        properties = merged_weapon(rec, self._magic(v, rec)).get('properties') or []
        light = bool(property_flag(properties, 'dual_wield', self.refs.records.get))
        return light or (melee and 'one_handed' in self.offhand)

    def _is_melee(self, v):
        """Вещь — рукопашное оружие: у записи основы есть категория оружия, и она не дальнобойная."""
        rec = counted_record(self.refs, v) or {}
        return bool(rec.get('category')) and not self.refs.build(rec['category']).get('ranged')

    def _extra_attacks(self, more, attack_damage=None):
        """
        prop «Бонусным действием» (`bonus_attacks`): с костью (`dice`) — «+5, 1к4+3 психическая
        энергия» (`attack_damage` — готовые атака и урон), без неё — «ещё 2 атаки»; трата — «, 1 ци».
        """
        note = ([] if attack_damage else [self._extra_attacks_words(more)]) + (
            [to_html(self._spend(more['spend']))] if more.get('spend') else [])
        return mode_prop('Бонусным действием', *(attack_damage or ()), note=', '.join(note))

    @staticmethod
    def _extra_attacks_words(more):
        """`bonus_attacks` без кости словами: «ещё 2 атаки»."""
        return 'ещё %d %s' % (more['count'], attacks_word(more['count']))

    def _feature_row(self, rid, row, modifier, pb):
        """
        Своя строка атаки умения (`build.attack_row` записи `rid`), которая не считается оружием
        (`оружием`): «Луч сияющего солнца — Атака +5, Урон 1к4+3 излучение, Дальность 30 фт».
        Кость — `damage.dice` или кость умения `damage.die_of` на уровне класса, характеристика —
        лучшая из `abilities`; пометка строки, ещё атаки бонусным действием с затратой. Атака
        умения — не атака оружием: прибавок к оружию (`weapon_bonus`), крита Чемпиона и
        «Тяжёлого» нет.
        """
        ab_mod = max(modifier[a] for a in row['abilities'])
        d = row['damage']
        die = self._row_die(d)
        kind = damage_kind(self.refs.records.get, d['type'])
        props = [prop_row('attack', signed(ab_mod + proficiency_bonus(row.get('proficient'), pb))),
                 prop_row('damage', damage(die, ab_mod, kind, []))]
        if row.get('range'):
            props.append(prop_row('range', weapon_range(self.refs, row['range']), ATTACK_PROPS))
        if row.get('note'):
            props.append({'k': 'Пометка', 'v': to_html(row['note'])})
        if row.get('bonus_attacks'):
            props.append(self._extra_attacks(row['bonus_attacks']))
        props += proficiency_mark(row.get('proficient'))
        return {'name': row['name'], 'from': rid, 'props': props,
                'abilities': row_abilities(a for a in row['abilities'] if modifier[a] == ab_mod)}
