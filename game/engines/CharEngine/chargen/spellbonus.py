# -*- coding: utf-8 -*-
"""
Прибавка умения к урону и лечению заклинания (`build.spell_damage`: «Родство со стихией», «Усиленное воплощение»):
подходит ли правило к заклинанию и при каком виде урона. Одно решение для листа (карточка, способ наложения —
`sheet_spell_ways._damage_bonus`) и боя (напоминание при наложении и попадании). Число прибавки, класс заклинания
(«только заклинания класса», `class_spells`) и условие `if` решает зовущий: у него модификатор, источник заклинания и
бой.
"""
from .damage import damage_kind


def fits(rule, rec, healing=False, chosen=None):
    """
    Подходит ли прибавка `rule` к заклинанию `rec`: None — нет; иначе [коды видов], при которых подходит, — [] без
    условия по виду. Школы (`schools`) — у урона и лечения. К лечению (`healing`) — только с `heals`, вид не
    сверяется. К урону: без `types` — к любому; вид прибавки у части с одним видом (`deals.type`) — без условия;
    вид только среди видов части по условию или на выбор (`deals.types`: «Дыхание дракона») — эти виды условием,
    а выбранный при наложении вид (`chosen`, код) решает: из видов прибавки — без условия, нет — None; все виды выбора
    — виды прибавки — без условия.
    """
    if rule.get('schools') and rec.get('school') not in rule['schools']:
        return None
    if healing:
        return [] if rule.get('heals') else None
    want = set(rule.get('types') or ())
    if not want:
        return []
    deals = [d for d in (rec.get('mech') or {}).get('deals') or [] if isinstance(d, dict)]
    if want & {d.get('type') for d in deals if d.get('type')}:
        return []
    if chosen is not None:
        return [] if chosen in want else None
    choice = {t for d in deals for t in d.get('types') or ()}
    if choice and choice <= want:
        return []
    return sorted(want & choice) or None


def kinds_words(lookup, kinds):
    """Виды-условие прибавки (`fits`) словами: «если огонь», «если огонь или холод»; без условия — ''."""
    return 'если %s' % ' или '.join(damage_kind(lookup, k) for k in kinds) if kinds else ''
