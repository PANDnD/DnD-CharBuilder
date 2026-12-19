# -*- coding: utf-8 -*-
"""
Лист героя, строки атаки: подбор строке оружия того, что идёт ей от умений и предметов, — фильтр оружия
(`weapon_filter`: `_row_fits`), прибавки `weapon_bonus` строки и их отбор по режиму атаки, характеристика
атаки строки (`attack_ability_add`). Эти методы зовут через `self` строки оружия (`Attacks`, `sheet_attacks.py`) и окно
строки (`sheet_hints._weapon_window`). Правило признака `magic` фильтра, общее с боем, — `magic_fits`.
"""
from .abilities import ability_captions
from .damage import part
from .items import weapon_fits


def magic_fits(weapon_filter, magic, magic_item):
    """
    Признак `magic` фильтра оружия (форма `weapon_filter`) у строки: `magic` — правка магического оружия, если предмет
    бьёт как магическое оружие (действует: настроен или настройки не требует; иначе None), `magic_item` — строка от
    магического предмета, действует он или нет. `true` — только магическое (правка действует), `false` — только
    немагическое: ни правки, ни магического предмета («Магическое оружие»: ненастроенный магический меч — всё равно
    магический предмет), ключа нет — любое. Одно правило у листа (`WeaponFilter._row_fits`) и боя
    (`attackwith.target_weapons`).
    """
    want = (weapon_filter or {}).get('magic')
    if want is None:
        return True
    return magic is not None if want else not (magic_item or magic is not None)


# Признак условия прибавки к оружию (`weapon_bonus.if`) и его значение, которые сборка проверяет
# (`_mode_bonuses`): у магического оружия строки нет своего бонуса. Прочее условие прибавку не
# гасит.
WEAPON_BONUS_CHECKED = {'weapon_magic_bonus': (False,)}


class WeaponFilter:
    def _row_ability(self, wpn, modifier):
        """
        Подписью бланка — характеристика, от которой модификатор атаки строки `wpn.ab_mod`: пометка
        умения («ХАР («Проклятый воитель»)»), иначе первая по порядку бланка с этим модификатором
        (`_attack_modifier` берёт наибольший — равные дают одно число).
        """
        if wpn.ability:
            return wpn.ability
        return next(abil_caption for a, abil_caption in ability_captions(self.refs).items() if modifier[a] == wpn.ab_mod)

    def _attack_modifier(self, cat, properties, martial_art, modifier, own=None, feature_abils=()):
        """
        (модификатор к атаке и урону, пометка или None, {коды годных строке характеристик с этим модификатором}):
        характеристика категории оружия (`attack_ability`, без неё — Сила), свойства («фехтовальное»: Сила или Ловкость),
        боевые искусства — Ловкость, если она выше, `own` — характеристики строки умения (`abilities`: Мудрость у «Рук
        астрального тела»). Берётся наибольший. `feature_abils` — [(характеристики, умение)] `attack_ability_add` под фильтр
        строки: их наибольшая — если строго больше, с пометкой «ХАР («Проклятый воитель»)»; равная — среди кодов.
        """
        ability_ = cat.get('attack_ability') or ['str']
        for p in properties:
            ability_ = self.refs.build(p).get('attack_ability') or ability_
        if martial_art:
            ability_ = list(ability_) + martial_art['abilities']   # Ловкость вместо Силы — если она выше
        usable = list(ability_) + list(own or [])
        ab_mod = max(modifier[a] for a in usable)
        best = max(((modifier[a], a, rid) for abilities, rid in feature_abils for a in abilities), default=None)
        from_features = [a for abilities, _rid in feature_abils for a in abilities]
        if best and best[0] > ab_mod:
            return best[0], '%s («%s»)' % (self.refs.label('attack_ability_add', ['abilities'], best[1]),
                                             self.refs.title(best[2])), {a for a in from_features if modifier[a] == best[0]}
        # равная своей характеристика умения — тоже годится («Проклятый воитель»: ХАР вместо ЛОВ при равных)
        return ab_mod, None, {a for a in usable + from_features if modifier[a] == ab_mod}

    def _feature_abilities(self, base_id, category, properties, magic, from_feature, unarmed, magic_item):
        """
        [(характеристики, умение)] — `attack_ability_add` умений героя, под чей фильтр `weapons`
        подходит строка оружия (`_row_fits`): Харизма «Проклятого воителя», Интеллект
        «Боевой готовности».
        """
        return [(x['abilities'], rid) for rid, x in self.granted.get('attack_ability_add') or []
                if self._row_fits(base_id, category, properties, magic, from_feature, x.get('weapons'), unarmed,
                                         magic_item)]

    def _row_fits(self, base_id, category, properties, magic, from_feature, row_filter, unarmed, magic_item):
        """
        Строка оружия под фильтром (форма `weapon_filter`): признаки строки — `magic` (`magic_fits`: `true` — магическое
        оружие, правка предмета действует, `_magic`; оружие договора «магическое для преодоления сопротивления» — нет;
        `false` — немагическое: и не от магического предмета, `magic_item`, даже ненастроенного), `feature` (оружие
        этого умения: его строка `attack_row` или привязанная вещь — `feature` строки), `chosen` (вид оружия, выбранный
        выбором этой записи, `chosen_weapons`), `unarmed` (безоружный удар: запись строки с `build.unarmed` —
        `unarmed`; природное оружие расы, «Руки астрального тела»), — потом `ids`, `properties`, `except`
        (`weapon_fits`; и по группе строки `category`: строки умения-оружия, своей вещи — её основа не запись
        снаряжения). Признаки читает только она:
        `attack_ability_add`, `weapon_bonus`, `attacks`, `weapon_mode` («Дубинка»), `magic_attacks`.
        """
        row_filter = row_filter or {}
        if not magic_fits(row_filter, magic, magic_item):
            return False
        if row_filter.get('unarmed') and not unarmed:
            return False
        if row_filter.get('feature') and from_feature.get('feature') != row_filter['feature']:
            return False
        if row_filter.get('chosen') and base_id not in self._chosen_weapons(row_filter['chosen']):
            return False
        return weapon_fits(self.refs, base_id, row_filter, properties, category)

    def _row_bonuses(self, base_id, category, properties, magic, from_feature, modifier, unarmed, magic_item):
        """
        [(источник, `weapon_bonus`)] умений и предметов, под чей фильтр `weapons` подходит строка
        оружия (`_row_fits`: «Наручи стрельбы из лука» — длинный и короткий лук, «Лук
        клятвы» — длинный лук); без фильтра — все. Кости сверх характеристикой (`extra.ability`:
        «Пьющий жизнь» — Харизма, минимум 1) — числом формулы `_number` вместо костей.
        """
        out = []
        for rid, wb in self.bonuses:
            if not self._row_fits(base_id, category, properties, magic, from_feature, wb.get('weapons'), unarmed,
                                         magic_item):
                continue
            if (wb.get('extra') or {}).get('ability'):
                wb = dict(wb, extra=dict(wb['extra'], dice=str(self._number(wb['extra'], modifier, 0, rid))))
            out.append((rid, wb))
        return out

    def _mode_bonuses(self, bonuses, kinds, own_bonus=False):
        """
        (к атаке, к урону, [кости сверх строкой]) — из прибавок строки (`_row_bonuses`) те, чей
        вид атаки (`mode`) в `kinds`, без `mode` — в любом режиме; кости сверх урона оружия — своим
        видом («1к8 излучение» у «Улучшенной божественной кары»). `own_bonus` — у магического
        оружия строки есть бонус: прибавки с условием `if: {weapon_magic_bonus: false}`
        (`WEAPON_BONUS_CHECKED`) к атаке и урону не идут («Улучшенное оружие договора»: +1 не
        складывается с «Оружием, +1»).
        """
        attack = damage_bonus = 0
        beyond = []
        for _rid, wb in bonuses:
            if wb.get('mode') and wb['mode'] not in kinds:
                continue
            said = (wb.get('if') or {}).get('weapon_magic_bonus')
            if said not in WEAPON_BONUS_CHECKED['weapon_magic_bonus'] or said == own_bonus:
                attack += wb.get('attack') or 0
                damage_bonus += wb.get('damage') or 0
            if wb.get('extra'):
                beyond.append(part(self.refs.records.get, wb['extra']))
        return attack, damage_bonus, beyond
