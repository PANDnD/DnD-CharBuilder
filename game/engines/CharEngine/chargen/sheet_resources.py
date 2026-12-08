# -*- coding: utf-8 -*-
"""
Лист героя: расходуемые ресурсы — строки `resources` и ячейки заклинаний (`_sheet_resources`), строка ресурса и её
название, добавки восстановления (`regain`), ресурс героя по id и единица затраты (`_hero_resource`, `_unit`,
`_spend`). Методы примеси зовут другие разделы листа через `Builder`.
"""
from . import spending
from .common import at_level
from .hitdice import HIT_DICE, hit_dice_row
from .refbuild import regain_replaces, resource_title
from .refcosts import PACT_SLOT, SLOT_BLOCKS


def _slot_levels(slots):
    """Строки блока ячеек листа по ячейкам [1 круга, 2-го, …]: {level, total, left} у кругов с ячейками, все полные."""
    return [{'level': i + 1, 'total': n, 'left': n} for i, n in enumerate(slots) if n]


class SheetResources:
    def _sheet_resources(self, s, modifier, pb):
        """
        Расходуемые ресурсы (`resources`): ресурсы умений с ростом по уровню, ресурсы магических вещей
        снаряжения (`_item_resources`: заряды; `_item_part_resources`: свои счётчики свойств — раз до рассвета на
        заклинание вещи, счётчик варианта — по копиям; запас при находке — из `ref.stock` копии, не задан — строки
        нет, заметка `_stock_notes`), вдохновение из бланка и кости хитов — строка бланка с частями по виду кости
        уровней героя (`hitdice.hit_dice_row`); общие ячейки заклинаний (`spellSlots`, `common_slots`) и ячейки
        договора колдуна отдельным блоком той же формы (`pactSlots`, `pact_slots`: свой срок — короткий отдых), нет
        ячеек — нет и блока. Когда восстанавливается — код формы и подпись действующей ступени, при `dawn` — и
        сколько на рассвете (`build.regain` своей записи, `_resource_row`).
        → какие круги ячеек у героя есть (`hero_slots`, для вкладки заклинаний).
        """
        refs = self.refs
        # ресурсы: умений, вещей, кости хитов и вдохновение из бланка
        blank_resources = {x['id']: x for x in s['resources']}
        resource_rows = []
        for rid, res in self.resources:
            # рост по уровню класса записи (`progression`, `sheet_axis_level`); `unlimited` — с этого уровня не ресурс
            # (Архидруид: «Дикий облик» без ограничения)
            progression = at_level(res.get('progression'), self.sheet_axis_level(rid))
            if progression.get('unlimited'):
                continue
            total_count = self._own_total(rid, res, modifier, pb)
            # прибавленные к запасу (`adds_to`: кость «Воинского адепта» у мастера) — его единицы сверху
            total_count += sum(self._number(x, modifier, pb, r) for r, x in self.pool_adds.get(res['id'], []))
            die, restore = progression.get('die', res.get('die')), progression.get('restore', res['restore'])
            res_name = self._resource_name(rid, res)
            resource_rows.append(self._resource_row(res['id'], '%s (%s)' % (res_name, die) if die else res_name, res, total_count, restore,
                                          rid))
        # заряды вещей и свои счётчики их свойств (по копиям): всего — той же формулой, что у умения; когда
        # восстанавливаются — своей записью (у ресурса вещи кода может не быть: отдых его не возвращает)
        for sid, name, res, _item, rid, _v in self._item_resources() + self._item_part_resources():
            resource_rows.append(self._resource_row(sid, name, res, self._number(res, modifier, pb, rid), res.get('restore'), rid))
        self._stock_notes()
        # кости хитов — частями по виду кости уровней героя (`hitdice.hit_dice_row`); ячейки — по уровню героя
        level = self.sheet_axis_level()
        dice = hit_dice_row(refs, blank_resources[HIT_DICE], [x['die'] for x in self.levels if x['die']])
        resource_rows += [dice, blank_resources['inspiration']]
        s['resources'] = resource_rows
        # общие ячейки (`common_slots`) — блок бланка с его сроком; нет — без блока
        common = self.common_slots(level)
        if any(common):
            s['spellSlots'] = dict(s['spellSlots'], **refs.restore_fields(s['spellSlots']['restore']),
                                   levels=_slot_levels(common))
        else:
            s.pop('spellSlots', None)
        # ячейки договора колдуна (`pact_slots`) — свой блок той же формы: название и срок — таблицы магии договора
        pact = self.pact_slots(level)
        if any(pact):
            table = refs.build(self._pact_caster(level)[1]['slots'])
            s[SLOT_BLOCKS[PACT_SLOT]] = {'title': table['slots_name'], **refs.restore_fields(table['slots_restore']),
                              'levels': _slot_levels(pact)}
        return self.hero_slots(level)

    def _own_total(self, rid, res, modifier, pb):
        """
        Свой запас ресурса умения `res` записи `rid`, без прибавленных к нему (`pool_adds`): ступень роста по уровню оси
        записи (`progression`, `sheet_axis_level`), иначе числом (`total`), по модификатору характеристики (`total_mod`,
        не меньше 1: Вдохновение барда), от уровня (`level_part`: Магическая защита) — одна формула `_number`. Одно число у
        строки листа и у выбора лучшего из «не складывается» (`sources._join_no_stack`).
        """
        progression = at_level(res.get('progression'), self.sheet_axis_level(rid))
        return progression.get('total', self._number(res, modifier, pb, rid))

    def _resource_row(self, sid, name, res, total, restore, rid):
        """
        Строка ресурса листа: id `sid`, название, вид (`kind: counter` — число с кнопками −/+, как запас хитов
        «Наложения рук», иначе кружки), полный запас `total`, когда восстанавливается — код `restore` действующей
        ступени и подпись, при `dawn` — и сколько на рассвете: замена `build.regain` записи `rid`, которая даёт ресурс
        (`refbuild.regain_replaces`), — на ступени с тем же кодом (`refs.restore_fields`); `ref` — id записи `rid`, что даёт
        ресурс (бой по нему находит запись вещи — её цену, копию под `<id>_N`, переименованную героем). Одна строка у
        ресурса умения и вещи. Добавки — `_regain_rows`.
        """
        kind = {'kind': 'counter'} if res.get('kind') == 'counter' else {'kind': 'pips', 'shape': 'circle'}
        b = self.refs.build(rid)
        own = next((x for x in b.get('regain') or []
                    if regain_replaces(b, x) and spending.ids(x['resource'])[0] == res['id'] and x['when'] == restore),
                   None)
        return dict({'id': sid, 'name': name}, **kind, left=total, total=total,
                    **self.refs.restore_fields(restore, own['amount'] if own else None,
                                               bool(own and own.get('set'))), ref={'id': rid})

    def _resource_name(self, rid, res):
        """
        Название ресурса героя в листе: своё (`name`), иначе заголовок записи, которая его даёт, с подписью свойства
        (`refbuild.resource_title`).
        """
        return resource_title(res, self.refs.title(rid))

    def _regain_rows(self, s):
        """
        Событие, которым умение героя восполняет ресурс (`build.regain`: «Совершенство» — 4 ци при броске инициативы,
        если не осталось), — элементом списка `regain` у строки ресурса листа (`_regain_entry`; бой восполняет по нему в
        `combat add`). Кроме замены (`refbuild.regain_replaces`: свой ресурс записи в событие его кода восстановления) — её
        берёт строка (`_resource_row`), на ступени с другим кодом её нет. `resource` — id (список — первый: что
        восполнять; запас из разных источников — одна строка, `adds_to`). Умения — из готового листа: заменённые и
        скрытые не в счёт. Строки ресурса у героя нет — ничего.
        """
        rows = {r['id']: r for r in s['resources']}
        for f in s['features']:
            rid = (f.get('ref') or {}).get('id')
            b = self.refs.build(rid) if rid else {}
            for x in b.get('regain') or []:
                r = rows.get(spending.ids(x['resource'])[0])
                if r is not None and not regain_replaces(b, x):
                    self._regain_entry(r, x)

    def _regain_entry(self, r, x):
        """
        Элемент `regain` строки ресурса `r` по событию `x` (`build.regain`): {when, amount или fraction[, min][, empty][,
        set][, up_to], label} — `label` — подпись словаря («при броске инициативы, если не осталось: +4»; с `set` — «…:
        становится 1»; с `up_to` (2024: «Высшее вдохновение») — «…: до 2»; сумма словами — `refs.regain_amount_words`), её
        показывают стол и `dm sheet`; восполнение до числа применяет движок (Е6). Два умения на одно событие — большее.
        Запас из разных источников — одна строка (`adds_to`), строк «того же запаса» нет.
        """
        e = {k: x[k] for k in ('when', 'amount', 'fraction', 'min') if k in x}
        for k in ('empty', 'set', 'up_to'):
            if x.get(k):
                e[k] = True
        e['label'] = '%s%s: %s' % (self.refs.label('regain', ['when'], x['when']),
                                   ', ' + self.refs.field_key_label('regain', ['empty']) if x.get('empty') else '',
                                   self.refs.regain_amount_words(x))
        rows = r.setdefault('regain', [])
        old = next((i for i, o in enumerate(rows) if o['when'] == e['when']), None)
        if old is None:
            rows.append(e)
        elif (e.get('amount') or 0) > (rows[old].get('amount') or 0):
            rows[old] = e

    def _hero_resource(self, ids):
        """
        Ресурс героя по id или списку id по порядку — первый, что есть у героя: (источник,
        `build.resource`), нет ни одного — (None, {}). Одно правило для затраты `spend.resource`
        и кости `die.resource`: один запас из разных источников (кости превосходства).
        """
        return next(((r, res) for i in spending.ids(ids) for r, res in self.resources if res['id'] == i), (None, {}))

    def _unit(self, spend, resource=None):
        """
        Единица затраты `build.spend`: `unit` ресурса героя, иначе его название в листе
        («за 1 Совет предков» — ресурс без своего имени); ресурса у героя нет — id. `resource` — (id записи,
        `build.resource`) уже известного ресурса (заряды вещи, `_item_spends`), иначе — по `spend.resource`
        (`_hero_resource`).
        """
        rid, res = resource or self._hero_resource(spend['resource'])
        if res.get('unit'):
            return res['unit']
        if rid:
            return self._resource_name(rid, res)
        return spending.ids(spend['resource'])[0]

    def _spend(self, spend, ceiling=None, resource=None):
        """
        `build.spend` → «2 ци», «1 кость превосходства», «1–3 ци»: цена строкой (`spending.words`) в единице героя
        (`_unit`, `resource` — её); `ceiling` — рост цены способов заклинания («Кто тратит»: «2–4 ци»).
        """
        return spending.words(spend, self._unit(spend, resource), ceiling)
