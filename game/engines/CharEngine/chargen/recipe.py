# -*- coding: utf-8 -*-
"""
Сборка по рецепту: раса и разновидность, предыстория, класс и подкласс, умения по
уровням — порядок, в котором применяются источники; в конце — лист.
"""
import heapq
from itertools import zip_longest

from . import fields
from .kinds import class_feature, is_tome, subclass_feature
from .legacy import open_books, selectable
from .levelscale import MAX_LEVEL, default_order, hero_level_at, recipe_order
from .nostack import no_stack_repeat
from .recipeform import FIELD_TITLES, recipe_field
from .refs import DEFAULT_EDITION, EDITIONS, RefError, book_edition
from .sheet_html import name_fault

# Виды событий сборки (`_push_event`); число — и порядок на одном уровне и месте: умение,
# затем источник, затем новые заклинания; поздняя особенность расы, затем позднее заклинание особенности;
# заклинание, переписанное в книгу волшебника в игре; вход в класс, взятый не первым.
FEATURE, SOURCE, NEW_SPELLS, TRAIT, INNATE_SPELL, COPIED, CLASS_ENTRY = 0, 1, 2, 3, 4, 5, 6
# Место расовых событий и поздних заклинаний особенностей среди событий уровня: раньше событий класса (от 0).
RACE_ORDER = -1
# Место входа в класс, взятый не первым: раньше всего на своём уровне — его владения видят умения и раса этого уровня,
# как у первого класса, собранного до событий.
CLASS_ENTRY_ORDER = -2


def character_level(recipe):
    """
    Уровень персонажа по рецепту — длина его порядка уровней (`levelscale.recipe_order`: у верного рецепта — сумма
    уровней классов, и несобранных — книга выключена), от 1 до `MAX_LEVEL`. Без сборки — бой (`dmlib.hero.class_level`:
    заговоры `by_level`), уровень прочтения тома и переписанного в книгу «сейчас» (`dmlib.commands.char_gear`,
    `spellbook.with_copied`); у сборки — предел этих уровней (`_tomes`, `_copied_events`), а числа героя — от уровня её
    шкалы (`hero_level`).
    """
    return max(1, len(hero_order(recipe)))


def can_raise(recipe):
    """Есть ли герою рецепта куда расти: уровень героя (`character_level`) ниже предела."""
    return character_level(recipe) < MAX_LEVEL


def hero_order(recipe):
    """
    Порядок уровней рецепта, по которому собирается лист: `order[i]` — класс уровня героя `i + 1`
    (`levelscale.recipe_order`: верное поле `order`, иначе классы подряд; не больше `MAX_LEVEL`), без ошибок. Уровень
    героя (`character_level`) и повышение уровня (`levelup`: прежние уровни стоят, новый — последним).
    """
    return recipe_order(class_levels(recipe), recipe_field(recipe, 'order'))[0]


def order_mixed(recipe):
    """Классы взяты вперемешку: порядок уровней (`hero_order`) — не «подряд, с первого» (`default_order`)."""
    return hero_order(recipe) != default_order(class_levels(recipe))[:MAX_LEVEL]


def level_limits(recipe):
    """До какого уровня можно поднять каждый класс рецепта {класс: уровень}: предел героя без уровней прочих классов."""
    levels = class_levels(recipe)
    return {cls: max(1, MAX_LEVEL - sum(n for c, n in levels if c != cls)) for cls, _level in levels if cls}


def hp_rolls(recipe, level):
    """
    Выброшенное на кости хитов по уровням героя 1…`level` — поле рецепта `hp_rolls` (`[i]` — уровень героя `i + 1`, как
    у `order`; без модификатора Телосложения), ровно `level` значений: поля нет, оно `null` или короче — None (уровень
    средним), длиннее — обрезано. Без проверки значений (её делает сборка, `Sheet._level_rolls`). Одно приведение на
    хиты листа и повышение (`levelup.raised`, `levelup.review`): нет поля и хвост из `null` — одно и то же.
    """
    return ((recipe_field(recipe, 'hp_rolls') or []) + [None] * level)[:level]


def without_changed_rolls(was, recipe):
    """
    (рецепт `recipe` без бросков хитов уровней, у которых со времени рецепта `was` того же героя сменился класс или
    которых больше нет, уровни героя со сменившимся классом): кость к броску не хранится (`Sheet._level_rolls`), поэтому
    бросок держится, пока класс уровня прежний (`hero_order`). В `was` классов нет — сравнить не с чем, рецепт как есть.
    """
    rolls, before, after = recipe_field(recipe, 'hp_rolls') or [], hero_order(was), hero_order(recipe)
    gone = [i for i, (x, old, new) in enumerate(zip_longest(rolls, before, after)) if x is not None and old != new]
    if not before or not gone:
        return recipe, []
    kept = [None if i in gone else x for i, x in enumerate(rolls)]
    while kept and kept[-1] is None:
        kept.pop()
    out = dict(recipe, hp_rolls=kept)
    if not kept:
        del out['hp_rolls']
    return out, [i + 1 for i in gone if i < len(after)]


def edition_of(recipe):
    """
    Редакция правил рецепта — поле `edition` (код `refs.EDITIONS` строкой: «2024»); без поля или не того вида (ошибку
    вида называет сборка) — 2014. Хозяин ключей рецепта `edition` и `books` — этот модуль (`books_of`).
    """
    return recipe_field(recipe, 'edition') or DEFAULT_EDITION


def books_of(recipe):
    """
    Книги рецепта: поле `books`, без него (и пустое) — книги его редакции по умолчанию (`edition_of`,
    `Edition.default_books`: у 2014 — PHB, у 2024 — PHB24).
    """
    return list(recipe_field(recipe, 'books') or EDITIONS[edition_of(recipe)].default_books)


def edition_refusal(recipe, edition):
    """
    Почему рецепт не читается справочниками редакции `edition`; читается — ''. Редакция рецепта (`edition_of`) не та —
    текст с обеими: так движок, чьи справочники пока только 2014, отказывает герою 2024, перенесённому с сайта (план
    «Правила 2024», шаг Е2 заменит отказ выбором справочников по кампании). Книги рецепта не своей редакции — текст с
    ними, а не молча скрытые записи; кроме книг наследия (`legacy.selectable`: книги 2014 в рецепте 2024). Одно
    правило у сборки (`check_edition`) и движка (`dmlib.hero.sheet_recipe`: рецепт героя из файла).
    """
    own = edition_of(recipe)
    if own != edition:
        return 'рецепт редакции %s, справочники редакции %s: редакция 2024 пока только в конструкторе' % (own, edition)
    foreign = [b for b in recipe_field(recipe, 'books') or [] if book_edition(b) != own]
    legacy = selectable(own) if foreign else {}
    foreign = [b for b in foreign if b not in legacy]
    if foreign:
        return ('книги %s — не книги редакции %s рецепта%s' % (
            ', '.join(foreign), own, ' и не книги наследия (%s)' % ', '.join(legacy) if legacy else ''))
    return ''


def check_edition(recipe, refs):
    """
    Рецепт собирается справочниками своей редакции (`Refs.edition`) и с наследием его книг (`Refs.legacy_books`: книга
    2014 рецепта, которой у справочников нет, — запись молча не пропадает): нет — `RefError` с причиной
    (`edition_refusal`). Одна проверка на сборку (`Builder`): через неё идут `build`, `assembled`, повышение уровня.
    """
    why = edition_refusal(recipe, refs.edition)
    if why:
        raise RefError(why)
    missing = [b for b in open_books(refs.edition, books_of(recipe)) if b not in refs.legacy_books]
    if missing:
        raise RefError('справочники собраны без книг наследия %s рецепта' % ', '.join(missing))


def class_levels(recipe):
    """Классы рецепта с уровнями: [(класс, уровень)], уровень — от 1 до `MAX_LEVEL` (класс без уровня — 1)."""
    return [(k.get('class'), max(1, min(MAX_LEVEL, k.get('level') or 1)))
            for k in recipe_field(recipe, 'classes') or []]


def classes_text(classes, subclass_title):
    """
    Классы строкой: «Воин (Чемпион) 5 ур.», мультикласс — через запятую. `classes` — [(класс, подкласс или None,
    уровень или None)] (уровень None — «ур.» не пишется: подзаголовок без рецепта); `subclass_title` — подпись подкласса
    (у конструктора — `refs.title`, у движка — заголовок индекса). Одна на лист, биографию и сводку героя движка.
    """
    return ', '.join('%s%s%s' % (kk, ' (%s)' % subclass_title(pp) if pp else '', ' %s ур.' % n if n else '')
                     for kk, pp, n in classes)


def subclass_from(refs, class_id):
    """
    Умение класса `class_id`, которое даёт подкласс, — (id, запись) записи с `subclasses` в справочниках `refs` — или
    None: у класса подкласс не размечен. Уровень записи — с какого уровня класса подкласс выбирается. Одна на сборку
    (`Recipe._subclass`), карточку класса сервера конструктора и рецепт до уровня (`levelup.upto`).
    """
    return next(((rid, rec) for rid, rec in refs.where('classes', {'class': class_id})
                 if refs.build(rid).get('subclasses')), None)


def classes_of(recipe):
    """Классы рецепта: [(класс, подкласс или None, уровень класса)]; класс без уровня — 1. Один список на лист и бой."""
    return [(k['class'], k.get('subclass') or None, k.get('level') or 1)
            for k in recipe_field(recipe, 'classes') or [] if k.get('class')]


def classes_line(refs, recipe, part=None):
    """
    Классы рецепта строкой (`classes_text`). Одна на подзаголовок листа (`sheet._sheet_header`), строку «Класс»
    биографии (`personality`) и ответ сборки сервера конструктора (`classes_line`: сводка и печать страницы).
    `part` — часть для шапки печати героя нескольких классов: `first` — первый класс без подкласса («Колдун 4 ур.»:
    клетка «класс», подкласс — своей клеткой; `first_class_line` сервера), `rest` — без первого (строка
    «Мультикласс: …», `other_classes_line`; у одного класса — '').
    """
    classes = classes_of(recipe)
    if part == 'first':
        classes = [(kk, None, n) for kk, _pp, n in classes[:1]]
    elif part == 'rest':
        classes = classes[1:]
    return classes_text(classes, refs.title)


class Recipe:
    def assemble(self):
        r = self.r
        race, subrace, background = r.get('race'), r.get('subrace'), r.get('background')
        classes = r.get('classes') or []
        if name_fault(r.get('name')):
            self.fault('имя героя: %s' % name_fault(r.get('name')), 'name', where='')
        for field in ('race', 'background', 'classes'):
            if not r.get(field):
                self.open_field(field)
        # Значения — до источников: прибавка «при максимуме 20» и требования черт их видят.
        self.base_scores = self.scores()
        self._build_order(classes)
        own_ = None
        if subrace and race:
            rec = self._record(subrace, 'races', 'разновидность', 'subrace', in_text=True)
            if rec and rec.get('base') != race:
                self.fault('«%s» — разновидность не расы «%s»' % (subrace, race), 'subrace', where='')
            elif rec:
                own_ = subrace
        if race and self._record(race, 'races', 'раса', 'race'):
            # Разновидность заменяет поля и особенности основной расы своими (`replaces`:
            # вариант человека — прибавки, тифлинги MToF — ещё «Дьявольское наследие»).
            self._race(race, tuple(self.refs.build(own_).get('replaces') or []) if own_ else ())
        # Разновидность обязательна, если есть хоть одна не `optional`.
        subraces = fields.ids(self.refs, 'subrace', self.books, race) if race else []
        if race and not subrace and any(not self.refs.build(x).get('optional') for x in subraces):
            self.opened_choices.append({'path': 'subrace', 'title': FIELD_TITLES['subrace'], 'kind': 'subrace',
                                 'options': [{'id': x, 'title': x} for x in subraces]})
        if own_:
            self._race(own_)
        if background and self._record(background, 'backgrounds', 'предыстория', 'background'):
            self.source(background)
            feature = self._background_feature(background)
            if feature in self.refs.records:
                self.feature(feature, origin=background.lower())
            self.starting_kit(background)
        # правила создания персонажа редакции — источником каждого героя (2024: «Языки персонажа»)
        for rid in self.refs.edition_rules.hero_sources:
            self.source(rid)
        places = {}
        for cls in dict.fromkeys(self.level_order):
            level = self.level_order.count(cls)
            index = self.class_row(cls)
            if cls == self.level_order[0]:
                # первый класс — `build` целиком, со снаряжением, на 1 уровне героя
                self.source(cls)
                self.starting_kit(cls)
            else:
                self._push_event(hero_level_at(self.level_order, cls, 1), CLASS_ENTRY_ORDER, CLASS_ENTRY, cls)
            places[cls] = self._class_events(cls, level, self._subclass(cls, level, classes[index].get('subclass'), index))
        self._hero_events(places)
        self._run_events()
        self.lvl = 1
        # вещи героя — после умений (копии изобретателя, предел настройки) и до всего, что
        # считает по значениям характеристик: «Повязка интеллекта» — и число подготовленных;
        # событий вещи не ставят: их заклинания (`build.spells`) — без уровня, сразу (`_item_spell_sources`)
        self._items_in_play()
        self._preparation()
        self._check_requirements()
        self._check_conditions()
        self._check_expertise()
        self._check_weapon_choices()
        self._check_known_spells()
        self.check_line_marks()
        self.stale = sorted(set(self.choices) - self.used_paths)
        for path in self.stale:
            self.fault('такого выбора у героя нет', path)
        # прибавляемые ресурсы (`adds_to`) — к запасу, не складывающиеся (`no_stack: best`) — одной записью, когда собраны
        # все источники
        self._join_pools()
        self._join_no_stack()
        return self.sheet_doc()

    def open_field(self, field, title='', kind=''):
        """
        Несделанное поле рецепта `field` — в `open`: {path, kind — вид несделанного (нет — само поле), place — поле
        словом (`FIELD_TITLES`), title — что в нём выбрать; пусто — само поле}.
        """
        self.opened_choices.append({'path': field, 'kind': kind or field, 'place': FIELD_TITLES[field], 'title': title})

    def _build_order(self, classes):
        """
        Шкала уровней героя (`level_order`) — до расы и предыстории: черта, взятая ими (вариант человека), и числа
        расы видят итоговый уровень героя. Порядок — поле рецепта `order` (`levelscale.recipe_order`: неверный —
        ошибки и порядок по умолчанию); без `order` — порядок по умолчанию (классы подряд, с первого), молча, без
        выбора (слово игрока 20.11): `order` пишет повышение (`levelup.raised`) — порядок, как повышали. Класс без
        записи или вне книг рецепта — ошибка, его уровней в шкале нет; уровень класса вне 1–`MAX_LEVEL` — ошибка, к
        краю. Порядок с уровнями несобранных классов — `recipe_levels` (места полей рецепта `order`, `hp_rolls`), место
        в нём каждого уровня шкалы — `level_places`.
        """
        found = set()
        for i, k in enumerate(classes):
            cls, level = k.get('class'), k.get('level') or 1
            if not self._record(cls, 'classes', 'класс', 'classes/%d' % i):
                continue
            found.add(cls)
            if not 1 <= level <= MAX_LEVEL:
                self.fault('уровень класса — от 1 до %d, а не %d' % (MAX_LEVEL, level), 'classes/%d' % i, where='')
        self.recipe_levels, faults = recipe_order(class_levels(self.r), self.r.get('order'))
        self.put_faults(faults)
        self.level_places = [i for i, cls in enumerate(self.recipe_levels) if cls in found]
        self.level_order = [self.recipe_levels[i] for i in self.level_places]

    def _class_events(self, class_id, lvl, subclass):
        """
        Ставит в очередь (`_push_event`) события класса `class_id` уровня `lvl` с подклассом `subclass`. Событие уровня класса
        `k` — на уровне героя, где класс взят `k`-й раз (`hero_level_of`); суффикс выбора — уровнем класса («@4»).
        По уровням: умения уровня, потом заклинания уровня — каждый выбор видит, что герой уже
        знает к этому уровню. Умение, которое даётся снова (Увеличение характеристик, Тайны
        магии), — с выборами на каждом своём уровне. Выборы из книги заклинаний («Мастерство
        заклинателя», «Фирменное заклинание») — после заклинаний уровня: вписанное в книгу на
        этом уровне уже в ней. Данное без выбора, которое другое умение может заменить
        (`replace.given`: «Родство со стихией»), — раньше него на том же уровне: замена его уже
        видит. Заглавная запись подкласса — источником с уровня выбора подкласса (заклинания домена).
        Выбранное умением с `known` (Тайны магии) — среди известных заклинаний класса: на этом
        уровне класса новых по таблице меньше (`magical_secrets` по ключу (класс, уровень класса)).
        → (место «после заклинаний уровня», место томов) — для событий героя (`_hero_events`): заклинания,
        переписанные в книгу в игре, — после выборов книги уровня (их выбор переписанного не предлагает) и до выборов
        из книги («Мастерство заклинателя» этого уровня его видит); тома — после умений уровня.
        """
        features_ = [(rid, rec) for rid, rec in self.refs.where('classes', {'class': class_id})
                  if int(rec.get('level') or 0) <= lvl and (
                      class_feature(rec)
                      or (subclass and rec.get('subclass') == subclass and subclass_feature(rec)))]
        data = {x for rid, _rec in features_ for x in (self.refs.build(rid).get('replace') or {}).get('given') or []}
        features_ = sorted(features_, key=lambda x: (int(x[1].get('level') or 0), x[0] not in data))
        after_spells, tomes = len(features_), len(features_) + 2
        for k, (rid, rec) in enumerate(features_):
            own_one = int(rec.get('level') or 1)
            repeats = [n for n in self.refs.build(rid).get('levels') or [] if n <= lvl]
            self._push_event(self.hero_level_of(class_id, own_one), k, FEATURE, rid)
            from_spellbook = any(ch.get('spellbook') for ch in self.refs.build(rid).get('choices') or [])
            for n in repeats or [own_one]:
                self._push_event(self.hero_level_of(class_id, n), after_spells + 1 if from_spellbook else k, SOURCE, rid,
                                 '@%d' % n if repeats else '')
                for ch in self.refs.build(rid).get('choices') or []:
                    if ch.get('known') and (ch.get('level') or 0) <= lvl:
                        self.magical_secrets[(class_id, n)] = self.magical_secrets.get((class_id, n), 0) + ch.get('pick', 1)
        for n in range(1, lvl + 1):
            self._push_event(self.hero_level_of(class_id, n), after_spells, NEW_SPELLS, extra={'class': class_id})
        sub_head = self._subclass_head(class_id, subclass)
        if sub_head:
            self._push_event(self.hero_level_of(class_id, sub_head[1]), after_spells, SOURCE, sub_head[0], '')
        return after_spells, tomes

    def _hero_events(self, places):
        """
        События героя, не класса, — один раз на сборку: прочитанные тома (`_tomes`) — источником на уровне прочтения,
        после умений любого класса этого уровня (место — наибольшее из мест томов классов); заклинания, переписанные в
        книгу (`_copied_events`), — местом «после заклинаний уровня» класса с книгой волшебника (нет такого — первого
        класса). Уровень записи рецепта — с несобранными классами, событие — на своём уровне шкалы (`scale_level`).
        `places` — {класс: (место после заклинаний, место томов)} от `_class_events`. Без класса — только ошибки
        переписанного (`_copied_without_class`).
        """
        if not places:
            self._copied_without_class()
            return
        for t in self._tomes():
            self._push_event(self.scale_level(t['level']), max(p[1] for p in places.values()), SOURCE, t['id'], '')
        book = next((cls for cls in places if any((self.refs.build(rid).get('spellcasting') or {}).get('spellbook')
                                                  for rid, _rec in self.refs.where('classes', {'class': cls}))),
                    next(iter(places)))
        self._copied_events(places[book][0])

    def _push_event(self, n, order, kind, rid=None, suffix=None, extra=None):
        """
        Событие сборки в очередь: на уровне `n`, местом `order` среди событий уровня, вида `kind`
        (`EVENT_KINDS`), запись `rid`, суффикс выбора `suffix` (`@5` у повторяемого умения), `extra` — что
        ещё нужно виду (подпись расы, заклинание особенности). Порядок — (уровень, место, вид), при
        равенстве — порядок постановки. Ставить можно и во время прогона (`_run_events`): событие
        уровнем выше наступит в свой черёд.
        """
        heapq.heappush(self.events, (n, order, kind, next(self.event_seq), rid, suffix, extra))

    def _run_events(self):
        """
        Прогон очереди событий по порядку: `self.lvl` — уровень героя события; запись с требованием
        (`requires`) — только если оно выполнено к её уровню («Идеальная броня (страж)» —
        бронику с моделью «Страж»); умение, которое уже дал класс, взятый раньше (`_no_stack_taken`), — не наступает;
        дальше — функция вида из `EVENT_KINDS`.
        """
        while self.events:
            n, _order, kind, _seq, rid, suffix, extra = heapq.heappop(self.events)
            self.lvl = n
            reqs = self.refs.build(rid).get('requires') if rid else None
            if (reqs and not self._met(reqs, rid, n)) or self._no_stack_taken(rid):
                continue
            self.EVENT_KINDS[kind](self, n, rid, suffix, extra)

    def _no_stack_taken(self, rid):
        """
        Умение записи `rid` не складывается между классами и его уже дал другой класс (`build.no_stack: first`:
        «Защита без доспехов» варвара и монаха, PHB, гл. 6): у героя есть умение с тем же заголовком записи и тем же
        ключом от другой записи. Тогда событие записи не наступает — ни строки умения, ни её `build` (КД). События идут
        по уровню героя: «уже есть» — от класса, взятого раньше по `order`. Правило — `nostack.no_stack_repeat` (его же
        берёт справочник героя движка).
        """
        return no_stack_repeat(rid, [u[0] for u in self.features_], self.refs.build, self.refs.title)

    def _on_feature(self, n, rid, suffix, extra):
        """Умение класса или подкласса — строкой листа."""
        self.feature(rid)

    def _on_source(self, n, rid, suffix, extra):
        """Запись — источником: её `build` (выборы уровня — с суффиксом `suffix`)."""
        self.source(rid, at=suffix)

    def _on_new_spells(self, n, rid, suffix, extra):
        """Новые заговоры и заклинания класса события (`extra['class']`) на уровне героя `n`."""
        self._new_spells(n, extra['class'])

    def _on_trait(self, n, rid, suffix, extra):
        """
        Особенность расы с `level` («Сияющая душа» аасимара — с 3-го) на своём уровне героя: умение листа с
        подписью расы (`extra['label']`) и источник; её заклинания уровнем выше — своими событиями.
        """
        self.feature(rid, origin=extra['label'])
        self.source(rid)

    def _on_innate_spell(self, n, rid, suffix, extra):
        """
        Заклинание особенности `rid` с `level` выше уровня, на котором особенность дана (`extra`: `spell` — запись
        `build.spells.spells[]`, `grant` — выдача особенности в `innate`): учится на своём уровне
        (`_innate_spell`). Особенность, к этому уровню забытая (`_forget` снял её из `innate`) или забытая и
        взятая снова (у новой выдачи своё событие), по этой выдаче его не даёт; в данных такого нет — поздние
        заклинания только у рас и «Глаз тьмы», их не заменяют.
        """
        if self.innate.get(rid) is extra['grant']:
            self._innate_spell(rid, extra['spell'])

    def _on_copied(self, n, rid, suffix, extra):
        """Заклинание, переписанное в книгу в игре (`extra`: номер в `spellbook_copied`, id, уровень)."""
        self._copy_into_book(n, extra['index'], extra['id'], extra['level'])

    def _on_class_entry(self, n, rid, suffix, extra):
        """Класс `rid`, взятый не первым, на уровне героя `n` его 1-го уровня (`multiclass._enter_class`)."""
        self._enter_class(n, rid)

    EVENT_KINDS = {FEATURE: _on_feature, SOURCE: _on_source, NEW_SPELLS: _on_new_spells, TRAIT: _on_trait,
                   INNATE_SPELL: _on_innate_spell, COPIED: _on_copied, CLASS_ENTRY: _on_class_entry}

    def _subclass(self, class_id, lvl, chosen, index):
        """
        Подкласс класса `class_id` (строка `index` рецепта `classes`, уровень класса `lvl`) — id заглавной записи (её же
        значение поля `subclass` у записей подкласса) — или None. Предлагаются заглавные записи из `subclasses` умения
        класса, с его уровня, — книг рецепта; в варианте `title` — название для показа. Не выбран — открытый выбор
        `classes/<index>/subclass` (`kind: subclass`): путь — место ответа в рецепте, он же — у ошибок подкласса.
        """
        path = 'classes/%d/subclass' % index
        feature = subclass_from(self.refs, class_id)
        if not feature:
            if chosen:
                self.fault('у класса «%s» подкласс не размечен' % class_id, path, where='')
            return None
        rid, rec = feature
        from_level = int(rec.get('level') or 1)
        every = self.refs.build(rid)['subclasses']
        options = [x for x in every if not self.refs.hidden(x, self.books)]
        if lvl < from_level:
            if chosen:
                self.fault('подкласс выбирается с %d уровня' % from_level, path, where='')
            return None
        if not chosen:
            self.opened_choices.append({'path': path, 'title': 'Подкласс', 'kind': 'subclass',
                                 'source': rid, 'source_ref': 'classes', 'class': class_id,
                                 'options': [{'id': x, 'title': self.refs.title(x), 'record': x} for x in options]})
            return None
        if chosen in every and chosen not in options:
            self.fault('подкласс «%s»: %s' % (chosen, self.refs.hidden(chosen, self.books)), path, where='')
            return None
        if chosen not in options:
            self.fault('подкласс «%s» — нет среди: %s' % (chosen, ', '.join(options)), path, where='')
            return None
        return chosen

    def _subclass_head(self, class_id, subclass):
        """(заглавная запись выбранного подкласса, уровень выбора) или None."""
        if not subclass:
            return None
        for rid, rec in self.refs.where('classes', {'class': class_id}):
            if subclass in (self.refs.build(rid).get('subclasses') or []):
                return subclass, int(rec.get('level') or 1)
        return None

    def _tomes(self):
        """
        Прочитанные тома и руководства (рецепт `tomes`: `[{id, level}]`, повторять можно) — записи
        `magic-items`, которые читаются (`kinds.is_tome`: 2014 — с `asi_max_raise`, 2024 — с `asi_max: 30`); уровень
        прочтения — уровень героя (целое; не назван — 1), не выше нынешнего, по рецепту (`character_level`). Неверное —
        ошибкой, такой том не применяется.
        """
        out, lvl = [], character_level(self.r)
        for i, t in enumerate(self.r.get('tomes') or []):
            rid, n = t.get('id'), t.get('level')
            n = 1 if n is None else n
            if self.refs.file.get(rid) != 'magic-items' or not is_tome(self.refs.build(rid)):
                self.fault('«%s» — не том и не руководство справочника магических предметов' % rid, 'tomes/%d' % i)
            elif type(n) is not int:
                self.fault('«%s» — уровень прочтения %r: нужно число от 1 до %d (уровень героя)' % (rid, n, lvl), 'tomes/%d' % i)
            elif not 1 <= n <= lvl:
                self.fault('«%s» прочитан на %d уровне, а уровень героя — %d' % (rid, n, lvl), 'tomes/%d' % i)
            else:
                out.append({'id': rid, 'level': n})
        return out

    def _background_feature(self, background):
        """
        Умение предыстории — поле записи `feature`; `feature_options` сборки — умения, которые
        можно взять вместо него (благородный — «Слуги» вместо «Привилегированности»): выбор по
        желанию `<предыстория>#feature`, без ответа — умение записи. Того, что у записи и так
        есть, среди вариантов нет: рыцарю, у которого «Слуги», выбирать не из чего.
        """
        feature = self.refs.get(background).get('feature')
        other_features = [x for x in self.refs.build(background).get('feature_options') or [] if x != feature]
        if not other_features:
            return feature
        x = self.choice('%s#feature' % background, {'title': 'Умение вместо «%s»' % self.refs.title(feature),
                                             'pick': 1, 'features': other_features},
                       to_open=False, extra_={'optional': True})
        return x[0] if x else feature

    def _record(self, rid, ref, what, path, in_text=False):
        """
        Запись рецепта места `path` или None с ошибкой: нет такой или её книга не включена. `what` — слово места
        («раса», «класс»): местом ошибки (`Fault.where`), а `in_text` — началом текста, когда без него неясно, чего
        нет (разновидность: её место на странице — раса).
        """
        try:
            rec = self.refs.get(rid, ref)
        except RefError:
            text = 'нет записи «%s» в справочнике %s' % (rid, ref)
        else:
            why = self.refs.hidden(rid, self.books)
            text = why and '«%s» — %s' % (rid, why)
        if not text:
            return rec
        self.fault('%s: %s' % (what, text) if in_text else text, path, where='' if in_text else what)
        return None

    def _race(self, rid, except_=()):
        """
        Раса или разновидность: её `build`, затем особенности из `traits` — умениями листа со
        своим `build`. Особенность с полем записи `level` («Сияющая душа» аасимара — с 3-го) —
        событием на этот уровень героя (`TRAIT`, раньше событий класса того же уровня), если герой
        до него дорос; без класса уровень героя 1, поздних событий нет. `except_` — что заменила
        разновидность (`replaces`): поля `build` и id особенностей расы — такой особенности у героя нет
        вовсе, событие для неё не ставится.
        """
        self.source(rid, except_=except_)
        for t in self.refs.get(rid).get('traits') or []:
            if isinstance(t, str) and t in self.refs.records:
                own_one = int(self.refs.get(t).get('level') or 0)
                if t in except_ or own_one > self.sheet_axis_level():
                    continue
                if own_one > 1:
                    self._push_event(own_one, RACE_ORDER, TRAIT, t, extra={'label': rid.lower()})
                    continue
                self.feature(t, origin=rid.lower())
                self.source(t)
