# -*- coding: utf-8 -*-
"""
Сборка, раздел «заклинания»: известные, книга, подготовленные, заклинания особенностей,
ячейки и новые заклинания по уровням класса.
"""
from itertools import zip_longest

from .abilities import доля_уровня
from .common import ключ, на_уровне
from .damage import spell_line, spell_parts
from .recipe import COPIED, INNATE_SPELL, RACE_ORDER
from .refs import PACT_SLOT, RefError, costs, pact_table, spell_resource_name
from .upcast import base_level

# Поле рецепта с заклинаниями, переписанными в книгу в игре, и путь записи в нём — начало её ошибки
# (`chargen.spellbook.copy_check`).
COPIED_FIELD = 'spellbook_copied'
COPIED_PATH = COPIED_FIELD + '/%d'

# Поля способа наложения (`_как_накладывать`), с которыми запись класса — свой источник заклинания, а не
# заклинательство класса: ритуалом из книги, раз до отдыха, без ячейки сколько угодно, за ци, как заклинание уровня.
OWN_WAY = ('ritual_only', 'resource', 'at_will', 'spend', 'cast_level')


def уровни_замены(replace, ур, после=0, увеличения=()):
    """
    Уровни класса, на которых можно заменить выбранное прежде (`replace`): `levels` — на этих
    (приёмы — 7, 10, 15), `from` — на каждом, начиная с этого (воззвания — с 3-го, заклинания —
    со 2-го в классе), `asi` — на уровнях `увеличения` («Увеличение характеристик» класса:
    черты TCE); выше `после` (уровня, на котором взята черта) и не выше `ур`.
    """
    if not replace:
        return []
    if replace.get('asi'):
        уровни = увеличения
    elif replace.get('levels'):
        уровни = replace['levels']
    else:
        уровни = range(replace.get('from', 2), ур + 1)
    return [n for n in уровни if после < n <= ур]


def top_circle(slots):
    """Высший круг, для которого в ячейках [1-го круга, 2-го, …] (`_table_slots`) есть хоть одна; нет — 0."""
    return max((i + 1 for i, n in enumerate(slots) if n), default=0)


class Заклинания:
    def _выучить(self, x, rid, known, любой=False):
        """
        `known` — входит в число известных заклинаний класса: его можно заменить. `любой` —
        взято выбором «любой школы» (`any_school`) или заменой такого: заменяется на любое.
        `level` — уровень, на котором выучено: для требований выборов прежних уровней. Источники заклинания —
        списком в порядке получения (`известные[x]`); тот же источник снова — его запись уходит в конец. Главный
        источник — последний (`_main_source`); прежний источник без своего способа наложения — обычный путь
        (`_class_source`): бой накладывает заклинание и его ячейкой. Вещь (`item_spells`) встаёт первой: главным
        источником она бывает, только когда другого нет (её заклинания учатся после всех событий героя, а числа и
        метки заклинания класса — по его главному источнику).
        """
        прежние = [v for v in self.известные.get(x) or [] if v['from'] != rid]
        это = {'from': rid, 'known': known, 'any': любой, 'level': self.ур}
        self.известные[x] = [это] + прежние if rid in self.item_spells else прежние + [это]

    def _main_source(self, x):
        """
        Главный источник известного заклинания `x` — последний из давших его ({from, known, any, level}): его
        читают карточка, счёт известных, замена и требования.
        """
        return self.известные[x][-1]

    def _always_add(self, x, rid, main=False):
        """
        Источник `rid` всегда подготовленного `x` (`всегда`: список источников, у двух классов — оба, [МК-10]); `main` —
        главным, впереди (выбор с `prepared`: фирменное), иначе в конец (`always_prepared` подкласса).
        """
        было = [r for r in self.всегда.get(x) or [] if r != rid]
        self.всегда[x] = [rid] + было if main else было + [rid]

    def _always_classes(self, x):
        """Классы героя, у которых `x` всегда подготовлено (`record_class` источников `всегда`)."""
        return {self.record_class(r) for r in self.всегда.get(x) or ()} - {None}

    def _own_way(self, rid):
        """
        Даёт ли запись `rid` свой способ наложения своих заклинаний (`OWN_WAY` у выбора заклинаний или у
        заклинания `build.spells`): «Книга древних секретов» — ритуалом, «Знак дурного предзнаменования» —
        раз до отдыха.
        """
        b = self.refs.build(rid) if rid in self.refs.records else {}
        части = list(b.get('choices') or []) + list((b.get('spells') or {}).get('spells') or [])
        return any(x.get(k) for x in части for k in OWN_WAY)

    def _same_source(self, a, b):
        """
        Один ли это источник для выбора заклинаний: та же запись или записи одного класса (умения класса и
        подкласса, его заклинательство, «Тайны магии», заговоры гримуара) без своего способа наложения
        (`_own_way`). Запись класса со своим способом («Книга древних секретов»), раса, черта, вещь — каждая
        сама по себе: то же заклинание от них накладывается иначе, и выбор его не прячет, а помечает.
        """
        if a == b:
            return True
        кл = self.refs.records.get(a, {}).get('class')
        return (bool(кл) and кл == self.refs.records.get(b, {}).get('class')
                and not self._own_way(a) and not self._own_way(b))

    def _own_spells(self, rid):
        """
        Известные заклинания, которые уже даёт источник `rid` (`_same_source`), — их его выбор не предлагает.
        Заклинание другого источника (раса, черта, вещь) остаётся среди вариантов с пометкой `known_from` (`выбор`).
        """
        return [x for x, v in self.известные.items() if any(self._same_source(e['from'], rid) for e in v)]

    def _forget_source(self, x, rid):
        """Снимает источник `rid` у известного заклинания `x`; заклинание уходит, когда источников не осталось."""
        осталось = [v for v in self.известные.get(x) or [] if v['from'] != rid]
        if осталось:
            self.известные[x] = осталось
        else:
            self.известные.pop(x, None)

    def _class_source(self, x):
        """
        Источник, ячейками которого заклинание `x` накладывается обычным путём, хотя главный — другой, или None:
        первый прежний источник без своего способа наложения `x`, после которого пришёл источник другой записи
        вне известных класса (не `known`) — «Адское возмездие» колдуна, которое потом дала раса.
        """
        класс, прежний = None, None
        for v in self.известные.get(x) or []:
            if not класс and прежний and прежний != v['from'] and not v['known'] and \
                    not any(r == прежний and y == x for r, y, _поля in self.способы):
                класс = прежний
            прежний = v['from']
        return класс

    def _врождённые(self, rid, sp):
        """
        Заклинания особенности (`build.spells`: «Дьявольское наследие»): вне известных класса; «раз в
        отдых» — ресурсом листа с названием заклинания и источником в скобках (`_имя_ресурса`). Заклинание
        на выбор (заговор высшего эльфа) — выбором этой же записи. `level` заклинания — в оси записи: уровень
        класса у умения класса («Тьма» «Глаз тьмы» — с 3-го уровня чародея, `axis_level`), уровень героя у расы,
        черты, вещи. Выше уровня записи сейчас (`self.ур` в её оси) — событием на уровне героя, где она его
        достигает (`INNATE_SPELL`, раньше событий класса), выше итогового — не даётся. Внутри поздней
        особенности заклинание наступает на большем из уровней особенности и своего («Невидимость»
        дуэргара — на 5-м). Событие несёт эту выдачу (`grant` — своя копия `sp` в `врождённые`): особенность,
        забытая к его уровню или забытая и взятая снова, по прежней выдаче заклинания не даёт.
        """
        self.врождённые[rid] = sp = dict(sp)
        final, now = self.sheet_axis_level(rid), self.axis_level(rid, self.ур)
        for x in sp.get('spells') or []:
            своё = x.get('level') or 1
            if своё > final:
                continue
            if своё > now:
                self._push_event(self.hero_level_of(rid, своё), RACE_ORDER, INNATE_SPELL, rid,
                                 extra={'spell': x, 'grant': sp})
                continue
            self._innate_spell(rid, x)

    def _innate_spell(self, rid, x):
        """
        Заклинание `x` (запись `build.spells.spells[]`) особенности `rid` на уровне `self.ур`: известное,
        ресурс и способ наложения. У заклинания `no_components` — без этих компонентов (псионика гитов —
        без «М», «Телепат» — без всех), `self_only` — только на себя («Дуэргарская магия»), `if_unknown` —
        только если к этому уровню ещё не известно («Малая иллюзия» Техники тени): известное остаётся
        своему источнику; `if` — условие наложения (свет, цель: проверяет мастер), `text` — что ещё («вдвое большая
        площадь»): у заклинаний вещи. Ресурс заклинания вещи («Лира строительства» — каждое раз до рассвета) заводят
        строки её копий (`items._item_part_resources`), способ платит строкой действующей копии
        (`items._item_spell_source`); строки нет (запас при находке по видам: этого вида бусин у вещи нет, `ref.stock`) — нет и заклинания, и способа.
        Вещь, чьё заклинание платит зарядами с запасом при находке, а их нет (запас не задан или 0: «Клинок удачи» с
        1к4 − 1 = 0), источником не становится (`items._item_spell_sources`) — сюда не доходит.
        """
        if x.get('if_unknown') and x['spell'] in self.известные:
            return
        item, res = self.item_spells.get(rid), x.get('resource')
        if res and item and res['id'] not in item['spell_resources']:
            return
        self._выучить(x['spell'], rid, False)
        if res and item:
            res = dict(res, id=item['spell_resources'][res['id']])
        elif res:
            self.ресурсы.append((rid, dict(res, name=self._имя_ресурса(x['spell'], rid), total=1)))
        self._как_накладывать(x['spell'], rid, at_will=x.get('at_will'), cast_level=x.get('cast_level'),
                                  slot=x.get('slot'), ritual_only=x.get('ritual_only'), spend=x.get('spend'),
                                  resource=res, no_components=x.get('no_components'),
                                  self_only=x.get('self_only'), or_slot=x.get('or_slot'), cost=x.get('cost'),
                                  text=x.get('text'), item=bool(item), **{'if': x.get('if')})

    def _вместо_известного(self, rid, путь, x):
        """
        `learn_other` («Улучшенная малая иллюзия»): заклинание `x` из `learn` уже известно —
        выбор другого того же уровня из списка класса записи, тоже вне числа известных.
        """
        кл = self._заклинатель(self.refs.records[rid].get('class') or '')
        if not кл:
            return
        ch = self._список_класса(кл[1], title='Вместо известного: ' + self.refs.title(x), pick=1,
                                 spell_level=int(self.refs.records[x].get('spell_level') or 0))
        for y in self.выбор(путь, ch, list(self.известные)) or []:
            self._выучить(y, rid, False)

    def _имя_ресурса(self, x, rid):
        """
        Ресурс «раз до отдыха» заклинания `x` записи `rid` — с источником в скобках, чтобы в листе
        было видно, откуда он: «Огненный шар (Таинственный арканум)», «Порча (Вор пяти судеб)». Формула — одна у листа
        и боя (`refs.spell_resource_name`).
        """
        return spell_resource_name(self.refs.title(x), self.refs.short(rid))

    def _как_накладывать(self, x, rid, **поля):
        """
        Как заклинание `x` источника `rid` накладывается не по-обычному — одно место для особенностей
        (`build.spells`) и выборов (`choices[]`), способ на источник: `at_will` — без ячейки сколько угодно;
        `needs_prepared` — этот способ только у подготовленного («Мастерство заклинателя»: без ячейки, если подготовлено);
        `cast_level` — как заклинание этого уровня; `resource` — один раз до отдыха (`{id, restore}`, id ресурса
        листа), со `slot` — ячейкой заклинаний, иначе без ячейки; `ritual_only` — только ритуалом, с `book`
        — из ритуальной книги; `spend` — за единицы ресурса (ци), без ячейки (компоненты
        те же); `no_components` — без этих компонентов («В», «С», «М»); `self_only` — только
        на себя; `or_slot` — можно и обычной ячейкой; `cost` — своя затрата накладывания; `item` — источник — вещь
        (`item_spells`: способ `item`, без компонентов); `if` — условие наложения, `text` — что ещё. Пустое не
        пишется.
        """
        поля = {k: v for k, v in поля.items() if v}
        if поля:
            self.способы.append((rid, x, поля))

    def _source_way(self, x, rid):
        """Способ заклинания `x` одного источника `rid` (`_как_накладывать`) одним словарём: так его показывает блок."""
        out = {}
        for r, y, поля in self.способы:
            if y == x and r == rid:
                out.update(поля)
        return out

    def _как(self, x):
        """Способы заклинания `x` (`_как_накладывать`) одним словарём: так их показывает карточка."""
        out = {}
        for _rid, y, поля in self.способы:
            if y == x:
                out.update(поля)
        return out

    def common_slots(self, ур):
        """
        Общие ячейки [1 круга, 2-го, …] на уровне героя `ур` (PHB, гл. 6, мультикласс, «Ячейки заклинаний») — у
        заклинателей, взятых к этому уровню, кроме магии договора (`refs.pact_table`: её ячейки — `pact_slots`).
        Заклинатель один — его таблица `slots` на уровне его класса (`axis_level`) с долей `caster_level`
        (`_table_slots`: паладин 5 — как заклинатель 3). Два и больше — уровень заклинателя = сумма долей уровней их
        классов (`multiclass_level`, `доля_уровня`: нет — весь уровень; паладин и следопыт — половина вниз, мистический
        рыцарь и ловкач — треть вниз, изобретатель — половина вверх), ячейки — строка этого уровня общей таблицы:
        таблицы `slots` таких заклинателей (у всех одна — «Мультиклассовый заклинатель»; разные — `RefError`).
        """
        casters = [(rid, sc) for rid, sc, с in self.колдовство
                   if с <= ур and not pact_table(self.refs.build(sc['slots']))]
        if len(casters) < 2:
            return self._table_slots(casters[0][1], self.axis_level(casters[0][0], ур)) if casters else []
        tables = {sc['slots'] for _rid, sc in casters}
        if len(tables) > 1:
            raise RefError('у заклинателей героя разные таблицы ячеек (%s) — общей таблицы мультикласса нет'
                           % ', '.join(sorted(tables)))
        level = sum(доля_уровня(self.refs, self.axis_level(rid, ур), (sc.get('multiclass_level') or {}).get('fraction'))
                    for rid, sc in casters)
        rows = self.refs.build(tables.pop()).get('spell_slots') or []
        return next((x['slots'] for x in rows if x['level'] == level), [])

    def _pact_caster(self, ур):
        """(запись, `spellcasting`) магии договора колдуна (`refs.pact_table`), взятой к уровню героя `ур`, или None."""
        return next(((rid, sc) for rid, sc, с in self.колдовство
                     if с <= ур and pact_table(self.refs.build(sc['slots']))), None)

    def pact_slots(self, ур):
        """
        Ячейки договора колдуна [1 круга, 2-го, …] на уровне героя `ур`: таблица магии договора на уровне колдуна
        (`axis_level`), в общие ячейки не входит (PHB, гл. 6, мультикласс, «Магия договора»). Колдуна нет — [].
        """
        caster = self._pact_caster(ур)
        return self._table_slots(caster[1], self.axis_level(caster[0], ур)) if caster else []

    def hero_slots(self, ур):
        """
        Какие круги ячеек у героя есть на уровне `ур`: [1 круга, 2-го, …] — поэлементно большее из общих
        (`common_slots`) и договора (`pact_slots`). Читают уровни карточек, «или ячейкой» черты и круг записи без класса.
        """
        return [max(a, b) for a, b in zip_longest(self.common_slots(ур), self.pact_slots(ур), fillvalue=0)]

    def _table_slots(self, sc, ур):
        """Ячейки [1 уровня, 2-го, …] таблицы `slots` заклинателя `sc` на уровне класса `ур` (`common_slots`, `pact_slots`)."""
        строки = self.refs.build(sc['slots']).get('spell_slots') or []
        по = доля_уровня(self.refs, ур, (sc.get('caster_level') or {}).get('fraction'))
        return next((x['slots'] for x in строки if x['level'] == по), [])

    def pact_level(self, ур):
        """
        Круг ячеек договора колдуна на уровне героя `ур`: высший круг его ячеек (`pact_slots`); колдуна нет — None.
        """
        return top_circle(self.pact_slots(ур)) or None

    def _class_caster(self, cls, ур=None):
        """
        (запись, `spellcasting`) заклинательства класса героя `cls`, взятого к уровню героя `ур` (None — любое из
        заклинательств героя: числа листа), или None — среди заклинательств героя (`колдовство`); `_заклинатель(класс)`
        ищет его в справочнике, без героя.
        """
        return next(((rid, sc) for rid, sc, с in self.колдовство
                     if (ур is None or с <= ур) and self.record_class(rid) == cls), None)

    def class_circle(self, rid, ур):
        """
        Высший круг заклинаний источника `rid` на уровне героя `ур` (PHB, гл. 6, мультикласс: известные и
        подготовленные — по каждому классу, как будто он один): по таблице ячеек его класса (`_class_caster`) на уровне
        этого класса (`axis_level`), а не по общей таблице ячеек мультикласса. Класс героя без заклинательства к `ур`
        (паладин 1) — 0. Запись без класса героя (`record_class` None: черта, раса, `Плут#multiclass/…`) — высший круг
        ячеек, которые у героя есть (`hero_slots`: общие и договора; PHB — «заклинание уровня, для которого у вас есть
        ячейки»); выборов «доступных уровней» (`castable`) вне записей класса в данных нет.
        """
        cls = self.record_class(rid)
        if cls:
            caster = self._class_caster(cls, ур)
            return top_circle(self._table_slots(caster[1], self.axis_level(caster[0], ур))) if caster else 0
        return top_circle(self.hero_slots(ур))

    def pact_damage_mark(self, rid, ур):
        """
        Пометка у названия умения, чья затрата тратит ячейку договора без заклинания (`mech.cost.slot: pact`:
        «Мистическая кара»): урон частей `mech.deals` на круге ячеек договора героя (`pact_level`) — та же сборка, что
        строка «Урон» заклинания (`damage.spell_parts`, `spell_line`; основа роста — `upcast.base_level`): «+4к8 силовое
        поле к попаданию оружием». Не такое умение или ячеек договора нет — None.
        """
        rec = self.refs.records.get(rid) or {}
        m = rec.get('mech') or {}
        slot = self.pact_level(ур)
        if not (slot and m.get('deals') and any(x.get('slot') == PACT_SLOT for x in costs(m) if isinstance(x, dict))):
            return None
        lookup = self.refs.records.get
        return spell_line(lookup, spell_parts(lookup, m['deals'], 0, 0, slot, base_level(rec)), slot) or None

    def _заклинания(self, ch, rid):
        """
        Заклинания списков `spell_list` уровней `spell_levels` для выбора источника `rid` — заговоры и (или) доступных
        кругов: на текущем уровне по таблице класса источника (`class_circle`); по уровню, потом по имени.
        """
        круг = self.class_circle(rid, self.ур)
        уровни = ch.get('spell_levels') or ['cantrip', 'castable']
        списки = set(ch['spell_list'])
        # списки других классов целиком — к списку класса записи (божественная душа: жреца)
        списки |= {c for r, cs in self.доп_классы if self.refs.records[r].get('class') in ch['spell_list'] for c in cs}
        out = []
        for rid, rec in self.refs.records.items():
            if self.refs.file[rid] != 'spells' or not self.in_spell_lists(rid, rec, списки):
                continue
            # только ритуалы (ритуальная книга), только с броском атаки (Меткие заклинания),
            # только этих школ (мистический рыцарь)
            if (ch.get('ritual') and not rec.get('ritual')) or \
                    (ch.get('attack') and not ((rec.get('mech') or {}).get('strike') or {}).get('attack')) or \
                    (ch.get('schools') and rec.get('school') not in ch['schools']):
                continue
            n = int(rec.get('spell_level') or 0)
            if ch.get('spell_level') is not None:
                # точный уровень (Таинственный арканум — 6-го на 11 уровне), без ячеек
                if n == ch['spell_level']:
                    out.append((n, ключ(rid), rid))
                continue
            if (n == 0 and 'cantrip' in уровни) or (1 <= n <= круг and 'castable' in уровни) or \
                    (n == 1 and 'level1' in уровни):
                out.append((n, ключ(rid), rid))
        return [rid for _n, _k, rid in sorted(out)]

    def in_spell_lists(self, rid, rec, lists):
        """
        Заклинание `rid` (запись `rec`) в списках `lists` (названия списков — классы): `classes` записи или расширенный
        список покровителя (`spell_list_add`) класса из `lists`. Одна проверка у выбора заклинаний (`_заклинания`) и
        свитка (`readable`).
        """
        if rid in self.доп_список and self.refs.records[self.доп_список[rid]].get('class') in lists:
            return True
        return bool(set(lists) & set(rec.get('classes') or []))

    def spell_lists(self):
        """
        Списки заклинаний героя (DMG, «Свиток заклинания» — «в списке заклинаний вашего класса»): классы рецепта по
        шкале (`level_order`: паладин 1 — список паладина и без заклинательства), списки заклинательств
        (`spellcasting.list`: «Волшебник» у мистического рыцаря) и списки других классов целиком
        (`spell_list_add_classes`: божественная душа — весь список жреца). → [названия списков] без повторов.
        """
        out = list(self.level_order) + [sc['list'] for _r, sc, _с in self.колдовство if sc.get('list')]
        out += [c for _r, cs in self.доп_классы for c in cs]
        return list(dict.fromkeys(out))

    def readable(self, rid):
        """
        Свиток заклинания `rid` понятен герою (слово игрока 20.11, [МК-27]: расширенный список): заклинание в списках
        героя (`spell_lists`, `in_spell_lists`: и расширенный список покровителя), всегда подготовлено (домен, клятва,
        круг — `всегда`) или известно от умения класса героя («Тайны магии» барда, «Божественная магия» чародея:
        источник — запись класса героя, `record_class`).
        """
        rec = self.refs.records.get(rid) or {}
        return (self.in_spell_lists(rid, rec, self.spell_lists()) or rid in self.всегда
                or any(self.record_class(v['from']) for v in self.известные.get(rid) or []))

    @staticmethod
    def _список_класса(sc, уровни=('castable',), **ещё):
        """Выбор из списка заклинаний класса (`spellcasting.list`) уровней `уровни` — как `choices[]`."""
        return dict(ещё, spell_list=[sc['list']], spell_levels=list(уровни))

    def _своих_школ(self, sc):
        """
        Выбор известных заклинаний (не заговоров) из списка класса — только школ `schools`, если
        они есть: «Заклинания (воплощение, ограждение)», подписи школ — из словаря (`form.schools`).
        """
        школы = sc.get('schools')
        if not школы:
            return self._список_класса(sc, title='Заклинания')
        return self._список_класса(sc, schools=школы, title='Заклинания (%s)' % ', '.join(
            self.refs.label('spellcasting', ['schools'], x) for x in школы))

    def _заклинатель(self, класс):
        """(умение, `spellcasting`) класса — размечено ли его заклинательство; иначе None."""
        for rid, rec in self.refs.where('classes', {'class': класс}):
            sc = self.refs.build(rid).get('spellcasting')
            if sc:
                return rid, sc
        return None

    def _новые_заклинания(self, at, cls):
        """
        Что заклинательство класса `cls` (`spellcasting` записей этого класса) выбирает на уровне героя `at` — на уровне
        своего класса `ур` (`axis_level`): новые заговоры и
        заклинания — на сколько выросли таблицы (без выбранных умениями с `known` этого класса и уровня — Тайны
        магии), и замену одного известного (`replace`), со второго уровня в классе. Со
        `schools` заклинания — своих школ, а сколько выросла `any_school`, — отдельным выбором
        «любой школы» (`#any_school`); одно заклинание в обоих выборах уровня не предлагается.
        Не предлагается то, что уже даёт класс (`_own_spells`); заклинание расы, черты, вещи — с пометкой. Ключи выборов —
        уровнем класса.
        """
        for rid, sc, granted_at in self.колдовство:
            if at < granted_at or self.record_class(rid) != cls:
                continue
            ур, с = self.axis_level(rid, at), self.axis_level(rid, granted_at)

            def рост(табл):
                return на_уровне(табл, ур).get('count', 0) - (на_уровне(табл, ур - 1).get('count', 0) if ур > с else 0)

            любой = рост(sc.get('any_school'))
            for вид, n, ch in (('cantrips', рост(sc.get('cantrips')), self._список_класса(sc, ['cantrip'], title='Заговоры')),
                               ('spells', рост(sc.get('spells_known')) - self.секреты.get((cls, ур), 0) - любой,
                                self._своих_школ(sc)),
                               ('any_school', любой, self._список_класса(sc, title='Заклинание любой школы'))):
                if n <= 0:
                    continue
                уже = self._own_spells(rid)
                if вид == 'spells':
                    уже += list(self.выборы.get('%s@%d#any_school' % (rid, ур)) or [])
                for x in self.выбор('%s@%d#%s' % (rid, ур, вид), dict(ch, pick=n), уже) or []:
                    self._выучить(x, rid, True, любой=вид == 'any_school')
            if sc.get('spellbook'):
                # Книга волшебника: на первом уровне в классе — `first`, дальше по `per_level`.
                n = sc['spellbook']['first'] if ур == с else sc['spellbook']['per_level']
                ch = self._список_класса(sc, title='Книга заклинаний', pick=n)
                for x in self.выбор('%s@%d#spellbook' % (rid, ур), ch, list(self.книга)) or []:
                    self.книга[x] = rid
            if ур - с + 1 in уровни_замены(sc.get('replace'), ур):   # уровень в классе
                self._замена(rid, sc, ур)

    def _copied_events(self, ур, order):
        """
        Заклинания, переписанные в книгу волшебника в игре (рецепт `spellbook_copied`: `[{id, level}]`, `level` —
        уровень героя, на котором переписано), — событиями сборки на своём уровне, местом `order` (`_hero_events`).
        Поле не список, запись без строки `id`, уровень не от 1 до `ур` (уровня героя) — ошибка рецепта, такое не
        переписано.
        """
        записи = self.r.get(COPIED_FIELD) or []
        if not isinstance(записи, list):
            self.ошибки.append('%s: нужен список записей {id, level}, а не %r' % (COPIED_FIELD, записи))
            return
        for i, x in enumerate(записи):
            x = x if isinstance(x, dict) else {}
            rid, n = x.get('id'), x.get('level')
            if not isinstance(rid, str):
                self.ошибки.append('%s: нужна запись {id, level} с id заклинания, а не %r' % (COPIED_PATH % i, записи[i]))
            elif type(n) is not int or not 1 <= n <= ур:
                self.ошибки.append('%s: «%s» — уровень, на котором переписано, %r: нужно число от 1 до %d '
                                   '(уровень героя)' % (COPIED_PATH % i, rid, n, ур))
            else:
                self._push_event(n, order, COPIED, extra={'index': i, 'id': rid})

    def _copied_without_class(self):
        """Переписанное в книгу у героя без класса (рецепт без него, класса нет в справочнике) — ошибки: книги нет."""
        for i, x in enumerate(self.r.get(COPIED_FIELD) or []):
            self.ошибки.append('%s: «%s» — у героя нет класса, книги заклинаний нет' % (
                COPIED_PATH % i, x.get('id') if isinstance(x, dict) else x))

    def _copy_into_book(self, n, i, x):
        """
        Заклинание `x`, переписанное в книгу в игре (`spellbook_copied[i]`), на уровне героя `n` — по правилу PHB
        «Копирование заклинания в книгу»: заклинание из списка класса с книгой (`_список_класса`, как у выбора книги
        `#spellbook`), 1-го круга и выше, круг — доступный по таблице этого класса на его уровне (`class_circle`:
        волшебник 3 — до 2-го, сколько бы уровней ни дали другие классы), и его ещё нет в книге. Книги рецепта (`books`) не сверяются: найденное в игре кладёт ведущий, а не выбирает игрок; в выборах
        из книги (`#prepared`, «Мастерство заклинателя») оно не прячется (`выбор`). Верное — в книгу (источник —
        заклинательство класса), неверное — ошибкой рецепта `spellbook_copied/i: …`.
        """
        где = '%s: «%s»' % (COPIED_PATH % i, x)
        книга = next(((rid, sc) for rid, sc, с in self.колдовство if sc.get('spellbook') and с <= n), None)
        if self.refs.file.get(x) != 'spells':
            self.ошибки.append('%s — не заклинание справочника' % где)
            return
        круг = int(self.refs.records[x].get('spell_level') or 0)
        if книга is None:
            self.ошибки.append('%s — у героя нет книги заклинаний: в неё переписывает волшебник' % где)
        elif x in self.книга:
            self.ошибки.append('%s — уже в книге' % где)
        elif x not in self._заклинания(self._список_класса(книга[1], spell_level=круг), книга[0]):
            self.ошибки.append('%s — не из списка заклинаний класса «%s»' % (где, книга[1]['list']))
        elif not круг:
            self.ошибки.append('%s — заговор: в книгу переписываются заклинания 1 круга и выше' % где)
        elif круг > self.class_circle(книга[0], n):
            self.ошибки.append('%s — %d круг, а класс «%s» %d уровня — заклинания до %d круга' % (
                где, круг, self.record_class(книга[0]), self.axis_level(книга[0], n), self.class_circle(книга[0], n)))
        else:
            self.книга[x] = книга[0]

    def _подготовка(self):
        """
        Подготовленные заранее (по желанию) — у каждого готовящего класса героя свои (PHB, гл. 6: как будто он один):
        `<умение>#prepared` — не больше модификатора его базовой характеристики + уровня его класса (не меньше
        одного), из того, что он может подготовить (`_preparable`: жрец — из списка класса, волшебник — из книги).
        Всегда подготовленные своим классом (домен, фирменные) — не в счёт и не среди вариантов; другим классом — среди
        них: заклинание домена жреца волшебник готовит сам. Чего среди вариантов уже нет (уровень снизили), —
        убирается с заметкой, где назван класс. Итог — `prepared_by` {запись заклинательства: [подготовленные]}.
        """
        for rid, sc in self._preparers():
            self.ур = self.hero_level()
            cls = self.record_class(rid)
            варианты = [x for x in self._preparable(rid, sc) if cls not in self._always_classes(x)]
            путь = '%s#prepared' % rid
            было = self.выборы.get(путь)
            if isinstance(было, list) and any(x not in варианты for x in было):
                self.заметки.append('подготовлено (%s): %s — уже не среди доступных, сняты'
                                    % (cls, ', '.join(self.refs.title(x) for x in было if x not in варианты)))
                self.выборы = dict(self.выборы, **{путь: [x for x in было if x in варианты]})
            значение = self.выбор(путь, {'title': 'Подготовленные заклинания', 'pick': self._сколько_готовить(rid, sc),
                                          'spells': варианты}, открыть=False,
                                  доп={'optional': True, 'up_to': True, 'prepared': True})
            self.prepared_by[rid] = list(значение or [])
            self.ур = 1

    def _preparable(self, rid, sc):
        """
        Что класс с заклинательством `sc` записи `rid` может подготовить на своём уровне — одно место для вариантов
        `#prepared` (`_подготовка`) и флага `prepared` карточки (`_по_уровням`): волшебник — из книги, остальные —
        из списка класса; заклинания 1-го круга и выше, доступных по таблице своего класса кругов (`class_circle`),
        заговоры не готовятся.
        От какого источника заклинание герой уже знает (раса, черта), не важно: «Огонь фей» дроу-друид готовит
        и накладывает ячейкой, как любое заклинание списка. По уровню, потом по имени.
        """
        прежний, self.ур = self.ур, self.hero_level()
        if sc.get('spellbook'):
            круг = self.class_circle(rid, self.hero_level())
            out = sorted((x for x in self.книга if 0 < int(self.refs.records[x].get('spell_level') or 0) <= круг),
                         key=lambda x: (int(self.refs.records[x]['spell_level']), ключ(x)))
        else:
            out = self._заклинания(self._список_класса(sc), rid)
        self.ур = прежний
        return out

    def _preparers(self):
        """[(запись, `spellcasting`)] заклинательств героя, которые готовят заклинания (`prepare: prepared`), по порядку
        взятия (`колдовство`): жрец, друид, волшебник, паладин, изобретатель."""
        return [(rid, sc) for rid, sc, _с in self.колдовство if sc.get('prepare') == 'prepared']

    def _сколько_готовить(self, rid, sc):
        """
        Модификатор базовой характеристики + уровень класса заклинательства `sc` записи `rid`, не меньше одного;
        `prepare_max` — другая доля уровня (`{axis: class, fraction: half}` — половина вниз, паладин).
        """
        часть = sc.get('prepare_max') or {'axis': 'class'}
        return self._число({'ability': sc['ability'], 'min': 1, 'level_part': часть}, self._мод(), 0, rid)
