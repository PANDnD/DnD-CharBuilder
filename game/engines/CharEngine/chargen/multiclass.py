# -*- coding: utf-8 -*-
"""
Сборка, раздел «класс, взятый не первым» (PHB, глава 6 «Мультиклассирование»; изобретатель — TCE): вход в класс на
уровне героя его первого взятия — требования к характеристикам и что класс даёт (`build.multiclass` и поля `build`
класса из белого списка). Первый класс даёт `build` целиком (`recipe.собрать`).
"""
from .abilities import ability_titles
from .kinds import class_head

# Поля `build` головы класса, которые класс, взятый не первым, даёт сверх `build.multiclass`: кость хитов и пометки к
# строкам владений («не из металла» друида). Прочие поля головы (спасброски, владения, выбор навыков, стартовое
# снаряжение) — только первому классу; владения и выборы второго — `build.multiclass`. Сверка данных:
# `refcheck_data` (поле головы класса вне этого списка и не владение — замечание).
SECOND_CLASS_FIELDS = ('hit_die', 'marks')
# Поля головы класса, которые второй класс берёт не из `build`, а из `build.multiclass` (или не берёт вовсе).
FIRST_CLASS_FIELDS = ('saves', 'armor', 'weapons', 'tools', 'choices', 'equipment', 'multiclass')
# Место `build.multiclass` в `build` класса — часть пути выборов: `"Плут#multiclass/choices/0"`.
MULTICLASS_ROOT = 'multiclass/'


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
        self.источник(cls, b=given, root=MULTICLASS_ROOT)

    def _check_multiclass_requires(self, n, cls):
        """
        Требования к характеристикам при взятии класса `cls` на уровне героя `n` (`_multiclass_faults` классов героя к
        этому уровню, новый среди них). Не выполнено — ошибка сборки с классом и характеристиками; класс всё равно взят:
        лист собирается. Путь `order/<i>` — и когда `order` в рецепте нет (порядок по умолчанию): так и сказано.
        """
        default = '' if 'order' in self.r else ' (порядок по умолчанию — `order` в рецепте нет)'
        for fault in self._multiclass_faults(n, self.hero_classes(n)):
            self.ошибки.append('order/%d: «%s» на %d уровне героя — %s%s' % (n - 1, cls, n, fault, default))

    def _multiclass_faults(self, n, classes):
        """
        Невыполненные требования к характеристикам при взятии нового класса на уровне героя `n` (PHB, гл. 6):
        `build.multiclass.requires` каждого из классов `classes` (классы героя и новый) — на значениях с прибавками до
        него (журнал не позже `n − 1`; вещи не в счёт). → [«требование «Плут»: Ловкость 13, у героя 12»]. Одна фраза на
        ошибку сборки (`_check_multiclass_requires`) и причину в списке классов страницы (`class_offers`).
        """
        out = []
        for other in classes:
            req = (self.refs.build(other).get('multiclass') or {}).get('requires') or {}
            if not self._выполнено(req, None, n - 1):
                out.append('требование «%s»: %s' % (other, self._requires_words(req, n - 1)))
        return out

    def class_offers(self):
        """
        Классы, которые герой может взять следующим уровнем впервые, — для страницы конструктора («+ уровень»): головы
        классов книг рецепта (тем же отбором, что каталог сервера), ещё не взятые. → [{id, why, unchecked}]: `why` —
        невыполненные требования (`_multiclass_faults` на уровне героя + 1: классов героя и нового) через «; » или None;
        `unchecked` — характеристик в рецепте нет, требования проверит сборка ошибкой `order/…`. Ещё уровень взятого
        класса — без требований, его здесь нет. Без класса или на 20 уровне героя — пусто.
        """
        n = self.hero_level()
        if not n or n >= 20:
            return []
        taken = self.hero_classes()
        out = []
        for rid, rec in self.refs.records.items():
            if (self.refs.file.get(rid) != 'classes' or not rec.get('build') or not class_head(rid, rec)
                    or rid in taken or self.refs.hidden(rid, self.books)):
                continue
            faults = self._multiclass_faults(n + 1, taken + [rid])
            out.append({'id': rid, 'why': '; '.join(faults) or None, 'unchecked': self.база is None})
        return out

    def _requires_words(self, req, level):
        """
        Невыполненное требование к характеристикам `req` на уровне героя `level` словами: «Ловкость 13, у героя 12»;
        «или» (`any`) — через «или».
        """
        titles = ability_titles(self.refs)
        words = []
        for part in req.get('any') or [req]:
            faults = self._ability_faults(part.get('abilities'), None, level)
            words.append(', '.join('%s %d, у героя %d' % (titles[a], need, have) for a, need, have in faults))
        return ' или '.join(w for w in words if w)
