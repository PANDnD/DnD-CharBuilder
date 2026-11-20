# -*- coding: utf-8 -*-
"""
Сборка по рецепту: раса и разновидность, предыстория, класс и подкласс, умения по
уровням — порядок, в котором применяются источники; в конце — лист.
"""
import heapq

from .kinds import class_feature, subclass_feature
from .levelscale import hero_level_at, recipe_order
from .nostack import no_stack_repeat
from .refs import RefError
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
    уровней классов), от 1 до 20: без сборки — бой
    (`dmlib.hero.class_level`: заговоры `by_level`), уровень прочтения тома и переписанного в книгу «сейчас»
    (`dmlib.commands.char_gear`, `spellbook.with_copied`). Сборка берёт уровень героя со своей шкалы (`hero_level`).
    """
    return max(1, len(hero_order(recipe)))


def hero_order(recipe):
    """
    Порядок уровней рецепта, по которому собирается лист: `order[i]` — класс уровня героя `i + 1`
    (`levelscale.recipe_order`: верное поле `order`, иначе классы подряд; не больше 20), без ошибок. Уровень героя
    (`character_level`) и повышение уровня (`levelup`: прежние уровни стоят, новый — последним).
    """
    return recipe_order(class_levels(recipe), recipe.get('order'))[0]


def hp_rolls(recipe, level):
    """
    Выброшенное на кости хитов по уровням героя 1…`level` — поле рецепта `hp_rolls` (`[i]` — уровень героя `i + 1`, как
    у `order`; без модификатора Телосложения), ровно `level` значений: поля нет, оно `null` или короче — None (уровень
    средним), длиннее — обрезано. Без проверки значений (её делает сборка, `Лист.level_rolls`). Одно приведение на
    хиты листа и повышение (`levelup.raised`, `levelup.review`): нет поля и хвост из `null` — одно и то же.
    """
    rolls = recipe.get('hp_rolls')
    return ((list(rolls) if isinstance(rolls, list) else []) + [None] * level)[:level]


def class_levels(recipe):
    """Классы рецепта с уровнями: [(класс, уровень)], уровень — от 1 до 20 (класс без уровня — 1)."""
    return [(k.get('class'), max(1, min(20, int(k.get('level') or 1)))) for k in recipe.get('classes') or []]


def classes_text(classes, subclass_title):
    """
    Классы строкой: «Воин (Чемпион) 5 ур.», мультикласс — через запятую. `classes` — [(класс, подкласс или None,
    уровень или None)] (уровень None — «ур.» не пишется: подзаголовок без рецепта); `subclass_title` — подпись подкласса
    (у конструктора — `refs.title`, у движка — заголовок индекса). Одна на лист, биографию и сводку героя движка.
    """
    return ', '.join('%s%s%s' % (kk, ' (%s)' % subclass_title(pp) if pp else '', ' %s ур.' % n if n else '')
                     for kk, pp, n in classes)


def classes_of(recipe):
    """Классы рецепта: [(класс, подкласс или None, уровень класса)]; класс без уровня — 1. Один список на лист и бой."""
    return [(k['class'], k.get('subclass') or None, int(k.get('level') or 1))
            for k in recipe.get('classes') or [] if k.get('class')]


def classes_line(refs, recipe, part=None):
    """
    Классы рецепта строкой (`classes_text`). Одна на подзаголовок листа (`sheet._лист_шапка`), строку «Класс»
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


class Рецепт:
    def собрать(self):
        r = self.r
        раса, разн, пред = r.get('race'), r.get('subrace'), r.get('background')
        классы = r.get('classes') or []
        if name_fault(r.get('name')):
            self.ошибки.append('имя героя: %s' % name_fault(r.get('name')))
        for поле, что in (('race', 'раса'), ('background', 'предыстория'), ('classes', 'класс')):
            if not r.get(поле):
                self.открыто.append({'path': поле, 'title': что, 'kind': поле})
        # Значения — до источников: прибавка «при максимуме 20» и требования черт их видят.
        self.база = self.значения()
        self._build_order(классы)
        своя = None
        if разн and раса:
            rec = self._запись(разн, 'races', 'разновидность')
            if rec and rec.get('base') != раса:
                self.ошибки.append('«%s» — разновидность не расы «%s»' % (разн, раса))
            elif rec:
                своя = разн
        if раса and self._запись(раса, 'races', 'раса'):
            # Разновидность заменяет поля и особенности основной расы своими (`replaces`:
            # вариант человека — прибавки, тифлинги MToF — ещё «Дьявольское наследие»).
            self._раса(раса, tuple(self.refs.build(своя).get('replaces') or []) if своя else ())
        # Разновидность обязательна, если есть хоть одна не `optional`.
        if раса and not разн and any(not self.refs.build(x).get('optional') for x in self.разновидности(раса)):
            self.открыто.append({'path': 'subrace', 'title': 'разновидность', 'kind': 'subrace',
                                 'options': [{'id': x, 'title': x} for x in self.разновидности(раса)]})
        if своя:
            self._раса(своя)
        if пред and self._запись(пред, 'backgrounds', 'предыстория'):
            self.источник(пред)
            умение = self._умение_предыстории(пред)
            if умение in self.refs.records:
                self.умение(умение, откуда=пред.lower())
            self.снаряжение(пред)
        places = {}
        for cls in dict.fromkeys(self.level_order):
            level = self.level_order.count(cls)
            index = next(i for i, k in enumerate(классы) if k.get('class') == cls)
            if cls == self.level_order[0]:
                # первый класс — `build` целиком, со снаряжением, на 1 уровне героя
                self.источник(cls)
                self.снаряжение(cls)
            else:
                self._push_event(hero_level_at(self.level_order, cls, 1), CLASS_ENTRY_ORDER, CLASS_ENTRY, cls)
            places[cls] = self._class_events(cls, level, self._подкласс(cls, level, классы[index].get('subclass'), index))
        self._hero_events(places)
        self._run_events()
        self.ур = 1
        # вещи героя — после умений (копии изобретателя, предел настройки) и до всего, что
        # считает по значениям характеристик: «Повязка интеллекта» — и число подготовленных;
        # событий вещи не ставят: их заклинания (`build.spells`) — без уровня, сразу (`_item_spell_sources`)
        self._вещи_в_деле()
        self._подготовка()
        self._проверить_требования()
        self._проверить_условия()
        self._проверить_компетентность()
        self._проверить_оружие_на_выбор()
        self.check_line_marks()
        self.устарело = sorted(set(self.выборы) - self.использовано)
        for путь in self.устарело:
            self.ошибки.append('%s: такого выбора у героя нет' % путь)
        # прибавляемые ресурсы (`adds_to`) — к запасу, не складывающиеся (`no_stack: best`) — одной записью, когда собраны
        # все источники
        self._join_pools()
        self._join_no_stack()
        return self.лист()

    def _build_order(self, классы):
        """
        Шкала уровней героя (`level_order`) — до расы и предыстории: черта, взятая ими (вариант человека), и числа
        расы видят итоговый уровень героя. Порядок — поле рецепта `order` (`levelscale.recipe_order`: неверный —
        ошибки и порядок по умолчанию); без `order` — порядок по умолчанию (классы подряд, с первого), молча, без
        выбора (слово игрока 20.11): `order` пишет повышение (`levelup.raised`) — порядок, как повышали. Класс без
        записи или вне книг рецепта — ошибка, его уровней в шкале нет; уровень класса вне 1–20 — ошибка, к краю.
        """
        found = set()
        for k in классы:
            cls, level = k.get('class'), int(k.get('level') or 1)
            if not self._запись(cls, 'classes', 'класс'):
                continue
            found.add(cls)
            if not 1 <= level <= 20:
                self.ошибки.append('уровень класса — от 1 до 20, а не %d' % level)
        order, faults = recipe_order(class_levels(self.r), self.r.get('order'))
        self.ошибки += faults
        self.level_order = [cls for cls in order if cls in found]

    def _class_events(self, кл, ур, подкласс):
        """
        Ставит в очередь (`_push_event`) события класса `кл` уровня `ур` с подклассом `подкласс`. Событие уровня класса
        `k` — на уровне героя, где класс взят `k`-й раз (`hero_level_of`); суффикс выбора — уровнем класса («@4»).
        По уровням: умения уровня, потом заклинания уровня — каждый выбор видит, что герой уже
        знает к этому уровню. Умение, которое даётся снова (Увеличение характеристик, Тайны
        магии), — с выборами на каждом своём уровне. Выборы из книги заклинаний («Мастерство
        заклинателя», «Фирменное заклинание») — после заклинаний уровня: вписанное в книгу на
        этом уровне уже в ней. Данное без выбора, которое другое умение может заменить
        (`replace.given`: «Родство со стихией»), — раньше него на том же уровне: замена его уже
        видит. Заглавная запись подкласса — источником с уровня выбора подкласса (заклинания домена).
        Выбранное умением с `known` (Тайны магии) — среди известных заклинаний класса: на этом
        уровне класса новых по таблице меньше (`секреты` по ключу (класс, уровень класса)).
        → (место «после заклинаний уровня», место томов) — для событий героя (`_hero_events`): заклинания,
        переписанные в книгу в игре, — после выборов книги уровня (их выбор переписанного не предлагает) и до выборов
        из книги («Мастерство заклинателя» этого уровня его видит); тома — после умений уровня.
        """
        умения = [(rid, rec) for rid, rec in self.refs.where('classes', {'class': кл})
                  if int(rec.get('level') or 0) <= ур and (
                      class_feature(rec)
                      or (подкласс and rec.get('subclass') == подкласс and subclass_feature(rec)))]
        данные = {x for rid, _rec in умения for x in (self.refs.build(rid).get('replace') or {}).get('given') or []}
        умения = sorted(умения, key=lambda x: (int(x[1].get('level') or 0), x[0] not in данные))
        after_spells, tomes = len(умения), len(умения) + 2
        for k, (rid, rec) in enumerate(умения):
            своё = int(rec.get('level') or 1)
            повторы = [n for n in self.refs.build(rid).get('levels') or [] if n <= ур]
            self._push_event(self.hero_level_of(кл, своё), k, FEATURE, rid)
            из_книги = any(ch.get('spellbook') for ch in self.refs.build(rid).get('choices') or [])
            for n in повторы or [своё]:
                self._push_event(self.hero_level_of(кл, n), after_spells + 1 if из_книги else k, SOURCE, rid,
                                 '@%d' % n if повторы else '')
                for ch in self.refs.build(rid).get('choices') or []:
                    if ch.get('known') and (ch.get('level') or 0) <= ур:
                        self.секреты[(кл, n)] = self.секреты.get((кл, n), 0) + ch.get('pick', 1)
        for n in range(1, ур + 1):
            self._push_event(self.hero_level_of(кл, n), after_spells, NEW_SPELLS, extra={'class': кл})
        глава = self._глава_подкласса(кл, подкласс)
        if глава:
            self._push_event(self.hero_level_of(кл, глава[1]), after_spells, SOURCE, глава[0], '')
        return after_spells, tomes

    def _hero_events(self, places):
        """
        События героя, не класса, — один раз на сборку: прочитанные тома (`_тома`) — источником на уровне прочтения,
        после умений любого класса этого уровня (место — наибольшее из мест томов классов); заклинания, переписанные в
        книгу (`_copied_events`), — местом «после заклинаний уровня» класса с книгой волшебника (нет такого — первого
        класса). `places` — {класс: (место после заклинаний, место томов)} от `_class_events`. Без класса — только
        ошибки переписанного (`_copied_without_class`).
        """
        if not places:
            self._copied_without_class()
            return
        for t in self._тома(self.hero_level()):
            self._push_event(t['level'], max(p[1] for p in places.values()), SOURCE, t['id'], '')
        book = next((cls for cls in places if any((self.refs.build(rid).get('spellcasting') or {}).get('spellbook')
                                                  for rid, _rec in self.refs.where('classes', {'class': cls}))),
                    next(iter(places)))
        self._copied_events(self.hero_level(), places[book][0])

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
        Прогон очереди событий по порядку: `self.ур` — уровень героя события; запись с требованием
        (`requires`) — только если оно выполнено к её уровню («Идеальная броня (страж)» —
        бронику с моделью «Страж»); умение, которое уже дал класс, взятый раньше (`_no_stack_taken`), — не наступает;
        дальше — функция вида из `EVENT_KINDS`.
        """
        while self.events:
            n, _order, kind, _seq, rid, suffix, extra = heapq.heappop(self.events)
            self.ур = n
            треб = self.refs.build(rid).get('requires') if rid else None
            if (треб and not self._выполнено(треб, rid, n)) or self._no_stack_taken(rid):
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
        return no_stack_repeat(rid, [u[0] for u in self.умения], self.refs.build, self.refs.title)

    def _on_feature(self, n, rid, suffix, extra):
        """Умение класса или подкласса — строкой листа."""
        self.умение(rid)

    def _on_source(self, n, rid, suffix, extra):
        """Запись — источником: её `build` (выборы уровня — с суффиксом `suffix`)."""
        self.источник(rid, при=suffix)

    def _on_new_spells(self, n, rid, suffix, extra):
        """Новые заговоры и заклинания класса события (`extra['class']`) на уровне героя `n`."""
        self._новые_заклинания(n, extra['class'])

    def _on_trait(self, n, rid, suffix, extra):
        """
        Особенность расы с `level` («Сияющая душа» аасимара — с 3-го) на своём уровне героя: умение листа с
        подписью расы (`extra['label']`) и источник; её заклинания уровнем выше — своими событиями.
        """
        self.умение(rid, откуда=extra['label'])
        self.источник(rid)

    def _on_innate_spell(self, n, rid, suffix, extra):
        """
        Заклинание особенности `rid` с `level` выше уровня, на котором особенность дана (`extra`: `spell` — запись
        `build.spells.spells[]`, `grant` — выдача особенности в `врождённые`): учится на своём уровне
        (`_innate_spell`). Особенность, к этому уровню забытая (`_забыть` снял её из `врождённые`) или забытая и
        взятая снова (у новой выдачи своё событие), по этой выдаче его не даёт; в данных такого нет — поздние
        заклинания только у рас и «Глаз тьмы», их не заменяют.
        """
        if self.врождённые.get(rid) is extra['grant']:
            self._innate_spell(rid, extra['spell'])

    def _on_copied(self, n, rid, suffix, extra):
        """Заклинание, переписанное в книгу в игре (`extra`: номер в `spellbook_copied` и id), на своём уровне."""
        self._copy_into_book(n, extra['index'], extra['id'])

    def _on_class_entry(self, n, rid, suffix, extra):
        """Класс `rid`, взятый не первым, на уровне героя `n` его 1-го уровня (`multiclass._enter_class`)."""
        self._enter_class(n, rid)

    EVENT_KINDS = {FEATURE: _on_feature, SOURCE: _on_source, NEW_SPELLS: _on_new_spells, TRAIT: _on_trait,
                   INNATE_SPELL: _on_innate_spell, COPIED: _on_copied, CLASS_ENTRY: _on_class_entry}

    def _подкласс(self, кл, ур, выбран, index):
        """
        Подкласс класса `кл` (строка `index` рецепта `classes`, уровень класса `ур`) — id заглавной записи (её же
        значение поля `subclass` у записей подкласса) — или None. Предлагаются заглавные записи из `subclasses` умения
        класса, с его уровня, — книг рецепта; в варианте `title` — название для показа. Не выбран — открытый выбор
        `classes/<index>/subclass` (`kind: subclass`): путь — место ответа в рецепте.
        """
        умение = next(((rid, rec) for rid, rec in self.refs.where('classes', {'class': кл})
                       if self.refs.build(rid).get('subclasses')), None)
        if not умение:
            if выбран:
                self.ошибки.append('у класса «%s» подкласс не размечен' % кл)
            return None
        rid, rec = умение
        с_уровня = int(rec.get('level') or 1)
        every = self.refs.build(rid)['subclasses']
        варианты = [x for x in every if not self.refs.hidden(x, self.books)]
        if ур < с_уровня:
            if выбран:
                self.ошибки.append('подкласс выбирается с %d уровня' % с_уровня)
            return None
        if not выбран:
            self.открыто.append({'path': 'classes/%d/subclass' % index, 'title': 'подкласс', 'kind': 'subclass',
                                 'source': rid, 'source_ref': 'classes',
                                 'options': [{'id': x, 'title': self.refs.title(x), 'record': x} for x in варианты]})
            return None
        if выбран in every and выбран not in варианты:
            self.ошибки.append('подкласс «%s»: %s' % (выбран, self.refs.hidden(выбран, self.books)))
            return None
        if выбран not in варианты:
            self.ошибки.append('подкласс «%s» — нет среди: %s' % (выбран, ', '.join(варианты)))
            return None
        return выбран

    def _глава_подкласса(self, кл, подкласс):
        """(заглавная запись выбранного подкласса, уровень выбора) или None."""
        if not подкласс:
            return None
        for rid, rec in self.refs.where('classes', {'class': кл}):
            if подкласс in (self.refs.build(rid).get('subclasses') or []):
                return подкласс, int(rec.get('level') or 1)
        return None

    def _тома(self, ур):
        """
        Прочитанные тома и руководства (рецепт `tomes`: `[{id, level}]`, повторять можно) — записи
        `magic-items` с `asi_max_raise`; уровень прочтения — уровень героя, не выше `ур` (нынешнего уровня героя).
        Неверное — ошибкой, такой том не применяется.
        """
        out = []
        for i, t in enumerate(self.r.get('tomes') or []):
            rid, n = (t or {}).get('id'), int((t or {}).get('level') or 1)
            if self.refs.file.get(rid) != 'magic-items' or not self.refs.build(rid).get('asi_max_raise'):
                self.ошибки.append('tomes/%d: «%s» — не том и не руководство справочника магических предметов' % (i, rid))
            elif not 1 <= n <= ур:
                self.ошибки.append('tomes/%d: «%s» прочитан на %d уровне, а уровень героя — %d' % (i, rid, n, ур))
            else:
                out.append({'id': rid, 'level': n})
        return out

    def _умение_предыстории(self, пред):
        """
        Умение предыстории — поле записи `feature`; `feature_options` сборки — умения, которые
        можно взять вместо него (благородный — «Слуги» вместо «Привилегированности»): выбор по
        желанию `<предыстория>#feature`, без ответа — умение записи. Того, что у записи и так
        есть, среди вариантов нет: рыцарю, у которого «Слуги», выбирать не из чего.
        """
        умение = self.refs.get(пред).get('feature')
        другие = [x for x in self.refs.build(пред).get('feature_options') or [] if x != умение]
        if not другие:
            return умение
        x = self.выбор('%s#feature' % пред, {'title': 'Умение вместо «%s»' % self.refs.title(умение),
                                             'pick': 1, 'features': другие},
                       открыть=False, доп={'optional': True})
        return x[0] if x else умение

    def разновидности(self, раса):
        """Разновидности расы, размеченные для сборки (с `build`), книг рецепта."""
        return [rid for rid, rec in self.refs.records.items()
                if self.refs.file[rid] == 'races' and rec.get('build') and not self.refs.hidden(rid, self.books)
                and rec.get('base') == раса]

    def _запись(self, rid, ref, что):
        """Запись рецепта (раса, класс) или None с ошибкой: нет такой или её книга не включена."""
        try:
            rec = self.refs.get(rid, ref)
        except RefError:
            self.ошибки.append('%s: нет записи «%s» в справочнике %s' % (что, rid, ref))
            return None
        why = self.refs.hidden(rid, self.books)
        if why:
            self.ошибки.append('%s «%s»: %s' % (что, rid, why))
            return None
        return rec

    def _раса(self, rid, кроме=()):
        """
        Раса или разновидность: её `build`, затем особенности из `traits` — умениями листа со
        своим `build`. Особенность с полем записи `level` («Сияющая душа» аасимара — с 3-го) —
        событием на этот уровень героя (`TRAIT`, раньше событий класса того же уровня), если герой
        до него дорос; без класса уровень героя 1, поздних событий нет. `кроме` — что заменила
        разновидность (`replaces`): поля `build` и id особенностей расы — такой особенности у героя нет
        вовсе, событие для неё не ставится.
        """
        self.источник(rid, кроме=кроме)
        for t in self.refs.get(rid).get('traits') or []:
            if isinstance(t, str) and t in self.refs.records:
                своё = int(self.refs.get(t).get('level') or 0)
                if t in кроме or своё > self.sheet_axis_level():
                    continue
                if своё > 1:
                    self._push_event(своё, RACE_ORDER, TRAIT, t, extra={'label': rid.lower()})
                    continue
                self.умение(t, откуда=rid.lower())
                self.источник(t)
