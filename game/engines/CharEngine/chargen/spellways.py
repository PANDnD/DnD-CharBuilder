# -*- coding: utf-8 -*-
"""
Способ наложения заклинания для боя (поле `casts` карточки) — поля способа источника без прибавок героя, отдельно от
сборщика листа (`sheet_spell_ways.SpellWays._way` добавляет прибавки героя): их строят и там, где сборщика нет.
"""
from . import spending


def way_price(fields, circle, resource=None, ceiling=None):
    """
    `spend` способа: ресурс «раз в отдых» — одна единица, с повтором `again` (`spending.resource_price`: кончился —
    бой платит повтор, «Мастер телекинеза»); цена по уровню заклинания — числом уровня способа `circle`
    (`spending.amount`: способ накладывает на своём уровне, выше — только ячейкой, «Псионическое чародейство»); рост
    цены — `per_spell_level` и потолок `max`: свой у заклинания (`spend.max` — число или `unlimited`: вещь), иначе
    посчитанный (`ceiling(spend)`: `spend.max_of` или своя запись — у листа; нет `ceiling` — роста нет), если он выше
    базы. Вещь платит строками своих копий (`resource`: `items._item_spell_source`, у боя — строка вещи или ссылка на
    чужой счётчик); у вещи с ценой и раз до отдыха вместе («Клинок удачи») — цена зарядов, раз до отдыха — вторая
    затрата способа (`way_fields`, ключ `also`). Новый словарь: `fields` держат ссылку на запись справочника.
    """
    if fields.get('resource') and not fields.get('spend'):
        return spending.resource_price(fields['resource'])
    spend = fields.get('spend')
    if not spend:
        return None
    out = {'resource': resource or spend['resource'], 'amount': spending.amount(spend, circle)}
    if spend.get('per_spell_level'):
        cap = spend.get('max') or (ceiling(spend) if ceiling else 0)
        if cap == spending.UNLIMITED or cap > spend['amount']:
            out.update(per_spell_level=spend['per_spell_level'], max=cap)
    return out


def way_fields(rid, fields, rec, title, item=False, resource=None, inactive=None, ceiling=None, prepared_by=None):
    """
    Способ источника `rid` для боя: `how` — код `cast.from` журнала (`way_how`: вещь `item` — `item`, иначе `ritual`,
    `slot` — и ресурс, и ячейка, `innate`), `of` — id записи, `title` — для показа и поиска, `inactive` — почему вещь
    при себе не действует, `level` — закреплённый уровень у способа без ячейки (`cast_level` поля или уровень
    заклинания `rec`), `spend` (`way_price`: `resource`, `ceiling`), `also` — вторая затрата того же наложения: раз до
    отдыха у заклинания с ценой («Клинок удачи»: заряд и раз до рассвета; бой платит обе одним счётом), `self_only`,
    `no_concentration` — без концентрации, `no_components` — без этих компонентов (буквы «В», «С», «М»: бой не требует
    для них руки и фокусировки, `dmlib.commands.castcomponents`), `cost` — затрата накладывания, `needs_prepared` — способ только у подготовленного классом `prepared_by` (класс
    записи; из данных выбора: «Мастерство заклинателя»), `if` — условие наложения (у вещи и особенности: «Восстанавливающие реагенты»). `fields` — способ
    источника (`spells._cast_how`).
    """
    how = way_how(fields, item)
    out = {'how': how, 'of': rid, 'title': title}
    if inactive:
        out['inactive'] = inactive
    if fields.get('if'):
        out['if'] = fields['if']
    circle = fields.get('cast_level') or int(rec.get('spell_level') or 0)
    if how != 'slot':
        out['level'] = circle
    cost = way_price(fields, circle, resource, ceiling)
    if cost:
        out['spend'] = cost
    if fields.get('resource') and fields.get('spend'):
        out['also'] = spending.resource_price(fields['resource'])
    for k in ('self_only', 'no_concentration'):
        if fields.get(k):
            out[k] = True
    if fields.get('no_components'):
        out['no_components'] = list(fields['no_components'])
    if fields.get('needs_prepared'):
        out['needs_prepared'] = prepared_by
    if fields.get('cost'):
        out['cost'] = fields['cost']['type']
    return out


def way_how(fields, item=False):
    """
    Код способа (`cast.from`) источника с полями `fields`: вещь (`item`) — `item`, только ритуалом — `ritual`, ячейкой —
    `slot`, иначе — `innate`. Одно правило у листа и боя.
    """
    return 'item' if item else 'ritual' if fields.get('ritual_only') else 'slot' if fields.get('slot') else 'innate'


def item_way(rid, build, spell, rec, title, resource=None, spell_resources=None, inactive=None):
    """
    Способ «предмет» заклинания `spell` (запись `rec`) вещи `rid` по её сборке `build` (`build.spells`): поля строки
    заклинания вещи (непустые, как их кладёт сборщик листа — `spells._cast_how`) → `way_fields` вещи (`how:
    item`), названием строки вещи `title`, ресурсом её зарядов `resource` (строки вещи в листе или ссылка на чужой
    счётчик), строками её счётчиков «раз до отдыха» `spell_resources` ({id ресурса записи: строки копии}; нет — id записи)
    и кодом `inactive` — почему при себе не действует: те же данные, что у вещи листа (`items._item_spell_source`).
    Заклинания у вещи нет — None. Бой берёт его у листа без рецепта (спутник: камень послания со ссылкой на счётчик
    героя, [ЧАТ4-41]); у собранного листа способ строит сборщик (`sheet_spell_ways._way`).
    """
    x = next((x for x in ((build or {}).get('spells') or {}).get('spells') or [] if x.get('spell') == spell), None)
    if x is None:
        return None
    fields = {k: v for k, v in x.items() if v and k != 'spell'}
    own = fields.get('resource')
    if own and own['id'] in (spell_resources or {}):
        fields['resource'] = dict(own, id=spell_resources[own['id']])
    return way_fields(rid, fields, rec, title, item=True, resource=resource, inactive=inactive)
