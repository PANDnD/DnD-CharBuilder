# -*- coding: utf-8 -*-
"""
Часть-аура записи (3.21, [ЧАТ3-89]): часть «на существ в области» (`mech.in_area`) без своей области (`mech.area`;
радиус — аура умения `build.aura`). Хозяин признака части-ауры (`aura_part`) и значения «союзник и носитель»
(`WITH_CARRIER`) — и для боя: движок берёт их через `dmlib.mechanics.chargen_module('auraform')`
(`effectmech.aura_part`, `modifiers.aura_covers`, `combatsave._save_auras`). Часть с `who: ally_and_self` («Аура
отваги», «Аура преданности», «Аура опеки») действует и на самого носителя — как на союзника в 0 фт: в листе — у
носителя (`carrier_mech`), в бою — `dmlib.modifiers.aura_on`. Движок не импортирует.
"""

AREA = 'in_area'
WITH_CARRIER = 'ally_and_self'
PART_ONLY = ('who', 'if')       # ключи самой части, не механика: на кого и условие («в сознании» — решает бой)


def aura_part(m, build):
    """
    Часть-аура механики записи `m` (`build` — сборка записи с основой): часть «на существ в области» объектом у записи
    без своей области (`mech.area`) с аурой умения (`build.aura`); иначе пусто. Одно правило листа и боя.
    """
    part = m.get(AREA)
    return part if isinstance(part, dict) and 'area' not in m and (build or {}).get('aura') else {}


def carrier_mech(m, build):
    """
    Механика записи `m` (`build` — её сборка) для носителя в листе: у части-ауры (`aura_part`) «союзник и носитель»
    её поля (иммунитет, урон, броски) поднимаются в механику записи — лист показывает их у героя, как постоянные;
    условие части (`if`) в лист не идёт (строка «состояние «испуган» (Аура отваги)» — без «в сознании»: его решает
    бой). Прочая механика — она же.
    """
    part = aura_part(m, build)
    if part.get('who') != WITH_CARRIER:
        return m
    out = {k: v for k, v in m.items() if k != AREA}
    for k, v in part.items():
        if k not in PART_ONLY:
            out[k] = (out.get(k) or []) + v if isinstance(v, list) else v
    return out
