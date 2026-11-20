# -*- coding: utf-8 -*-
"""
Способ наложения заклинания для боя (поле `casts` карточки) — поля способа источника без прибавок героя, отдельно от
сборщика листа (`sheet_spell_ways.SpellWays._способ` добавляет прибавки героя): их строят и там, где сборщика нет.
"""
from . import spending


def way_price(поля, круг, resource=None, ceiling=None):
    """
    `spend` способа: ресурс «раз в отдых» — одна единица, с повтором `again` (`spending.resource_price`: кончился —
    бой платит повтор, «Мастер телекинеза»); цена по уровню заклинания — числом уровня способа `круг`
    (`spending.amount`: способ накладывает на своём уровне, выше — только ячейкой, «Псионическое чародейство»); рост
    цены — `per_spell_level` и потолок `max`: свой у заклинания (`spend.max` — число или `unlimited`: вещь), иначе
    посчитанный (`ceiling(spend)`: `spend.max_of` или своя запись — у листа; нет `ceiling` — роста нет), если он выше
    базы. Вещь платит строками своих копий (`resource`: `items._item_spell_source`, у боя — строка вещи или ссылка на
    чужой счётчик); у вещи с ценой и раз до отдыха вместе («Клинок удачи») — цена зарядов, раз до отдыха — вторая
    затрата способа (`way_fields`, ключ `also`). Новый словарь: `поля` держат ссылку на запись справочника.
    """
    if поля.get('resource') and not поля.get('spend'):
        return spending.resource_price(поля['resource'])
    spend = поля.get('spend')
    if not spend:
        return None
    out = {'resource': resource or spend['resource'], 'amount': spending.amount(spend, круг)}
    if spend.get('per_spell_level'):
        потолок = spend.get('max') or (ceiling(spend) if ceiling else 0)
        if потолок == spending.UNLIMITED or потолок > spend['amount']:
            out.update(per_spell_level=spend['per_spell_level'], max=потолок)
    return out


def way_fields(rid, поля, rec, title, item=False, resource=None, inactive=None, ceiling=None, prepared_by=None):
    """
    Способ источника `rid` для боя: `how` — код `cast.from` журнала (`way_how`: вещь `item` — `item`, иначе `ritual`,
    `slot` — и ресурс, и ячейка, `innate`), `of` — id записи, `title` — для показа и поиска, `inactive` — почему вещь
    при себе не действует, `level` — закреплённый уровень у способа без ячейки (`cast_level` поля или уровень
    заклинания `rec`), `spend` (`way_price`: `resource`, `ceiling`), `also` — вторая затрата того же наложения: раз до
    отдыха у заклинания с ценой («Клинок удачи»: заряд и раз до рассвета; бой платит обе одним счётом), `self_only`,
    `cost` — затрата накладывания, `needs_prepared` — способ только у подготовленного классом `prepared_by` (класс
    записи; из данных выбора: «Мастерство заклинателя»), `if` — условие наложения (у вещи и особенности: «Восстанавливающие реагенты»). `поля` — способ
    источника (`spells._как_накладывать`).
    """
    how = way_how(поля, item)
    out = {'how': how, 'of': rid, 'title': title}
    if inactive:
        out['inactive'] = inactive
    if поля.get('if'):
        out['if'] = поля['if']
    круг = поля.get('cast_level') or int(rec.get('spell_level') or 0)
    if how != 'slot':
        out['level'] = круг
    цена = way_price(поля, круг, resource, ceiling)
    if цена:
        out['spend'] = цена
    if поля.get('resource') and поля.get('spend'):
        out['also'] = spending.resource_price(поля['resource'])
    if поля.get('self_only'):
        out['self_only'] = True
    if поля.get('needs_prepared'):
        out['needs_prepared'] = prepared_by
    if поля.get('cost'):
        out['cost'] = поля['cost']['type']
    return out


def way_how(поля, item=False):
    """
    Код способа (`cast.from`) источника с полями `поля`: вещь (`item`) — `item`, только ритуалом — `ritual`, ячейкой —
    `slot`, иначе — `innate`. Одно правило у листа и боя.
    """
    return 'item' if item else 'ritual' if поля.get('ritual_only') else 'slot' if поля.get('slot') else 'innate'


def item_way(rid, build, spell, rec, title, resource=None):
    """
    Способ «предмет» заклинания `spell` (запись `rec`) вещи `rid` по её сборке `build` (`build.spells`): поля строки
    заклинания вещи (непустые, как их кладёт сборщик листа — `spells._как_накладывать`) → `way_fields` вещи (`how:
    item`), названием строки вещи `title` и ресурсом её зарядов `resource` (строка вещи в листе или ссылка на чужой
    счётчик); ресурс «раз до отдыха» заклинания — id записи: перевод на строку копии (`spells._innate_spell`) — у
    сборщика листа, не здесь. Заклинания у вещи нет — None. Бой берёт его у листа без рецепта (спутник: камень
    послания со ссылкой на счётчик героя, [ЧАТ4-41]); у собранного листа способ строит сборщик (`sheet_spells._способ`).
    """
    x = next((x for x in ((build or {}).get('spells') or {}).get('spells') or [] if x.get('spell') == spell), None)
    if x is None:
        return None
    поля = {k: v for k, v in x.items() if v and k != 'spell'}
    return way_fields(rid, поля, rec, title, item=True, resource=resource)
