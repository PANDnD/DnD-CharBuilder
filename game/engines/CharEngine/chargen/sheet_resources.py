# -*- coding: utf-8 -*-
"""
Лист героя: расходуемые ресурсы — строки `resources` и ячейки заклинаний (`_лист_ресурсы`), строка ресурса и её
название, добавки восстановления (`regain`), ресурс героя по id и единица затраты (`_ресурс_героя`, `_единица`,
`_затрата`). Методы примеси зовут другие разделы листа через `Сборка`.
"""
from . import spending
from .common import на_уровне
from .dice import грани
from .refs import pact_table, regain_replaces, resource_title


class SheetResources:
    def _лист_ресурсы(self, s, мод, уровень, мб):
        """
        Расходуемые ресурсы (`resources`): ресурсы умений с ростом по уровню, ресурсы магических вещей
        снаряжения (`_item_resources`: заряды; `_item_part_resources`: свои счётчики свойств — раз до рассвета на
        заклинание вещи, счётчик варианта — по копиям; запас при находке — из `ref.stock` копии, не задан — строки
        нет, заметка `_stock_notes`), кости хитов и вдохновение из бланка; ячейки заклинаний
        (`spellSlots`) по таблице заклинателя, не
        заклинатель — без ячеек. Когда восстанавливается — код формы и подпись действующей ступени, при `dawn` — и
        сколько на рассвете (`build.regain` своей записи, `_resource_row`).
        → ячейки по уровням (для вкладки заклинаний).
        """
        refs = self.refs
        h = грани(self.hit_die) if self.hit_die else 0
        # ресурсы: умений, вещей, кости хитов и вдохновение из бланка
        бланк_рес = {x['id']: x for x in s['resources']}
        рес = []
        for rid, res in self.ресурсы:
            # рост по уровню класса (`progression`); `unlimited` — с этого уровня не ресурс
            # (Архидруид: «Дикий облик» без ограничения)
            рост = на_уровне(res.get('progression'), уровень)
            if рост.get('unlimited'):
                continue
            # Всего — числом (`total`), по модификатору характеристики (`total_mod`, не меньше 1:
            # Вдохновение барда), от уровня (`level_part`: Магическая защита) — одна формула
            # `_число`; рост по уровню — сверху.
            всего = рост.get('total', self._число(res, мод, мб))
            # прибавленные к запасу (`adds_to`: кость «Воинского адепта» у мастера) — его единицы сверху
            всего += sum(self._число(x, мод, мб) for _r, x in self.pool_adds.get(res['id'], []))
            кость, восст = рост.get('die', res.get('die')), рост.get('restore', res['restore'])
            имя = self._resource_name(rid, res)
            рес.append(self._resource_row(res['id'], '%s (%s)' % (имя, кость) if кость else имя, res, всего, восст,
                                          rid))
        # заряды вещей и свои счётчики их свойств (по копиям): всего — той же формулой, что у умения; когда
        # восстанавливаются — своей записью (у ресурса вещи кода может не быть: отдых его не возвращает)
        for sid, name, res, _item, rid, _v in self._item_resources() + self._item_part_resources():
            рес.append(self._resource_row(sid, name, res, self._число(res, мод, мб), res.get('restore'), rid))
        self._stock_notes()
        кости = refs.hit_dice_row(бланк_рес['hitdice'], h, уровень)
        рес += [кости, бланк_рес['inspiration']]
        s['resources'] = рес
        # Ячейки — по таблице заклинателя; не заклинатель — без ячеек.
        ячейки = self._ячейки(уровень)
        if ячейки:
            табл = refs.build(self.колдовство[0][1]['slots'])
            # когда восстанавливаются: своя таблица ячеек (договор колдуна) или код бланка; подпись — формы
            s['spellSlots'] = dict(s['spellSlots'], **refs.restore_fields(s['spellSlots']['restore']))
            if pact_table(табл):
                s['spellSlots'] = dict(s['spellSlots'], title=табл['slots_name'],
                                       **refs.restore_fields(табл['slots_restore']))
            s['spellSlots'] = dict(s['spellSlots'], levels=[{'level': i + 1, 'total': n, 'left': n}
                                                            for i, n in enumerate(ячейки) if n])
        else:
            s.pop('spellSlots', None)
        return ячейки

    def _resource_row(self, sid, name, res, total, restore, rid):
        """
        Строка ресурса листа: id `sid`, название, вид (`kind: counter` — число с кнопками −/+, как запас хитов
        «Наложения рук», иначе кружки), полный запас `total`, когда восстанавливается — код `restore` действующей
        ступени и подпись, при `dawn` — и сколько на рассвете: замена `build.regain` записи `rid`, которая даёт ресурс
        (`refs.regain_replaces`), — на ступени с тем же кодом (`refs.restore_fields`); `ref` — id записи `rid`, что даёт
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
        (`refs.resource_title`).
        """
        return resource_title(res, self.refs.title(rid))

    def _regain_rows(self, s):
        """
        Событие, которым умение героя восполняет ресурс (`build.regain`: «Совершенство» — 4 ци при броске инициативы,
        если не осталось), — элементом списка `regain` у строки ресурса листа (`_regain_entry`; бой восполняет по нему в
        `combat add`). Кроме замены (`refs.regain_replaces`: свой ресурс записи в событие его кода восстановления) — её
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
        set], label} — `label` — подпись словаря («при броске инициативы, если не осталось: +4»; с `set` — «…: становится
        1»; доля — `refs.regain_amount_words`), её показывают стол и `dm sheet`. Два умения на одно событие — большее.
        Запас из разных источников — одна строка (`adds_to`), строк «того же запаса» нет.
        """
        e = {k: x[k] for k in ('when', 'amount', 'fraction', 'min') if k in x}
        for k in ('empty', 'set'):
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

    def _ресурс_героя(self, ids):
        """
        Ресурс героя по id или списку id по порядку — первый, что есть у героя: (источник,
        `build.resource`), нет ни одного — (None, {}). Одно правило для затраты `spend.resource`
        и кости `die.resource`: один запас из разных источников (кости превосходства).
        """
        return next(((r, res) for i in spending.ids(ids) for r, res in self.ресурсы if res['id'] == i), (None, {}))

    def _единица(self, spend, ресурс=None):
        """
        Единица затраты `build.spend`: `unit` ресурса героя, иначе его название в листе
        («за 1 Совет предков» — ресурс без своего имени); ресурса у героя нет — id. `ресурс` — (id записи,
        `build.resource`) уже известного ресурса (заряды вещи, `_траты_вещей`), иначе — по `spend.resource`
        (`_ресурс_героя`).
        """
        rid, res = ресурс or self._ресурс_героя(spend['resource'])
        if res.get('unit'):
            return res['unit']
        if rid:
            return self._resource_name(rid, res)
        return spending.ids(spend['resource'])[0]

    def _затрата(self, spend, потолок=None, ресурс=None):
        """
        `build.spend` → «2 ци», «1 кость превосходства», «1–3 ци»: цена строкой (`spending.words`) в единице героя
        (`_единица`, `ресурс` — её); `потолок` — рост цены способов заклинания («Кто тратит»: «2–4 ци»).
        """
        return spending.words(spend, self._единица(spend, ресурс), потолок)
