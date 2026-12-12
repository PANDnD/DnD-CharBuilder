# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: числа заклинательства — модификатор, СЛ, атака, строки чисел
классов и вещей, источники чисел.
"""
from .common import signed, at_level
from .abilities import ability_captions
from .castparts import material_replaced, material_words, parts
from .refs import RefError
from .sheet_html import name_html, to_html
from .sheet_spells import CLASS_ROW, CLASS_ROW_ID, SPELL_DC, spell_mod
from .spellprops import MATERIAL_LETTER


def best_ability(abilities, mods):
    """
    Базовая характеристика заклинаний вещи у героя с заклинательствами классов: из характеристик `abilities` (по порядку
    классов) — с наибольшим модификатором `mods` ({код: модификатор}), при равенстве — первая (решение плана 7.7,
    мультикласс); нет ни одной — None. Одно правило у листа (`_item_ability`) и боя (`dmlib.sheetfight.item_class_record`:
    вещь мимо листа, проверка свитка выше высшей ячейки).
    """
    best = None
    for a in abilities:
        if best is None or mods[a] > mods[best]:
            best = a
    return best


def item_numbers(sp, dc, attack, base, bonus=0):
    """
    (СЛ, атака) заклинаний вещи со своими числами — `build.spells` `sp` поверх чисел героя `dc` и `attack`: своё — вместо
    своего; только своя СЛ — атака по ней же: СЛ − основа правила `spell.dc` (`base`) + бонусы вещей ко всем атакам
    заклинаниями (`bonus`): «Демономикон Иггвилв», СЛ 20 — атака +12. Одно правило у листа (`_source_numbers`) и боя
    (`dmlib.sheetfight.spell_numbers`: вещь без строки чисел в листе).
    """
    if 'dc' in sp and 'attack' not in sp:
        return sp['dc'], sp['dc'] - base + bonus
    return sp.get('dc', dc), sp.get('attack', attack)


class SpellNumbers:
    def _numbers(self, a, modifier, pb, class_=None):
        """
        (СЛ, атака заклинанием) от базовой характеристики `a` — по правилу `spell.dc` (`_dc_base`: 8) — основа +
        мастерство + модификатор и мастерство + модификатор, и бонусы действующих вещей к
        заклинаниям класса `class_` (`_from_items`). Одно место для строк «Заклинательства», полей
        `dc`/`attackMod` и боевых свойств карточки (`_fight_props`). `a` None — вещь у героя без заклинательства
        (`_source_numbers`): модификатор +0 и бонус мастерства не применяется — СЛ 8, атака +0 (русская DMG, гл. 7
        «Сокровища», «Активация», заклинания: «ваш бонус мастерства при этом не будет применяться»; слово игрока
        14.11.2026); бонусы вещей — как у всех. У редакции с `Edition.item_spell_proficiency` (DMG 2024: «ваш бонус
        мастерства применяется») — модификатор +0 и бонус мастерства: СЛ 8 + БМ, атака +БМ.
        """
        ability_mod = spell_mod(modifier, a)
        prof = pb if a or self.refs.edition_rules.item_spell_proficiency else 0
        return (self._dc_base() + prof + ability_mod + self._items_sum('dc_bonus', class_),
                prof + ability_mod + self._items_sum('attack', class_))

    def _source_numbers(self, origin, modifier, pb):
        """
        (базовая характеристика или None, СЛ, атака заклинанием) заклинаний источника `origin` — `_numbers`. Вещь
        (`item_spells`): характеристика заклинательства класса героя (нет его — None: +0 и без мастерства, `_numbers`), бонусы вещей без
        `classes`; свои СЛ и атака вещи (`build.spells.dc`, `attack`: палочка — СЛ 15) — `item_numbers`: к своей СЛ вещи
        бонусы СЛ не идут, к атаке по ней — бонусы вещей ко всем атакам («Волшебная палочка боевого мага»).
        """
        a = self._spell_ability(origin)
        if origin not in self.item_spells:
            return (a,) + self._numbers(a, modifier, pb, self._source_class(origin))
        return (a,) + item_numbers(self.innate[origin], *self._numbers(a, modifier, pb, None), self._dc_base(),
                                   self._items_sum('attack', None))

    def _items_sum(self, field, class_):
        """Сумма бонусов действующих предметов к полю `field` заклинаний класса `class_` (`_from_items`)."""
        return sum(n for n, _i in self._from_items(field, class_))

    def _from_items(self, field, class_):
        """
        [(число, название вещи)] бонусов действующих предметов (`build.spell_bonus`) к атаке
        (`attack`) или СЛ (`dc_bonus`) заклинаний: с `classes` — только к заклинаниям этих классов
        (`class_`; у заклинания особенности класса нет — не идут), без него — ко всем.
        """
        return [(b[field], name) for name, b in self.spell_bonuses
                if b.get(field) and (not b.get('classes') or class_ in b['classes'])]

    def _source_class(self, origin):
        """Класс заклинаний из источника `origin` (поле `class` записи умения) или None — у особенности расы."""
        return (self.refs.records.get(origin) or {}).get('class')

    def _spellcasting_rows(self, modifier, pb, equipment, weapons):
        """
        Строки «Заклинательство»: у заклинателя — характеристика, СЛ, атака, фокусировка, у волшебника — сколько в
        книге; у особенности с заклинаниями (`build.spells`) не от характеристики класса — своя строка: «Дьявольское
        наследие (тифлинг) — ХАР +3, СЛ 13, атака +5» (`_not_from_class`); чем сейчас заменить материал — строки
        «Материал» по вещам листа `equipment` и строкам оружия `weapons` (`_material_rows`). Порядок — по видам (слово
        игрока 20.11): сперва все строки чисел (классов по порядку взятия, особенностей, вещей), потом все фокусировки,
        потом «Материал», потом книга.
        Числа для боя — полями той строки, что называет характеристику источника (`_number_fields`);
        `of` строки — источники, чьи числа в ней: у строки «Характеристика» класса — все без своей строки
        (`_not_from_class`), у строки особенности — её записи (особенностей с одинаковыми числами строка одна, подписи
        через запятую: «Высший эльф (эльф), Посвящённый в магию»). Карточка, её способы в `casts` и блоки находят
        свою строку по своему `of`.
        """
        # характеристика — подписью бланка, как везде в листе: «ХАР +3»
        captions = ability_captions(self.refs)
        lines, focus_rows, prepare_rows = [], [], []
        classes = self._caster_classes()
        for cls, _rid, sc in classes:
            numbers, focus_row, prepare_row = self._class_rows(cls, len(classes) > 1, sc, modifier, pb, captions)
            lines += numbers
            focus_rows += focus_row
            prepare_rows += prepare_row
        # Особенности со своей характеристикой — одной строкой на одинаковые числа (характеристика, СЛ, атака и окно
        # бонусов): умения класса без его заклинательства — «Монах — МДР +3, СЛ 13, атака +5»; вид и черта с теми же
        # числами — «Высший эльф (эльф), Посвящённый в магию — МДР +3, СЛ 13, атака +5».
        before = {}
        for rid in self.innate:
            a = self._not_from_class(rid)
            if not a:
                continue
            whose = self.refs.records[rid].get('class')
            dc, attack = self._numbers(a, modifier, pb, whose)
            line = {'k': whose or self._spell_whose(rid),
                      'v': '%s %s, СЛ %d, атака %s' % (captions[a], signed(modifier[a]), dc, signed(attack)),
                      **self._number_fields(a, modifier, pb, whose), 'of': [rid], **self._spell_row_window(dc, attack, whose)}
            same = (line['v'], str(line.get('hint')))
            if same in before:
                kept = before[same]
                kept['of'].append(rid)
                if line['k'] not in kept['k'].split(', '):
                    kept['k'] += ', ' + line['k']
                continue
            before[same] = line
            lines.append(line)
        lines += (self._item_number_rows(modifier, pb, captions) + focus_rows
                  + self._material_rows(classes, equipment, weapons) + prepare_rows)
        self._mark_same([line for line in lines if 'classTitle' in line], 'v', 'hint')
        sources = [s for s in self._spell_sources() if not self._own_number_row(s)]
        for line in lines:
            if 'class' in line:
                line['of'] = [s for s in sources if self._row_class(s) == line['class']]
        return lines

    def _class_rows(self, class_, several, sc, modifier, pb, captions):
        """
        Строки «Заклинательства» класса героя `class_` с заклинательством `sc` (PHB, гл. 6, мультикласс: у каждого класса
        своя характеристика, СЛ и атака) по видам: (строки чисел, фокусировка, строки подготовки). Заклинатель один (`several`
        ложно) — «Характеристика» (`CLASS_ROW`), «СЛ спасброска», «Атака заклинанием», фокусировка, у волшебника — сколько
        в книге. Двое и больше — строка класса «Жрец — МДР +3, СЛ 13, атака +5» (как у умения без заклинательства) и его
        «Фокусировка (Жрец)», «В книге (Волшебник)»; у каждой — `classTitle`, подпись класса, и ключ показа `same`
        (`_mark_same`): строки разных классов с одним ключом стол показывает одной («Колдун/Паладин»). Сколько заговоров
        и известных, лист не пишет (слово игрока 20.11). Поля чисел для боя (`_number_fields`) и `class` — у строки
        чисел: по нему `of` (`_row_class`) и запасная строка боя.
        """
        a = sc['ability']
        dc, attack = self._numbers(a, modifier, pb, class_)
        if not several:
            out = [{'id': CLASS_ROW_ID, 'k': CLASS_ROW, 'v':'%s %s' % (captions[a], signed(modifier[a])), **self._number_fields(a, modifier, pb, class_),
                    'class': class_},
                   # число полное, вклад вещей — окном (`sheet_hints`)
                   {'k': 'СЛ спасброска', 'v': str(dc), **self._spells_window(dc, 'dc_bonus', class_)},
                   {'k': 'Атака заклинанием', 'v': signed(attack),
                    **self._spells_window(attack, 'attack', class_, signed)}]
        else:
            out = [{'k': self.refs.title(class_), 'v': '%s %s, СЛ %d, атака %s' % (captions[a], signed(modifier[a]), dc, signed(attack)),
                    **self._number_fields(a, modifier, pb, class_), 'class': class_,
                    **self._spell_row_window(dc, attack, class_)}]
        whose, hint = self._whose(class_, several), self._hint(class_, several)
        out[0].update(whose)
        # Фокусировки у следопыта нет — нет и строки. Кто готовит — «Подготовлено X / Y» стол считает сам
        # (`spells.prepare`); у волшебника — сколько в книге.
        focus_row = [dict({'k': 'Фокусировка' + hint, 'v': to_html(sc['focus'])}, **whose)] if sc.get('focus') else []
        # строки подготовки: сколько в книге (волшебник) и сколько подготовленных сменить после Долгого отдыха
        # (`prepare_change` 2024: паладин, следопыт — одно; меняет в игре `dm char prepare`)
        prepare_row = [dict({'k': 'В книге' + hint, 'v': str(len(self.spellbook))}, **whose)] \
            if sc.get('prepare') == 'prepared' and sc.get('spellbook') else []
        if sc.get('prepare_change'):
            prepare_row.append(dict({'k': 'Смена подготовленных' + hint,
                                     'v': '%d после Долгого отдыха' % sc['prepare_change']}, **whose))
        return out, focus_row, prepare_row

    def _whose(self, class_, several):
        """Подпись класса строки заклинательства (`classTitle`) — у нескольких заклинателей, у одного — нет."""
        return {'classTitle': self.refs.title(class_)} if several else {}

    def _hint(self, class_, several):
        """Хвост названия строки — класс в скобках («Фокусировка (Жрец)») у нескольких заклинателей, у одного — ''."""
        return ' (%s)' % self.refs.title(class_) if several else ''

    def _material_rows(self, classes, equipment, weapons):
        """
        Строки «Материал»: чем сейчас заменить материальный компонент без стоимости (`castparts`: фокусировка класса на
        своём месте, мешочек при свободной руке) по вещам листа `equipment` и строкам оружия `weapons`. У каждого класса-заклинателя `classes` (`_caster_classes`) — «Материал», у нескольких —
        «Материал (Жрец)»; класс без фокусировки в заклинательстве (`focus`: следопыт, мистический рыцарь 2014) — только
        мешочек; правила фокусировки класса — его заклинательство `sc` (изобретатель — только в руках). У заклинаний
        прочих источников — раса, черта, умение класса без заклинательства — тоже только мешочек (фокусировку даёт
        заклинательство класса; слово игрока 12.12): строка на класс источника («Материал (Монах)»; без
        класса — с источниками: «Материал (Дьявольское наследие (тифлинг))»), только если у известного от него
        (`known_ones`; всегда подготовленные и способы — только у заклинателей и известных) есть материал, который
        заменяется (`castparts.material_replaced`) и способ не снимает (`no_components`: «М»); вещи (их способы без
        компонентов) строки не дают.
        """
        several = len(classes) > 1
        out = [dict(self._whose(cls, several), k='Материал' + self._hint(cls, several),
                    v=material_words(parts(self.refs, equipment, weapons, cls if sc.get('focus') else None, sc)))
               for cls, _rid, sc in classes]
        casters, others = {cls for cls, _rid, _sc in classes}, {}
        for x, given in self.known_ones.items():
            for origin in [v['from'] for v in given]:
                cls = self.record_class(origin)
                if cls in casters or origin in self.item_spells or not material_replaced(self.refs, self.refs.records[x]) \
                        or MATERIAL_LETTER in (self._source_way(x, origin).get('no_components') or ()):
                    continue
                others.setdefault(cls, []).append(origin)
        for cls, origins in others.items():
            whose = self.refs.title(cls) if cls else ', '.join(dict.fromkeys(self._spell_whose(r) for r in origins))
            out.append({'k': 'Материал (%s)' % whose,
                        'v': material_words(parts(self.refs, equipment, weapons, None))})
        return out

    def _caster_classes(self):
        """[(класс, запись, `spellcasting`)] заклинательств классов героя по порядку взятия (`spellcasting`)."""
        return [(self.record_class(rid), rid, sc) for rid, sc, _s in self.spellcasting]

    def _class_ability(self, cls):
        """Базовая характеристика заклинательства класса героя `cls` (`_class_caster`); класса-заклинателя такого нет —
        None."""
        return (self._class_caster(cls) or (None, {}))[1].get('ability')

    def _ability_class(self, a):
        """Первый класс-заклинатель героя с базовой характеристикой `a` или None."""
        return next((c for c, _rid, sc in self._caster_classes() if sc['ability'] == a), None)

    def _class_list(self, cls):
        """Список заклинаний заклинательства класса героя `cls` (`spellcasting.list`, `_class_caster`) или None."""
        return (self._class_caster(cls) or (None, {}))[1].get('list')

    def _own_class_spell(self, origin, rid):
        """
        Источник `origin` — заклинание класса умения `rid` (запись класса или подкласса героя-заклинателя: заклинательство,
        всегда подготовленные домена), а не расы, черты или другого класса героя.
        """
        cls = self.record_class(origin)
        return cls is not None and self._class_ability(cls) is not None and cls == self.record_class(rid)

    def _item_ability(self):
        """
        Базовая характеристика заклинаний вещи без своих СЛ и атаки у героя с заклинательством класса — наибольший
        модификатор из характеристик заклинательств героя, при равенстве — первая по порядку (`best_ability`);
        заклинательства нет — None.
        """
        return best_ability([sc['ability'] for _c, _rid, sc in self._caster_classes()], self._mod())

    def _row_class(self, origin):
        """
        Класс, в чьей строке «Заклинательства» числа источника `origin` без своей строки (`_own_number_row`): источник
        класса-заклинателя героя — его класс; особенность и вещь — первый класс с той же характеристикой
        (`_spell_ability`); прочие (запись без класса героя) — первый класс.
        """
        cls = self.record_class(origin)
        if origin not in self.innate and self._class_ability(cls) is not None:
            return cls
        return self._ability_class(self._spell_ability(origin)) or self._caster_classes()[0][0]

    def _item_number_rows(self, modifier, pb, captions):
        """
        Свои строки «Заклинательства» вещей-источников, чьи числа не те, что у класса (`_own_number_row`): «Волшебная
        палочка огненных шаров — СЛ 15, атака +7». Поля для боя — `dc`, `attackMod` всегда, `ability` — если у героя
        есть характеристика заклинаний (без неё +0 — поля нет); `of` — вещь.
        """
        out = []
        for rid in self.item_spells:
            if not self._own_number_row(rid):
                continue
            a, dc, attack = self._source_numbers(rid, modifier, pb)
            ability_words = '%s %s, ' % (captions[a], signed(modifier[a])) if a else ''
            out.append(dict({'k': name_html(self._spell_whose(rid)), 'v': '%sСЛ %d, атака %s' % (ability_words, dc, signed(attack)),
                             'dc': dc, 'attackMod': signed(attack), 'of': [rid]}, **({'ability': a} if a else {})))
        return out

    def _own_number_row(self, origin):
        """
        У источника `origin` своя строка «Заклинательства» и свои числа в карточке: особенность со своей
        характеристикой (`_not_from_class`); вещь — без заклинательства класса у героя, со своими СЛ или атакой
        (`build.spells.dc`, `attack`) или когда бонус вещи только классу (`spell_bonus.classes`) делает числа класса
        другими. Иначе её заклинания — в строке класса с её характеристикой (`_item_ability`, `_row_class`).
        """
        if origin not in self.item_spells:
            return bool(self._not_from_class(origin))
        sp = self.innate[origin]
        if not self.spellcasting or 'dc' in sp or 'attack' in sp:
            return True
        class_id = self._ability_class(self._item_ability())
        return any(self._from_items(x, None) != self._from_items(x, class_id) for x in ('attack', 'dc_bonus'))

    def _spell_sources(self):
        """Все источники заклинаний героя по порядку: заклинательство класса, давшие известные, всегда подготовленные,
        книга, способы особенностей — для `of` строки «Заклинательства» класса."""
        out = []
        for s in [r for r, _sc, _s in self.spellcasting] + [v['from'] for vs in self.known_ones.values() for v in vs] \
                + [r for rs in self.always_prepared.values() for r in rs] + list(self.spellbook.values()) + [r for r, _y, _p in self.ways]:
            if s not in out:
                out.append(s)
        return out

    def _number_fields(self, a, modifier, pb, class_=None):
        """
        Поля чисел заклинаний для боя у строки «Заклинательства» (шаг 9.4): `ability` — код
        базовой характеристики, `dc` — СЛ числом, `attackMod` — атака заклинанием знаковой строкой
        (как `saveMod`); с бонусами вещей к заклинаниям класса `class_`.
        """
        dc, attack = self._numbers(a, modifier, pb, class_)
        return {'ability': a, 'dc': dc, 'attackMod': signed(attack)}

    def _dc_base(self):
        """Основа СЛ спасброска от заклинаний — `build.save_dc.base` правила `SPELL_DC` (PHB: 8); нет — `RefError`."""
        return self.refs.field(SPELL_DC, 'build.save_dc', ('base',))['base']

    def _dc_formula(self, rid, dc, field='save_dc'):
        """
        Формула СЛ умения `rid` (`build.save_dc` `dc`) для `_number` — одна для табло и скобок у умения: с бонусом
        мастерства; `spell_ability` — базовая характеристика заклинаний записи (`_feature_ability`: у Телекинетика —
        увеличенная чертой) вместо `abilities`; у записи без своих заклинаний (`build.spells`: «Проведение энергии»
        2024) — характеристика заклинательства её класса; нет и его — `RefError` с её id.
        """
        save_dc = self._ability_from(rid, dict(dc, proficiency=True))
        if save_dc.get('spell_ability'):
            ability = self._feature_ability(rid) if rid in self.innate else self._class_ability(self.record_class(rid))
            if not ability:
                raise RefError('у записи «%s» %s.spell_ability, а ни своих заклинаний (build.spells), ни '
                               'заклинательства класса нет' % (rid, field))
            save_dc['abilities'] = [ability]
        return save_dc

    def _ability_from(self, rid, formula):
        """
        Формула числа записи `rid` с характеристикой из ответа её выбора (`ability_from: "choices/N"` у `save_dc`,
        `mark_value`: «Отравитель», «Вдохновляющий лидер» 2024) — `abilities` выбранной; выбор без ответа — его варианты
        (лучшая из них, как «на ваш выбор»; ответ ждёт сборка). Без `ability_from` — как есть.
        """
        where = formula.get('ability_from')
        if not where:
            return formula
        picked = [a for r, (p, a) in self.granted.get('ability_choice') or [] if r == rid and p == where][-1:]
        if not picked:
            picked = (self.refs.build(rid).get('choices') or [])[int(where.rsplit('/', 1)[1])].get('abilities') or []
        return dict(formula, abilities=picked)

    def _feature_dc(self, rid, modifier, pb, field='save_dc'):
        """
        СЛ умения `rid` при его строке (`build.save_dc`) числом: у умения со своей костью (дыхание) и с `in_feature`
        («Пугающее присутствие»), с уровня персонажа `level` (эффекты «Фейского шага» эладрина — с 3-го); прочие — в
        табло. Одно число у названия строки («(СЛ 14)», `sheet_dice._with_die`) и поля `dc` строки умения — его читает бой
        (`dmlib.commands.savedamage._sheet_dc`). `field` — `check_dc`: СЛ проверки той же формы («Актёр»: СЛ
        подражания). Нет — None.
        """
        dc = self.refs.build(rid).get(field)
        if dc and (self._die(rid) or dc.get('in_feature')) and dc.get('level', 1) <= self.sheet_axis_level(rid):
            return self._number(self._dc_formula(rid, dc, field), modifier, pb, rid)
        return None

    def _feature_ability(self, rid):
        """
        Базовая характеристика заклинаний особенности (`build.spells`): своя, увеличенная
        чертой (`ability_from` на выбор характеристики: Телепат) или класса, выбранного черте
        (`ability_from` на выбор класса: «Посвящённый в магию» жреца — Мудрость).
        """
        sp = self.innate[rid]
        if sp.get('ability'):
            return sp['ability']
        caster = self._caster_of(self.spell_classes.get(rid) or '')
        return caster[1]['ability'] if caster else 'int'

    def _not_from_class(self, origin):
        """
        Характеристика заклинаний особенности (`build.spells`), если она не та, что у
        заклинательства класса, класса-заклинателя нет или бонус вещи только классу
        (`spell_bonus.classes`) делает её числа другими; иначе None. Только у такой
        особенности своя строка «Заклинательства» и свои атака и СЛ в карточке (слово игрока:
        с той же характеристикой числа те же, что у класса), а у заклинания при классе-заклинателе
        — метка «от МДР».
        """
        if origin not in self.innate or origin in self.item_spells:
            return None
        a = self._feature_ability(origin)
        ability_class = self._ability_class(a)
        if ability_class is None:
            return a
        # с той же характеристикой, что у класса героя (первого такого, `_ability_class`), — своя строка, только если
        # бонус вещи только классу (`spell_bonus.classes`) делает числа другими: иначе бой взял бы числа класса
        own_one = self._source_class(origin)
        return a if any(self._from_items(x, own_one) != self._from_items(x, ability_class) for x in ('attack', 'dc_bonus')) else None

    def _spell_ability(self, origin):
        """
        Базовая характеристика заклинания из этого источника: особенности — своя; источника класса-заклинателя героя —
        его класса (PHB, гл. 6, мультикласс); вещи — наибольшая из характеристик заклинательств героя
        (`_item_ability`), без заклинательства класса — None (+0, `_numbers`); прочего (запись без класса героя) — первого
        заклинательства.
        """
        if origin in self.innate and origin not in self.item_spells:
            return self._feature_ability(origin)
        if origin in self.item_spells:
            return self._item_ability()
        if self.spellcasting:
            return self._class_ability(self.record_class(origin)) or self.spellcasting[0][1]['ability']
        return 'int'

    def _spell_whose(self, rid):
        """
        Источник заклинания в листе: «Тайны магии», «Дьявольское наследие (тифлинг)»; вещь — её название в листе
        («Посох деда»: им её зовёт `dm char item`); заклинательство класса у героя двух заклинателей и больше — с классом
        («Использование заклинаний (Жрец)»). Это `title` способа и блока — данные боя; в выводе и на столе источник
        класса зовётся подписью `source` («Жрец», `_card_source`), ячейку класса бой называет `--class Жрец`.
        """
        if rid in self.item_spells:
            return self.item_spells[rid]['title']
        rec = self.refs.records.get(rid) or {}
        if rec.get('race'):
            return '%s (%s)' % (self.refs.title(rid), rec['race'].lower())
        if len(self.spellcasting) > 1 and rid in [r for r, _sc, _s in self.spellcasting]:
            return '%s (%s)' % (self.refs.title(rid), self.refs.title(self.record_class(rid)))
        return self.refs.title(rid)

    def _ceiling(self, formula, modifier, pb, rid):
        """
        Потолок цены заклинания `build.spend_max` записи `rid`: ступень на уровне записи (`sheet_axis_level`) или число по
        формуле — как «всего» у ресурса.
        """
        return at_level(formula.get('progression'), self.sheet_axis_level(rid)).get('total', self._number(formula, modifier, pb, rid))
