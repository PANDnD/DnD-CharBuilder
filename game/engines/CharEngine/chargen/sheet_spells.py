# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: строки заклинательства, карточки заклинаний по
уровням, их боевые свойства, дистанция и урон.
"""
from .common import key
from .shown import key_label
from .sheet_html import name_html, to_html
from .spells import top_circle
from .spellprops import (RITUAL, cast_fields, component_fields, conc_fields, damage_words, prop_rows, range_words, reaction_when,
                         strike_props)

# Строка «Заклинательства» с числами заклинательства класса у героя с одним заклинателем: код (`id`) и подпись. Хозяин —
# этот модуль: по ней бой берёт числа заклинания, чей источник не назван (`engine/dmlib/sheetfight.spell_numbers`).
CLASS_ROW_ID = 'spell_ability'
CLASS_ROW = 'Характеристика'
# Правило СЛ спасброска от заклинаний (PHB, гл. 10): основа — `build.save_dc.base` этой записи (8 + мастерство +
# модификатор базовой характеристики); атака заклинанием — та же формула без основы.
SPELL_DC = 'spell.dc'


def spell_mod(mods, a):
    """
    Модификатор базовой характеристики заклинаний `a` из модификаторов героя `mods`; характеристики нет (вещь у героя
    без заклинательства: `SheetSpells._spell_ability`) — 0. Одно правило у СЛ и атаки, урона и лечения.
    """
    return mods[a] if a else 0


class SheetSpells:
    def _fight_props(self, x, origin, modifier, pb, level):
        """
        Боевые свойства заклинания — одни и те же для карточки во вкладке «Заклинания» и для
        строки атаки заговора; карточка и строка только по-разному их показывают. `level` — уровень героя: по нему
        растёт урон заговора (PHB).
        {'ability': базовая характеристика, 'attack': melee/ranged или None, 'weapon': melee —
        атака оружием в составе заклинания (заговоры-клинки) или None, 'bonus': бросок
        атаки, 'save': [характеристики спасброска] или None, 'dc': СЛ, 'half': половина урона
        при успехе (промахе), 'reach': докуда достаёт атака, если не дистанция заклинания
        («Сотворение пламени» — На себя, атака до 30 футов), 'range': дистанция заклинания с
        умножением умений, 'damage': урон строкой или '', 'parts': [(часть, её урон без обёртки —
        `damage.spell_part`)] — для строки атаки клинка: часть — элемент `mech.deals`, а при модификаторе
        к урону (`spell_mod`, `cantrip_mod`) — его копия с `mod`; 'damage_bonus': прибавки умений (`_damage_bonus`) строкой
        или '' — своим свойством «Прибавка к урону», не в 'damage': её решает игрок (бой только напоминает), и урон
        строки боя без неё}.
        Модификатор характеристики к урону — одно правило: `spell_mod` у названных заклинаний
        («Мучительный взрыв») и `cantrip_mod` у заговоров класса («Могущественное колдовство»
        — к любому заговору жреца, PHB; у героя нескольких классов — по списку класса источника), не у заговоров
        особенностей (раса, черта).
        """
        rec = self.refs.records[x]
        m = rec.get('mech') or {}
        st = m.get('strike') or {}
        a, dc, attack = self._source_numbers(origin, modifier, pb)
        spell_lvl = int(rec.get('spell_level') or 0)
        out = {'ability': a, 'attack': st.get('attack'), 'weapon': st.get('weapon'), 'bonus': attack,
               'save': st.get('save'),
               'dc': dc, 'half': bool(st.get('half')),
               'reach': range_words(self.refs, rec, self.spell_ranges, d=st['range']) if st.get('range') else None,
               'range': range_words(self.refs, rec, self.spell_ranges, x=x), 'damage': '', 'parts': [], 'damage_bonus': ''}
        if m.get('deals'):
            slot = self._slot_of(x, rec, origin)
            # заговор класса — списка своего заклинательства (`cantrip_mod`: «Могущественное колдовство» жреца — к
            # заговорам жреца, не волшебника того же героя)
            class_cantrip = not spell_lvl and origin not in self.innate \
                and self._class_list(self.record_class(origin)) in self.cantrip_bonuses
            with_mod = x in self.spell_mods or class_cantrip
            deals = [dict(d, mod=True) for d in m['deals']] if with_mod else m['deals']
            line, out['parts'] = damage_words(self.refs.records.get, deals, spell_mod(modifier, a), level, slot,
                                              spell_lvl)
            out['damage'], out['damage_bonus'] = line, self._damage_bonus(rec, modifier, origin).lstrip(', ')
        return out

    def _slot_of(self, x, rec, origin):
        """
        На какой ячейке накладывается заклинание `x` особенности «как заклинание N уровня» (тифлинг: «Адское возмездие»
        как 2-го — 2), без `cast_level` — своего уровня: рост от ячейки уже в костях и лечении, без суффикса; заклинание
        не особенности (накладывается ячейкой героя) — None: рост — суффиксом.
        """
        if not self.innate.get(origin):
            return None
        return self._source_way(x, origin).get('cast_level') or int(rec.get('spell_level') or 0)

    def _spell_roll(self, bb, origin):
        """
        Как заклинание достаёт цель (`mech.strike`) — свойствами `attack` и `save` карточки (`spellprops.strike_props`).
        Число (атака, СЛ) — только если не то, что в заголовке «Заклинательство» (слово игрока): у заклинаний
        особенности (раса, черта) со своей характеристикой, у вещи со своей строкой чисел или у героя без
        заклинательства класса (`_own_number_row`); одно правило у карточки и у блока источника (`_source_strike`,
        слово игрока 20.11). `bb` — `_fight_props`.
        """
        return strike_props(self.refs, bb, self._own_number_row(origin))

    def _available(self):
        """
        {заклинание: источник} — всё, что герой может наложить или подготовить: известные;
        у каждого готовящего класса — ещё весь список класса доступных уровней (жрец) или книга
        (волшебник), источник — класса, взятого первым; всегда подготовленные — с их главным источником (домен,
        фирменное; `всегда`). Вещь (`item_spells`) — источник, только когда другого нет: известное от вещи, что есть в
        списке или книге готовящего, — от класса (его числа и метки у карточки; вещь — своим способом в `casts`).
        """
        origin = {x: self._main_source(x)['from'] for x in self.known_ones}

        def class_source(x, src):
            if origin.get(x) is None or origin[x] in self.item_spells:
                origin[x] = src
        for rid, sc in self._preparers():
            if sc.get('spellbook'):
                for x, src in self.spellbook.items():
                    class_source(x, src)
            else:
                for x in self._preparable(rid, sc):
                    class_source(x, rid)
        origin.update({x: rs[0] for x, rs in self.always_prepared.items()})
        return origin

    def _by_levels(self, slots, modifier, level, rows):
        """
        Карточки уровней блока «Заклинания»: доступные заклинания и каждый круг до высшего с ячейками (общими или
        договора: у колдуна 3 — 1-й и 2-й, хоть ячеек 1-го нет). У карточки 1-го круга и
        выше — `prepare` (`_card_prepare`): подготовлена ли она каждым готовящим классом, который может её подготовить
        или у которого она всегда подготовлена; стол рисует карточки без подготовки ни одним классом плотным блоком
        ниже. `rows` — строки «Заклинательства» (`_spellcasting_rows`).
        """
        origin = self._available()
        # что может подготовить каждый готовящий класс (`_preparable`): {запись заклинательства: множество}
        preparable = {rid: set(self._preparable(rid, sc)) for rid, sc in self._preparers()}
        by_level = {}
        for x in origin:
            by_level.setdefault(int(self.refs.records[x].get('spell_level') or 0), []).append(x)
        higher_levels = key_label(self.refs.fields['spells'], 'higher_levels', self.refs.records.get)
        higher_levels = higher_levels[:1].upper() + higher_levels[1:]
        out = []
        # круги до высшего с ячейками (`top_circle`): у колдуна 3 ячейки только 2-го круга — карточки 1-го и 2-го
        for n in sorted(set(range(1, top_circle(slots) + 1)) | set(by_level)):
            lv = {'level': n, 'title': 'Заговоры (0 ур.)'} if n == 0 else {'level': n}
            lv['spells'] = []
            for x in sorted(by_level.get(n, []), key=lambda x: key(self.refs.title(x))):
                s = self._spell(x, modifier, level, higher_levels, origin[x], preparable, rows)
                prepare_rows = self._card_prepare(x, preparable) if n > 0 else []
                if prepare_rows:
                    s['prepare'] = prepare_rows
                lv['spells'].append(s)
            out.append(lv)
        return out

    def _card_prepare(self, x, preparable):
        """
        Поле `prepare` карточки `x`: [{class, prepared, always?}] — по готовящему классу (`_preparers`), который может её
        подготовить (`preparable`: из книги или списка, 1-го круга и выше, доступных по таблице класса), от какого
        источника её герой ни знал бы (раса, черта), или у которого она всегда подготовлена (домен, фирменное:
        `prepared` и `always`, не в счёт подготовленных); подготовлена ли — `prepared_by` класса. Домен жреца в книге
        волшебника — запись у обоих ([МК-10]). Нет таких классов — [].
        """
        out = []
        for rid, _sc in self._preparers():
            cls = self.record_class(rid)
            always = cls in self._always_classes(x)
            if always or x in preparable[rid]:
                out.append(dict({'class': cls, 'prepared': always or x in self.prepared_by.get(rid, ())},
                                **({'always': True} if always else {})))
        return out

    def _spell(self, x, modifier, level, higher_levels, origin, preparable, rows):
        """
        Заклинание в листе: время с кодами блоков листа по тем же затратам (`spellprops.cast_fields`), компоненты и
        концентрация (`spellprops.conc_fields`) — метками; на виду (`props`,
        строки `spellprops.prop_rows` — с ключом свойства) — наложение, когда (у реакции, `reaction_when`), атака и
        спасбросок, дистанция, длительность, материал (`material`), цели, урон и лечение; описание и «На больших
        уровнях» (`higher_levels` — подпись ключа `higher_levels`, одна на лист) — `text`, стол раскрывает его по названию; таблицы записи — `tables`. `origin` — источник:
        не заклинательство класса — подписью `source` («Тайны магии», «Домен жизни», `_card_source`; у героя нескольких
        классов-заклинателей — и класс), не от характеристики класса — меткой «от ХАР»; оно же — `of` карточки: по нему бой находит
        строку чисел «Заклинательства», когда способ не назван (заговор, обычный путь). `preparable` — {запись
        заклинательства: что этот класс может подготовить} (`_preparable`): у них способ ячейкой класса есть всегда
        (`_from_class`).
        Компоненты, дистанция и материал — по способу (`_way_view`): «На себя» и без компонентов у «Дуэргарской
        магии», без «М» за ци у «Техники тени». У заклинания с двумя и более источниками (`_card_sources`: «Адское
        возмездие» тифлинга-колдуна — от расы и от класса) — `blocks`, по блоку на источник (`_block`): что у
        источников расходится — наложение и восстановление, метка времени, компоненты, дистанция и материал по его
        способу, урон и лечение на его ячейке, «Цели» (`_targets_props`), если у источников расходятся, атака и
        спасбросок (`_source_strike`: числа из строки «Заклинательства» источника по `of`, `rows`, а пишется число по
        правилу карточки одного источника — только у своей строки чисел), если у источников они расходятся; «от ХАР»
        вещи — если строки чисел у источников разные; общее (то, в чём способы всех источников сходятся, длительность,
        «Цели», атака и спасбросок, одинаковые у всех источников, текст, `casts`) — у карточки один раз; метка времени карточки — затраты всех
        источников через «или»; у блоков — ключ показа `same` (`_mark_same`), подписи `source` у такой карточки нет.
        """
        rec = self.refs.records[x]
        spell_ways = self._ways(x, rec, origin, modifier, level, preparable)
        sources = self._card_sources(x, origin, spell_ways)
        bb = self._fight_props(x, origin, modifier, self._pb(), level)
        when = reaction_when(self.refs, rec)
        if len(sources) < 2:
            # как накладывается не по-обычному (`_cast_how`): «как заклинание 2 уровня, один
            # раз без ячейки, восстановление — длинный отдых» у тифлинга, «только ритуалом, из
            # ритуальной книги» у черты, «за 2 ци, без ячейки» у техники тени
            how = self._how(x)
            common = self._way_view(rec, how, bb)
            cast_costs = self._way_costs(rec, how)
            props = self._casting_props(how, origin, spell_ways) + ([('reaction', when)] if when else []) \
                + self._spell_roll(bb, origin)
            tail = self._targets_props(x, rec, origin) + self._damage_props(x, rec, bb, origin, modifier)
            source_tags, source, blocks = self._ability_tags(origin), self._card_source(origin), []
        else:
            ways = {s: self._source_way(x, s) for s in sources}
            fights = {s: self._fight_props(x, s, modifier, self._pb(), level) for s in sources}
            views = {s: self._way_view(rec, ways[s], fights[s]) for s in sources}
            common = self._common_view(list(views.values()))
            cast_costs = self._union([self._way_costs(rec, ways[s]) for s in sources])
            numbers = {s: self._row_numbers(s, rows) for s in sources}
            differ = any(n != numbers[sources[0]] for n in numbers.values())
            strikes = {s: self._source_strike(s, fights[s], numbers[s]) for s in sources}
            one_attack = all(v == strikes[sources[0]] for v in strikes.values())
            props = ([('reaction', when)] if when else []) + (strikes[sources[0]] if one_attack else [])
            targets = {s: self._targets_props(x, rec, s) for s in sources}
            same_targets = all(t == targets[sources[0]] for t in targets.values())
            tail, source_tags, source = targets[sources[0]] if same_targets else [], [], None
            # источник (`of`, `title`, `source`) в ключ показа не входит: стол (`spellView`, `spellways.js`) сливает
            # блоки с одним ключом среди источников, у которых заклинание подготовлено (у неподготовленного блока на
            # столе нет — его рамочка у названия зачёркнута); остался один — карточка без блоков
            blocks = self._mark_same([
                self._block(x, rec, s, modifier, spell_ways, numbers[s] if differ else None, ways[s], fights[s],
                            self._view_props(views[s], common), [] if one_attack else strikes[s],
                            [] if same_targets else targets[s])
                for s in sources], 'cast', 'tags', 'props')
        letters, codes = component_fields(common['letters'])
        tags = letters + ([RITUAL] if rec.get('ritual') else []) + source_tags
        if x in self.spell_list_add and origin in [r for r, _sc, _s in self.spellcasting] \
                and self.record_class(origin) == self.record_class(self.spell_list_add[x]):
            # из расширенного списка покровителя
            tags.append(self.refs.title(self.refs.records[self.spell_list_add[x]].get('subclass') or self.spell_list_add[x]))
        for r, cs in self.spell_list_add_classes:
            # из списка другого класса (божественная душа — жреца), которого нет в своём
            own = rec.get('classes') or []
            if origin in [s for s, _sc, _s in self.spellcasting] and self.record_class(origin) == self.record_class(r) \
                    and self.refs.records[r].get('class') not in own \
                    and set(cs) & set(own):
                tags.append(self.refs.title(self.refs.records[r].get('subclass') or r))
        props += ([('range', common['range'])] if common['range'] else []) \
            + [('duration', rec.get('duration') or '—')] \
            + ([('material', common['material'])] if common['material'] else []) + tail
        text = to_html(rec.get('text') or '').replace('\n', '<br>')
        if rec.get('higher_levels'):
            text += '<br><b>%s.</b> %s' % (to_html(higher_levels),
                                            to_html(rec['higher_levels']))
        out = {'name': self.refs.title(x), 'of': origin, **cast_fields(self.refs, cast_costs), 'tags': tags, **codes,
               'props': prop_rows(props), 'text': text}
        if source:
            out['source'] = name_html(source)
        if blocks:
            out['blocks'] = blocks
        if spell_ways:
            out['casts'] = spell_ways
        out.update(self.refs.tables_field(x))
        out.update(conc_fields(rec))
        return out
