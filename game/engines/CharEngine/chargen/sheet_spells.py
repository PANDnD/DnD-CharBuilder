# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: строки заклинательства, карточки заклинаний по
уровням, их боевые свойства, дистанция и урон.
"""
import re

from .common import знак, ключ, на_уровне
from .damage import spell_line, spell_parts
from .dice import add_dice
from .abilities import подписи_характеристик, спасброски
from .shown import field_text, key_label, refs_readers
from .refs import RefError, cost_types, cost_words, costs
from .upcast import at_slot, concentration_at, growth_words, part_at
from .spellrange import spell_range
from .gearrow import inactive_words
from .slots import item_charges
from .spellways import way_fields
from .sheet_html import to_html

# Книжная строка времени накладывания пишет затрату-действие числом и подписью затраты словаря: «1 действие»,
# «1 бонусное действие»; у реакции после неё — повод: «1 реакция, совершаемая вами, когда…». Хозяин — этот модуль:
# его берёт сверка разработки `casting_time` ↔ `mech.cost` (`check_spell_fields.py`).
BOOK_COST = '1 %s'
BOOK_REACTION = BOOK_COST + ', '
# Затраты, которые лист метит «⚡» (легенда стола: «⚡ реакция или бонусное действие»).
FAST_COSTS = ('bonus', 'reaction')
# Компоненты заклинания: буква книжной строки `components.raw` и флаг записи, в порядке книги («В, С, М (…)»).
# Хозяин — этот модуль: метки листа и сверка разработки `raw` ↔ флаги (`check_spell_fields.py`).
COMPONENT_LETTERS = (('В', 'verbal'), ('С', 'somatic'), ('М', 'material'))
# Книжная длительность заклинания с концентрацией начинается с этого слова; метка `conc` листа — его сокращение.
# Хозяин — этот модуль: его берёт сверка разработки `concentration` ↔ `duration` (`check_spell_fields.py`).
CONCENTRATION = 'Концентрация'
# Подпись строки «Заклинательства» с числами заклинательства класса. Хозяин — этот модуль: по ней бой берёт числа
# заклинания, чей источник не назван (`engine/dmlib/sheetfight.spell_numbers`).
CLASS_ROW = 'Характеристика'
# Правило СЛ спасброска от заклинаний (PHB, гл. 10): основа — `build.save_dc.base` этой записи (8 + мастерство +
# модификатор базовой характеристики); атака заклинанием — та же формула без основы.
SPELL_DC = 'spell.dc'


def conc_label(rec):
    """
    Метка концентрации карточки заклинания (`conc` листа): нужна ли концентрация, решает форма длительности
    (`upcast.concentration_at` без ячейки; лист показывает заклинание на его уровне — основа формы), текст —
    книжная строка `duration` с «Конц.» вместо `CONCENTRATION`: «Конц., вплоть до 1 минуты». Без концентрации — None.
    """
    if not concentration_at(rec, None):
        return None
    return re.sub('^' + CONCENTRATION, 'Конц.', rec.get('duration') or '')


def spell_mod(mods, a):
    """
    Модификатор базовой характеристики заклинаний `a` из модификаторов героя `mods`; характеристики нет (вещь у героя
    без заклинательства: `ЛистЗаклинаний._хар_заклинания`) — 0. Одно правило у СЛ и атаки, урона и лечения.
    """
    return mods[a] if a else 0


class ЛистЗаклинаний:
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
        if self.колдовство:
            rid, sc, _с = self.колдовство[0]
            a = sc['ability']
            класс = self._класс_источника(rid)
            dc, атака = self._числа(a, мод, мб, класс)
            свои = [x for x, v in self.известные.items() if any(e['from'] not in self.врождённые for e in v)]
            заговоров = sum(1 for x in свои if not int(self.refs.records[x].get('spell_level') or 0))
            строки += [{'k': CLASS_ROW, 'v': '%s %s' % (подписи[a], знак(мод[a])),
                        **self._поля_чисел(a, мод, мб, класс)},
                       # число полное, вклад вещей — окном (`sheet_hints`)
                       {'k': 'СЛ спасброска', 'v': str(dc), **self._окно_заклинаний(dc, 'dc_bonus', класс)},
                       {'k': 'Атака заклинанием', 'v': знак(атака),
                        **self._окно_заклинаний(атака, 'attack', класс, знак)}]
            # Фокусировки у следопыта нет, заговоров у паладина и следопыта — нет и строки
            # (заговор черты — есть).
            if sc.get('focus'):
                строки.append({'k': 'Фокусировка', 'v': to_html(sc['focus'])})
            if sc.get('cantrips') or заговоров:
                строки.append({'k': 'Заговоры', 'v': str(заговоров)})
            # Кто готовит — «Подготовлено X / Y» стол считает сам (`spells.prepare`); у
            # волшебника — сколько в книге.
            if sc.get('prepare') != 'prepared':
                # по таблице класса (`known`): арканум, домен и прочее сверх неё — не в счёт
                строки.append({'k': 'Известные заклинания', 'v': str(sum(
                    1 for x in свои if any(e['known'] for e in self.известные[x]) and int(self.refs.records[x].get('spell_level') or 0)))})
            elif sc.get('spellbook'):
                строки.append({'k': 'В книге', 'v': str(len(self.книга))})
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
        if self.колдовство:
            строки[0]['of'] = [s for s in self._spell_sources() if not self._own_number_row(s)]
        return строки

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
        другими. Иначе её заклинания — в строке класса.
        """
        if откуда not in self.item_spells:
            return bool(self._не_от_класса(откуда))
        sp = self.врождённые[откуда]
        if not self.колдовство or 'dc' in sp or 'attack' in sp:
            return True
        class_id = self._класс_источника(self.колдовство[0][0])
        return any(self._от_вещей(x, None) != self._от_вещей(x, class_id) for x in ('attack', 'dc_bonus'))

    def _spell_sources(self):
        """Все источники заклинаний героя по порядку: заклинательство класса, давшие известные, всегда подготовленные,
        книга, способы особенностей — для `of` строки «Заклинательства» класса."""
        out = []
        for s in [r for r, _sc, _с in self.колдовство] + [v['from'] for vs in self.известные.values() for v in vs] \
                + list(self.всегда.values()) + list(self.книга.values()) + [r for r, _y, _п in self.способы]:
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

    def _сл_умения(self, rid, уровень, мод, мб):
        """
        СЛ умения `rid` при его строке (`build.save_dc`) числом: у умения со своей костью (дыхание) и с `in_feature`
        («Пугающее присутствие»), с уровня персонажа `level` (эффекты «Фейского шага» эладрина — с 3-го); прочие — в
        табло. Одно число у названия строки («(СЛ 14)», `sheet._с_костью`) и поля `dc` строки умения — его читает бой
        (`dmlib.commands.savedamage._sheet_dc`). Нет — None.
        """
        dc = self.refs.build(rid).get('save_dc')
        if dc and (self._кость(rid, уровень) or dc.get('in_feature')) and dc.get('level', 1) <= self.ур_героя:
            return self._число(self._формула_сл(rid, dc), мод, мб)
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
        if not self.колдовство or a != self.колдовство[0][1]['ability']:
            return a
        # с той же характеристикой — своя строка, только если бонус вещи только классу
        # (`spell_bonus.classes`) делает числа другими: иначе бой взял бы числа класса
        своё, класса = self._класс_источника(откуда), self._класс_источника(self.колдовство[0][0])
        return a if any(self._от_вещей(x, своё) != self._от_вещей(x, класса) for x in ('attack', 'dc_bonus')) else None

    def _боевое(self, x, откуда, мод, мб, уровень):
        """
        Боевые свойства заклинания — одни и те же для карточки во вкладке «Заклинания» и для
        строки атаки заговора; карточка и строка только по-разному их показывают.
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
        — к любому заговору жреца, PHB), не у заговоров особенностей (раса, черта).
        """
        rec = self.refs.records[x]
        m = rec.get('mech') or {}
        st = m.get('strike') or {}
        a, dc, атака = self._source_numbers(откуда, мод, мб)
        уровень_закл = int(rec.get('spell_level') or 0)
        out = {'ability': a, 'attack': st.get('attack'), 'weapon': st.get('weapon'), 'bonus': атака,
               'save': st.get('save'),
               'dc': dc, 'half': bool(st.get('half')),
               'reach': self._дистанция(rec, st['range']) if st.get('range') else None,
               'range': self._дистанция(rec, x=x), 'damage': '', 'parts': []}
        if m.get('deals'):
            ячейка = self._ячейка(x, rec, откуда)
            заговор_класса = not уровень_закл and откуда not in self.врождённые and bool(self.колдовство) \
                and self.колдовство[0][1]['list'] in self.к_заговорам
            с_мод = x in self.мод_урона or заговор_класса
            deals = [dict(d, mod=True) for d in m['deals']] if с_мод else m['deals']
            lookup = self.refs.records.get
            out['parts'] = spell_parts(lookup, deals, spell_mod(мод, a), уровень, ячейка, уровень_закл)
            out['damage'] = spell_line(lookup, out['parts'], ячейка) + self._к_урону(rec, мод, откуда)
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

    def _бросок(self, б, откуда, число=None):
        """
        Как заклинание достаёт цель (`mech.strike`) — свойствами карточки: «Атака:
        дальнобойная», «Атака: оружием, рукопашная» (заговор-клинок: бросок — оружия, число — в его
        строке атаки), «Спасбросок: Ловкости, при успехе половина урона». Число (атака, СЛ) —
        только если не то, что в заголовке «Заклинательство» (слово игрока): у заклинаний
        особенности (раса, черта) со своей характеристикой или у героя без заклинательства
        класса; `число=True` — с числом в любом случае (блок источника, у которого строка чисел своя). `б` — `_боевое`.
        """
        число = self._own_number_row(откуда) if число is None else число
        out = []
        if б['weapon']:
            out.append(('Атака', 'оружием, ' + self.refs.label('strike', ['weapon'], б['weapon'], field='mech')))
        if б['attack']:
            v = self.refs.label('strike', ['attack'], б['attack'], field='mech')
            if число:
                v += ', ' + знак(б['bonus'])
            if б['reach']:
                v += ', до ' + б['reach']
            if б['half'] and not б['save']:
                v += ', при промахе половина урона'
            out.append(('Атака', v))
        if б['save']:
            out.append(('Спасбросок', спасброски(self.refs, б['save'], dc=б['dc'] if число else None, half=б['half'])))
        return out

    def _дистанция(self, rec, d=None, x=None):
        """
        Дистанция заклинания `x` с умениями героя (`build.spell_range`) — текстом: правило — `spellrange.spell_range`
        (одно на лист и бой), здесь только показ. «Меткие заклинания» — «240 футов (Меткие заклинания)»; своя
        дистанция умения без числа — подписью формы `distance`; умения дистанцию не меняют или она не числом —
        книжная `range` как есть («1 миля», «На себя (30-футовый радиус)»). `d` — дистанция атаки (`mech.strike.range`,
        футы числом), если она не дистанция заклинания.
        """
        дист, кто = spell_range(rec, self.дистанция, x, d)
        if дист is None:
            return rec.get('range') or '—'
        if isinstance(дист, str):
            return self.refs.label('spell_range', ['range'], дист)
        return '%d футов' % дист + (' (%s)' % ', '.join(self.refs.title(rid) for rid in кто) if кто else '')

    def _хар_заклинания(self, откуда):
        """
        Базовая характеристика заклинания из этого источника: особенности — своя, иначе класса; у вещи — класса, а без
        заклинательства класса — None (+0, `_числа`).
        """
        if откуда in self.врождённые and откуда not in self.item_spells:
            return self._хар_особенности(откуда)
        if self.колдовство:
            return self.колдовство[0][1]['ability']
        return None if откуда in self.item_spells else 'int'

    def _чьё_заклинание(self, rid):
        """
        Источник заклинания в листе: «Тайны магии», «Дьявольское наследие (тифлинг)»; вещь — её название в листе
        («Посох деда»: им её зовёт `dm char item`).
        """
        if rid in self.item_spells:
            return self.item_spells[rid]['title']
        rec = self.refs.records.get(rid) or {}
        return '%s (%s)' % (self.refs.title(rid), rec['race'].lower()) if rec.get('race') else self.refs.title(rid)

    def _доступные(self):
        """
        {заклинание: источник} — всё, что герой может наложить или подготовить: известные;
        у того, кто готовит, — ещё весь список класса доступных уровней (жрец) или книга
        (волшебник); всегда подготовленные — с их источником (домен, фирменное). Вещь (`item_spells`) —
        источник, только когда другого нет: известное от вещи, что есть в списке или книге готовящего, — от класса
        (его числа и метки у карточки; вещь — своим способом в `casts`).
        """
        откуда = {x: self._main_source(x)['from'] for x in self.известные}

        def class_source(x, src):
            if откуда.get(x) is None or откуда[x] in self.item_spells:
                откуда[x] = src
        if self.колдовство and self.колдовство[0][1].get('prepare') == 'prepared':
            rid, sc, _с = self.колдовство[0]
            if sc.get('spellbook'):
                for x, src in self.книга.items():
                    class_source(x, src)
            else:
                for x in self._preparable(sc):
                    class_source(x, rid)
        откуда.update(self.всегда)
        return откуда

    def _по_уровням(self, ячейки, мод, уровень, rows):
        """
        Карточки уровней блока «Заклинания»: доступные заклинания и каждый уровень ячеек. У
        того, кто готовит, у заклинания, которое класс может подготовить (`_preparable`: из книги или
        списка, 1-го уровня и выше, для которых есть ячейки), от какого источника оно ни было бы (раса,
        черта), — `prepared` (подготовлено ли; стол рисует неподготовленные плотным блоком ниже) и `always`
        у всегда подготовленных: они не в счёт подготовленных. `rows` — строки «Заклинательства» (`_заклинательство`).
        """
        откуда = self._доступные()
        готовит = bool(self.колдовство) and self.колдовство[0][1].get('prepare') == 'prepared'
        preparable = set(self._preparable(self.колдовство[0][1])) if готовит else set()
        по = {}
        for x in откуда:
            по.setdefault(int(self.refs.records[x].get('spell_level') or 0), []).append(x)
        усиление = key_label(self.refs.fields['spells'], 'higher_levels', self.refs.records.get)
        усиление = усиление[:1].upper() + усиление[1:]
        out = []
        for n in sorted(set(range(1, len([k for k in ячейки if k]) + 1)) | set(по)):
            lv = {'level': n, 'title': 'Заговоры (0 ур.)'} if n == 0 else {'level': n}
            lv['spells'] = []
            for x in sorted(по.get(n, []), key=lambda x: ключ(self.refs.title(x))):
                s = self._заклинание(x, мод, уровень, усиление, откуда[x], preparable, rows)
                if готовит and n > 0 and (x in preparable or x in self.всегда):
                    s['prepared'] = x in self.всегда or x in self.подготовлено
                    if x in self.всегда:
                        s['always'] = True
                lv['spells'].append(s)
            out.append(lv)
        return out

    def _заклинание(self, x, мод, уровень, усиление, откуда, preparable, rows):
        """
        Заклинание в листе: время (`_cast_label`), компоненты и концентрация — метками; на виду (`props`) —
        когда (у реакции, `_reaction_when`), дистанция, длительность, материал (`_material`), урон и
        лечение; описание и «На больших уровнях» (`усиление` — подпись ключа `higher_levels`, одна на
        лист) — `text`, стол прячет его под «текст»; таблицы записи — `tables`. `откуда` — источник:
        не заклинательство класса — меткой («Тайны магии», «Домен жизни»); оно же — `of` карточки: по нему бой находит
        строку чисел «Заклинательства», когда способ не назван (заговор, обычный путь). `preparable` — что класс может
        подготовить (`_preparable`): у них способ ячейкой класса есть всегда (`_от_класса`).
        Компоненты, дистанция и материал — по способу (`_way_view`): «На себя» и без компонентов у «Дуэргарской
        магии», без «М» за ци у «Техники тени». У заклинания с двумя и более источниками (`_card_sources`: «Адское
        возмездие» тифлинга-колдуна — от расы и от класса) — `blocks`, по блоку на источник (`_block`): что у
        источников расходится — наложение и восстановление, метка времени, компоненты, дистанция и материал по его
        способу, урон и лечение на его ячейке, «Цели» (`_targets_props`), если у источников расходятся, числа
        (характеристика, СЛ, атака — из строки «Заклинательства» источника по `of`, `rows`), если строки у источников
        разные; общее (то, в чём способы всех источников сходятся, длительность, «Цели», одинаковые у всех источников,
        текст, `casts`) — у карточки один раз; метка времени карточки — затраты всех
        источников через «или».
        """
        rec = self.refs.records[x]
        способы = self._способы(x, rec, откуда, мод, уровень, preparable)
        sources = self._card_sources(x, откуда, способы)
        б = self._боевое(x, откуда, мод, self._мб(), уровень)
        when = self._reaction_when(rec)
        if len(sources) < 2:
            # как накладывается не по-обычному (`_как_накладывать`): «как заклинание 2 уровня, один
            # раз без ячейки, восстановление — длинный отдых» у тифлинга, «только ритуалом, из
            # ритуальной книги» у черты, «за 2 ци, без ячейки» у техники тени
            как = self._как(x)
            common = self._way_view(rec, как, б)
            cast = self._cast_label(self._way_costs(rec, как))
            props = self._casting_props(как, откуда, способы) + ([('Реакция', when)] if when else []) \
                + self._бросок(б, откуда)
            tail = self._targets_props(x, rec, откуда) + self._damage_props(x, rec, б, откуда, мод)
            source_tags, blocks = self._source_tags(откуда), []
        else:
            ways = {s: self._source_way(x, s) for s in sources}
            fights = {s: self._боевое(x, s, мод, self._мб(), уровень) for s in sources}
            views = {s: self._way_view(rec, ways[s], fights[s]) for s in sources}
            common = self._common_view(list(views.values()))
            cast = self._cast_label(self._union([self._way_costs(rec, ways[s]) for s in sources]))
            numbers = {s: self._row_numbers(s, rows) for s in sources}
            differ = any(n != numbers[sources[0]] for n in numbers.values())
            props = ([('Реакция', when)] if when else []) + ([] if differ else self._бросок(б, откуда))
            targets = {s: self._targets_props(x, rec, s) for s in sources}
            одни_цели = all(t == targets[sources[0]] for t in targets.values())
            tail, source_tags = targets[sources[0]] if одни_цели else [], []
            blocks = [self._block(x, rec, s, мод, способы, numbers[s] if differ else None, ways[s], fights[s],
                                  self._view_props(views[s], common), [] if одни_цели else targets[s])
                      for s in sources]
        tags = common['letters'] + (['Ритуал'] if rec.get('ritual') else []) + source_tags
        if x in self.доп_список and откуда in [r for r, _sc, _с in self.колдовство]:
            # из расширенного списка покровителя
            tags.append(self.refs.title(self.refs.records[self.доп_список[x]].get('subclass') or self.доп_список[x]))
        for r, cs in self.доп_классы:
            # из списка другого класса (божественная душа — жреца), которого нет в своём
            свои = rec.get('classes') or []
            if откуда in [s for s, _sc, _с in self.колдовство] and self.refs.records[r].get('class') not in свои \
                    and set(cs) & set(свои):
                tags.append(self.refs.title(self.refs.records[r].get('subclass') or r))
        props += ([('Дистанция', common['range'])] if common['range'] else []) \
            + [('Длительность', rec.get('duration') or '—')] \
            + ([('Материал', common['material'])] if common['material'] else []) + tail
        текст = to_html(rec.get('text') or '').replace('\n', '<br>')
        if rec.get('higher_levels'):
            текст += '<br><b>%s.</b> %s' % (to_html(усиление),
                                            to_html(rec['higher_levels']))
        out = {'name': self.refs.title(x), 'of': откуда, 'cast': cast, 'tags': tags,
               'props': [{'k': k, 'v': to_html(v)} for k, v in props], 'text': текст}
        if blocks:
            out['blocks'] = blocks
        if способы:
            out['casts'] = способы
        out.update(self.refs.tables_field(x))
        conc = conc_label(rec)
        if conc:
            out['conc'] = conc
        return out

    def _way_view(self, rec, как, б):
        """
        Что показ берёт из способа `как` (`_как_накладывать`: одного источника или всех, `_как`): буквы компонентов
        (без `no_components` способа — практики, «Техника тени»; наложение за ресурс `spend` компонентов само не снимает:
        «Глаза тьмы»; без всех у вещи — DMG, «Заклинания»), дистанцию
        («На себя» у `self_only`: «Дуэргарская магия», «Доспех теней») и материал, если «М» осталась. `б` — `_боевое`.
        """
        c = rec.get('components') or {}
        без = set(как.get('no_components') or [])
        if как.get('item'):
            без |= {t for t, _k in COMPONENT_LETTERS}
        letters = [t for t, k in COMPONENT_LETTERS if c.get(k) and t not in без]
        return {'letters': letters, 'range': 'На себя' if как.get('self_only') else б['range'],
                'material': self._material(rec) if 'М' in letters else None}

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
        «Дистанция» и «Материал»), которых в общем нет.
        """
        letters = [t for t in view['letters'] if t not in common['letters']]
        props = [] if common['range'] else [('Дистанция', view['range'])]
        if view['material'] and not common['material']:
            props.append(('Материал', view['material']))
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

    def _source_tags(self, откуда):
        """
        Метки источника у заклинания: не заклинательство класса — его название («Тайны магии», «Магия дроу
        (дроу)»), не от характеристики класса при классе-заклинателе — «от МДР».
        """
        out = []
        if откуда not in [rid for rid, _sc, _с in self.колдовство]:
            out.append(self._чьё_заклинание(откуда))
        своя = self._не_от_класса(откуда) if self.колдовство else None
        if своя:
            out.append('от ' + подписи_характеристик(self.refs)[своя])
        return out

    def _casting_props(self, как, откуда, способы):
        """
        Свойства «Наложение» источника `откуда` по его способу `как` (`_как_накладывать`): без ячейки сколько угодно
        (с `needs_prepared` — «если подготовлено»), «как заклинание N уровня», раз до отдыха (ячейкой или без, «или
        ячейкой заклинаний» — `or_slot`, если ячейка у героя есть), только ритуалом, за единицы ресурса. Одно место для карточки с одним источником и для блока.
        """
        props = []
        # `or_slot`, и ячейка у героя есть: игрок за столом должен это видеть
        или = ', или ячейкой заклинаний' if как.get('or_slot') and any(
            w['how'] == 'slot' and not w.get('spend') for w in способы) else ''
        if как.get('at_will'):
            # выбор при заклинании класса («Мастерство заклинателя») — только на своём уровне, только подготовленное
            props.append(('Наложение', 'неограниченно, без ячейки' if откуда in self.врождённые
                          else 'на своём уровне без ячейки%s; выше — обычной ячейкой'
                          % (', если подготовлено' if как.get('needs_prepared') else '')))
        if как.get('cast_level') or как.get('resource'):
            props.append(('Наложение', ', '.join(
                (['как заклинание %d уровня' % как['cast_level']] if как.get('cast_level') else []) +
                (['%s %s, восстановление — %s%s' % (
                    self._resource_times(как['resource']), 'ячейкой заклинаний' if как.get('slot') else 'без ячейки',
                    self.refs.label('resource', ['restore'], как['resource']['restore']), или)]
                 if как.get('resource') else []))))
        if как.get('ritual_only'):
            props.append(('Наложение', 'только ритуалом' + (', из ритуальной книги' if как.get('book') else '')))
        if как.get('spend'):
            props.append(('Наложение', 'за %s, без ячейки%s' % (self._way_price_words(как, откуда, способы), или)))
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
        out = [('Наложение', 'сейчас нельзя: ' + inactive_words(way['inactive']))] if way else []
        out += [('Наложение', 'условие: ' + self.refs.if_words(как['if']))] if как.get('if') else []
        return out + ([('Наложение', как['text'])] if как.get('text') else [])

    def _targets_props(self, x, rec, откуда):
        """
        Свойство «Цели» заклинания из источника `откуда` (`mech.targets`; решения чата 2, Б1, шаг 3): на его ячейке
        (`_ячейка`: особенность «как заклинание N уровня») — итог (`upcast.at_slot`), ячейкой героя — с ростом словами
        формы; словами показа словаря (`shown.field_text`: «3», «сколько угодно: да»). Целей у записи нет — [].
        """
        targets = (rec.get('mech') or {}).get('targets')
        if not isinstance(targets, dict):
            return []
        ячейка = self._ячейка(x, rec, откуда)
        value = targets if ячейка is None else at_slot(targets, ячейка, int(rec.get('spell_level') or 0),
                                                       self.refs.records.get)
        return [('Цели', field_text(self.refs.dictionary('mech').get('targets'), value, refs_readers(self.refs)))]

    def _damage_props(self, x, rec, б, откуда, мод):
        """Свойства «Урон» и «Лечение» заклинания из источника `откуда` — на его ячейке (`_ячейка`); `б` — `_боевое`."""
        props = []
        m = rec.get('mech') or {}
        if б['damage']:
            props.append(('Урон', б['damage']))
        if m.get('heals'):
            h = m['heals']
            ячейка = self._ячейка(x, rec, откуда)
            кости = part_at(h, ячейка, int(rec.get('spell_level') or 0), self.refs.records.get)[0]
            s = add_dice(кости, spell_mod(мод, б['ability']) if h.get('mod') else 0)
            рост = growth_words(h, self.refs.records.get, self.refs.records['mech.heals']['keys'])
            props.append(('Лечение', s + (' (%s)' % рост if рост and ячейка is None else '')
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

    def _block(self, x, rec, s, мод, способы, numbers, как, б, own, targets):
        """
        Блок источника `s` карточки с несколькими источниками: {of, title, cast, tags, props}. `как` — способ источника
        (`_source_way`), `б` — его `_боевое`, `own` — его своё против общего карточки (`_view_props`: буквы компонентов,
        дистанция, материал). `cast` — метка времени по способу источника; `tags` — его буквы компонентов и, если строки
        чисел у источников разные (`numbers` — строка источника), «от ХАР»; `props` — его наложение (`_casting_props`:
        «или ячейкой заклинаний» у `or_slot` — по его способам: ячейка черты — его способ рядом с ячейкой класса),
        дистанция и материал, атака и спасбросок с его числами, «Цели» на его ячейке (`targets` — его `_targets_props`,
        [], если у всех источников цели одни: тогда они у карточки), урон и лечение на его ячейке (`_damage_props`).
        """
        letters, view_props = own
        tags, props = list(letters), self._casting_props(как, s, [w for w in способы if w['of'] == s]) + view_props
        if numbers:
            tags += ['от ' + подписи_характеристик(self.refs)[numbers['ability']]] if numbers['ability'] else []
            props += self._бросок(dict(б, bonus=int(numbers['attackMod']), dc=numbers['dc']), s, число=True)
        props += targets + self._damage_props(x, rec, б, s, мод)
        return {'of': s, 'title': self._чьё_заклинание(s), 'cast': self._cast_label(self._way_costs(rec, как)),
                'tags': tags, 'props': [{'k': k, 'v': to_html(v)} for k, v in props]}

    def _потолок(self, ф, мод, мб, уровень):
        """Потолок цены заклинания `build.spend_max`: ступень на уровне или число по формуле — как «всего» у ресурса."""
        return на_уровне(ф.get('progression'), уровень).get('total', self._число(ф, мод, мб))

    def _от_класса(self, x, откуда, preparable):
        """
        Запись, ячейками которой герой накладывает `x` обычным путём, или None: источник без способа, чьё заклинание потом
        дала особенность (`_class_source`), всегда подготовленное, то, что класс может подготовить (`preparable`,
        `_preparable`: подготовлено оно или нет — доступен ли способ, решает бой по флагу `prepared` карточки, одна
        истина); кто не готовит — заклинание класса.
        """
        класс = self._class_source(x)
        if класс:
            return класс
        if not self.колдовство:
            return None
        if x in self.всегда or x in preparable:
            return self.колдовство[0][0]
        своё = self.колдовство[0][1].get('prepare') != 'prepared' and откуда in [r for r, _sc, _с in self.колдовство]
        return откуда if своё else None

    def _способ(self, rid, поля, rec, мод, уровень):
        """
        Способ источника `rid` для боя (`spellways.way_fields`: код `how`, уровень, цена, вторая затрата, условие) и
        прибавки умений героя (`_прибавки`). Вещь (`item_spells`): `how: item`, `title` — её название в листе, цена —
        строками её копий, `inactive` — почему при себе не действует (`items._inactive_reason`). Потолок роста цены без
        своего `spend.max` — посчитанный у героя (`_потолок`: `spend.max_of` или своя запись).
        """
        item = self.item_spells.get(rid)
        out = way_fields(rid, поля, rec, self._чьё_заклинание(rid), item=bool(item),
                         resource=(item or {}).get('resource'), inactive=(item or {}).get('inactive'),
                         ceiling=lambda spend: self._потолок(self.refs.build(spend.get('max_of') or rid)['spend_max'],
                                                             мод, self._мб(), уровень))
        return dict(out, **self._прибавки(rec, мод, rid))

    def _прибавки(self, rec, мод, откуда):
        """
        `damage_note`, `heal_note` способа — готовые прибавки умений к урону и лечению заклинания источника `откуда` (`_к_урону`:
        `class_spells` зависит от источника), без запятой впереди. Число считает лист, бой только печатает их в итоге на ячейке.
        """
        m = rec.get('mech') or {}
        out = {'damage_note': self._к_урону(rec, мод, откуда) if m.get('deals') else '',
               'heal_note': self._к_урону(rec, мод, откуда, лечение=True) if m.get('heals') else ''}
        return {k: v.lstrip(', ') for k, v in out.items() if v}

    def _способы(self, x, rec, откуда, мод, уровень, preparable):
        """
        Поле карточки `casts` — как бой накладывает заклинание `x` и какие у него прибавки умений (`_прибавки`), по записи на
        источник: обычный путь (`_от_класса`) первым — у готовящего класса с пометкой `needs_prepared` (`_needs_prepared`: доступен
        ли он, решает флаг `prepared` карточки; у всегда подготовленного — домен, фирменное — пометки нет), способы особенностей (`_способ`:
        способ без ячейки «Мастерства заклинателя» — тоже с `needs_prepared`, из данных выбора), `or_slot` — ячейкой, если у героя есть ячейка
        этого уровня или выше, и рядом с обычным путём: ячейка черты («Затронутый феями») от подготовки не зависит.
        Ячейка у всех `or_slot` одна и та же — способ ячейкой черты один, первый: иначе вопрос об источнике не имел бы ответа.
        Строится для заклинания карточки: способ забытого источника без самого заклинания сюда не попадёт. Заговорам платить
        нечем и итога на ячейке у них нет — поле только у заговора вещи (`_item_cantrip_ways`); заклинанию без особенности и
        без прибавок (`[]`) поле не нужно: бой считает его обычным.
        """
        n = int(rec.get('spell_level') or 0)
        if not n:
            return self._item_cantrip_ways(x, rec, мод, уровень)

        def ячейка(rid, прибавки):
            out = {'how': 'slot', 'of': rid, 'title': self._чьё_заклинание(rid)}
            if self._needs_prepared(rid) and x not in self.всегда:
                out['needs_prepared'] = True
            return dict(out, **прибавки)

        свои = [(rid, поля) for rid, y, поля in self.способы if y == x]
        класс = self._от_класса(x, откуда, preparable)
        if not свои:
            прибавки = self._прибавки(rec, мод, класс or откуда)
            return [ячейка(класс or откуда, прибавки)] if прибавки else []
        обычный = [ячейка(класс, self._прибавки(rec, мод, класс))] if класс else []
        ячейкой = [ячейка(rid, self._прибавки(rec, мод, rid)) for rid, поля in свои
                   if поля.get('or_slot') and any(self._ячейки(уровень)[n - 1:])]
        return обычный + [self._способ(rid, поля, rec, мод, уровень) for rid, поля in свои] + ячейкой[:1]

    def _item_cantrip_ways(self, x, rec, мод, уровень):
        """
        `casts` заговора `x`, который даёт только вещь (`item_spells`): способ вещи (`_способ`: отказ боя, когда она не
        действует). Даёт и другой источник (класс, раса) — поля нет: заговор и так накладывается без ячейки, вопрос
        `--from` у него был бы лишним. Вещи нет — [].
        """
        if any(v['from'] not in self.item_spells for v in self.известные.get(x) or []):
            return []
        return [self._способ(rid, поля, rec, мод, уровень) for rid, y, поля in self.способы
                if y == x and rid in self.item_spells]

    def _needs_prepared(self, rid):
        """
        Ячейка источника `rid` доступна только подготовленному заклинанию: `rid` — запись готовящего класса без своего способа
        (`_same_source` с его заклинательством). Ячейка черты, расы, воззвания от подготовки не зависит.
        """
        return bool(self.колдовство) and self.колдовство[0][1].get('prepare') == 'prepared' \
            and self._same_source(rid, self.колдовство[0][0])

    def _cast_label(self, cs):
        """
        Метка времени накладывания (`cast`) — по затратам `cs` (`_way_costs`: затраты `mech.cost` записи или своя
        затрата особенности): у затраты `time` — её `time` («10 минут»), у прочих — подпись `mech.cost.type` словаря;
        несколько — через «или» («Действие или 8 часов»), первая буква заглавная; «⚡ » впереди, если среди затрат есть
        бонусное действие или реакция (`FAST_COSTS`). Книжную `casting_time` не читает; затрат нет — пустая метка.
        """
        text = cost_words(cs, lambda key, value: self.refs.label('cost', [key], value, field='mech'))
        return ('⚡ ' if any(c.get('type') in FAST_COSTS for c in cs) else '') + text[:1].upper() + text[1:]

    def _material(self, rec):
        """
        Текст материального компонента — строка «Материал» в `props`: `components.material_text` записи, только при
        `material`; книжную строку `raw` не читает. Нет — None.
        """
        c = rec.get('components') or {}
        return c.get('material_text') if c.get('material') else None

    def _reaction_when(self, rec):
        """
        «Когда» реакции — строка «Реакция» в `props`, только у записи с затратой `reaction` в `mech.cost`. Текст —
        показ: хвост книжной `casting_time` после «1 реакция, » (`BOOK_REACTION` с подписью затраты) и «совершаемая
        (вами),»: «когда вы видите…». Книжная строка не этой формы — None: строки нет, а не книжная строка целиком.
        """
        if 'reaction' not in cost_types(rec.get('mech')):
            return None
        prefix = BOOK_REACTION % self.refs.label('cost', ['type'], 'reaction', field='mech')
        m = re.match(re.escape(prefix) + r'(?:совершаемая(?: вами)?,?\s*)?(.+)', rec.get('casting_time') or '', re.S)
        return m.group(1) if m else None

    def _к_урону(self, rec, мод, откуда, лечение=False):
        """
        Прибавка умений к урону заклинания `rec` (запись, `build.spell_damage`): «, +3 к одному броску
        (Родство со стихией)» — у заклинаний, причиняющих урон огнём, красному предку. Без
        `types` — к урону любого вида (виды — `mech.deals` записи); `dice` вместо характеристики — кость
        («, +1к8 к одному броску (Магическое огнестрельное оружие)»); `heals` — и к лечению (`лечение`:
        строка «Лечение», «Учёный алхимик»); `class_spells` — только у заклинаний класса (`откуда` —
        запись класса или подкласса: заклинательство, всегда подготовленные специальности), не у
        заклинаний расы и черт; `schools` — только у заклинаний этих школ («Усиленное воплощение»).
        """
        out = ''
        классы = {self.refs.records[r].get('class') for r, _sc, _с in self.колдовство}
        свой = (self.refs.records.get(откуда) or {}).get('class') in классы
        deals = (rec.get('mech') or {}).get('deals') or []
        for _rid, пр in self.к_урону:
            if лечение and not пр.get('heals'):
                continue
            if пр.get('schools') and rec.get('school') not in пр['schools']:
                continue
            виды = {d.get('type') for d in deals} | {t for d in deals for t in d.get('types') or []}
            if not лечение and пр.get('types') and not виды & set(пр['types']):
                continue
            if пр.get('class_spells') and not свой:
                continue
            n = '+' + пр['dice'] if пр.get('dice') else знак(мод[пр['ability']])
            out += ', %s к одному броску (%s)' % (n, self.refs.title(пр['of']))
        return out
