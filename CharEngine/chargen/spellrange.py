# -*- coding: utf-8 -*-
"""
Дистанция заклинания с умениями героя (`build.spell_range`): одно правило на лист и бой движка.

Умения — «Меткие заклинания» (×2 у заклинаний с броском атаки, `factor` и `attack`), «Мистическое копьё» и
«Круг смерти» (своя дистанция названных заклинаний: `spells` и `range`). Лист показывает результат
(`sheet_spells._дистанция`: «240 футов (Меткие заклинания)»), бой меряет им дальность по карте.
"""


def spell_range(rec, rules, spell=None, own=None):
    """
    Дистанция заклинания `rec` по умениям героя `rules` — `[(id записи умения, её build.spell_range)]`:
    (дистанция формы `distance` — футы числом или значение без числа; None — книжная, умения её не меняют;
    [id умений, которые её дали]).
    Своя дистанция умения у названных заклинаний (`spells`, `range` — форма `distance`): у `spell` из списка — она;
    значение без числа — как есть, без множителей. `own` — дистанция атаки (`mech.strike.range`, футы), если она не
    дистанция заклинания: ей тоже множители. Иначе число — из `mech.range` записи, и только для множителей: умения
    её не меняют или она не числом («Касание», «На себя») — None. Множитель (`factor`) без `spells`; с `attack` —
    только у заклинания с броском атаки (`mech.strike.attack`).
    """
    mech = rec.get('mech') or {}
    d, given = own, []
    for rid, rule in rules:
        if rule.get('spells') and spell in rule['spells']:
            d = rule['range']
            given.append(rid)
    if isinstance(d, str):
        return d, given
    if d is None:
        d = mech.get('range')
        if isinstance(d, bool) or not isinstance(d, int):
            return None, []
        own_range = False
    else:
        own_range = True
    attack = bool((mech.get('strike') or {}).get('attack'))
    factors = [(rid, rule) for rid, rule in rules
               if not rule.get('spells') and not (rule.get('attack') and not attack)]
    if not own_range and not factors:
        return None, []
    for rid, rule in factors:
        d *= rule.get('factor') or 1
        given.append(rid)
    return d, given
