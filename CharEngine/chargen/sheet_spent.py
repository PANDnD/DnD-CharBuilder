# -*- coding: utf-8 -*-
"""
Лист героя: кто тратит ресурс — поле `spentBy` у строки ресурса (`resources`). Собирается из готового
листа, цену не считает: цена строкой — `_цена_строки` (`_затрата`, `spending.words`, кости за единицу цены),
потолок цены уже в способе `casts`.
"""
from . import spending
from .refs import cost_types, resources_made
from .slots import charges_row, item_charges

# Со скольких строк ресурс получает `spentBy`: одна строка — обычно сам ресурс («Ярость»).
ПОРОГ = 2


class ЛистТрат:
    def _лист_траты(self, s, spells, заменены):
        """
        Строки `spentBy` у ресурсов листа: [{'name': «Шаг тени», 'text': «2 ци»}], `text` нет, если цены нет.
        Источники по порядку: умения листа (запись ресурса, `build.spend`, варианты, повтор), магические вещи с
        зарядами (`_траты_вещей`), стандартные действия бонусным действием, добавочные атаки строк умений, способы
        заклинаний `casts`. Точные повторы — один раз, порог считается после всех отборов; у ресурса вещи строка с ценой
        идёт и одна: пометки цены у названия, как у умения, у вещи нет («Свирель канализации: 1–3 зар.»). Ресурса,
        которого в листе нет (`unlimited`), поле не касается.
        """
        строки = {r['id']: [] for r in s['resources']}
        цены = self._траты_умений(строки, s['features'], {r['id']: r.get('name') for r in s['resources']})
        вещи = self._траты_вещей(строки, s['resources'])
        for x, имя, источник in self._бонусные_действия(заменены):
            if x.get('spend'):
                self._в_строки(строки, x['spend'], '%s (%s)' % (имя, источник))
        for _rid, row in self.строки_умений:
            ещё = row.get('bonus_attacks') or {}
            if ещё.get('spend'):
                self._в_строки(строки, ещё['spend'], '%s: %s' % (row['name'], self._слова_ещё_атак(ещё)))
        self._траты_заклинаний(строки, spells, цены)
        for r in s['resources']:
            свои = list({(x['name'], x.get('text')): x for x in строки[r['id']]}.values())
            if len(свои) >= ПОРОГ or (r['id'] in вещи and any(x.get('text') for x in свои)):
                r['spentBy'] = свои

    def _траты_умений(self, строки, умения, ресурсы):
        """
        Строки умений листа по порядку: запись ресурса (`_сама_тратит`, без цены), `build.spend`, варианты со своей
        ценой (`options[].spend`: «Псионическая сила: Защитное поле») и повтор за ресурс — у ресурса, которым платят
        (`again` своего ресурса и ресурса способа, если он у героя есть, — под его именем в листе: «Искажающий взрыв» —
        «ещё раз: 5 ЕЧ»). Умения берутся из готового листа: так заменённые и скрытые в список не попадают. `ресурсы` —
        {id: имя} ресурсов листа. → {id записи: {'spend', 'row'}} — цена умения для `_траты_заклинаний`.
        """
        имена = {}
        for rid, имя, *_ in self.умения:
            имена.setdefault(rid, имя)
        цены = {}
        for f in умения:
            rid = (f.get('ref') or {}).get('id')
            if not rid:
                continue
            b = self.refs.build(rid)
            res = b.get('resource')
            if res and res.get('id') in строки and self._сама_тратит(rid, b):
                строки[res['id']].append({'name': имена[rid]})
            if b.get('spend'):
                row = self._в_строки(строки, b['spend'], имена[rid])
                if row:
                    цены[rid] = {'spend': b['spend'], 'row': row}
            for x in b.get('options') or []:
                if x.get('spend'):
                    self._в_строки(строки, x['spend'], '%s: %s' % (имена[rid], x['name']))
            for свой in resources_made(b):
                if свой.get('again') and свой['id'] in строки:
                    self._в_строки(строки, свой['again'], ресурсы[свой['id']] or имена[rid], 'ещё раз: ')
        return цены

    def _траты_вещей(self, строки, ресурсы):
        """
        Магические вещи с зарядами — строки у своей строки ресурса листа (`ресурсы`; ссылка `ref` на запись вещи,
        `slots.item_charges`; копия вещи `<id>_N` — у своей строки; строка ресурса заклинания вещи — не строка зарядов,
        `slots.charges_row`): сама вещь, если применение тратит единицу
        (`spending.own_use` вещи: затраты хода не нужно), цена `build.spend`, бросок за заряд
        (`magic_weapon.charge_throw.spend`: «Молот грома: бросок»), кости при попадании за заряд
        (`spending.hit_prices`: «Посох ударов: при попадании») и варианты со своей ценой («Куб силового поля:
        Грань 3») — та, что называет ресурс вещи. Имя — строки ресурса (вещь листа) без подписи свойства
        (`label`: свойство называет вариант — «Куб силового поля: Грань 3»), цена — в единице ресурса вещи
        (`_затрата`: `unit`, иначе название записи). → id строк ресурса вещей.
        """
        вещи = set()
        for r in ресурсы:
            rid = (r.get('ref') or {}).get('id')
            res = item_charges(self.refs, rid) if rid and r['id'] in строки else None
            if res and not charges_row(self.refs.build(rid), r['id']):
                res = None
            if not res:
                continue
            вещи.add(r['id'])
            b = self.refs.build(rid)
            имя = r['name'].replace(': %s' % res['label'], '', 1) if res.get('label') else r['name']
            if spending.own_use(b, (self.refs.records.get(rid) or {}).get('mech'), item=True):
                строки[r['id']].append({'name': имя})
            цены = [(имя, b.get('spend')), ('%s: бросок' % имя, spending.throw_price(b))] + [
                ('%s: при попадании' % имя, x['spend']) for x in spending.hit_prices(b)] + [
                ('%s: %s' % (имя, x['name']), x.get('spend')) for x in b.get('options') or []]
            строки[r['id']] += [{'name': n, 'text': self._цена_строки(x, (rid, res))} for n, x in цены
                                if x and res['id'] in spending.ids(x['resource'])]
        return вещи

    def _цена_строки(self, spend, ресурс=None):
        """
        Цена строкой «Кто тратит» — `_затрата` (в единице героя; `ресурс` — (id записи, `build.resource`) уже
        известного ресурса: заряды вещи) с костями за каждую единицу цены (`spend.dice`, `spending.EACH_UNIT`: у
        варианта умения и вещи и костей при попадании): «1–3 зар., 2к10 за 1 зар.».
        """
        text = self._затрата(spend, ресурс=ресурс)
        if spend.get('dice'):
            text += ', ' + spending.EACH_UNIT % (spend['dice'], self._единица(spend, ресурс))
        return text

    def _сама_тратит(self, rid, b):
        """
        Запись ресурса — сама трата: есть своя затрата `mech.cost`, кроме `free`, и применение тратит свой ресурс
        (`spending.own_use`: вариантов нет, траты не расписаны её строками). «Монах: Ци» затраты не имеет — тратят её
        «Поступь ветра» и другие умения ци; «Восстанавливающие реагенты» тратятся «Малым восстановлением»; у головы
        «Божественного канала» жреца затраты нет. `free` — правило показа, не цены: у «Боевого превосходства» только
        `free`, кости тратят приёмы, и строкой оно не идёт; «Всплеск действий» тоже `free`, но строка у него одна — поля
        нет и так.
        Цены у такой строки нет: своё применение данные ценой не называют («Источник магии» — таблицей в тексте).
        """
        типы = cost_types((self.refs.records.get(rid) or {}).get('mech'))
        return any(t != 'free' for t in типы) and spending.own_use(b, (self.refs.records.get(rid) or {}).get('mech'))

    def _траты_заклинаний(self, строки, spells, цены):
        """
        Способы заклинаний с ценой (`casts`). Способ записи с той же ценой, что у её строки умения, строкой не
        повторяется («Техника тени» и её заклинания), только поднимает в строку умения рост цены; другая цена
        или запись без своей цены — своей строкой по имени заклинания («Проекция в астрал: 8 ци» у «Пустого
        тела» за 4 ци, «Гадание» у «Совета предков»). Способ вещи (`how: item`) — у строк её копий (`_item_way_spends`).
        """
        for уровень in spells.get('levels') or []:
            for карта in уровень['spells']:
                for w in карта.get('casts') or []:
                    if w.get('spend') and w.get('how') == 'item':
                        self._item_way_spends(строки, карта['name'], w)
                    elif w.get('spend'):
                        self._трата_способа(строки, карта['name'], w, цены.get(w['of']))

    def _item_way_spends(self, rows, name, w):
        """
        Строка заклинания вещи `name` (способ `w`: цена с ростом до потолка) у каждой строки ресурса, которой он платит
        (id копий листа, `spend.resource`; `rows` — строки «Кто тратит» по id), — в единице зарядов вещи: «Лечение ран —
        1–4 зар.».
        """
        res = item_charges(self.refs, w['of']) or {}
        for sid in spending.ids(w['spend']['resource']):
            if sid in rows:
                rows[sid].append({'name': name, 'text': self._цена_строки(w['spend'], (w['of'], res))})

    def _трата_способа(self, строки, имя, w, своя):
        """
        Строка способа `w` или, если цена та же, что у строки умения `своя`, рост цены в ней: потолок — наибольший из
        способов; вилку самого умения (`spend.max`) он не сужает (`spending.words` берёт больший).
        """
        spend = w['spend']
        if своя and self._одна_цена(своя['spend'], spend):
            if spend.get('max'):
                своя['max'] = max(своя.get('max', 0), spend['max'])
                своя['row']['text'] = self._затрата(своя['spend'], своя['max'])
            return
        self._в_строки(строки, spend, имя)

    def _одна_цена(self, а, б):
        """Две затраты — один ресурс героя и одна база."""
        return а['amount'] == б['amount'] and self._ресурс_героя(а['resource']) == self._ресурс_героя(б['resource'])

    def _в_строки(self, строки, spend, имя, перед=''):
        """Строка затраты `spend` у её ресурса героя, перед ценой — `перед` («ещё раз: »); ресурса в листе нет — None."""
        rid = self._ресурс_героя(spend['resource'])[1].get('id')
        if rid not in строки:
            return None
        row = {'name': имя, 'text': перед + self._цена_строки(spend)}
        строки[rid].append(row)
        return row

