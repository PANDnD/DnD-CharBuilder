# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: показ способа и блоки карточки по источникам — компоненты,
дистанция, материал, цели, урон.
"""
from .abilities import ability_captions
from .refs import costs
from .upcast import at_slot
from .gearrow import inactive_words
from .slots import item_charges
from .sheet_html import name_html
from .sheet_spells import spell_mod
from .spellprops import COMPONENT_LETTERS, MATERIAL_LETTER, cast_fields, heal_words, material, prop_rows, targets_words
from .spellprops import component_fields, components


class SpellCards:
    def _way_view(self, rec, how, bb):
        """
        Что показ берёт из способа `how` (`_cast_how`: одного источника или всех, `_how`): буквы компонентов
        (без `no_components` способа — практики, «Техника тени»; наложение за ресурс `spend` компонентов само не снимает:
        «Глаза тьмы»; без всех у вещи — DMG, «Заклинания»), дистанцию
        («На себя» у `self_only`: «Дуэргарская магия», «Доспех теней») и материал, если буква `MATERIAL_LETTER` осталась. `bb` — `_fight_props`.
        """
        without = set(how.get('no_components') or [])
        if how.get('item'):
            without |= {t for t, _k in COMPONENT_LETTERS}
        return {'letters': components(rec, without),
                'range': 'На себя' if how.get('self_only') else bb['range'],
                'material': material(rec) if MATERIAL_LETTER not in without else None}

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
    def _way_costs(rec, how):
        """Затраты накладывания по способу `how`: своя затрата особенности (`cost`) или затраты `mech.cost` записи."""
        return [how['cost']] if how.get('cost') else costs(rec.get('mech'))

    @staticmethod
    def _union(lists):
        """Элементы списков по порядку, без повторов: затраты источников карточки — одной меткой."""
        out = []
        for xs in lists:
            out += [x for x in xs if x not in out]
        return out

    def _card_source(self, origin, block=False):
        """
        Подпись источника (`source`, стол — рамочкой у названия) карточки одного источника или блока (`block`): не
        заклинательство класса — его название («Тайны магии», «Магия дроу (дроу)»); заклинательство класса у героя
        нескольких классов-заклинателей и у блока — название класса («Жрец»): его строка «Заклинательства»; у карточки
        героя одного класса — None. Текстом: полем карточки и блока — через `sheet_html.name_html`.
        """
        if origin not in [rid for rid, _sc, _s in self.spellcasting]:
            return self._spell_whose(origin)
        return self.refs.title(self.record_class(origin)) if block or len(self.spellcasting) > 1 else None

    def _ability_tags(self, origin):
        """Метка карточки одного источника: не от характеристики класса при классе-заклинателе — «от МДР»; иначе []."""
        own_ = self._not_from_class(origin) if self.spellcasting else None
        return ['от ' + ability_captions(self.refs)[own_]] if own_ else []

    @staticmethod
    def _mark_same(rows, *fields):
        """
        Ключ показа строк `rows` (`same`): номер первой строки с теми же полями `fields` — стол показывает такие одной.
        Только показ: бой читает строки по `of` и заголовку.
        """
        looks = [[row.get(f) for f in fields] for row in rows]
        for row, look in zip(rows, looks):
            row['same'] = looks.index(look)
        return rows

    def _casting_props(self, how, origin, spell_ways):
        """
        Свойства «Наложение» источника `origin` по его способу `how` (`_cast_how`): без ячейки сколько угодно
        (с `needs_prepared` — «если подготовлено», у героя двух готовящих классов и больше — «если подготовлено
        (Волшебник)»: классом записи), «как заклинание N уровня», раз до отдыха (ячейкой или без, «или
        ячейкой заклинаний» — `or_slot`, если ячейка у героя есть), только ритуалом, за единицы ресурса. Одно место для карточки с одним источником и для блока.
        """
        props = []
        # `or_slot`, и ячейка у героя есть: игрок за столом должен это видеть
        or_slot_text = ', или ячейкой заклинаний' if how.get('or_slot') and any(
            w['how'] == 'slot' and not w.get('spend') for w in spell_ways) else ''
        if how.get('at_will'):
            # выбор при заклинании класса («Мастерство заклинателя») — только на своём уровне, только подготовленное
            by_whom = ' (%s)' % self.refs.title(self.record_class(origin)) if len(self._preparers()) > 1 else ''
            props.append(('casts', 'неограниченно, без ячейки' if origin in self.innate
                          else 'на своём уровне без ячейки%s; выше — обычной ячейкой'
                          % (', если подготовлено' + by_whom if how.get('needs_prepared') else '')))
        if how.get('cast_level') or how.get('resource'):
            props.append(('casts', ', '.join(
                (['как заклинание %d уровня' % how['cast_level']] if how.get('cast_level') else []) +
                (['%s %s, восстановление — %s%s' % (
                    self._resource_times(how['resource']), 'ячейкой заклинаний' if how.get('slot') else 'без ячейки',
                    self.refs.label('resource', ['restore'], how['resource']['restore']), or_slot_text)]
                 if how.get('resource') else []))))
        if how.get('ritual_only'):
            props.append(('casts', 'только ритуалом' + (', из ритуальной книги' if how.get('book') else '')))
        if how.get('spend'):
            props.append(('casts', 'за %s, без ячейки%s' % (self._way_price_words(how, origin, spell_ways), or_slot_text)))
        return props + self._casting_notes(how, origin, spell_ways)

    def _resource_times(self, res):
        """
        Сколько раз до восстановления накладывает способ с ресурсом `res` (`_cast_how`, id — строка листа или
        строки копий вещи): «один раз»; у ресурса с запасом при находке (`found`: бусины вида Ожерелья молитвенных
        чёток) — «всего N», «всего» строки листа (`items._item_part_resources`: запас вида), у нескольких копий — через
        « / »; запас 1 — «один раз».
        """
        if not res.get('found'):
            return 'один раз'
        ids = res['id'] if isinstance(res['id'], list) else [res['id']]
        totals = [r['total'] for sid, _name, r, _item, _rid, _v in self._item_part_resources() if sid in ids]
        return 'один раз' if set(totals) <= {1} else 'всего %s' % ' / '.join(str(n) for n in totals)

    def _way_price_words(self, how, origin, spell_ways):
        """
        Цена способа без ячейки словами (`_spend`): у особенности — её `spend` в единице героя («2 ци»); у вещи — цена
        её способа (`casts`) с ростом до потолка в единице её зарядов («1–4 зар.», «1 и больше зар.»).
        """
        if origin not in self.item_spells:
            return self._spend(how['spend'])
        way = next(w for w in spell_ways if w['of'] == origin)
        return self._spend(way['spend'], resource=(origin, item_charges(self.refs, origin) or {}))

    def _casting_notes(self, how, origin, spell_ways):
        """
        «Наложение» сверх цены: почему способ вещи сейчас нельзя (`inactive` — `gearrow.inactive_words`), условие
        наложения (`if` — `refs.if_words`: бой его не проверяет) и что ещё (`text`) — у всякого источника.
        """
        way = next((w for w in spell_ways if w['of'] == origin and w.get('inactive')), None)
        out = [('casts', 'сейчас нельзя: ' + inactive_words(way['inactive']))] if way else []
        out += [('casts', 'условие: ' + self.refs.if_words(how['if']))] if how.get('if') else []
        return out + ([('casts', how['text'])] if how.get('text') else [])

    def _targets_props(self, x, rec, origin):
        """
        Свойство «Цели» заклинания из источника `origin` (`mech.targets`; решения чата 2, Б1, шаг 3): на его ячейке
        (`_slot_of`: особенность «как заклинание N уровня») — итог (`upcast.at_slot`), ячейкой героя — с ростом словами
        формы; словами для игрока (`spellprops.targets_words`: «3 существа», «сколько угодно существ»). Целей у записи
        нет — [].
        """
        targets = (rec.get('mech') or {}).get('targets')
        if not isinstance(targets, dict):
            return []
        slot = self._slot_of(x, rec, origin)
        value = targets if slot is None else at_slot(targets, slot, int(rec.get('spell_level') or 0),
                                                       self.refs.records.get)
        return [('targets', targets_words(self.refs, value))]

    def _damage_props(self, x, rec, bb, origin, modifier):
        """Свойства `damage` и `heals` заклинания из источника `origin` — на его ячейке (`_slot_of`); `bb` — `_fight_props`;
        лечение — `spellprops.heal_words` с модификатором героя и прибавками умений (`_damage_bonus`)."""
        props = []
        if bb['damage']:
            props.append(('damage', bb['damage']))
        if bb['damage_bonus']:
            props.append(('damage_bonus', bb['damage_bonus']))
        if (rec.get('mech') or {}).get('heals'):
            props.append(('heals', heal_words(self.refs.records.get, rec, self._slot_of(x, rec, origin),
                                              spell_mod(modifier, bb['ability']))
                          + self._damage_bonus(rec, modifier, origin, healing=True)))
        return props

    def _card_sources(self, x, origin, spell_ways):
        """
        Источники заклинания `x` для карточки — по порядку: чьи способы в `casts` (обычный путь ячейкой первым), затем
        прочие, кто дал его в известные (заговор расы и класса — без `casts`), и источник карточки `origin`. Записи одного
        класса без своего способа (`_same_source`: заклинательство и домен, «Тайны магии») — один источник. Два и
        больше — карточка блоками (`_block`).
        """
        out = []
        for s in [w['of'] for w in spell_ways] + [v['from'] for v in self.known_ones.get(x) or []] + [origin]:
            if not any(self._same_source(s, t) for t in out):
                out.append(s)
        return out

    def _row_numbers(self, s, rows):
        """
        Числа заклинаний источника `s` — из строки «Заклинательства», чей `of` его называет: {ability, dc, attackMod};
        строки нет — None. Здесь числа не считаются, только берутся из строки (`_spellcasting_rows`).
        """
        row = next((r for r in rows if s in (r.get('of') or [])), None)
        return {k: row.get(k) for k in ('ability', 'dc', 'attackMod')} if row else None

    def _source_strike(self, s, bb, numbers):
        """
        Атака и спасбросок источника `s` карточки с несколькими источниками — по правилу карточки одного источника
        (`_spell_roll`: число только у своей строки «Заклинательства», `_own_number_row`; слово игрока 20.11), числа — из его
        строки (`numbers`, `_row_numbers`); строки нет — его `_fight_props` `bb` как есть.
        """
        return self._spell_roll(dict(bb, bonus=int(numbers['attackMod']), dc=numbers['dc']) if numbers else bb, s)

    def _block(self, x, rec, s, modifier, spell_ways, numbers, how, bb, own, strike, targets):
        """
        Блок источника `s` карточки с несколькими источниками: {of, title, source, cast, cost, tags, props} (`cost` —
        коды блоков листа по затратам способа, нет блока — нет поля). `how` — способ
        источника (`_source_way`), `bb` — его `_fight_props`, `own` — его своё против общего карточки (`_view_props`: буквы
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
        letters, codes = component_fields(letters)
        tags = letters + self._ability_tags(s)
        if numbers and numbers['ability'] and s in self.item_spells:
            tags.append('от ' + ability_captions(self.refs)[numbers['ability']])
        props = self._casting_props(how, s, [w for w in spell_ways if w['of'] == s]) + view_props + strike + targets \
            + self._damage_props(x, rec, bb, s, modifier)
        return {'of': s, 'title': self._spell_whose(s), 'source': name_html(self._card_source(s, block=True)),
                **cast_fields(self.refs, self._way_costs(rec, how)), 'tags': tags, **codes, 'props': prop_rows(props)}
