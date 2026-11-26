# -*- coding: utf-8 -*-
"""
Сборка, раздел «класс, взятый не первым» (PHB, глава 6 «Мультиклассирование»; изобретатель — TCE): вход в класс на
уровне героя его первого взятия — требования к характеристикам и что класс даёт (`build.multiclass` и поля `build`
класса из белого списка). Первый класс даёт `build` целиком (`recipe.assemble`).
"""
from .abilities import ABILITIES, ability_titles
from .kinds import class_head
from .levelscale import MAX_LEVEL, hero_level_at
from .ownedline import LINE_TITLES, line_marks, marks_by_name, owned_line
from .refs import RefError

# Поля `build` головы класса, которые класс, взятый не первым, даёт сверх `build.multiclass`: кость хитов и пометки к
# строкам владений («не из металла» друида). Прочие поля головы (спасброски, владения, выбор навыков, стартовое
# снаряжение) — только первому классу; владения и выборы второго — `build.multiclass`. Сверка данных:
# `refcheck_data` (поле головы класса вне этого списка и не владение — замечание).
SECOND_CLASS_FIELDS = ('hit_die', 'marks')
# Поля головы класса, которые второй класс берёт не из `build`, а из `build.multiclass` (или не берёт вовсе).
FIRST_CLASS_FIELDS = ('saves', 'armor', 'weapons', 'tools', 'choices', 'equipment', 'multiclass')
# Место `build.multiclass` в `build` класса — часть пути выборов: `"Плут#multiclass/choices/0"`.
MULTICLASS_ROOT = 'multiclass/'


def requires_by_ability(rows):
    """
    Строки требований мультикласса (`Multiclass._requirement_rows`) → {характеристика: [{class, min, any, ok, have, met}]}:
    форма `class_requires` сборки и `requires` кандидата `class_offers` — состояние требований героя, не форма данных
    `build.multiclass.requires`.
    """
    out = {}
    for row in rows:
        out.setdefault(row['ability'], []).append({k: v for k, v in row.items() if k != 'ability'})
    return out


def multiclass_text(refs, cls):
    """
    Владения класса `cls`, взятого не первым, словами (`build.multiclass`): строка на вид владения — названия с пометками
    класса («Средний доспех (не из металла)» друида), последней — выборы по названиям; не даёт ничего — так и сказано.
    Раздел «Владения при мультиклассе» карточки класса на странице.
    """
    head = refs.build(cls)
    given = head.get('multiclass') or {}
    marks = line_marks(head.get('marks'))
    lines = ['%s: %s' % (LINE_TITLES[kind], owned_line([refs.title(x) for x in given[kind]], marks_by_name(marks, kind)))
             for kind in ('armor', 'weapons', 'tools') if given.get(kind)]
    if given.get('choices'):
        lines.append('На выбор: %s' % ', '.join(c['title'].lower() for c in given['choices']))
    return '\n'.join(lines) or 'Новых владений нет.'


class Multiclass:
    def _enter_class(self, n, cls):
        """
        Класс `cls`, взятый не первым, на уровне героя `n` его 1-го уровня: требования (`_check_multiclass_requires`),
        затем источником — `build.multiclass` без `requires` и поля `SECOND_CLASS_FIELDS` головы класса; выборы —
        путём `<класс>#multiclass/…`. Стартового снаряжения нет.
        """
        self._check_multiclass_requires(n, cls)
        head = self.refs.build(cls)
        given = {k: v for k, v in (head.get('multiclass') or {}).items() if k != 'requires'}
        given.update({k: head[k] for k in SECOND_CLASS_FIELDS if k in head})
        self.source(cls, b=given, root=MULTICLASS_ROOT)

    def _check_multiclass_requires(self, n, cls):
        """
        Требования к характеристикам при взятии класса `cls` на уровне героя `n` (`_multiclass_faults` строк классов героя
        к этому уровню, новый среди них). Не выполнено — ошибка сборки с классом и характеристиками; класс всё равно
        взят: лист собирается. Уровень в словах и путь `order/<i>` — по рецепту (`recipe_level`): место в порядке
        уровней, и когда `order` в рецепте нет (классы подряд).
        """
        level = self.recipe_level(n)
        for why in self._multiclass_faults(self._entry_rows(n, self.hero_classes(n))):
            self.fault('«%s» на %d уровне героя — %s' % (cls, level, why), 'order/%d' % (level - 1))

    def _entry_rows(self, n, classes):
        """
        Строки требований (`_requirement_rows`) классов `classes` (классы героя и новый) при взятии нового класса на
        уровне героя `n` (PHB, гл. 6: требования всех классов героя и нового) — по порядку `classes`.
        """
        return [row for cls in classes for row in self._requirement_rows(cls, n)]

    def _multiclass_faults(self, rows):
        """
        Невыполненные требования к характеристикам строками `rows` (`_entry_rows`): класс, у которого есть строка с `ok`
        False. → [«требование «Плут»: Ловкость 13, у героя 12»]. Одна фраза на ошибку сборки
        (`_check_multiclass_requires`) и причину в списке классов страницы (`class_offers`).
        """
        by_class = {}
        for row in rows:
            by_class.setdefault(row['class'], []).append(row)
        return ['требование «%s»: %s' % (cls, self._requirement_words(own))
                for cls, own in by_class.items() if any(row['ok'] is False for row in own)]

    def class_requires(self):
        """
        Требования мультикласса классов героя для страницы (шаги «Характеристики» и «Класс») — {характеристика: [{class,
        min, any, ok, have, met}]} (`requires_by_ability` строк `_requirement_rows`), классы — по порядку первого взятия. Класс, взятый
        не первым, — на уровне героя своего 1-го уровня; первый — на уровне взятия второго класса (там его проверяет
        сборка; значения потом только растут). Герой одного класса — {}: требования мультикласса к нему не относятся.
        """
        classes = self.hero_classes()
        if len(classes) < 2:
            return {}
        entry = {cls: hero_level_at(self.level_order, cls, 1) for cls in classes[1:]}
        entry[classes[0]] = entry[classes[1]]
        return requires_by_ability(row for cls in classes for row in self._requirement_rows(cls, entry[cls]))

    def _requirement_rows(self, cls, n):
        """
        Требование к характеристикам класса `cls` (`build.multiclass.requires`) при взятии нового класса на уровне героя
        `n` — строками, одна на характеристику: {ability, class, min, any, ok, have, met}. Значения — с прибавками до этого
        уровня (журнал не позже `n − 1`, `_ability_value`). `any` — характеристики группы «или» (воин: Сила или
        Ловкость) или None. `met` — хватает ли этой характеристики (`_ability_faults`); `ok` у «и» — она же, у «или» — вся
        группа (`_met`); характеристик в рецепте нет — `ok`, `met` и `have` None. Ключ требования не `abilities` (или группа `any` из
        `abilities`) — RefError: строками его не проверить, молча выполненным он не считается.
        """
        req = (self.refs.build(cls).get('multiclass') or {}).get('requires') or {}
        unknown = sorted(set(req) - {'any' if 'any' in req else 'abilities'}
                         | {k for part in req.get('any') or [] for k in part if k != 'abilities'})
        if unknown:
            raise RefError('«%s»: в build.multiclass.requires ключ %s — требование мультикласса знает только '
                           '`abilities` и `any` из `abilities`' % (cls, ', '.join(unknown)))
        parts = req.get('any') or [req]
        group = [a for part in parts for a in part.get('abilities') or {}] if 'any' in req else None
        checked = self.base_scores is not None
        whole = self._met(req, None, n - 1) if checked and group else None
        rows = []
        for part in parts:
            for a, need in (part.get('abilities') or {}).items():
                met = not self._ability_faults({a: need}, None, n - 1) if checked else None
                rows.append({'ability': a, 'class': cls, 'min': need, 'any': group, 'ok': whole if group else met,
                             'have': self._ability_value(a, None, n - 1) if checked else None, 'met': met})
        return rows

    def offer_scores(self):
        """
        Характеристики, по которым сверены требования классов `class_offers` (уровень героя + 1): {характеристика:
        значение} с прибавками до нынешнего уровня героя (`_ability_value`: вещи не в счёт — потому не `ability_parts`);
        в рецепте их нет — None.
        """
        if self.base_scores is None:
            return None
        n = self.hero_level()
        return {a: self._ability_value(a, None, n) for a in ABILITIES}

    def class_offers(self, books=None):
        """
        Классы, которые герой может взять следующим уровнем впервые, — для страницы конструктора («+ Класс»): головы
        классов книг `books` (без них — книг рецепта; тем же отбором, что каталог сервера), ещё не взятые. `books` —
        повышение уровня: книги рецепта уровнем выше (`levelup.offers`). → [{id, why, unchecked, requires}]:
        строки требований (`_entry_rows`) на уровне героя + 1 — классов героя и нового; `why` — невыполненные из них
        (`_multiclass_faults`) через «; » или None; `requires` — те же строки формы `class_requires` ({характеристика:
        [{class, min, any, ok, have, met}]}, `requires_by_ability`), и у выполненных; `unchecked` — характеристик в рецепте
        нет, требования проверит сборка ошибкой `order/…`. Ещё уровень взятого класса — без требований, его здесь нет.
        Без класса или на пределе уровня героя — пусто.
        """
        n = self.hero_level()
        if not n or n >= MAX_LEVEL:
            return []
        taken = self.hero_classes()
        books = self.books if books is None else books
        out = []
        for rid, rec in self.refs.records.items():
            if (self.refs.file.get(rid) != 'classes' or not rec.get('build') or not class_head(rid, rec)
                    or rid in taken or self.refs.hidden(rid, books)):
                continue
            rows = self._entry_rows(n + 1, taken + [rid])
            out.append({'id': rid, 'why': '; '.join(self._multiclass_faults(rows)) or None,
                        'unchecked': self.base_scores is None, 'requires': requires_by_ability(rows)})
        return out

    def _requirement_words(self, rows):
        """
        Невыполненное требование строками `_requirement_rows` одного класса словами: «Ловкость 13, у героя 12»;
        у «и» — невыполненные характеристики через «, », у «или» (`any`) — через «или».
        """
        titles = ability_titles(self.refs)
        words = ['%s %d, у героя %d' % (titles[row['ability']], row['min'], row['have'])
                 for row in rows if row['ok'] is False]
        return (' или ' if rows[0]['any'] else ', ').join(words)
