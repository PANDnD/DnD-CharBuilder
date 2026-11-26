# -*- coding: utf-8 -*-
"""
Лист героя: кто тратит ресурс — поле `spentBy` у строки ресурса (`resources`), и обратная ссылка умения на строки
ресурсов, которыми оно является или которые тратит, — поле `resourceIds` у умения (`features`; траты добавочных атак
строки умения — и у этой строки атаки): одним проходом, из тех же данных. Собирается из готового листа, цену не считает: цена строкой — `_row_price` (`_spend`, `spending.words`,
кости за единицу цены), потолок цены уже в способе `casts`.
"""
from . import spending
from .refbuild import part_resource, resources_made
from .refcosts import cost_types
from .slots import charges_row, item_charges, item_resources, row_option, row_resource

# Со скольких строк ресурс получает `spentBy`: одна строка — обычно сам ресурс («Ярость»).
THRESHOLD = 2


def _link(x, ids):
    """Дописать строке листа `x` (умение, строка атаки) ссылки на строки ресурсов `ids` в `resourceIds`, без повторов."""
    if ids:
        x['resourceIds'] = list(dict.fromkeys((x.get('resourceIds') or []) + list(ids)))


class SheetSpent:
    def _sheet_spent(self, s, spells, superseded):
        """
        Строки `spentBy` у ресурсов листа: [{'name': «Шаг тени», 'text': «2 ци»}], `text` нет, если цены нет.
        Источники по порядку: умения листа (запись ресурса, `build.spend`, варианты, повтор), магические вещи с
        зарядами (`_item_spends`), стандартные действия бонусным действием, добавочные атаки строк умений, способы
        заклинаний `casts`. Точные повторы — один раз, порог считается после всех отборов; у ресурса вещи строка с ценой
        идёт и одна: пометки цены у названия, как у умения, у вещи нет («Свирель канализации: 1–3 зар.»). Ресурса,
        которого в листе нет (`unlimited`), поле не касается.
        """
        lines = {r['id']: [] for r in s['resources']}
        self._feature_spends(lines, s['features'], {r['id']: r.get('name') for r in s['resources']})
        items = self._item_spends(lines, s['resources'])
        basic = {f['name']: f for f in s['features'] if f.get('basic')}
        for x, name, source in self._bonus_action_rows(superseded):
            if x.get('spend'):
                linked = self._into_rows(lines, x['spend'], '%s (%s)' % (name, source))
                f = basic.get(self._bonus_action_name(x, name, source))
                if f is not None and linked:
                    f['resourceIds'] = linked
        for rid, row in self.feature_rows:
            more = row.get('bonus_attacks') or {}
            if more.get('spend'):
                linked = self._into_rows(lines, more['spend'], '%s: %s' % (row['name'], self._extra_attacks_words(more)))
                # те же строки — ссылкой умения и его строки атаки («Луч сияющего солнца» — ци)
                for x in [f for f in s['features'] if (f.get('ref') or {}).get('id') == rid] + [
                        w for w in spells.get('weapons') or [] if w.get('from') == rid and w.get('name') == row['name']]:
                    _link(x, linked)
        self._spell_spends(lines, spells)
        for r in s['resources']:
            own = list({(x['name'], x.get('text')): x for x in lines[r['id']]}.values())
            if len(own) >= THRESHOLD or (r['id'] in items and any(x.get('text') for x in own)):
                r['spentBy'] = own

    def _feature_spends(self, lines, features_, resources):
        """
        Строки умений листа по порядку: запись ресурса (`_spends_itself`, без цены), `build.spend`, варианты со своей
        ценой (`options[].spend`: «Псионическая сила: Защитное поле») и повтор за ресурс — у ресурса, которым платят
        (`again` своего ресурса и ресурса способа, если он у героя есть, — под его именем в листе: «Искажающий взрыв» —
        «ещё раз: 5 ЕЧ»). Умения берутся из готового листа: так заменённые и скрытые в список не попадают. `resources` —
        {id: имя} ресурсов листа.
        Тем же проходом — ссылка умения на строки ресурсов (`resourceIds`, только если есть): ресурсы, которыми умение
        является (`_own_rows`), затем те, куда легли строки его трат, по порядку.
        """
        names = {}
        for rid, name, *_ in self.features_:
            names.setdefault(rid, name)
        for f in features_:
            rid = (f.get('ref') or {}).get('id')
            if not rid:
                continue
            b = self.refs.build(rid)
            linked = self._own_rows(rid, b, lines)
            res = b.get('resource')
            if res and res.get('id') in lines and self._spends_itself(rid, b):
                lines[res['id']].append({'name': names[rid]})
            if b.get('spend'):
                linked += self._into_rows(lines, b['spend'], names[rid])
            for x in b.get('options') or []:
                if x.get('spend'):
                    linked += self._into_rows(lines, x['spend'], '%s: %s' % (names[rid], x['name']))
            for own_resource in resources_made(b):
                if own_resource.get('again') and own_resource['id'] in lines:
                    linked += self._into_rows(lines, own_resource['again'], resources[own_resource['id']] or names[rid],
                                              'ещё раз: ')
            if linked:
                f['resourceIds'] = list(dict.fromkeys(linked))

    def _own_rows(self, rid, b, lines):
        """
        Строки ресурсов листа (`lines` — по id), которыми является умение записи `rid` со сборкой `b`: ресурсы, которые
        оно заводит (`refbuild.resources_made` — одно правило «кто заводит ресурс»), и запас, к которому прибавлены его
        единицы (`adds_to`, `pool_adds`: кости «Воинского адепта» — в запасе мастера), если строка есть.
        """
        own = [x['id'] for x in resources_made(b) if x['id'] in lines]
        return own + [pool for pool, adds in self.pool_adds.items()
                      if pool in lines and any(source == rid for source, _x in adds)]

    def _item_spends(self, lines, resources):
        """
        Магические вещи — строки у своей строки ресурса листа (`resources`; ссылка `ref` на запись вещи; копия вещи
        `<id>_N` — у своей строки): у строки зарядов (`slots.charges_row`) — сама вещь, если применение тратит единицу
        (`spending.own_use` вещи: затраты хода не нужно), цена `build.spend`, бросок за заряд
        (`magic_weapon.charge_throw.spend`: «Молот грома: бросок»), кости при попадании за заряд
        (`spending.hit_prices`: «Посох ударов: при попадании») и варианты со своей ценой («Куб силового поля:
        Грань 3») — та, что называет ресурс вещи; у строки своего счётчика варианта (`slots.row_option`: «Посох грома и
        молнии: Удар молнии») — этот вариант. Строка ресурса заклинания вещи — не здесь (`_item_way_spends`). Имя — вещь
        листа: название строки без подписи свойства (`label`; у счётчика варианта — подпись `refbuild.part_resource`), цена —
        в единице этого ресурса (`_spend`: `unit`, иначе название записи). → id строк ресурса вещей.
        """
        items = set()
        for r in resources:
            rid = (r.get('ref') or {}).get('id')
            b = self.refs.build(rid) if rid and r['id'] in lines and item_resources(self.refs, rid) else None
            res = row_resource(b, r['id']) if b else None
            option = row_option(b, r['id']) if res else None
            if not (res and (option or charges_row(b, r['id']))):
                continue
            items.add(r['id'])
            caption = part_resource(b, res, '').get('label')
            name = r['name'].replace(': %s' % caption, '', 1) if caption else r['name']
            if option:
                prices = [('%s: %s' % (name, option['name']), spending.option_price(option))]
            else:
                if spending.own_use(b, (self.refs.records.get(rid) or {}).get('mech'), item=True):
                    lines[r['id']].append({'name': name})
                prices = [(name, b.get('spend')), ('%s: бросок' % name, spending.throw_price(b))] + [
                    ('%s: при попадании' % name, x['spend']) for x in spending.hit_prices(b)] + [
                    ('%s: %s' % (name, x['name']), spending.option_price(x)) for x in b.get('options') or []]
            lines[r['id']] += [{'name': n, 'text': self._row_price(x, (rid, res))} for n, x in prices
                                if x and res['id'] in spending.ids(x['resource'])]
        return items

    def _row_price(self, spend, resource=None):
        """
        Цена строкой «Кто тратит» — `_spend` (в единице героя; `resource` — (id записи, `build.resource`) уже
        известного ресурса: заряды вещи) с костями за каждую единицу цены (`spend.dice`, `spending.EACH_UNIT`: у
        варианта умения и вещи и костей при попадании): «1–3 зар., 2к10 за 1 зар.».
        """
        text = self._spend(spend, resource=resource)
        if spend.get('dice'):
            text += ', ' + spending.EACH_UNIT % (spend['dice'], self._unit(spend, resource))
        return text

    def _spends_itself(self, rid, b):
        """
        Запись ресурса — сама трата: есть своя затрата `mech.cost`, кроме `free`, и применение тратит свой ресурс
        (`spending.own_use`: вариантов нет, траты не расписаны её строками). «Монах: Ци» затраты не имеет — тратят её
        «Поступь ветра» и другие умения ци; «Восстанавливающие реагенты» тратятся «Малым восстановлением»; у головы
        «Божественного канала» жреца затраты нет. `free` — правило показа, не цены: у «Боевого превосходства» только
        `free`, кости тратят приёмы, и строкой оно не идёт; «Всплеск действий» тоже `free`, но строка у него одна — поля
        нет и так.
        Цены у такой строки нет: своё применение тратит единицу своего ресурса («Ярость»), ценой его данные не называют.
        """
        kinds_ = cost_types((self.refs.records.get(rid) or {}).get('mech'))
        return any(t != 'free' for t in kinds_) and spending.own_use(b, (self.refs.records.get(rid) or {}).get('mech'))

    def _spell_spends(self, lines, spells):
        """
        Способы заклинаний с ценой (`casts`) — строкой по имени заклинания («Тьма: 2 ци» у «Техники тени», «Проекция в
        астрал: 8 ци» у «Пустого тела» за 4 ци, «Гадание» у «Совета предков»); рост цены способа — в цене строки
        («Огненные ладони: 2–3 ци»). Цену умения-способа, что повторяет цену его заклинаний, не держат данные (сверка
        `dmlib.spendcheck.way_price_faults`, 3.14). Способ вещи (`how: item`) — у строк её копий (`_item_way_spends`).
        """
        for level in spells.get('levels') or []:
            for spell_card in level['spells']:
                for w in spell_card.get('casts') or []:
                    if w.get('spend') and w.get('how') == 'item':
                        self._item_way_spends(lines, spell_card['name'], w)
                    elif w.get('spend'):
                        self._into_rows(lines, w['spend'], spell_card['name'])

    def _item_way_spends(self, rows, name, w):
        """
        Строка заклинания вещи `name` (способ `w`: цена с ростом до потолка) у каждой строки ресурса, которой он платит
        (id копий листа, `spend.resource`; `rows` — строки «Кто тратит» по id), — в единице зарядов вещи: «Лечение ран —
        1–4 зар.». Строка своего счётчика заклинания (раз до рассвета: бусина «Лечения» — «Лечение ран» и «Малое
        восстановление») — без цены: каждое тратит одну отметку строки. Вторая затрата способа (`also`: раз до рассвета
        «Исполнения желаний» Клинка удачи рядом с зарядом) — так же, у строк своего счётчика.
        """
        res = item_charges(self.refs, w['of']) or {}
        build = self.refs.build(w['of'])
        for sid in spending.ids(w['spend']['resource']) + spending.ids((w.get('also') or {}).get('resource') or []):
            if sid not in rows:
                continue
            if charges_row(build, sid) or row_resource(build, sid) is None:
                rows[sid].append({'name': name, 'text': self._row_price(w['spend'], (w['of'], res))})
            else:
                rows[sid].append({'name': name})

    def _into_rows(self, lines, spend, name, before_it=''):
        """
        Строка затраты `spend` у её ресурса героя, перед ценой — `before_it` («ещё раз: »); ресурс списком — у каждого
        запаса героя из списка (решение игрока В6: метамагия — под единицами «Адепта метамагии» и под ЕЧ: бой платит по
        порядку списка), цена — в единице первого (`_row_price`). → id строк ресурсов, куда легла строка, по порядку
        (ссылка умения `resourceIds`); ресурса в листе нет — [].
        """
        first = self._hero_resource(spend['resource'])[1].get('id')
        if first not in lines:
            return []
        row = {'name': name, 'text': before_it + self._row_price(spend)}
        ids_ = [first] + [i for i in spending.ids(spend['resource']) if i != first and i in lines]
        for rid in ids_:
            lines[rid].append(row)
        return ids_

