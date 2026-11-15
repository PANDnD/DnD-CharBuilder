# -*- coding: utf-8 -*-
"""
Цена трат умений — одна форма `build.spend` (`of: spend`) во всех местах цены: умение (`build.spend`), заклинание
особенности (`spells[].spend`), бонусное действие (`bonus_actions[].spend`), добавочная атака строки атаки
(`attack_row.bonus_attacks.spend`), вариант умения (`options[].spend`), повтор за ресурс (`again`), бросок оружия за
заряд (`magic_weapon.charge_throw.spend`), кости при попадании за заряд (`magic_weapon.on_hit[].spend`; кости за
каждую единицу цены — `dice` цены, `spend_dice`; у варианта умения и вещи — тоже: «Кольцо тарана», 2к10 за заряд). Модуль только
читает цену: ресурсов героя не знает, единицу цены подаёт лист (`Лист._единица`), остаток — бой. Читают лист
(`Лист._затрата`: пометка у названия умения, бонусные действия, добавочные атаки, «Наложение» способа, «Кто тратит» —
`sheet_spent`) и бой движка (`dmlib.sheetfight` — счёт применения, `dmlib.spendcheck` — места цены).
"""
from .dice import add_dice
from .refs import build_items, costs

# Значения формы цены (`build.spend`): цена по уровню заклинания (`amount`) и вилка без потолка (`max`).
SPELL_LEVEL = 'spell_level'
UNLIMITED = 'unlimited'
SPEND_KEY = 'spend'    # ключ цены в `build`: во всех местах одна форма — поле `build.spend` (`of: spend`)
AGAIN_KEY = 'again'    # повтор за ресурс у ресурса раз в отдых (`build.resource`, способа заклинания) — та же форма
PRICE_KEYS = (SPEND_KEY, AGAIN_KEY)    # ключи мест цены в `build`
OWN_USE_KEY = 'own_use'    # отметка магической вещи `build.own_use: false`: своё применение заряда не тратит
EACH_UNIT = '%s за 1 %s'    # кости за каждую единицу цены словами: «1к6 силовое поле за 1 зар.», «2к10 за 1 зар.»


class PriceError(Exception):
    """
    Цену применения не назвать: не назван вариант (`flag` — `option`), сколько в вилке (`pay`) или уровень заклинания
    цены по уровню (`level`), либо названное вне цены. Бой отвечает отказом до любой записи.
    """
    def __init__(self, text, flag):
        super().__init__(text)
        self.flag = flag


def ids(resource):
    """Id ресурса списком: `resource` затраты и кости — id или список id по порядку (один запас из разных источников)."""
    return [resource] if isinstance(resource, str) else resource


def amount(spend, spell_level=None):
    """
    Сколько единиц стоит самое меньшее: число `amount`; цена по уровню заклинания — уровень `spell_level` (у заговора
    1: «Удвоенное заклинание»), уровень не назван — None.
    """
    if spend['amount'] == SPELL_LEVEL:
        return None if spell_level is None else max(1, int(spell_level))
    return spend['amount']


def amount_words(spend, top=None):
    """
    Сколько единиц словами, без единицы: «2»; вилка — до `max` цены или потолка `top` (рост цены способа заклинания),
    до большего: «1–3», «0–3»; без потолка (`max: unlimited`) — «1 и больше»; по уровню заклинания — «по уровню
    заклинания».
    """
    if spend['amount'] == SPELL_LEVEL:
        return 'по уровню заклинания'
    tops = [x for x in (spend.get('max'), top) if x]
    if UNLIMITED in tops:
        return '%d и больше' % spend['amount']
    if tops:
        return '%d–%d' % (spend['amount'], max(tops))
    return '%d' % spend['amount']


def words(spend, unit, top=None):
    """
    Цена строкой в единице `unit` (`amount_words`): «2 ци», «1 кость превосходства», «1–3 ци», «0–3 ци», «1 и больше
    ЕЧ»; по уровню заклинания — единица впереди: «ЕЧ по уровню заклинания».
    """
    if spend['amount'] == SPELL_LEVEL:
        return '%s %s' % (unit, amount_words(spend))
    return '%s %s' % (amount_words(spend, top), unit)


def count(spend, pay=None, level=None):
    """
    Сколько единиц за цену `spend` в этом применении: число `amount`; по уровню заклинания — уровень `level`
    (`amount`); вилка — названное `pay` в её пределах. Не названо нужное или названное вне цены — `PriceError`.
    """
    least = amount(spend, level)
    if least is None:
        raise PriceError('цена — по уровню заклинания: назови его уровень', 'level')
    top = spend.get('max')
    if not top:
        if pay is not None:
            raise PriceError('цена — %d, без вилки: сколько платить, не называют' % least, 'pay')
        return least
    if pay is None:
        raise PriceError('цена на выбор, %s: назови сколько' % amount_words(spend), 'pay')
    if pay < least or (top != UNLIMITED and pay > top):
        raise PriceError('цена на выбор, %s, а названо %s' % (amount_words(spend), pay), 'pay')
    return pay


def alternatives(spend, pay=None, level=None):
    """Цена `spend` счётом: [(id ресурса, сколько)] — ресурс списком по порядку, сколько — `count`."""
    n = count(spend, pay, level)
    return [(r, n) for r in ids(spend['resource'])]


def again_alternatives(again):
    """
    Повтор за ресурс (`again`) альтернативами: [(id, `amount`)] — одним числом: вилку и цену по уровню заклинания у
    повтора не пускает сверка (`dmlib.spendcheck.PRICE_UNREAD`); нет повтора — [].
    """
    return alternatives(again) if again else []


def way_bill(spend, pay=None, level=None):
    """
    Счёт пути с ценой (способ заклинания, бонусное действие): одна затрата — альтернативы цены (`alternatives`), за ними
    повтор `again` способа (свой ресурс кончился — платит повтор).
    """
    return [alternatives(spend, pay, level) + again_alternatives(spend.get(AGAIN_KEY))]


def bill(build, mech, option=None, pay=None, level=None, item=False):
    """
    Счёт одного применения записи со сборкой `build` и механикой `mech`: [[(id ресурса, сколько), …], …] — затраты, у каждой
    альтернативы по порядку (бой платит первой, на которую в листе хватает). Вариант (`options`) — только его цена
    (`option` — имя варианта, без цены — ничего; не назван — `PriceError`); иначе `build.spend` и единица своего
    ресурса (`own_use`; `item` — запись магического предмета). Повтор `again` своего ресурса — альтернатива к каждой
    затрате в своём ресурсе (свой кончился — платит повтор), и у варианта тоже. `pay` — сколько в вилке, `level` —
    уровень цены по уровню заклинания; `pay` без вилки — `PriceError`.
    """
    options = build.get('options') or []
    if option is not None and not options:
        raise PriceError('вариантов нет', 'option')
    if options:
        found = next((x for x in options if x.get('name') == option), None)
        if found is None:
            raise PriceError('назови вариант: %s' % ' | '.join('«%s»' % x.get('name') for x in options), 'option')
        spends = [found[SPEND_KEY]] if found.get(SPEND_KEY) else []
    else:
        spends = [build[SPEND_KEY]] if build.get(SPEND_KEY) else []
    if pay is not None and not any(x.get('max') for x in spends):
        raise PriceError('цена без вилки: сколько платить, не называют', 'pay')
    own = build.get('resource') if isinstance(build.get('resource'), dict) else {}
    again = again_alternatives(own.get(AGAIN_KEY))
    out = [alternatives(x, pay, level) + (again if _names(x, own.get('id')) else []) for x in spends]
    if not options and own_use(build, mech, item):
        out.append([(own['id'], 1)] + again)
    return out


def price_places(build):
    """
    Места цены в сборке `build` вглубь (`build_items`): [(шаги пути, ключ, объект цены)] у каждого ключа `PRICE_KEYS`
    с объектом — цена `spend` и повтор `again` везде, где они стоят.
    """
    return [(steps, k, v) for steps, k, v in build_items(build) if k in PRICE_KEYS and isinstance(v, dict)]


def spends(build, mech):
    """
    Id ресурсов, которые запись может тратить хоть каким применением: ресурсы всех мест цены (`price_places`: цена,
    варианты, повтор, способы, бонусные действия, добавочная атака) и свой ресурс, если применение его тратит
    (`own_use`). Читают строка хода героя (`dmlib.sheetfight.combat_resources`) и сверка набора «у ресурса есть затрата».
    """
    out = [r for _steps, _k, spend in price_places(build) if isinstance(spend.get('resource'), (str, list))
           for r in ids(spend['resource']) if isinstance(r, str)]
    if own_use(build, mech):
        out.append(build['resource']['id'])
    return list(dict.fromkeys(out))


def spent_by_rows(build):
    """
    Трата своего ресурса записи расписана её же строками за этот ресурс (id или в списке): бонусными действиями
    (`bonus_actions[].spend`), заклинаниями особенности (`spells[].spend`: «Восстанавливающие реагенты» — «Малое
    восстановление»), броском оружия за заряд (`magic_weapon.charge_throw.spend`: «Молот грома» тратит заряд
    броском — `combat attack`) или костями при попадании (`hit_prices`: «Посох ударов»). Тогда само применение записи
    своего ресурса не тратит.
    """
    own = (build.get('resource') or {}).get('id')
    rows = (build.get('bonus_actions') or []) + ((build.get('spells') or {}).get('spells') or []) + hit_prices(build)
    return bool(own) and (any(_names(x.get('spend'), own) for x in rows) or throws_own(build))


def hit_prices(build):
    """
    Части костей при попадании магического оружия с ценой (`magic_weapon.on_hit[]` со `spend`: «Посох иссушения» —
    +2к10 некротической энергией за 1 заряд, «Посох ударов» — 1к6 силовым полем за каждый заряд, 1–3): [часть].
    Тратит их `combat use --with <вещь>` после попадания (`fight_costs._resource_bill`, путь с ценой), строка «Кто
    тратит» — «<вещь>: при попадании» (`sheet_spent._траты_вещей`), пункт «При атаке» называет цену.
    """
    return [x for x in (build.get('magic_weapon') or {}).get('on_hit') or [] if isinstance(x.get(SPEND_KEY), dict)]


def spend_dice(spend, n):
    """
    Кости за `n` единиц цены `spend` с костями за каждую единицу (`dice`: «Посох ударов» — 1к6 за заряд, 3 заряда —
    «3к6»); костей за единицу у цены нет — None.
    """
    return add_dice(0, spend['dice'], n) if spend.get('dice') else None


def hit_dice(part, n):
    """
    Кости части при попадании (`hit_prices`) за `n` единиц её цены: кости за единицу (`spend_dice`), иначе свои кости
    части (`dice`: цена одним числом).
    """
    return spend_dice(part[SPEND_KEY], n) or part.get('dice')


def throw_price(build):
    """Цена броска оружия за заряд (`magic_weapon.charge_throw.spend`, «Молот грома»); нет — None."""
    return ((build.get('magic_weapon') or {}).get('charge_throw') or {}).get('spend')


def throws_own(build):
    """
    Свой ресурс записи (заряды вещи) тратит бросок оружия (`throw_price` называет его): «Молот грома». Одно правило у
    `spent_by_rows` и ответа боя на применение такой вещи (`fight_costs._resource_bill`).
    """
    own = (build.get('resource') or {}).get('id')
    return bool(own) and _names(throw_price(build), own)


def _names(spend, rid):
    """Цена `spend` (объект или нет) называет ресурс `rid` — id или в списке."""
    res = spend.get('resource') if isinstance(spend, dict) else None
    return res == rid or (isinstance(res, list) and rid in res)


def own_use(build, mech, item=False):
    """
    Применение записи (сборка `build`, механика `mech`) тратит единицу своего ресурса (`build.resource`): у неё есть
    затрата хода (`mech.cost`, любая, и `free`: «Всплеск действий» тратит единицу так же, как «Ярость»; записи без
    затраты не применяют — запас «Монах: Ци», «Магическое восстановление» на отдыхе), нет вариантов (`options` —
    тратит выбранный вариант своей ценой, вариант без `spend` ничего: «Псионическая сила» кость за саму запись не
    берёт), трата не расписана её строками (`spent_by_rows`) и своей ценой: `build.spend`, который называет свой ресурс,
    — цена применения вместо единицы («Свирель канализации» — 1–3 заряда, не вилка и ещё один). Магический предмет
    (`item`) затраты хода не требует: его `mech` — постоянное действие вещи, а применение вещи — само её свойство за
    заряд («Доспех неуязвимости», «Латный доспех эфирности»), как у вещи без `mech`; заряд вещи, который тратят её
    заклинания («Плащ летучей мыши»), — строками (`spent_by_rows`). Отметка `build.own_use: false` — своё
    применение вещи заряда не тратит: свойства за заряд, кроме расписанных строками (заклинания, кости при попадании,
    бросок), нет («Волшебная палочка огненных шаров»); ставят её только там, где трата и так расписана строками —
    сверка `dmlib.spendcheck.own_use_faults`.
    """
    own = (build.get('resource') or {}).get('id')
    return (bool(own) and (item or bool(costs(mech))) and not build.get('options') and build.get(OWN_USE_KEY) is not False
            and not spent_by_rows(build) and not _names(build.get(SPEND_KEY), own))
