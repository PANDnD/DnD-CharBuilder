# -*- coding: utf-8 -*-
"""
Сборка, раздел «заклинания»: известные, книга, подготовленные, заклинания особенностей,
ячейки и новые заклинания по уровням класса.
"""
from itertools import zip_longest

from .abilities import level_fraction
from .common import key, at_level
from .damage import spell_line, spell_parts
from .recipe import COPIED, INNATE_SPELL, RACE_ORDER, character_level
from .recipeform import COPIED_FIELD
from .refs import RefError, costs
from .refbuild import spell_resource_name
from .refcosts import PACT_SLOT, pact_table
from .upcast import base_level

# Путь записи переписанного в книгу — место её ошибки.
COPIED_PATH = COPIED_FIELD + '/%d'

# Поля способа наложения (`_cast_how`), с которыми запись класса — свой источник заклинания, а не
# заклинательство класса: ритуалом из книги, раз до отдыха, без ячейки сколько угодно, за ци, как заклинание уровня.
OWN_WAY = ('ritual_only', 'resource', 'at_will', 'spend', 'cast_level')


def replace_levels(replace, lvl, insert_at=0, asi_levels=()):
    """
    Уровни класса, на которых можно заменить выбранное прежде (`replace`): `levels` — на этих
    (приёмы — 7, 10, 15), `from` — на каждом, начиная с этого (воззвания — с 3-го, заклинания —
    со 2-го в классе), `asi` — на уровнях `asi_levels` («Увеличение характеристик» класса:
    черты TCE); выше `insert_at` (уровня, на котором взята черта) и не выше `lvl`.
    """
    if not replace:
        return []
    if replace.get('asi'):
        levels = asi_levels
    elif replace.get('levels'):
        levels = replace['levels']
    else:
        levels = range(replace.get('from', 2), lvl + 1)
    return [n for n in levels if insert_at < n <= lvl]


def spell_fits(rec, want):
    """
    Заклинание `rec` — такое, как названо в `want`: `attack` — с броском атаки (`mech.strike.attack`), `damage` — с
    уроном (`mech.deals` или урон удара). Одно правило у выбора заклинаний (`Spells._spells`: «Заговор Колдуна, наносящий
    урон») и требования известного заговора (`sources_requires._knows_cantrip`).
    """
    mech = rec.get('mech') or {}
    strike = mech.get('strike') or {}
    return not ((want.get('attack') and not strike.get('attack'))
                or (want.get('damage') and not (mech.get('deals') or strike.get('damage'))))


def top_circle(slots):
    """Высший круг, для которого в ячейках [1-го круга, 2-го, …] (`_table_slots`) есть хоть одна; нет — 0."""
    return max((i + 1 for i, n in enumerate(slots) if n), default=0)


class Spells:
    def _learn(self, x, rid, known, any_=False):
        """
        `known` — входит в число известных заклинаний класса: его можно заменить. `any_` —
        взято выбором «любой школы» (`any_school`) или заменой такого: заменяется на любое.
        `level` — уровень, на котором выучено: для требований выборов прежних уровней. Источники заклинания —
        списком в порядке получения (`known_ones[x]`); тот же источник снова — его запись уходит в конец. Главный
        источник — последний (`_main_source`); прежний источник без своего способа наложения — обычный путь
        (`_class_source`): бой накладывает заклинание и его ячейкой. Вещь (`item_spells`) встаёт первой: главным
        источником она бывает, только когда другого нет (её заклинания учатся после всех событий героя, а числа и
        метки заклинания класса — по его главному источнику).
        """
        previous_ones = [v for v in self.known_ones.get(x) or [] if v['from'] != rid]
        this_entry = {'from': rid, 'known': known, 'any': any_, 'level': self.lvl}
        self.known_ones[x] = [this_entry] + previous_ones if rid in self.item_spells else previous_ones + [this_entry]

    def _main_source(self, x):
        """
        Главный источник известного заклинания `x` — последний из давших его ({from, known, any, level}): его
        читают карточка, счёт известных, замена и требования.
        """
        return self.known_ones[x][-1]

    def _always_add(self, x, rid, main=False):
        """
        Источник `rid` всегда подготовленного `x` (`always_prepared`: список источников, у двух классов — оба, [МК-10]); `main` —
        главным, впереди (выбор с `prepared`: фирменное), иначе в конец (`always_prepared` подкласса).
        """
        before = [r for r in self.always_prepared.get(x) or [] if r != rid]
        self.always_prepared[x] = [rid] + before if main else before + [rid]

    def _always_classes(self, x):
        """Классы героя, у которых `x` всегда подготовлено (`record_class` источников `always_prepared`)."""
        return {self.record_class(r) for r in self.always_prepared.get(x) or ()} - {None}

    def _own_way(self, rid):
        """
        Даёт ли запись `rid` свой способ наложения своих заклинаний (`OWN_WAY` у выбора заклинаний или у
        заклинания `build.spells`): «Книга древних секретов» — ритуалом, «Знак дурного предзнаменования» —
        раз до отдыха.
        """
        b = self.refs.build(rid) if rid in self.refs.records else {}
        parts = list(b.get('choices') or []) + list((b.get('spells') or {}).get('spells') or [])
        return any(x.get(k) for x in parts for k in OWN_WAY)

    def _same_source(self, a, b):
        """
        Один ли это источник для выбора заклинаний: та же запись или записи одного класса (умения класса и
        подкласса, его заклинательство, «Тайны магии», заговоры гримуара) без своего способа наложения
        (`_own_way`). Запись класса со своим способом («Книга древних секретов»), раса, черта, вещь — каждая
        сама по себе: то же заклинание от них накладывается иначе, и выбор его не прячет, а помечает.
        """
        if a == b:
            return True
        class_id = self.refs.records.get(a, {}).get('class')
        return (bool(class_id) and class_id == self.refs.records.get(b, {}).get('class')
                and not self._own_way(a) and not self._own_way(b))

    def _own_spells(self, rid):
        """
        Известные заклинания, которые уже даёт источник `rid` (`_same_source`), — их его выбор не предлагает.
        Заклинание другого источника (раса, черта, вещь) остаётся среди вариантов с пометкой `known_from` (`выбор`).
        """
        return [x for x, v in self.known_ones.items() if any(self._same_source(e['from'], rid) for e in v)]

    def _forget_source(self, x, rid):
        """Снимает источник `rid` у известного заклинания `x`; заклинание уходит, когда источников не осталось."""
        left = [v for v in self.known_ones.get(x) or [] if v['from'] != rid]
        if left:
            self.known_ones[x] = left
        else:
            self.known_ones.pop(x, None)

    def _class_source(self, x):
        """
        Источник, ячейками которого заклинание `x` накладывается обычным путём, хотя главный — другой, или None:
        первый прежний источник без своего способа наложения `x`, после которого пришёл источник другой записи
        вне известных класса (не `known`) — «Адское возмездие» колдуна, которое потом дала раса.
        """
        class_, former = None, None
        for v in self.known_ones.get(x) or []:
            if not class_ and former and former != v['from'] and not v['known'] and \
                    not any(r == former and y == x for r, y, _fields in self.ways):
                class_ = former
            former = v['from']
        return class_

    def _innate(self, rid, sp):
        """
        Заклинания особенности (`build.spells`: «Дьявольское наследие»): вне известных класса; «раз в
        отдых» — ресурсом листа с названием заклинания и источником в скобках (`_resource_title`). Заклинание
        на выбор (заговор высшего эльфа) — выбором этой же записи. `level` заклинания — в оси записи: уровень
        класса у умения класса («Тьма» «Глаз тьмы» — с 3-го уровня чародея, `axis_level`), уровень героя у расы,
        черты, вещи. Выше уровня записи сейчас (`self.lvl` в её оси) — событием на уровне героя, где она его
        достигает (`INNATE_SPELL`, раньше событий класса), выше итогового — не даётся. Внутри поздней
        особенности заклинание наступает на большем из уровней особенности и своего («Невидимость»
        дуэргара — на 5-м). Событие несёт эту выдачу (`grant` — своя копия `sp` в `innate`): особенность,
        забытая к его уровню или забытая и взятая снова, по прежней выдаче заклинания не даёт.
        """
        self.innate[rid] = sp = dict(sp)
        final, now = self.sheet_axis_level(rid), self.axis_level(rid, self.lvl)
        for x in sp.get('spells') or []:
            own_one = x.get('level') or 1
            if own_one > final:
                continue
            if own_one > now:
                self._push_event(self.hero_level_of(rid, own_one), RACE_ORDER, INNATE_SPELL, rid,
                                 extra={'spell': x, 'grant': sp})
                continue
            self._innate_spell(rid, x)
        if sp.get('cantrip_replace'):
            self._innate_cantrip_swap(rid, sp)

    def _innate_cantrip_swap(self, rid, sp):
        """
        Заговор, данный записью `rid` (`build.spells`: «Фокусы» высшего эльфа 2024), меняется после отдыха на
        заговор списков `cantrip_replace.spell_list`: выбор по желанию `<запись>#cantrip_replace`, меняется в игре
        (`in_game`); ответ — вместо данного, тем же источником (характеристика и способ — записи). По желанию — в
        несделанное не идёт (`to_open=False`, как замены класса `_offer_replace`): без ответа героя можно сохранить.
        """
        given = [x['spell'] for x in sp.get('spells') or [] if x.get('spell') in self.known_ones
                 and not int(self.refs.records[x['spell']].get('spell_level') or 0)]
        if not given:
            return
        cr = sp['cantrip_replace']
        ch = {'title': cr.get('title') or 'Заменить заговор', 'pick': 1, 'spell_list': cr['spell_list'],
              'spell_levels': ['cantrip'], 'in_game': True}
        for y in self.choice('%s#cantrip_replace' % rid, ch, list(self.known_ones), to_open=False,
                             extra_={'optional': True, 'replaces': given[0]}) or []:
            self._forget_source(given[0], rid)
            self._learn(y, rid, False)

    def _innate_spell(self, rid, x):
        """
        Заклинание `x` (запись `build.spells.spells[]`) особенности `rid` на уровне `self.lvl`: известное,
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
        if x.get('if_unknown') and x['spell'] in self.known_ones:
            return
        item, res = self.item_spells.get(rid), x.get('resource')
        if res and item and res['id'] not in item['spell_resources']:
            return
        self._learn(x['spell'], rid, False)
        if res and item:
            res = dict(res, id=item['spell_resources'][res['id']])
        elif res:
            self.resources.append((rid, dict(res, name=self._resource_title(x['spell'], rid), total=1)))
        self._cast_how(x['spell'], rid, at_will=x.get('at_will'), cast_level=x.get('cast_level'),
                                  slot=x.get('slot'), ritual_only=x.get('ritual_only'), spend=x.get('spend'),
                                  resource=res, no_components=x.get('no_components'),
                                  no_concentration=x.get('no_concentration'),
                                  self_only=x.get('self_only'), or_slot=x.get('or_slot'), cost=x.get('cost'),
                                  text=x.get('text'), item=bool(item), **{'if': x.get('if')})

    def _instead_of_known(self, rid, path, x):
        """
        `learn_other` («Улучшенная малая иллюзия»): заклинание `x` из `learn` уже известно —
        выбор другого того же уровня из списка класса записи, тоже вне числа известных.
        """
        caster = self._caster_of(self.refs.records[rid].get('class') or '')
        if not caster:
            return
        ch = self._class_spell_list(caster[1], title='Вместо известного: ' + self.refs.title(x), pick=1,
                                 spell_level=int(self.refs.records[x].get('spell_level') or 0))
        for y in self.choice(path, ch, list(self.known_ones)) or []:
            self._learn(y, rid, False)

    def _resource_title(self, x, rid):
        """
        Ресурс «раз до отдыха» заклинания `x` записи `rid` — с источником в скобках, чтобы в листе
        было видно, откуда он: «Огненный шар (Таинственный арканум)», «Порча (Вор пяти судеб)». Формула — одна у листа
        и боя (`refbuild.spell_resource_name`).
        """
        return spell_resource_name(self.refs.title(x), self.refs.short(rid))

    def _cast_how(self, x, rid, **fields):
        """
        Как заклинание `x` источника `rid` накладывается не по-обычному — одно место для особенностей
        (`build.spells`) и выборов (`choices[]`), способ на источник: `at_will` — без ячейки сколько угодно;
        `needs_prepared` — этот способ только у подготовленного («Мастерство заклинателя»: без ячейки, если подготовлено);
        `cast_level` — как заклинание этого уровня; `resource` — один раз до отдыха (`{id, restore}`, id ресурса
        листа), со `slot` — ячейкой заклинаний, иначе без ячейки; `ritual_only` — только ритуалом, с `book`
        — из ритуальной книги; `spend` — за единицы ресурса (ци), без ячейки (компоненты
        те же); `no_components` — без этих компонентов («В», «С», «М»); `no_concentration` — без
        концентрации («Хрустальный шар телепатии»); `self_only` — только на себя; `or_slot` — можно и обычной ячейкой; `cost` — своя затрата накладывания; `item` — источник — вещь
        (`item_spells`: способ `item`, без компонентов); `if` — условие наложения, `text` — что ещё. Пустое не
        пишется.
        """
        fields = {k: v for k, v in fields.items() if v}
        if fields:
            self.ways.append((rid, x, fields))

    def _source_way(self, x, rid):
        """Способ заклинания `x` одного источника `rid` (`_cast_how`) одним словарём: так его показывает блок."""
        out = {}
        for r, y, fields in self.ways:
            if y == x and r == rid:
                out.update(fields)
        return out

    def _how(self, x):
        """Способы заклинания `x` (`_cast_how`) одним словарём: так их показывает карточка."""
        out = {}
        for _rid, y, fields in self.ways:
            if y == x:
                out.update(fields)
        return out

    def common_slots(self, lvl):
        """
        Общие ячейки [1 круга, 2-го, …] на уровне героя `lvl` (PHB, гл. 6, мультикласс, «Ячейки заклинаний») — у
        заклинателей, взятых к этому уровню, кроме магии договора (`refcosts.pact_table`: её ячейки — `pact_slots`).
        Заклинатель один — его таблица `slots` на уровне его класса (`axis_level`) с долей `caster_level`
        (`_table_slots`: паладин 5 — как заклинатель 3). Два и больше — уровень заклинателя = сумма долей уровней их
        классов (`multiclass_level`, `level_fraction`: нет — весь уровень; паладин и следопыт — половина вниз, мистический
        рыцарь и ловкач — треть вниз, изобретатель — половина вверх), ячейки — строка этого уровня общей таблицы:
        таблицы `slots` таких заклинателей (у всех одна — «Мультиклассовый заклинатель»; разные — `RefError`).
        """
        casters = [(rid, sc) for rid, sc, from_lvl in self.spellcasting
                   if from_lvl <= lvl and not pact_table(self.refs.build(sc['slots']))]
        if len(casters) < 2:
            return self._table_slots(casters[0][1], self.axis_level(casters[0][0], lvl)) if casters else []
        tables = {sc['slots'] for _rid, sc in casters}
        if len(tables) > 1:
            raise RefError('у заклинателей героя разные таблицы ячеек (%s) — общей таблицы мультикласса нет'
                           % ', '.join(sorted(tables)))
        level = sum(level_fraction(self.refs, self.axis_level(rid, lvl), (sc.get('multiclass_level') or {}).get('fraction'))
                    for rid, sc in casters)
        rows = self.refs.build(tables.pop()).get('spell_slots') or []
        return next((x['slots'] for x in rows if x['level'] == level), [])

    def _pact_caster(self, lvl):
        """(запись, `spellcasting`) магии договора колдуна (`refcosts.pact_table`), взятой к уровню героя `lvl`, или None."""
        return next(((rid, sc) for rid, sc, from_lvl in self.spellcasting
                     if from_lvl <= lvl and pact_table(self.refs.build(sc['slots']))), None)

    def pact_slots(self, lvl):
        """
        Ячейки договора колдуна [1 круга, 2-го, …] на уровне героя `lvl`: таблица магии договора на уровне колдуна
        (`axis_level`), в общие ячейки не входит (PHB, гл. 6, мультикласс, «Магия договора»). Колдуна нет — [].
        """
        caster = self._pact_caster(lvl)
        return self._table_slots(caster[1], self.axis_level(caster[0], lvl)) if caster else []

    def hero_slots(self, lvl):
        """
        Какие круги ячеек у героя есть на уровне `lvl`: [1 круга, 2-го, …] — поэлементно большее из общих
        (`common_slots`) и договора (`pact_slots`). Читают уровни карточек, «или ячейкой» черты и круг записи без класса.
        """
        return [max(a, b) for a, b in zip_longest(self.common_slots(lvl), self.pact_slots(lvl), fillvalue=0)]

    def _table_slots(self, sc, lvl):
        """Ячейки [1 уровня, 2-го, …] таблицы `slots` заклинателя `sc` на уровне класса `lvl` (`common_slots`, `pact_slots`)."""
        lines = self.refs.build(sc['slots']).get('spell_slots') or []
        table_level = level_fraction(self.refs, lvl, (sc.get('caster_level') or {}).get('fraction'))
        return next((x['slots'] for x in lines if x['level'] == table_level), [])

    def pact_level(self, lvl):
        """
        Круг ячеек договора колдуна на уровне героя `lvl`: высший круг его ячеек (`pact_slots`); колдуна нет — None.
        """
        return top_circle(self.pact_slots(lvl)) or None

    def _class_caster(self, cls, lvl=None):
        """
        (запись, `spellcasting`) заклинательства класса героя `cls`, взятого к уровню героя `lvl` (None — любое из
        заклинательств героя: числа листа), или None — среди заклинательств героя (`spellcasting`); `_caster_of(class_)`
        ищет его в справочнике, без героя.
        """
        return next(((rid, sc) for rid, sc, from_lvl in self.spellcasting
                     if (lvl is None or from_lvl <= lvl) and self.record_class(rid) == cls), None)

    def class_circle(self, rid, lvl):
        """
        Высший круг заклинаний источника `rid` на уровне героя `lvl` (PHB, гл. 6, мультикласс: известные и
        подготовленные — по каждому классу, как будто он один): по таблице ячеек его класса (`_class_caster`) на уровне
        этого класса (`axis_level`), а не по общей таблице ячеек мультикласса. Класс героя без заклинательства к `lvl`
        (паладин 1) — 0. Запись без класса героя (`record_class` None: черта, раса, `Плут#multiclass/…`) — высший круг
        ячеек, которые у героя есть (`hero_slots`: общие и договора; PHB — «заклинание уровня, для которого у вас есть
        ячейки»); выборов «доступных уровней» (`castable`) вне записей класса в данных нет.
        """
        cls = self.record_class(rid)
        if cls:
            caster = self._class_caster(cls, lvl)
            return top_circle(self._table_slots(caster[1], self.axis_level(caster[0], lvl))) if caster else 0
        return top_circle(self.hero_slots(lvl))

    def pact_damage_mark(self, rid, lvl):
        """
        Пометка у названия умения, чья затрата тратит ячейку договора без заклинания (`mech.cost.slot: pact`:
        «Мистическая кара»): урон частей `mech.deals` на круге ячеек договора героя (`pact_level`) — та же сборка, что
        строка «Урон» заклинания (`damage.spell_parts`, `spell_line`; основа роста — `upcast.base_level`): «+4к8 силовое
        поле к попаданию оружием». Не такое умение или ячеек договора нет — None.
        """
        rec = self.refs.records.get(rid) or {}
        m = rec.get('mech') or {}
        slot = self.pact_level(lvl)
        if not (slot and m.get('deals') and any(x.get('slot') == PACT_SLOT for x in costs(m) if isinstance(x, dict))):
            return None
        lookup = self.refs.records.get
        return spell_line(lookup, spell_parts(lookup, m['deals'], 0, 0, slot, base_level(rec)), slot) or None

    def _spells(self, ch, rid):
        """
        Заклинания списков `spell_list` уровней `spell_levels` для выбора источника `rid` — заговоры и (или) доступных
        кругов: на текущем уровне по таблице класса источника (`class_circle`); по уровню, потом по имени.
        """
        circle = self.class_circle(rid, self.lvl)
        levels = ch.get('spell_levels') or ['cantrip', 'castable']
        lists = set(ch['spell_list'])
        # списки других классов целиком — к списку класса записи (божественная душа: жреца)
        lists |= {c for r, cs in self.spell_list_add_classes if self.refs.records[r].get('class') in ch['spell_list'] for c in cs}
        out = []
        for rid, rec in self.refs.records.items():
            if self.refs.file[rid] != 'spells' or not self.in_spell_lists(rid, rec, lists):
                continue
            # только ритуалы (ритуальная книга), только с броском атаки (Меткие заклинания), только с уроном
            # (`spell_filter.damage`: воззвания 2024), только этих школ (мистический рыцарь)
            if (ch.get('ritual') and not rec.get('ritual')) or \
                    not spell_fits(rec, {'attack': ch.get('attack'), **(ch.get('spell_filter') or {})}) or \
                    (ch.get('schools') and rec.get('school') not in ch['schools']):
                continue
            n = int(rec.get('spell_level') or 0)
            if ch.get('spell_level') is not None:
                # точный уровень (Таинственный арканум — 6-го на 11 уровне), без ячеек
                if n == ch['spell_level']:
                    out.append((n, key(rid), rid))
                continue
            if (n == 0 and 'cantrip' in levels) or (1 <= n <= circle and 'castable' in levels) or \
                    (n == 1 and 'level1' in levels):
                out.append((n, key(rid), rid))
        return [rid for _n, _k, rid in sorted(out)]

    def in_spell_lists(self, rid, rec, lists):
        """
        Заклинание `rid` (запись `rec`) в списках `lists` (названия списков — классы): `classes` записи или расширенный
        список покровителя (`spell_list_add`) класса из `lists`. Одна проверка у выбора заклинаний (`_spells`) и
        свитка (`readable`).
        """
        if rid in self.spell_list_add and self.refs.records[self.spell_list_add[rid]].get('class') in lists:
            return True
        return bool(set(lists) & set(rec.get('classes') or []))

    def spell_lists(self):
        """
        Списки заклинаний героя (DMG, «Свиток заклинания» — «в списке заклинаний вашего класса»): классы рецепта по
        шкале (`level_order`: паладин 1 — список паладина и без заклинательства), списки заклинательств
        (`spellcasting.list`: «Волшебник» у мистического рыцаря) и списки других классов целиком
        (`spell_list_add_classes`: божественная душа — весь список жреца). → [названия списков] без повторов.
        """
        out = list(self.level_order) + [sc['list'] for _r, sc, _s in self.spellcasting if sc.get('list')]
        out += [c for _r, cs in self.spell_list_add_classes for c in cs]
        return list(dict.fromkeys(out))

    def readable(self, rid):
        """
        Свиток заклинания `rid` понятен герою (слово игрока 20.11, [МК-27]: расширенный список): заклинание в списках
        героя (`spell_lists`, `in_spell_lists`: и расширенный список покровителя), всегда подготовлено (домен, клятва,
        круг — `всегда`) или известно от умения класса героя («Тайны магии» барда, «Божественная магия» чародея:
        источник — запись класса героя, `record_class`).
        """
        rec = self.refs.records.get(rid) or {}
        return (self.in_spell_lists(rid, rec, self.spell_lists()) or rid in self.always_prepared
                or any(self.record_class(v['from']) for v in self.known_ones.get(rid) or []))

    @staticmethod
    def _class_spell_list(sc, levels=('castable',), **more):
        """Выбор из списка заклинаний класса (`spellcasting.list`) уровней `levels` — как `choices[]`."""
        return dict(more, spell_list=[sc['list']], spell_levels=list(levels))

    def _own_schools(self, sc):
        """
        Выбор известных заклинаний (не заговоров) из списка класса — только школ `schools`, если
        они есть: «Заклинания (воплощение, ограждение)», подписи школ — из словаря (`form.schools`).
        """
        schools = sc.get('schools')
        if not schools:
            return self._class_spell_list(sc, title='Заклинания')
        return self._class_spell_list(sc, schools=schools, title='Заклинания (%s)' % ', '.join(
            self.refs.label('spellcasting', ['schools'], x) for x in schools))

    def _caster_of(self, class_):
        """(умение, `spellcasting`) класса — размечено ли его заклинательство; иначе None."""
        for rid, rec in self.refs.where('classes', {'class': class_}):
            sc = self.refs.build(rid).get('spellcasting')
            if sc:
                return rid, sc
        return None

    def _new_spells(self, at, cls):
        """
        Что заклинательство класса `cls` (`spellcasting` записей этого класса) выбирает на уровне героя `at` — на уровне
        своего класса `lvl` (`axis_level`): новые заговоры и
        заклинания — на сколько выросли таблицы (без выбранных умениями с `known` этого класса и уровня — Тайны
        магии), и замену одного известного (`replace`), со второго уровня в классе. Со
        `schools` заклинания — своих школ, а сколько выросла `any_school`, — отдельным выбором
        «любой школы» (`#any_school`); одно заклинание в обоих выборах уровня не предлагается.
        Не предлагается то, что уже даёт класс (`_own_spells`); заклинание расы, черты, вещи — с пометкой. Ключи выборов —
        уровнем класса.
        """
        for rid, sc, granted_at in self.spellcasting:
            if at < granted_at or self.record_class(rid) != cls:
                continue
            lvl, from_lvl = self.axis_level(rid, at), self.axis_level(rid, granted_at)

            def progression(table):
                return at_level(table, lvl).get('count', 0) - (at_level(table, lvl - 1).get('count', 0) if lvl > from_lvl else 0)

            any_ = progression(sc.get('any_school'))
            # заговоры, заменяемые после отдыха (волшебник 2024: `cantrip_replace.rest`), меняются в игре (`in_game`)
            rest_swap = {'in_game': True} if (sc.get('cantrip_replace') or {}).get('rest') else {}
            for kind, n, ch in (('cantrips', progression(sc.get('cantrips')),
                                 self._class_spell_list(sc, ['cantrip'], title='Заговоры', **rest_swap)),
                               ('spells', progression(sc.get('spells_known')) - self.magical_secrets.get((cls, lvl), 0) - any_,
                                self._own_schools(sc)),
                               ('any_school', any_, self._class_spell_list(sc, title='Заклинание любой школы'))):
                if n <= 0:
                    continue
                already = self._own_spells(rid)
                if kind == 'spells':
                    already += list(self.choices.get('%s@%d#any_school' % (rid, lvl)) or [])
                for x in self.choice('%s@%d#%s' % (rid, lvl, kind), dict(ch, pick=n), already) or []:
                    self._learn(x, rid, True, any_=kind == 'any_school')
            if sc.get('spellbook'):
                # Книга волшебника: на первом уровне в классе — `first`, дальше по `per_level`.
                n = sc['spellbook']['first'] if lvl == from_lvl else sc['spellbook']['per_level']
                ch = self._class_spell_list(sc, title='Книга заклинаний', pick=n)
                for x in self.choice('%s@%d#spellbook' % (rid, lvl), ch, list(self.spellbook)) or []:
                    self.spellbook[x] = rid
            if lvl - from_lvl + 1 in replace_levels(sc.get('replace'), lvl):   # уровень в классе
                self._replacement(rid, sc, lvl)
            # замена заговора по уровням класса (2024: `cantrip_replace.from`); после отдыха (`rest`) — не по уровню,
            # а выбором заговоров, который меняется в игре (`in_game`, выше)
            by_level = sc.get('cantrip_replace') if not (sc.get('cantrip_replace') or {}).get('rest') else None
            if lvl - from_lvl + 1 in replace_levels(by_level, lvl):
                self._replacement(rid, sc, lvl, cantrips=True)

    def _copied_events(self, order):
        """
        Заклинания, переписанные в книгу волшебника в игре (рецепт `spellbook_copied`: `[{id, level}]`, `level` —
        уровень героя по рецепту, на котором переписано), — событиями сборки на своём уровне, местом `order`
        (`_hero_events`). Уровень не от 1 до уровня героя по рецепту (`character_level`) — ошибка рецепта, такое не
        переписано.
        """
        lvl = character_level(self.r)
        for i, x in enumerate(self.r.get(COPIED_FIELD) or []):
            rid, n = x.get('id'), x.get('level')
            if type(n) is not int or not 1 <= n <= lvl:
                self._refuse_copied(i, 'уровень, на котором переписано, %r: нужно число от 1 до %d (уровень героя)' % (n, lvl),
                                    rid)
            else:
                self._push_event(self.scale_level(n), order, COPIED, extra={'index': i, 'id': rid, 'level': n})

    def _refuse_copied(self, i, why, spell):
        """
        Запись `spellbook_copied[i]` не переписана: ошибка её пути — заклинание `spell` и причина `why`; причина — и в
        `copied_refused` по номеру (`chargen.spellbook.copy_check`).
        """
        self.copied_refused[i] = why
        self.fault('«%s» — %s' % (spell, why), COPIED_PATH % i)

    def _copied_without_class(self):
        """Переписанное в книгу у героя без класса (рецепт без него, класса нет в справочнике) — ошибки: книги нет."""
        for i, x in enumerate(self.r.get(COPIED_FIELD) or []):
            self._refuse_copied(i, 'у героя нет класса, книги заклинаний нет', x.get('id'))

    def _copy_into_book(self, n, i, x, at):
        """
        Заклинание `x`, переписанное в книгу в игре (`spellbook_copied[i]`), на уровне героя `n` (по рецепту — `at`) —
        по правилу PHB «Копирование заклинания в книгу»: заклинание из списка класса с книгой (`_class_spell_list`, как
        у выбора книги `#spellbook`), 1-го круга и выше, круг — доступный по таблице этого класса на его уровне
        (`class_circle`: волшебник 3 — до 2-го, сколько бы уровней ни дали другие классы), и его ещё нет в книге. Книги
        рецепта (`books`) не сверяются: найденное в игре кладёт ведущий, а не выбирает игрок; в выборах из книги
        (`#prepared`, «Мастерство заклинателя») оно не прячется (`выбор`). Верное — в книгу (источник — заклинательство
        класса), неверное — ошибкой рецепта пути `spellbook_copied/<i>` (`_refuse_copied`).
        """
        spellbook = next(((rid, sc) for rid, sc, from_lvl in self.spellcasting if sc.get('spellbook') and from_lvl <= n), None)
        if self.refs.file.get(x) != 'spells':
            self._refuse_copied(i, 'не заклинание справочника', x)
            return
        circle = int(self.refs.records[x].get('spell_level') or 0)
        if spellbook is None:
            self._refuse_copied(i, 'у героя нет книги заклинаний: в неё переписывает волшебник', x)
        elif x in self.spellbook:
            self._refuse_copied(i, 'уже в книге', x)
        elif x not in self._spells(self._class_spell_list(spellbook[1], spell_level=circle), spellbook[0]):
            self._refuse_copied(i, 'не из списка заклинаний класса «%s»' % spellbook[1]['list'], x)
        elif not circle:
            self._refuse_copied(i, 'заговор: в книгу переписываются заклинания 1 круга и выше', x)
        elif circle > self.class_circle(spellbook[0], n):
            self._refuse_copied(i, '%d круг, а класс «%s» %d уровня — заклинания до %d круга' % (
                circle, self.record_class(spellbook[0]), self.axis_level(spellbook[0], n), self.class_circle(spellbook[0], n)), x)
        else:
            self.spellbook[x] = spellbook[0]
            self.copied_at[x] = at

    def _preparation(self):
        """
        Подготовленные заранее (по желанию) — у каждого готовящего класса героя свои (PHB, гл. 6: как будто он один):
        `<умение>#prepared` — не больше модификатора его базовой характеристики + уровня его класса (не меньше
        одного), из того, что он может подготовить (`_preparable`: жрец — из списка класса, волшебник — из книги).
        Всегда подготовленные своим классом (домен, фирменные) — не в счёт и не среди вариантов; другим классом — среди
        них: заклинание домена жреца волшебник готовит сам. Чего среди вариантов уже нет (уровень снизили), —
        убирается с заметкой, где назван класс. Итог — `prepared_by` {запись заклинательства: [подготовленные]}.
        `to_prepare` выбора — сколько подготовить, чтобы было «сделано»: столько, сколько можно (не больше вариантов); при
        обязательной подготовке (`prepare_all`: страница конструктора) недобор — в несделанном (`open`).
        """
        for rid, sc in self._preparers():
            self.lvl = self.hero_level()
            cls = self.record_class(rid)
            options = [x for x in self._preparable(rid, sc) if cls not in self._always_classes(x)]
            path = '%s#prepared' % rid
            before = self.choices.get(path)
            if before and any(x not in options for x in before):
                self.remarks.append('подготовлено (%s): %s — уже не среди доступных, сняты'
                                    % (cls, ', '.join(self.refs.title(x) for x in before if x not in options)))
                self.choices = dict(self.choices, **{path: [x for x in before if x in options]})
            pick = self._prepare_count(rid, sc)
            need = min(pick, len(options))
            value = self.choice(path, {'title': 'Подготовленные заклинания', 'pick': pick, 'spells': options},
                                to_open=False,
                                extra_={'optional': True, 'up_to': True, 'prepared': True, 'to_prepare': need})
            # обязательная подготовка (`prepare_all`): недобор — несделанное; ответ с ошибкой (лишнее) — только ошибка
            if self.prepare_all and len(value or []) < need and (value is not None or self.choices.get(path) is None):
                self.opened_choices.append(self.all_choices[-1])
            self.prepared_by[rid] = list(value or [])
            self.lvl = 1

    def _preparable(self, rid, sc):
        """
        Что класс с заклинательством `sc` записи `rid` может подготовить на своём уровне — одно место для вариантов
        `#prepared` (`_preparation`) и флага `prepared` карточки (`_by_levels`): волшебник — из книги, остальные —
        из списка класса; заклинания 1-го круга и выше, доступных по таблице своего класса кругов (`class_circle`),
        заговоры не готовятся.
        От какого источника заклинание герой уже знает (раса, черта), не важно: «Огонь фей» дроу-друид готовит
        и накладывает ячейкой, как любое заклинание списка. По уровню, потом по имени.
        """
        former, self.lvl = self.lvl, self.hero_level()
        if sc.get('spellbook'):
            circle = self.class_circle(rid, self.hero_level())
            out = sorted((x for x in self.spellbook if 0 < int(self.refs.records[x].get('spell_level') or 0) <= circle),
                         key=lambda x: (int(self.refs.records[x]['spell_level']), key(x)))
        else:
            out = self._spells(self._class_spell_list(sc), rid)
        self.lvl = former
        return out

    def _preparers(self):
        """[(запись, `spellcasting`)] заклинательств героя, которые готовят заклинания (`prepare: prepared`), по порядку
        взятия (`spellcasting`): жрец, друид, волшебник, паладин, изобретатель."""
        return [(rid, sc) for rid, sc, _s in self.spellcasting if sc.get('prepare') == 'prepared']

    def _prepare_count(self, rid, sc):
        """
        Модификатор базовой характеристики + уровень класса заклинательства `sc` записи `rid`, не меньше одного;
        `prepare_max` — другая доля уровня (`{axis: class, fraction: half}` — половина вниз, паладин). Столбец таблицы
        класса (`prepare_count` {level, count}, 2024) — вместо формулы: число на уровне класса записи.
        """
        if sc.get('prepare_count'):
            return at_level(sc['prepare_count'], self.sheet_axis_level(rid)).get('count', 0)
        part = sc.get('prepare_max') or {'axis': 'class'}
        return self._number({'ability': sc['ability'], 'min': 1, 'level_part': part}, self._mod(), 0, rid)
