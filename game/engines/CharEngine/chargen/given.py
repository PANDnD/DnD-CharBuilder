# -*- coding: utf-8 -*-
"""
Сборка, раздел «дано»: что записи дали герою — списками с меткой источника (`_дать`), и
свойства-виды на эти списки: скорость, чувства, кость хитов и прочее; инициатива — функцией
(её прибавки считаются формулой `_число`).
"""


class Дано:
    def _дать(self, поле, rid, значение=True):
        """
        Запись `rid` дала герою `значение` поля `поле` (имя поля `build`; свой ключ — у строки
        атаки записи `feature_row`: `attack_row` здесь — строки выбора оружия; у пометок `marks` — `line_marks` к строке
        владения и `marks_levels` по уровню).
        """
        self.дано.setdefault(поле, []).append((rid, значение))

    def _give_speed(self, rid, speed):
        """
        Скорости записи `rid` (`build.speed`) по видам — числом или «равна ходьбе» (`refs.SPEED_AS_WALK`, ходьбой
        её делает `_скорости`): без условия — своей скоростью вида (`speed`); с условием `speed.if` (сборка его не
        проверяет: «Плащ летучей мыши» — в темноте) — строкой окна «Скорость» с подписью условия (`speed_shown_if`),
        в «наибольшую» и в свою скорость вида не идёт (`_скорости`).
        """
        cond = (speed or {}).get('if')
        for k, n in (speed or {}).items():
            if k == 'if':
                continue
            if cond:
                self._дать('speed_shown_if', rid, (k, n, self.refs.if_words(cond)))
            else:
                self._дать('speed', rid, (k, n))

    def _данное(self, поле):
        """Значения поля от всех источников по порядку."""
        return [v for _r, v in self.дано.get(поле, [])]

    def _выбранное_оружие(self, rid):
        """
        Виды оружия, выбранные выборами записи `rid` (`chosen_weapons`): признак фильтра
        `chosen`; выбранное прежде — не в вариантах (`known_weapons: show`).
        """
        return {x for r, x in self.дано.get('chosen_weapons') or [] if r == rid}

    def инициатива(self, мод, мб):
        """Прибавка к инициативе от всех источников — сумма `прибавки_инициативы`."""
        return sum(n for _rid, n in self.прибавки_инициативы(мод, мб))

    def прибавки_инициативы(self, мод, мб):
        """
        [(источник, прибавка к инициативе)]: каждая — формула `_число` без нижней границы («Бдительный» — `base` 5,
        «Тактическая смекалка» — модификатор Интеллекта). Одна для числа (`инициатива`) и окна плитки.
        """
        return [(rid, self._число(dict(f, min=None), мод, мб, rid)) for rid, f in self.дано.get('initiative', [])]

    @property
    def к_скорости(self):
        return sum(self._данное('speed_bonus'))

    @property
    def скорость_если(self):
        """[(запись, условие `build.if`, строки {level, bonus})] — speed_bonus с условием, speed_levels; уровень строк —
        уровень записи (`sheet_axis_level`)."""
        return [(rid, усл, rows) for rid, (усл, rows) in self.дано.get('speed_if', [])]

    @property
    def к_скоростям_видов(self):
        """
        Прибавки к своим скоростям видов, кроме ходьбы (`speed_bonus_kinds`: та же `speed_bonus` записи — к её видам,
        если у героя есть своя скорость вида): {вид: [(прибавка, запись)]}. С условием записи (`build.if`) — когда оно
        выполнено (`_надето_ли`), как прибавка к ходьбе.
        """
        out = {}
        for rid, (усл, виды, n) in self.дано.get('speed_bonus_kinds', []):
            if self._надето_ли(усл):
                for k in виды:
                    out.setdefault(k, []).append((n, rid))
        return out

    @property
    def пассивные(self):
        """build.passive: навык → прибавка (сумма по источникам)."""
        out = {}
        for k, n in self._данное('passive'):
            out[k] = out.get(k, 0) + n
        return out

    @property
    def безоружный(self):
        """build.unarmed_damage: часть урона безоружного удара {dice, type} или None."""
        return (self._данное('unarmed_damage') or [None])[-1]

    @property
    def безоружный_без_оружия(self):
        """build.unarmed_damage_empty: часть урона безоружного удара без оружия и щита в руках {dice, type} или None."""
        return (self._данное('unarmed_damage_empty') or [None])[-1]

    @property
    def вторая_рука(self):
        """build.offhand: как умения меняют атаку второй рукой — {«mod», «one_handed»}."""
        return set(self._данное('offhand'))

    @property
    def природное(self):
        """
        build.natural_weapon: (запись, {name, dice, type}) — укус, когти и запись расы, что их
        дала; последнее данное или None.
        """
        return (self.дано.get('natural_weapon') or [None])[-1]

    @property
    def строки_умений(self):
        """build.attack_row записи: [(умение, строка)] — свои строки атаки умений, по порядку."""
        return self.дано.get('feature_row') or []

    @property
    def предел_ловкости(self):
        """build.armor_dex_max: категория доспеха → предел (наибольший)."""
        out = {}
        for k, n in self._данное('armor_dex_max'):
            out[k] = max(n, out.get(k, n))
        return out

    @property
    def без_помехи(self):
        return set(self._данное('armor_no_stealth'))

    @property
    def size(self):
        return (self._данное('size') or [None])[-1]

    @property
    def speed(self):
        """
        build.speed: вид передвижения → футы или «равна ходьбе» (`refs.SPEED_AS_WALK`, ходьбой её делает `_скорости`);
        разновидность перекрывает расу (позднее поверх).
        """
        return dict(self._данное('speed'))

    @property
    def heavy_armor_given(self):
        """Штраф скорости тяжёлого доспеха от умений героя вместо правила группы (`heavy_armor_speed`: 0 у дварфа) —
        (кто, футов) с наименьшим штрафом, или None."""
        дали = self.дано.get('heavy_armor_speed') or []
        return min(дали, key=lambda x: x[1]) if дали else None

    @property
    def senses(self):
        """build.senses: чувство → дальность — наибольшая из дальностей источников (`sense_sources`)."""
        return {k: max(by.values()) for k, by in self.sense_sources.items()}

    @property
    def sense_sources(self):
        """
        Чувства по источникам: {чувство: {запись: дальность}} по порядку данного — одна функция для плитки чувства
        (`senses`) и её окна. Дальность записи — её `build.senses`; `senses_add` — прибавка к тому же чувству от
        расы, если оно у героя есть («Теневой взор»: расовое тёмное зрение + 30, без расового — своё 60); у
        магического предмета — к тому же чувству из любого другого источника («Ночные очки»: есть тёмное
        зрение — ещё 60, нет — своё 60). Запись, данная дважды, — наибольшее своё.
        """
        out = {}
        for rid, (k, n) in self.дано.get('senses', []):
            by = out.setdefault(k, {})
            by[rid] = max(n, by.get(rid, 0))
        for rid, (k, n) in self.дано.get('senses_add', []):
            предмет = self.refs.file.get(rid) == 'magic-items'
            было = max((m for r, (kk, m) in self.дано.get('senses', [])
                        if kk == k and r != rid and (предмет or self.refs.file.get(r) == 'races')), default=0)
            if было:
                by = out.setdefault(k, {})
                by[rid] = max(by.get(rid, 0), было + n)
        return out

    def own_kinds(self, rid, поле):
        """
        Виды, которые даёт сама запись `rid` полем-объектом сборки `поле` (`senses`, `speed`), — множество: из
        `build.<поле>` и полей той же формы (`of: senses` в словаре сборки: `senses_add`), у скорости — и по условию
        (`speed_shown_if`, `_give_speed`) — то же правило, что у сверки данных (`dmlib.markcheck._given_keys`).
        """
        поля = [поле] + [f for f, spec in self.refs.dictionary().items() if spec.get('of') == поле]
        поля += ['speed_shown_if'] if поле == 'speed' else []
        return {x[0] for p in поля for r, x in self.дано.get(p, []) if r == rid}

    @property
    def saves(self):
        """Владение спасбросками по порядку, без повторов."""
        out = []
        for a in self._данное('saves'):
            if a not in out:
                out.append(a)
        return out

    @property
    def hp_plus(self):
        """Прибавка к максимуму хитов от всех источников (`hp_plus` — доля уровня своей записи, `_часть_уровня`)."""
        return sum(self._часть_уровня(x, rid) for rid, x in self.дано.get('hp_plus', []))

    @property
    def полмастерства(self):
        return self._данное('half_proficiency')

    @property
    def потолки(self):
        """
        Характеристика → не выше: `asi_max` выше 20 поднимает предел, `max` выбора — опускает;
        тома и руководства (`asi_max_raise`) — поднимают на свою прибавку (с 20, если предела нет).
        """
        out = {}
        for a, n, как in self._данное('ability_cap'):
            out[a] = max(out.get(a, 0), n) if как == 'max' else min(n, out.get(a, n))
        for a, n, _ур in self._данное('ability_raise'):
            out[a] = out.get(a, 20) + n
        return out

    @property
    def пометки(self):
        """Умение → [пометки других записей] (build.marks: наследие драконов → дыхание)."""
        out = {}
        for of, marks in self._данное('marks'):
            out.setdefault(of, []).extend(marks)
        return out

    @property
    def пометки_ур(self):
        """
        Умение → [[{level, mark}]] (build.marks.levels); `replace` — эти пометки вместо прежних
        и последующих (круг луны — свои пределы Дикого облика).
        """
        out, взамен = {}, set()
        for of, levels, replace in self._данное('marks_levels'):
            if replace:
                out[of] = [levels]
                взамен.add(of)
            elif of not in взамен:
                out.setdefault(of, []).append(levels)
        return out

    @property
    def к_заговорам(self):
        """build.cantrip_mod: списки (классы), к урону заговоров которых — модификатор."""
        return [x for xs in self._данное('cantrip_mod') for x in xs]

    @property
    def удвоено(self):
        """Навыки и инструменты с компетентностью."""
        return set(self._данное('expertise'))
