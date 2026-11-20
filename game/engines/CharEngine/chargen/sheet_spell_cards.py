# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: показ способа и блоки карточки по источникам — компоненты,
дистанция, материал, цели, урон.
"""
from .abilities import подписи_характеристик
from .refs import costs
from .upcast import at_slot
from .gearrow import inactive_words
from .slots import item_charges
from .sheet_spells import spell_mod
from .spellprops import COMPONENT_LETTERS, cast_label, heal_words, material, prop_rows, targets_words
from .spellprops import letters as record_letters


class SpellCards:
    def _way_view(self, rec, как, б):
        """
        Что показ берёт из способа `как` (`_как_накладывать`: одного источника или всех, `_как`): буквы компонентов
        (без `no_components` способа — практики, «Техника тени»; наложение за ресурс `spend` компонентов само не снимает:
        «Глаза тьмы»; без всех у вещи — DMG, «Заклинания»), дистанцию
        («На себя» у `self_only`: «Дуэргарская магия», «Доспех теней») и материал, если «М» осталась. `б` — `_боевое`.
        """
        без = set(как.get('no_components') or [])
        if как.get('item'):
            без |= {t for t, _k in COMPONENT_LETTERS}
        буквы = record_letters(rec, без)
        return {'letters': буквы, 'range': 'На себя' if как.get('self_only') else б['range'],
                'material': material(rec) if 'М' in буквы else None}

    @staticmethod
    def _common_view(views):
        """
        Общее способов всех источников карточки (`_way_view`): буквы, что есть у всех; дистанция и материал — если у
        всех одни, иначе None (тогда они в блоках, `_view_props`).
        """
        first = views[0]
        return {'letters': [t for t in first['letters'] if all(t in v['letters'] for v in views)],
                'range': first['range'] if all(v['range'] == first['range'] for v in views) else None,
                'material': first['material'] if all(v['material'] == first['material'] for v in views) else None}

    @staticmethod
    def _view_props(view, common):
        """
        Своё у способа источника (`_way_view`) против общего карточки (`_common_view`): (буквы компонентов, свойства
        `range` и `material`), которых в общем нет.
        """
        letters = [t for t in view['letters'] if t not in common['letters']]
        props = [] if common['range'] else [('range', view['range'])]
        if view['material'] and not common['material']:
            props.append(('material', view['material']))
        return letters, props

    @staticmethod
    def _way_costs(rec, как):
        """Затраты накладывания по способу `как`: своя затрата особенности (`cost`) или затраты `mech.cost` записи."""
        return [как['cost']] if как.get('cost') else costs(rec.get('mech'))

    @staticmethod
    def _union(lists):
        """Элементы списков по порядку, без повторов: затраты источников карточки — одной меткой."""
        out = []
        for xs in lists:
            out += [x for x in xs if x not in out]
        return out

    def _card_source(self, откуда, block=False):
        """
        Подпись источника (`source`, стол — рамочкой у названия) карточки одного источника или блока (`block`): не
        заклинательство класса — его название («Тайны магии», «Магия дроу (дроу)»); заклинательство класса у героя
        нескольких классов-заклинателей и у блока — название класса («Жрец»): его строка «Заклинательства»; у карточки
        героя одного класса — None.
        """
        if откуда not in [rid for rid, _sc, _с in self.колдовство]:
            return self._чьё_заклинание(откуда)
        return self.refs.title(self.record_class(откуда)) if block or len(self.колдовство) > 1 else None

    def _ability_tags(self, откуда):
        """Метка карточки одного источника: не от характеристики класса при классе-заклинателе — «от МДР»; иначе []."""
        своя = self._не_от_класса(откуда) if self.колдовство else None
        return ['от ' + подписи_характеристик(self.refs)[своя]] if своя else []

    @staticmethod
    def _mark_same(blocks):
        """
        Ключ показа блоков карточки (`same`): номер первого блока с той же меткой времени (`cast`), метками (`tags`) и
        свойствами (`props`); источник (`of`, `title`, `source`) в ключ не входит. Стол (`spellView`, `spellways.js`)
        сливает блоки с одним ключом среди источников, у которых заклинание подготовлено (у неподготовленного блока
        на столе нет — его рамочка у названия зачёркнута); остался один — карточка без блоков. Только показ: бой
        читает блоки по `of` и заголовку, как прежде.
        """
        looks = [(b['cast'], b['tags'], b['props']) for b in blocks]
        for b, look in zip(blocks, looks):
            b['same'] = looks.index(look)
        return blocks

    def _casting_props(self, как, откуда, способы):
        """
        Свойства «Наложение» источника `откуда` по его способу `как` (`_как_накладывать`): без ячейки сколько угодно
        (с `needs_prepared` — «если подготовлено», у героя двух готовящих классов и больше — «если подготовлено
        (Волшебник)»: классом записи), «как заклинание N уровня», раз до отдыха (ячейкой или без, «или
        ячейкой заклинаний» — `or_slot`, если ячейка у героя есть), только ритуалом, за единицы ресурса. Одно место для карточки с одним источником и для блока.
        """
        props = []
        # `or_slot`, и ячейка у героя есть: игрок за столом должен это видеть
        или = ', или ячейкой заклинаний' if как.get('or_slot') and any(
            w['how'] == 'slot' and not w.get('spend') for w in способы) else ''
        if как.get('at_will'):
            # выбор при заклинании класса («Мастерство заклинателя») — только на своём уровне, только подготовленное
            кем = ' (%s)' % self.refs.title(self.record_class(откуда)) if len(self._preparers()) > 1 else ''
            props.append(('casts', 'неограниченно, без ячейки' if откуда in self.врождённые
                          else 'на своём уровне без ячейки%s; выше — обычной ячейкой'
                          % (', если подготовлено' + кем if как.get('needs_prepared') else '')))
        if как.get('cast_level') or как.get('resource'):
            props.append(('casts', ', '.join(
                (['как заклинание %d уровня' % как['cast_level']] if как.get('cast_level') else []) +
                (['%s %s, восстановление — %s%s' % (
                    self._resource_times(как['resource']), 'ячейкой заклинаний' if как.get('slot') else 'без ячейки',
                    self.refs.label('resource', ['restore'], как['resource']['restore']), или)]
                 if как.get('resource') else []))))
        if как.get('ritual_only'):
            props.append(('casts', 'только ритуалом' + (', из ритуальной книги' if как.get('book') else '')))
        if как.get('spend'):
            props.append(('casts', 'за %s, без ячейки%s' % (self._way_price_words(как, откуда, способы), или)))
        return props + self._casting_notes(как, откуда, способы)

    def _resource_times(self, res):
        """
        Сколько раз до восстановления накладывает способ с ресурсом `res` (`_как_накладывать`, id — строка листа или
        строки копий вещи): «один раз»; у ресурса с запасом при находке (`found`: бусины вида Ожерелья молитвенных
        чёток) — «всего N», «всего» строки листа (`items._item_part_resources`: запас вида), у нескольких копий — через
        « / »; запас 1 — «один раз».
        """
        if not res.get('found'):
            return 'один раз'
        ids = res['id'] if isinstance(res['id'], list) else [res['id']]
        totals = [r['total'] for sid, _name, r, _item, _rid, _v in self._item_part_resources() if sid in ids]
        return 'один раз' if set(totals) <= {1} else 'всего %s' % ' / '.join(str(n) for n in totals)

    def _way_price_words(self, как, откуда, способы):
        """
        Цена способа без ячейки словами (`_затрата`): у особенности — её `spend` в единице героя («2 ци»); у вещи — цена
        её способа (`casts`) с ростом до потолка в единице её зарядов («1–4 зар.», «1 и больше зар.»).
        """
        if откуда not in self.item_spells:
            return self._затрата(как['spend'])
        way = next(w for w in способы if w['of'] == откуда)
        return self._затрата(way['spend'], ресурс=(откуда, item_charges(self.refs, откуда) or {}))

    def _casting_notes(self, как, откуда, способы):
        """
        «Наложение» сверх цены: почему способ вещи сейчас нельзя (`inactive` — `gearrow.inactive_words`), условие
        наложения (`if` — `refs.if_words`: бой его не проверяет) и что ещё (`text`) — у всякого источника.
        """
        way = next((w for w in способы if w['of'] == откуда and w.get('inactive')), None)
        out = [('casts', 'сейчас нельзя: ' + inactive_words(way['inactive']))] if way else []
        out += [('casts', 'условие: ' + self.refs.if_words(как['if']))] if как.get('if') else []
        return out + ([('casts', как['text'])] if как.get('text') else [])

    def _targets_props(self, x, rec, откуда):
        """
        Свойство «Цели» заклинания из источника `откуда` (`mech.targets`; решения чата 2, Б1, шаг 3): на его ячейке
        (`_ячейка`: особенность «как заклинание N уровня») — итог (`upcast.at_slot`), ячейкой героя — с ростом словами
        формы; словами для игрока (`spellprops.targets_words`: «3 существа», «сколько угодно существ»). Целей у записи
        нет — [].
        """
        targets = (rec.get('mech') or {}).get('targets')
        if not isinstance(targets, dict):
            return []
        ячейка = self._ячейка(x, rec, откуда)
        value = targets if ячейка is None else at_slot(targets, ячейка, int(rec.get('spell_level') or 0),
                                                       self.refs.records.get)
        return [('targets', targets_words(self.refs, value))]

    def _damage_props(self, x, rec, б, откуда, мод):
        """Свойства `damage` и `heals` заклинания из источника `откуда` — на его ячейке (`_ячейка`); `б` — `_боевое`;
        лечение — `spellprops.heal_words` с модификатором героя и прибавками умений (`_к_урону`)."""
        props = []
        if б['damage']:
            props.append(('damage', б['damage']))
        if (rec.get('mech') or {}).get('heals'):
            props.append(('heals', heal_words(self.refs.records.get, rec, self._ячейка(x, rec, откуда),
                                              spell_mod(мод, б['ability']))
                          + self._к_урону(rec, мод, откуда, лечение=True)))
        return props

    def _card_sources(self, x, откуда, способы):
        """
        Источники заклинания `x` для карточки — по порядку: чьи способы в `casts` (обычный путь ячейкой первым), затем
        прочие, кто дал его в известные (заговор расы и класса — без `casts`), и источник карточки `откуда`. Записи одного
        класса без своего способа (`_same_source`: заклинательство и домен, «Тайны магии») — один источник. Два и
        больше — карточка блоками (`_block`).
        """
        out = []
        for s in [w['of'] for w in способы] + [v['from'] for v in self.известные.get(x) or []] + [откуда]:
            if not any(self._same_source(s, t) for t in out):
                out.append(s)
        return out

    def _row_numbers(self, s, rows):
        """
        Числа заклинаний источника `s` — из строки «Заклинательства», чей `of` его называет: {ability, dc, attackMod};
        строки нет — None. Здесь числа не считаются, только берутся из строки (`_заклинательство`).
        """
        row = next((r for r in rows if s in (r.get('of') or [])), None)
        return {k: row.get(k) for k in ('ability', 'dc', 'attackMod')} if row else None

    def _source_strike(self, s, б, numbers):
        """
        Атака и спасбросок источника `s` карточки с несколькими источниками — по правилу карточки одного источника
        (`_бросок`: число только у своей строки «Заклинательства», `_own_number_row`; слово игрока 20.11), числа — из его
        строки (`numbers`, `_row_numbers`); строки нет — его `_боевое` `б` как есть.
        """
        return self._бросок(dict(б, bonus=int(numbers['attackMod']), dc=numbers['dc']) if numbers else б, s)

    def _block(self, x, rec, s, мод, способы, numbers, как, б, own, strike, targets):
        """
        Блок источника `s` карточки с несколькими источниками: {of, title, source, cast, tags, props}. `как` — способ
        источника (`_source_way`), `б` — его `_боевое`, `own` — его своё против общего карточки (`_view_props`: буквы
        компонентов, дистанция, материал). `source` — подпись источника для стола (`_card_source`: у класса — «Колдун»);
        `cast` — метка времени по способу источника; `tags` — его буквы компонентов и «от ХАР»: у расы или черты — по
        правилу карточки одного источника (`_ability_tags`: не от характеристики класса), у вещи — характеристика её
        строки чисел (`numbers`), если строки у источников разные, у класса метки нет — её даёт класс, и блоки двух
        классов с одними числами совпадают, `same` (слово игрока 20.11); `props` — его наложение (`_casting_props`:
        «или ячейкой заклинаний» у `or_slot` — по его способам: ячейка черты — его способ рядом с ячейкой класса),
        дистанция и материал, атака и спасбросок (`strike` — его `_source_strike`: число только у своей строки чисел;
        [], если у всех источников они одни: тогда они у карточки), «Цели» на его ячейке (`targets` — его
        `_targets_props`, [], если у всех источников цели одни), урон и лечение на его ячейке (`_damage_props`).
        """
        letters, view_props = own
        tags = list(letters) + self._ability_tags(s)
        if numbers and numbers['ability'] and s in self.item_spells:
            tags.append('от ' + подписи_характеристик(self.refs)[numbers['ability']])
        props = self._casting_props(как, s, [w for w in способы if w['of'] == s]) + view_props + strike + targets \
            + self._damage_props(x, rec, б, s, мод)
        return {'of': s, 'title': self._чьё_заклинание(s), 'source': self._card_source(s, block=True),
                'cast': cast_label(self.refs, self._way_costs(rec, как)), 'tags': tags, 'props': prop_rows(props)}
