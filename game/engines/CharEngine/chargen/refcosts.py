# -*- coding: utf-8 -*-
"""
Затраты записи (`mech.cost`) для листа и боя: ячейки заклинаний (общие и договора колдуна), выбор из затрат, виды
и подпись затрат. Общие функции ядра справочников — `refs`; затраты поля `mech` списком даёт `refs.costs`.
"""
from .refs import costs


PACT_SLOT = 'pact'    # ячейка договора колдуна у затраты с ячейкой без заклинания (`mech.cost.slot`, форма `turn_cost`)
COMMON_SLOT = 'common'    # общие ячейки заклинаний (PHB, гл. 6, мультикласс: все заклинатели, кроме магии договора)
# Блоки ячеек листа (`data-sheet`) по пулу: общие и договора колдуна — одной формы {title, restore, restoreLabel,
# levels: [{level, total, left}]}. Пишет сборка листа (`sheet_resources`), читают «Обновить» и движок (`dmlib.slotpools`).
SLOT_BLOCKS = {COMMON_SLOT: 'spellSlots', PACT_SLOT: 'pactSlots'}


def pact_table(build):
    """
    Таблица ячеек заклинателя (`build` записи `slots`) — ячейки договора колдуна: у неё свой срок восстановления
    (`slots_restore`; она одна — «Магия договора»). Одно правило у названия и отдыха ячеек листа и круга договора
    (`spells.pact_level`).
    """
    return bool((build or {}).get('slots_restore'))


def cost_alternatives(costs_):
    """
    Затраты, из которых выбирают (`costs` по порядку): реакции подряд — поводы одной реакции («Падение пёрышком»: я
    падаю, падает другое существо; «Рунический щит»: попадание по союзнику, по мне), одна затрата — первая из них.
    Одно правило у подписи затрат листа и боя (`cost_words`) и сверки книжного времени накладывания
    (`check_spell_fields.cost_faults`, через `dmlib.mechanics.chargen_module`).
    """
    return [c for i, c in enumerate(costs_)
            if not (i and c.get('type') == 'reaction' and costs_[i - 1].get('type') == 'reaction')]


def cost_words(costs_, label, if_words=None, sep=' или '):
    """
    Затраты словами — одна сборка у листа и боя: затраты выбора (`cost_alternatives`: поводы одной реакции — одна
    «реакция»), подпись вида (`label(ключ, значение)` — словарь `mech.cost`), у `time`
    — сколько («10 минут»), ячейка без заклинания (`slot`) — «и <подпись>» («бонусное действие и ячейка любого
    класса»: «Лечение ячейкой» — не «бонусное или бонусное»), условие (`if`) — в скобках, если дан `if_words`
    («действие (скрутить схваченное существо)»); у поводов одной реакции — условия всех через «или», хоть один без
    условия — без него. Через `sep`.
    """
    out = []
    reaction_ifs = [c.get('if') for c in costs_ if c.get('type') == 'reaction']     # реакция у записи одна
    for c in cost_alternatives(costs_):
        word = c['time'] if c.get('type') == 'time' and c.get('time') else label('type', c.get('type'))
        if c.get('slot'):
            word += ' и %s' % label('slot', c['slot'])
        ifs = reaction_ifs if c.get('type') == 'reaction' else [c.get('if')]
        if all(ifs) and if_words:
            word += ' (%s)' % ' или '.join(dict.fromkeys(if_words(x) for x in ifs))
        out.append(word)
    return sep.join(out)


def cost_types(mech):
    """Виды затрат поля `mech` (`type`) списком по порядку."""
    return [c.get('type') for c in costs(mech)]


def block_costs(refs, costs_):
    """
    Коды блоков листа, куда идут затраты `costs_` (список затрат `mech.cost`): виды затрат, у которых есть блок
    (словарь `mech.cost`: `blocks`), в порядке блоков. Поле `cost` умения листа (`sheet._sheet_features`), карточки
    заклинания и её блоков (`sheet_spells._spell`, `sheet_spell_cards._block`) и каталога (`spellprops.book_view`);
    затрат без блока (`time`, `free`) в нём нет.
    """
    kinds_ = [c.get('type') for c in costs_]
    return [t for t in refs.dictionary('mech')['cost']['blocks'] if t in kinds_]
