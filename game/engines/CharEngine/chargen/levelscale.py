# -*- coding: utf-8 -*-
"""
Шкала уровней героя: время сборки — уровень героя `n`, уровень класса — функция от `n` и порядка уровней `order`
(`order[i]` — класс, взятый на уровне героя `i + 1`; PHB, гл. 6). Одна шкала на сборку, лист и (позже) движок: уровень
класса записи и уровень героя, на котором класс взят `k`-й раз, считаются только здесь.

Чистые функции — над списком `order`, без сборки. Примесь `LevelScale` — у сборки (`build.Сборка`): порядок уровней
`level_order`, уровень и классы героя по нему, уровень записи по её оси (`axis_level`).
"""


def default_order(classes):
    """Порядок уровней по умолчанию: классы `[(класс, уровень)]` подряд, каждый своим уровнем — `[класс] * уровень`."""
    return [cls for cls, level in classes for _ in range(level)]


def recipe_order(classes, order=None):
    """
    Порядок уровней рецепта и его ошибки: `classes` — [(класс, уровень)] рецепта, `order` — поле рецепта `order`
    (`order[i]` — класс уровня героя `i + 1`) или None. → (порядок, [ошибки]). Верный `order` — он сам
    (`order_faults`); неверный или его нет — порядок по умолчанию (`default_order`): лист собирается. Класс дважды в
    `classes` — ошибка; уровней героя больше 20 — ошибка, порядок — первые 20.
    """
    names = [cls for cls, _level in classes]
    faults = ['classes: «%s» — дважды, а класс пишется одной строкой' % cls
              for cls in dict.fromkeys(names) if names.count(cls) > 1]
    out = default_order(classes)
    if order is not None:
        wrong = order_faults(classes, order)
        faults += wrong
        out = out if wrong else list(order)
    if len(out) > 20:
        faults.append('уровень героя — до 20, а уровней классов %d' % len(out))
        out = out[:20]
    return out, faults


def order_faults(classes, order):
    """
    Ошибки поля `order` против классов рецепта `classes` ([(класс, уровень)]): список строк; вхождений класса — его
    уровень; классов, которых нет в `classes`, нет; первый — первый класс рецепта (PHB, гл. 6: владения и снаряжение —
    от него).
    """
    if not isinstance(order, list) or not all(isinstance(x, str) for x in order):
        return ['order: нужен список классов по уровням героя, а не %r' % (order,)]
    levels = {}
    for cls, level in classes:
        levels[cls] = levels.get(cls, 0) + level
    faults = []
    for cls in dict.fromkeys(list(levels) + order):
        taken, level = order.count(cls), levels.get(cls)
        if level is None:
            faults.append('order: «%s» — такого класса в classes нет' % cls)
        elif taken != level:
            faults.append('order: «%s» взят %d раз, а его уровень в classes — %d' % (cls, taken, level))
    if order and classes and order[0] != classes[0][0]:
        faults.append('order: на 1 уровне героя «%s», а первый класс в classes — «%s»' % (order[0], classes[0][0]))
    return faults


def class_level_at(order, cls, n):
    """Уровень класса `cls` на уровне героя `n` — сколько раз он взят в `order[:n]`."""
    return order[:n].count(cls)


def hero_level_at(order, cls, k):
    """Уровень героя, на котором класс `cls` взят `k`-й раз (`k` от 1), или None — столько раз он не взят."""
    seen = 0
    for i, x in enumerate(order):
        if x == cls:
            seen += 1
            if seen == k:
                return i + 1
    return None


class LevelScale:
    def hero_level(self):
        """
        Уровень героя по шкале сборки — длина порядка уровней (`level_order`); без класса — 0 (итоговым числам — не
        меньше 1, `sheet_axis_level`). Один уровень героя на сборку: мастерство, поздние особенности расы, числа с осью
        героя — от него же.
        """
        return len(self.level_order)

    def hero_classes(self, at=None):
        """
        Классы героя на уровне героя `at` (None — итог) по порядку первого взятия — из шкалы (`level_order`): требования
        «только герою этого класса» (воззвание «Адепту таинств» — если колдун к уровню взятия черты), `requires.class`
        вещей, «Увеличение характеристик». Класс без записи справочника в шкалу не входит.
        """
        return list(dict.fromkeys(self.level_order[:at]))

    def record_class(self, rid):
        """
        Класс записи `rid` (поле `class`; запись подкласса несёт класс главы), если он у героя есть по шкале; иначе None:
        раса, черта, вещь, боевой стиль, запись чужого класса, взятая чертой (воззвание «Адепта таинств»). `rid` бывает не
        из справочника (копии вещей в ресурсах и прибавках).
        """
        cls = (self.refs.records.get(rid) or {}).get('class')
        return cls if cls in self.level_order else None

    def axis_level(self, rid, at=None):
        """
        Уровень оси записи `rid` на уровне героя `at` (None — итоговый): у записи класса героя — уровень её класса
        (`class_level_at`), у прочих (`record_class` None) — уровень героя.
        """
        n = self.hero_level() if at is None else at
        cls = self.record_class(rid)
        return class_level_at(self.level_order, cls, n) if cls else n

    def sheet_axis_level(self, rid=None):
        """Итоговый уровень записи `rid` (`axis_level`), не меньше 1: числа листа и итоговые проверки сборки (поздние
        особенности и заклинания расы, СЛ «с уровня»); герой без класса — как 1-й; без `rid` — уровень героя."""
        return self.axis_level(rid) or 1

    def hero_level_of(self, rid, k):
        """
        Уровень героя, на котором запись `rid` достигает уровня `k` своей оси: у записи класса героя — уровень героя `k`-го
        взятия её класса (`hero_level_at`), у прочих — `k`. Класс взят меньше `k` раз — такого события у героя нет:
        ошибка сборки, событие — на конце шкалы.
        """
        cls = self.record_class(rid)
        if not cls:
            return k
        n = hero_level_at(self.level_order, cls, k)
        if n is None:
            fault = '%s: класс «%s» не взят %d раз' % (rid, cls, k)
            if fault not in self.ошибки:
                self.ошибки.append(fault)
            return self.hero_level()
        return n
