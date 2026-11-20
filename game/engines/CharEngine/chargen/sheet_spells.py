# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: строки заклинательства, карточки заклинаний по
уровням, их боевые свойства, дистанция и урон.
"""
from .common import ключ
from .shown import key_label
from .sheet_html import to_html
from .spells import top_circle
from .spellprops import (RITUAL, cast_label, conc_label, damage_words, prop_rows, range_words, reaction_when,
                         strike_props)

# Подпись строки «Заклинательства» с числами заклинательства класса. Хозяин — этот модуль: по ней бой берёт числа
# заклинания, чей источник не назван (`engine/dmlib/sheetfight.spell_numbers`).
CLASS_ROW = 'Характеристика'
# Правило СЛ спасброска от заклинаний (PHB, гл. 10): основа — `build.save_dc.base` этой записи (8 + мастерство +
# модификатор базовой характеристики); атака заклинанием — та же формула без основы.
SPELL_DC = 'spell.dc'


def spell_mod(mods, a):
    """
    Модификатор базовой характеристики заклинаний `a` из модификаторов героя `mods`; характеристики нет (вещь у героя
    без заклинательства: `ЛистЗаклинаний._хар_заклинания`) — 0. Одно правило у СЛ и атаки, урона и лечения.
    """
    return mods[a] if a else 0


class ЛистЗаклинаний:
    def _боевое(self, x, откуда, мод, мб, уровень):
        """
        Боевые свойства заклинания — одни и те же для карточки во вкладке «Заклинания» и для
        строки атаки заговора; карточка и строка только по-разному их показывают. `уровень` — уровень героя: по нему
        растёт урон заговора (PHB).
        {'ability': базовая характеристика, 'attack': melee/ranged или None, 'weapon': melee —
        атака оружием в составе заклинания (заговоры-клинки) или None, 'bonus': бросок
        атаки, 'save': [характеристики спасброска] или None, 'dc': СЛ, 'half': половина урона
        при успехе (промахе), 'reach': докуда достаёт атака, если не дистанция заклинания
        («Сотворение пламени» — На себя, атака до 30 футов), 'range': дистанция заклинания с
        умножением умений, 'damage': урон строкой или '', 'parts': [(часть, её урон без обёртки —
        `damage.spell_part`)] — для строки атаки клинка: часть — элемент `mech.deals`, а при модификаторе
        к урону (`spell_mod`, `cantrip_mod`) — его копия с `mod`; прибавки умений (`_к_урону`) —
        только в 'damage'}.
        Модификатор характеристики к урону — одно правило: `spell_mod` у названных заклинаний
        («Мучительный взрыв») и `cantrip_mod` у заговоров класса («Могущественное колдовство»
        — к любому заговору жреца, PHB; у героя нескольких классов — по списку класса источника), не у заговоров
        особенностей (раса, черта).
        """
        rec = self.refs.records[x]
        m = rec.get('mech') or {}
        st = m.get('strike') or {}
        a, dc, атака = self._source_numbers(откуда, мод, мб)
        уровень_закл = int(rec.get('spell_level') or 0)
        out = {'ability': a, 'attack': st.get('attack'), 'weapon': st.get('weapon'), 'bonus': атака,
               'save': st.get('save'),
               'dc': dc, 'half': bool(st.get('half')),
               'reach': range_words(self.refs, rec, self.дистанция, d=st['range']) if st.get('range') else None,
               'range': range_words(self.refs, rec, self.дистанция, x=x), 'damage': '', 'parts': []}
        if m.get('deals'):
            ячейка = self._ячейка(x, rec, откуда)
            # заговор класса — списка своего заклинательства (`cantrip_mod`: «Могущественное колдовство» жреца — к
            # заговорам жреца, не волшебника того же героя)
            заговор_класса = not уровень_закл and откуда not in self.врождённые \
                and self._class_list(self.record_class(откуда)) in self.к_заговорам
            с_мод = x in self.мод_урона or заговор_класса
            deals = [dict(d, mod=True) for d in m['deals']] if с_мод else m['deals']
            line, out['parts'] = damage_words(self.refs.records.get, deals, spell_mod(мод, a), уровень, ячейка,
                                              уровень_закл)
            out['damage'] = line + self._к_урону(rec, мод, откуда)
        return out

    def _ячейка(self, x, rec, откуда):
        """
        На какой ячейке накладывается заклинание `x` особенности «как заклинание N уровня» (тифлинг: «Адское возмездие»
        как 2-го — 2), без `cast_level` — своего уровня: рост от ячейки уже в костях и лечении, без суффикса; заклинание
        не особенности (накладывается ячейкой героя) — None: рост — суффиксом.
        """
        if not self.врождённые.get(откуда):
            return None
        return self._source_way(x, откуда).get('cast_level') or int(rec.get('spell_level') or 0)

    def _бросок(self, б, откуда):
        """
        Как заклинание достаёт цель (`mech.strike`) — свойствами `attack` и `save` карточки (`spellprops.strike_props`).
        Число (атака, СЛ) — только если не то, что в заголовке «Заклинательство» (слово игрока): у заклинаний
        особенности (раса, черта) со своей характеристикой, у вещи со своей строкой чисел или у героя без
        заклинательства класса (`_own_number_row`); одно правило у карточки и у блока источника (`_source_strike`,
        слово игрока 20.11). `б` — `_боевое`.
        """
        return strike_props(self.refs, б, self._own_number_row(откуда))

    def _доступные(self):
        """
        {заклинание: источник} — всё, что герой может наложить или подготовить: известные;
        у каждого готовящего класса — ещё весь список класса доступных уровней (жрец) или книга
        (волшебник), источник — класса, взятого первым; всегда подготовленные — с их главным источником (домен,
        фирменное; `всегда`). Вещь (`item_spells`) — источник, только когда другого нет: известное от вещи, что есть в
        списке или книге готовящего, — от класса (его числа и метки у карточки; вещь — своим способом в `casts`).
        """
        откуда = {x: self._main_source(x)['from'] for x in self.известные}

        def class_source(x, src):
            if откуда.get(x) is None or откуда[x] in self.item_spells:
                откуда[x] = src
        for rid, sc in self._preparers():
            if sc.get('spellbook'):
                for x, src in self.книга.items():
                    class_source(x, src)
            else:
                for x in self._preparable(rid, sc):
                    class_source(x, rid)
        откуда.update({x: rs[0] for x, rs in self.всегда.items()})
        return откуда

    def _по_уровням(self, ячейки, мод, уровень, rows):
        """
        Карточки уровней блока «Заклинания»: доступные заклинания и каждый круг до высшего с ячейками (общими или
        договора: у колдуна 3 — 1-й и 2-й, хоть ячеек 1-го нет). У карточки 1-го круга и
        выше — `prepare` (`_card_prepare`): подготовлена ли она каждым готовящим классом, который может её подготовить
        или у которого она всегда подготовлена; стол рисует карточки без подготовки ни одним классом плотным блоком
        ниже. `rows` — строки «Заклинательства» (`_заклинательство`).
        """
        откуда = self._доступные()
        # что может подготовить каждый готовящий класс (`_preparable`): {запись заклинательства: множество}
        preparable = {rid: set(self._preparable(rid, sc)) for rid, sc in self._preparers()}
        по = {}
        for x in откуда:
            по.setdefault(int(self.refs.records[x].get('spell_level') or 0), []).append(x)
        усиление = key_label(self.refs.fields['spells'], 'higher_levels', self.refs.records.get)
        усиление = усиление[:1].upper() + усиление[1:]
        out = []
        # круги до высшего с ячейками (`top_circle`): у колдуна 3 ячейки только 2-го круга — карточки 1-го и 2-го
        for n in sorted(set(range(1, top_circle(ячейки) + 1)) | set(по)):
            lv = {'level': n, 'title': 'Заговоры (0 ур.)'} if n == 0 else {'level': n}
            lv['spells'] = []
            for x in sorted(по.get(n, []), key=lambda x: ключ(self.refs.title(x))):
                s = self._заклинание(x, мод, уровень, усиление, откуда[x], preparable, rows)
                готовят = self._card_prepare(x, preparable) if n > 0 else []
                if готовят:
                    s['prepare'] = готовят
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

    def _заклинание(self, x, мод, уровень, усиление, откуда, preparable, rows):
        """
        Заклинание в листе: время (`spellprops.cast_label`), компоненты и концентрация — метками; на виду (`props`,
        строки `spellprops.prop_rows` — с ключом свойства) — наложение, когда (у реакции, `reaction_when`), атака и
        спасбросок, дистанция, длительность, материал (`material`), цели, урон и лечение; описание и «На больших
        уровнях» (`усиление` — подпись ключа `higher_levels`, одна на лист) — `text`, стол прячет его под «текст»; таблицы записи — `tables`. `откуда` — источник:
        не заклинательство класса — подписью `source` («Тайны магии», «Домен жизни», `_card_source`; у героя нескольких
        классов-заклинателей — и класс), не от характеристики класса — меткой «от ХАР»; оно же — `of` карточки: по нему бой находит
        строку чисел «Заклинательства», когда способ не назван (заговор, обычный путь). `preparable` — {запись
        заклинательства: что этот класс может подготовить} (`_preparable`): у них способ ячейкой класса есть всегда
        (`_от_класса`).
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
        способы = self._способы(x, rec, откуда, мод, уровень, preparable)
        sources = self._card_sources(x, откуда, способы)
        б = self._боевое(x, откуда, мод, self._мб(), уровень)
        when = reaction_when(self.refs, rec)
        if len(sources) < 2:
            # как накладывается не по-обычному (`_как_накладывать`): «как заклинание 2 уровня, один
            # раз без ячейки, восстановление — длинный отдых» у тифлинга, «только ритуалом, из
            # ритуальной книги» у черты, «за 2 ци, без ячейки» у техники тени
            как = self._как(x)
            common = self._way_view(rec, как, б)
            cast = cast_label(self.refs, self._way_costs(rec, как))
            props = self._casting_props(как, откуда, способы) + ([('reaction', when)] if when else []) \
                + self._бросок(б, откуда)
            tail = self._targets_props(x, rec, откуда) + self._damage_props(x, rec, б, откуда, мод)
            source_tags, source, blocks = self._ability_tags(откуда), self._card_source(откуда), []
        else:
            ways = {s: self._source_way(x, s) for s in sources}
            fights = {s: self._боевое(x, s, мод, self._мб(), уровень) for s in sources}
            views = {s: self._way_view(rec, ways[s], fights[s]) for s in sources}
            common = self._common_view(list(views.values()))
            cast = cast_label(self.refs, self._union([self._way_costs(rec, ways[s]) for s in sources]))
            numbers = {s: self._row_numbers(s, rows) for s in sources}
            differ = any(n != numbers[sources[0]] for n in numbers.values())
            strikes = {s: self._source_strike(s, fights[s], numbers[s]) for s in sources}
            одна_атака = all(v == strikes[sources[0]] for v in strikes.values())
            props = ([('reaction', when)] if when else []) + (strikes[sources[0]] if одна_атака else [])
            targets = {s: self._targets_props(x, rec, s) for s in sources}
            одни_цели = all(t == targets[sources[0]] for t in targets.values())
            tail, source_tags, source = targets[sources[0]] if одни_цели else [], [], None
            blocks = self._mark_same([
                self._block(x, rec, s, мод, способы, numbers[s] if differ else None, ways[s], fights[s],
                            self._view_props(views[s], common), [] if одна_атака else strikes[s],
                            [] if одни_цели else targets[s])
                for s in sources])
        tags = common['letters'] + ([RITUAL] if rec.get('ritual') else []) + source_tags
        if x in self.доп_список and откуда in [r for r, _sc, _с in self.колдовство] \
                and self.record_class(откуда) == self.record_class(self.доп_список[x]):
            # из расширенного списка покровителя
            tags.append(self.refs.title(self.refs.records[self.доп_список[x]].get('subclass') or self.доп_список[x]))
        for r, cs in self.доп_классы:
            # из списка другого класса (божественная душа — жреца), которого нет в своём
            свои = rec.get('classes') or []
            if откуда in [s for s, _sc, _с in self.колдовство] and self.record_class(откуда) == self.record_class(r) \
                    and self.refs.records[r].get('class') not in свои \
                    and set(cs) & set(свои):
                tags.append(self.refs.title(self.refs.records[r].get('subclass') or r))
        props += ([('range', common['range'])] if common['range'] else []) \
            + [('duration', rec.get('duration') or '—')] \
            + ([('material', common['material'])] if common['material'] else []) + tail
        текст = to_html(rec.get('text') or '').replace('\n', '<br>')
        if rec.get('higher_levels'):
            текст += '<br><b>%s.</b> %s' % (to_html(усиление),
                                            to_html(rec['higher_levels']))
        out = {'name': self.refs.title(x), 'of': откуда, 'cast': cast, 'tags': tags,
               'props': prop_rows(props), 'text': текст}
        if source:
            out['source'] = source
        if blocks:
            out['blocks'] = blocks
        if способы:
            out['casts'] = способы
        out.update(self.refs.tables_field(x))
        conc = conc_label(rec)
        if conc:
            out['conc'] = conc
        return out
