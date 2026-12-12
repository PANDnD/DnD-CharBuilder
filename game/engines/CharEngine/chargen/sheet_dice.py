# -*- coding: utf-8 -*-
"""
Лист героя: умение с костью — название с броском и затратой в скобках (`_with_die`) и кость умения на уровне героя
(`_die`, `_die_at_level`). Примесь `Builder`, данные у неё общие.
"""
from .common import MINUS, at_level
from .refbuild import die_key
from .refs import build_path


class SheetDice:
    def _with_die(self, rid, name, parens, modifier, pb, aura=None):
        """
        Имя умения в листе — одна сборка скобок. Первые скобки — при источнике (`parens`):
        откуда умение («Тёмное зрение (дварф)») и выбранное в нём («Стихийный адепт (огонь)»,
        «Избранный враг (драконы, нежить)»). Вторые — по уровню и значениям, ниже.
        «Песнь отдыха» → «Песнь отдыха (к8)»: кость умения (`die`) на уровне класса записи (`sheet_axis_level`); пометки по
        уровню (`marks.levels`) — тоже уровнем записи `rid` (у всех таких пометок в данных источник того же класса).
        `die.resource` — id ресурсов героя по порядку: кость первого, что есть
        («Парирование (к8, …)» — кость превосходства мастера, иначе черты «Воинский адепт», иначе
        стиля); ни одного нет — без кости. За костью через пробел — пометки других записей
        (`marks`: вид урона, форма, спасбросок от наследия драконов) и радиус ауры (`aura` — из
        `_aura`: «Аура защиты (10 фт)»); дальше через запятую — кости только крита из механики (`crit_labels`: «+2 кости
        на крите»), затрата (`spend`: «1 кость
        превосходства») и числа (`mark_value`), за ними СЛ умения со своей костью (`save_dc`):
        «Оружие дыхания (драконорождённый) (2к6 огонь, конус 15 фт, спасбросок Ловкости, СЛ 13)»;
        без кости — только с `save_dc.in_feature`: «Пугающее присутствие (СЛ 14)».
        """
        b = self.refs.build(rid)
        if parens:
            name = '%s (%s)' % (name, ', '.join(parens))
        level = self.sheet_axis_level(rid)
        die = self._die(rid)
        # пометка по уровню класса (`marks.levels`): с какого уровня какая
        level_mark_texts = [at_level(t, level).get('mark', '') for t in self.level_marks.get(rid) or []]
        # радиус ауры (`aura.levels`): «Аура защиты (10 фт)»
        # слова к кости — через пробел: «2к10 силовым полем»; затрата и числа — через запятую:
        # «Парирование (к8, 1 кость превосходства)»
        radius = [self.refs.measure(aura['feet'], 'aura', ['levels', 'feet'])] if aura else []
        damage = self.pact_damage_mark(rid, self.sheet_axis_level())   # «Мистическая кара (+4к8 силовое поле к попаданию оружием)»
        die_extras = (self.marks_list.get(rid) or []) + [x for x in level_mark_texts if x] + ([damage] if damage else []) + radius
        marks_list = self.crit_labels(rid)    # «Сильный критический удар (+2 кости на крите)»
        if b.get('spend'):
            marks_list.append(self._spend(b['spend']))       # «Шаг тени (2 ци)»
        for i, mv in enumerate(b.get('mark_value') or []):
            if (rid, build_path('mark_value', i, 'die_of')) in self.broken_die_of:
                continue                                    # битый `die_of` — ошибка сборки, пометки нет
            # кость по уровню класса: своими ступенями (`progression`, форма `build.die`: «Звёздная
            # форма») или броском умения другой записи (`die_of`: кость боевых искусств «Исцеляющей руки»)
            if mv.get('dice'):
                mv = dict(mv, dice=self._die_at_level(mv, level))
            if mv.get('die_of'):
                mv = dict(mv, dice=self._die(mv['die_of']))
            n = self._number(self._ability_from(rid, mv), modifier, pb, rid)
            unit = ' %s' % mv['unit'] if mv.get('unit') else ''   # мера числа: «прибавка к прыжку с разбега 4 фт»
            if not mv.get('dice'):
                marks_list.append('%s %d%s' % (mv['label'], n, unit))
            elif n:
                # прибавка к кости со знаком; итог броска с отрицательной не меньше 0
                marks_list.append('%s %s %s %d%s%s' % (mv['label'], mv['dice'], '+' if n > 0 else MINUS, abs(n), unit,
                                                    ', не меньше 0' if n < 0 else ''))
            else:
                marks_list.append('%s %s%s' % (mv['label'], mv['dice'], unit))
        ceiling = self._ceiling(b['spend_max'], modifier, pb, rid) if b.get('spend_max') else 0
        if ceiling:
            marks_list.append('%s %d' % (b['spend_max']['label'], ceiling))    # «Адепт стихий (ци на заклинание до 3)»
        die_note = ' '.join(x for x in (die, ', '.join(die_extras)) if x)
        parts = [', '.join(x for x in [die_note] + marks_list if x)]
        save_dc = self._feature_dc(rid, modifier, pb)    # у «Боевого превосходства» и ци СЛ — в табло
        parts += ['СЛ %d' % save_dc] if save_dc else []
        # СЛ проверки (`check_dc`: «Актёр (СЛ подражания 14)») — со своим названием: не спасбросок
        check_dc = self._feature_dc(rid, modifier, pb, 'check_dc')
        parts += ['%s %d' % (b['check_dc']['name'], check_dc)] if check_dc else []
        parts = [x for x in parts if x]
        return '%s (%s)' % (name, ', '.join(parts)) if parts else name

    def _die(self, rid):
        """
        Кость умения (`build.die`) на уровне класса записи `rid` (`sheet_axis_level`) или None: бросок (`dice`: «2к6» —
        Скрытая атака) или вид кости (`die`: «к8» — Песнь отдыха), ступени — тем же ключом; `die.resource` — вид
        кости ресурса героя (`resource.die`) на уровне записи — владельца ресурса.
        """
        d = self.refs.build(rid).get('die')
        if d and d.get('resource'):
            rid, d = self._hero_resource(d['resource'])
        return self._die_at_level(d, self.sheet_axis_level(rid))

    @staticmethod
    def _die_at_level(d, level):
        """
        Кость формы `build.die` на уровне класса или None: бросок (`dice`) или вид кости (`die`) верхнего уровня записи,
        ступени `progression` тем же ключом. Читают кость умения (`_die`) и пометка числом
        (`mark_value`: «Звёздная форма»).
        """
        key = die_key(d)
        if key is None:
            return None
        return at_level(d.get('progression'), level).get(key, d[key])
