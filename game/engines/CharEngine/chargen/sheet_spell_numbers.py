# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: числа заклинательства — модификатор, СЛ, атака, строки чисел
классов и вещей, источники чисел.
"""
from .common import знак, на_уровне
from .abilities import подписи_характеристик
from .refs import RefError
from .sheet_html import to_html
from .sheet_spells import CLASS_ROW, SPELL_DC, spell_mod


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


class SpellNumbers:
    def _числа(self, a, мод, мб, класс=None):
        """
        (СЛ, атака заклинанием) от базовой характеристики `a` — по правилу `spell.dc` (`_основа_сл`: 8) — основа +
        мастерство + модификатор и мастерство + модификатор, и бонусы действующих вещей к
        заклинаниям класса `класс` (`_от_вещей`). Одно место для строк «Заклинательства», полей
        `dc`/`attackMod` и боевых свойств карточки (`_боевое`). `a` None — вещь у героя без заклинательства
        (`_source_numbers`): модификатор +0 и бонус мастерства не применяется — СЛ 8, атака +0 (русская DMG, гл. 7
        «Сокровища», «Активация», заклинания: «ваш бонус мастерства при этом не будет применяться»; слово игрока
        14.11.2026); бонусы вещей — как у всех.
        """
        ability_mod, prof = spell_mod(мод, a), мб if a else 0
        return (self._основа_сл() + prof + ability_mod + self._сумма_от_вещей('dc_bonus', класс),
                prof + ability_mod + self._сумма_от_вещей('attack', класс))

    def _source_numbers(self, откуда, мод, мб):
        """
        (базовая характеристика или None, СЛ, атака заклинанием) заклинаний источника `откуда` — `_числа`. Вещь
        (`item_spells`): характеристика заклинательства класса героя (нет его — None: +0 и без мастерства, `_числа`), бонусы вещей без
        `classes`; свои СЛ и атака вещи (`build.spells.dc`, `attack`: палочка — СЛ 15) — каждое вместо своего; только
        своя СЛ — атака по ней же (`_атака_по_сл`); к своей СЛ вещи бонусы СЛ не идут.
        """
        a = self._хар_заклинания(откуда)
        if откуда not in self.item_spells:
            return (a,) + self._числа(a, мод, мб, self._класс_источника(откуда))
        dc, attack = self._числа(a, мод, мб, None)
        sp = self.врождённые[откуда]
        if 'dc' in sp and 'attack' not in sp:
            return a, sp['dc'], self._атака_по_сл(sp['dc'])
        return a, sp.get('dc', dc), sp.get('attack', attack)

    def _сумма_от_вещей(self, поле, класс):
        """Сумма бонусов действующих предметов к полю `поле` заклинаний класса `класс` (`_от_вещей`)."""
        return sum(n for n, _и in self._от_вещей(поле, класс))

    def _от_вещей(self, поле, класс):
        """
        [(число, название вещи)] бонусов действующих предметов (`build.spell_bonus`) к атаке
        (`attack`) или СЛ (`dc_bonus`) заклинаний: с `classes` — только к заклинаниям этих классов
        (`класс`; у заклинания особенности класса нет — не идут), без него — ко всем.
        """
        return [(b[поле], имя) for имя, b in self.к_заклинаниям
                if b.get(поле) and (not b.get('classes') or класс in b['classes'])]

    def _класс_источника(self, откуда):
        """Класс заклинаний из источника `откуда` (поле `class` записи умения) или None — у особенности расы."""
        return (self.refs.records.get(откуда) or {}).get('class')

    def _заклинательство(self, мод, мб):
        """
        Строки «Заклинательство»: у заклинателя — характеристика, СЛ, атака, фокусировка,
        сколько известно (без заклинаний особенностей); у особенности с заклинаниями
        (`build.spells`) не от характеристики класса — своя строка: «Дьявольское наследие
        (тифлинг) — ХАР +3, СЛ 13, атака +5» (`_не_от_класса`).
        Числа для боя — полями той строки, что называет характеристику источника (`_поля_чисел`);
        `of` строки — источники, чьи числа в ней: у строки «Характеристика» класса — все без своей строки
        (`_не_от_класса`), у строки особенности — её записи. Карточка, её способы в `casts` и блоки находят
        свою строку по своему `of`.
        """
        # характеристика — подписью бланка, как везде в листе: «ХАР +3»
        подписи = подписи_характеристик(self.refs)
        строки = []
        классы = self._caster_classes()
        for cls, _rid, sc in классы:
            строки += self._class_rows(cls, len(классы) > 1, sc, мод, мб, подписи)
        # Умения класса без его заклинательства (практики монаха, ритуалы тотемного воина) —
        # одной строкой на класс и характеристику: «Монах — МДР +3, СЛ 13, атака +5».
        было = {}
        for rid in self.врождённые:
            a = self._не_от_класса(rid)
            if not a:
                continue
            чей = self.refs.records[rid].get('class')
            if чей and (чей, a) in было:
                было[(чей, a)]['of'].append(rid)
                continue
            dc, атака = self._числа(a, мод, мб, чей)
            строка = {'k': чей or self._чьё_заклинание(rid),
                      'v': '%s %s, СЛ %d, атака %s' % (подписи[a], знак(мод[a]), dc, знак(атака)),
                      **self._поля_чисел(a, мод, мб, чей), 'of': [rid], **self._окно_строки_заклинаний(dc, атака, чей)}
            if чей:
                было[(чей, a)] = строка
            строки.append(строка)
        строки += self._item_number_rows(мод, мб, подписи)
        sources = [s for s in self._spell_sources() if not self._own_number_row(s)]
        for строка in строки:
            if 'class' in строка:
                строка['of'] = [s for s in sources if self._row_class(s) == строка['class']]
        return строки

    def _class_rows(self, класс, several, sc, мод, мб, подписи):
        """
        Строки «Заклинательства» класса героя `класс` с заклинательством `sc` (PHB, гл. 6, мультикласс: у каждого класса
        своя характеристика, СЛ и атака). Заклинатель один (`several` ложно) — «Характеристика» (`CLASS_ROW`), «СЛ спасброска»,
        «Атака заклинанием», фокусировка, сколько заговоров и известных (без заклинаний особенностей; у волшебника —
        сколько в книге). Двое и больше — строка класса «Жрец — МДР +3, СЛ 13, атака +5» (как у умения без
        заклинательства) и его счётные строки «Заговоры (Жрец)». Поля чисел для боя (`_поля_чисел`) и `class` — у первой
        строки: по нему `of` (`_row_class`) и запасная строка боя.
        """
        a = sc['ability']
        dc, атака = self._числа(a, мод, мб, класс)
        свои = [x for x, v in self.известные.items()
                if any(e['from'] not in self.врождённые and (not several or self.record_class(e['from']) == класс)
                       for e in v)]
        заговоров = sum(1 for x in свои if not int(self.refs.records[x].get('spell_level') or 0))
        if not several:
            out = [{'k': CLASS_ROW, 'v': '%s %s' % (подписи[a], знак(мод[a])), **self._поля_чисел(a, мод, мб, класс),
                    'class': класс},
                   # число полное, вклад вещей — окном (`sheet_hints`)
                   {'k': 'СЛ спасброска', 'v': str(dc), **self._окно_заклинаний(dc, 'dc_bonus', класс)},
                   {'k': 'Атака заклинанием', 'v': знак(атака),
                    **self._окно_заклинаний(атака, 'attack', класс, знак)}]
        else:
            out = [{'k': self.refs.title(класс), 'v': '%s %s, СЛ %d, атака %s' % (подписи[a], знак(мод[a]), dc, знак(атака)),
                    **self._поля_чисел(a, мод, мб, класс), 'class': класс,
                    **self._окно_строки_заклинаний(dc, атака, класс)}]
        hint = ' (%s)' % self.refs.title(класс) if several else ''
        # Фокусировки у следопыта нет, заговоров у паладина и следопыта — нет и строки
        # (заговор черты — есть).
        if sc.get('focus'):
            out.append({'k': 'Фокусировка' + hint, 'v': to_html(sc['focus'])})
        if sc.get('cantrips') or заговоров:
            out.append({'k': 'Заговоры' + hint, 'v': str(заговоров)})
        # Кто готовит — «Подготовлено X / Y» стол считает сам (`spells.prepare`); у
        # волшебника — сколько в книге.
        if sc.get('prepare') != 'prepared':
            # по таблице класса (`known`): арканум, домен и прочее сверх неё — не в счёт
            out.append({'k': 'Известные заклинания' + hint, 'v': str(sum(
                1 for x in свои if any(e['known'] for e in self.известные[x])
                and int(self.refs.records[x].get('spell_level') or 0)))})
        elif sc.get('spellbook'):
            out.append({'k': 'В книге' + hint, 'v': str(len(self.книга))})
        return out

    def _caster_classes(self):
        """[(класс, запись, `spellcasting`)] заклинательств классов героя по порядку взятия (`колдовство`)."""
        return [(self.record_class(rid), rid, sc) for rid, sc, _с in self.колдовство]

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

    def _own_class_spell(self, откуда, rid):
        """
        Источник `откуда` — заклинание класса умения `rid` (запись класса или подкласса героя-заклинателя: заклинательство,
        всегда подготовленные домена), а не расы, черты или другого класса героя.
        """
        cls = self.record_class(откуда)
        return cls is not None and self._class_ability(cls) is not None and cls == self.record_class(rid)

    def _item_ability(self):
        """
        Базовая характеристика заклинаний вещи без своих СЛ и атаки у героя с заклинательством класса — наибольший
        модификатор из характеристик заклинательств героя, при равенстве — первая по порядку (`best_ability`);
        заклинательства нет — None.
        """
        return best_ability([sc['ability'] for _c, _rid, sc in self._caster_classes()], self._мод())

    def _row_class(self, откуда):
        """
        Класс, в чьей строке «Заклинательства» числа источника `откуда` без своей строки (`_own_number_row`): источник
        класса-заклинателя героя — его класс; особенность и вещь — первый класс с той же характеристикой
        (`_хар_заклинания`); прочие (запись без класса героя) — первый класс.
        """
        cls = self.record_class(откуда)
        if откуда not in self.врождённые and self._class_ability(cls) is not None:
            return cls
        return self._ability_class(self._хар_заклинания(откуда)) or self._caster_classes()[0][0]

    def _item_number_rows(self, мод, мб, подписи):
        """
        Свои строки «Заклинательства» вещей-источников, чьи числа не те, что у класса (`_own_number_row`): «Волшебная
        палочка огненных шаров — СЛ 15, атака +7». Поля для боя — `dc`, `attackMod` всегда, `ability` — если у героя
        есть характеристика заклинаний (без неё +0 — поля нет); `of` — вещь.
        """
        out = []
        for rid in self.item_spells:
            if not self._own_number_row(rid):
                continue
            a, dc, attack = self._source_numbers(rid, мод, мб)
            ability_words = '%s %s, ' % (подписи[a], знак(мод[a])) if a else ''
            out.append(dict({'k': self._чьё_заклинание(rid), 'v': '%sСЛ %d, атака %s' % (ability_words, dc, знак(attack)), 'dc': dc,
                             'attackMod': знак(attack), 'of': [rid]}, **({'ability': a} if a else {})))
        return out

    def _own_number_row(self, откуда):
        """
        У источника `откуда` своя строка «Заклинательства» и свои числа в карточке: особенность со своей
        характеристикой (`_не_от_класса`); вещь — без заклинательства класса у героя, со своими СЛ или атакой
        (`build.spells.dc`, `attack`) или когда бонус вещи только классу (`spell_bonus.classes`) делает числа класса
        другими. Иначе её заклинания — в строке класса с её характеристикой (`_item_ability`, `_row_class`).
        """
        if откуда not in self.item_spells:
            return bool(self._не_от_класса(откуда))
        sp = self.врождённые[откуда]
        if not self.колдовство or 'dc' in sp or 'attack' in sp:
            return True
        class_id = self._ability_class(self._item_ability())
        return any(self._от_вещей(x, None) != self._от_вещей(x, class_id) for x in ('attack', 'dc_bonus'))

    def _spell_sources(self):
        """Все источники заклинаний героя по порядку: заклинательство класса, давшие известные, всегда подготовленные,
        книга, способы особенностей — для `of` строки «Заклинательства» класса."""
        out = []
        for s in [r for r, _sc, _с in self.колдовство] + [v['from'] for vs in self.известные.values() for v in vs] \
                + [r for rs in self.всегда.values() for r in rs] + list(self.книга.values()) + [r for r, _y, _п in self.способы]:
            if s not in out:
                out.append(s)
        return out

    def _поля_чисел(self, a, мод, мб, класс=None):
        """
        Поля чисел заклинаний для боя у строки «Заклинательства» (шаг 9.4): `ability` — код
        базовой характеристики, `dc` — СЛ числом, `attackMod` — атака заклинанием знаковой строкой
        (как `saveMod`); с бонусами вещей к заклинаниям класса `класс`.
        """
        dc, атака = self._числа(a, мод, мб, класс)
        return {'ability': a, 'dc': dc, 'attackMod': знак(атака)}

    def _основа_сл(self):
        """Основа СЛ спасброска от заклинаний — `build.save_dc.base` правила `SPELL_DC` (PHB: 8); нет — `RefError`."""
        return self.refs.field(SPELL_DC, 'build.save_dc', ('base',))['base']

    def _атака_по_сл(self, сл):
        """
        Атака заклинанием по своей СЛ вещи `сл` — правило `spell.dc` обратно (`_основа_сл`, как `_числа` вперёд):
        СЛ − основа и бонусы вещей ко всем атакам заклинаниями (`_от_вещей('attack')`: «Волшебная палочка боевого
        мага»). «Демономикон Иггвилв», СЛ 20 — атака +12.
        """
        return сл - self._основа_сл() + self._сумма_от_вещей('attack', None)

    def _формула_сл(self, rid, dc):
        """
        Формула СЛ умения `rid` (`build.save_dc` `dc`) для `_число` — одна для табло и скобок у умения: с бонусом
        мастерства; `spell_ability` — базовая характеристика заклинаний записи (`_хар_особенности`: у Телекинетика —
        увеличенная чертой) вместо `abilities`; у записи без заклинаний (`build.spells`) — `RefError` с её id.
        """
        сл = dict(dc, proficiency=True)
        if сл.get('spell_ability'):
            if rid not in self.врождённые:
                raise RefError('у записи «%s» save_dc.spell_ability, а своих заклинаний (build.spells) нет' % rid)
            сл['abilities'] = [self._хар_особенности(rid)]
        return сл

    def _сл_умения(self, rid, мод, мб):
        """
        СЛ умения `rid` при его строке (`build.save_dc`) числом: у умения со своей костью (дыхание) и с `in_feature`
        («Пугающее присутствие»), с уровня персонажа `level` (эффекты «Фейского шага» эладрина — с 3-го); прочие — в
        табло. Одно число у названия строки («(СЛ 14)», `sheet._с_костью`) и поля `dc` строки умения — его читает бой
        (`dmlib.commands.savedamage._sheet_dc`). Нет — None.
        """
        dc = self.refs.build(rid).get('save_dc')
        if dc and (self._кость(rid) or dc.get('in_feature')) and dc.get('level', 1) <= self.sheet_axis_level(rid):
            return self._число(self._формула_сл(rid, dc), мод, мб, rid)
        return None

    def _хар_особенности(self, rid):
        """
        Базовая характеристика заклинаний особенности (`build.spells`): своя, увеличенная
        чертой (`ability_from` на выбор характеристики: Телепат) или класса, выбранного черте
        (`ability_from` на выбор класса: «Посвящённый в магию» жреца — Мудрость).
        """
        sp = self.врождённые[rid]
        if sp.get('ability'):
            return sp['ability']
        кл = self._заклинатель(self.класс_черты.get(rid) or '')
        return кл[1]['ability'] if кл else 'int'

    def _не_от_класса(self, откуда):
        """
        Характеристика заклинаний особенности (`build.spells`), если она не та, что у
        заклинательства класса, класса-заклинателя нет или бонус вещи только классу
        (`spell_bonus.classes`) делает её числа другими; иначе None. Только у такой
        особенности своя строка «Заклинательства» и свои атака и СЛ в карточке (слово игрока:
        с той же характеристикой числа те же, что у класса), а у заклинания при классе-заклинателе
        — метка «от МДР».
        """
        if откуда not in self.врождённые or откуда in self.item_spells:
            return None
        a = self._хар_особенности(откуда)
        класса = self._ability_class(a)
        if класса is None:
            return a
        # с той же характеристикой, что у класса героя (первого такого, `_ability_class`), — своя строка, только если
        # бонус вещи только классу (`spell_bonus.classes`) делает числа другими: иначе бой взял бы числа класса
        своё = self._класс_источника(откуда)
        return a if any(self._от_вещей(x, своё) != self._от_вещей(x, класса) for x in ('attack', 'dc_bonus')) else None

    def _хар_заклинания(self, откуда):
        """
        Базовая характеристика заклинания из этого источника: особенности — своя; источника класса-заклинателя героя —
        его класса (PHB, гл. 6, мультикласс); вещи — наибольшая из характеристик заклинательств героя
        (`_item_ability`), без заклинательства класса — None (+0, `_числа`); прочего (запись без класса героя) — первого
        заклинательства.
        """
        if откуда in self.врождённые and откуда not in self.item_spells:
            return self._хар_особенности(откуда)
        if откуда in self.item_spells:
            return self._item_ability()
        if self.колдовство:
            return self._class_ability(self.record_class(откуда)) or self.колдовство[0][1]['ability']
        return 'int'

    def _чьё_заклинание(self, rid):
        """
        Источник заклинания в листе: «Тайны магии», «Дьявольское наследие (тифлинг)»; вещь — её название в листе
        («Посох деда»: им её зовёт `dm char item`); заклинательство класса у героя двух заклинателей и больше — с классом
        («Использование заклинаний (Жрец)»: способ ячейкой класса бой называет `--from "Жрец"`).
        """
        if rid in self.item_spells:
            return self.item_spells[rid]['title']
        rec = self.refs.records.get(rid) or {}
        if rec.get('race'):
            return '%s (%s)' % (self.refs.title(rid), rec['race'].lower())
        if len(self.колдовство) > 1 and rid in [r for r, _sc, _с in self.колдовство]:
            return '%s (%s)' % (self.refs.title(rid), self.refs.title(self.record_class(rid)))
        return self.refs.title(rid)

    def _потолок(self, ф, мод, мб, rid):
        """
        Потолок цены заклинания `build.spend_max` записи `rid`: ступень на уровне записи (`sheet_axis_level`) или число по
        формуле — как «всего» у ресурса.
        """
        return на_уровне(ф.get('progression'), self.sheet_axis_level(rid)).get('total', self._число(ф, мод, мб, rid))
