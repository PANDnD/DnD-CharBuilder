# -*- coding: utf-8 -*-
"""
Сборка, раздел «дано»: что записи дали герою — списками с меткой источника (`_grant`), и
свойства-виды на эти списки: скорость, чувства, кость хитов и прочее; инициатива — функцией
(её прибавки считаются формулой `_number`).
"""


class Granted:
    def _grant(self, field, rid, value=True):
        """
        Запись `rid` дала герою `value` поля `field` (имя поля `build`; свой ключ — у строки
        атаки записи `feature_row`: `attack_row` здесь — строки выбора оружия; у пометок `marks` — `line_marks` к строке
        владения и `marks_levels` по уровню).
        """
        self.granted.setdefault(field, []).append((rid, value))

    def _give_speed(self, rid, speed):
        """
        Скорости записи `rid` (`build.speed`) по видам — числом или «равна ходьбе» (`refs.SPEED_AS_WALK`, ходьбой
        её делает `_speeds`): без условия — своей скоростью вида (`speed`); с условием `speed.if` (сборка его не
        проверяет: «Плащ летучей мыши» — в темноте) — строкой окна «Скорость» с подписью условия (`speed_shown_if`),
        в «наибольшую» и в свою скорость вида не идёт (`_speeds`).
        """
        cond = (speed or {}).get('if')
        for k, n in (speed or {}).items():
            if k == 'if':
                continue
            if cond:
                self._grant('speed_shown_if', rid, (k, n, self.refs.if_words(cond)))
            else:
                self._grant('speed', rid, (k, n))

    def _granted(self, field):
        """Значения поля от всех источников по порядку."""
        return [v for _r, v in self.granted.get(field, [])]

    def _chosen_weapons(self, rid):
        """
        Виды оружия, выбранные выборами записи `rid` (`chosen_weapons`): признак фильтра
        `chosen`; выбранное прежде — не в вариантах (`known_weapons: show`).
        """
        return {x for r, x in self.granted.get('chosen_weapons') or [] if r == rid}

    def initiative(self, modifier, pb):
        """Прибавка к инициативе от всех источников — сумма `initiative_bonuses`."""
        return sum(n for _rid, n in self.initiative_bonuses(modifier, pb))

    def initiative_bonuses(self, modifier, pb):
        """
        [(источник, прибавка к инициативе)]: каждая — формула `_number` без нижней границы («Бдительный» — `base` 5,
        «Тактическая смекалка» — модификатор Интеллекта). Одна для числа (`initiative`) и окна плитки.
        """
        return [(rid, self._number(dict(f, min=None), modifier, pb, rid)) for rid, f in self.granted.get('initiative', [])]

    @property
    def speed_bonuses(self):
        return sum(self._granted('speed_bonus'))

    @property
    def speed_if(self):
        """[(запись, условие `build.if`, строки {level, bonus})] — speed_bonus с условием, speed_levels; уровень строк —
        уровень записи (`sheet_axis_level`)."""
        return [(rid, cond, rows) for rid, (cond, rows) in self.granted.get('speed_if', [])]

    @property
    def speed_bonus_kinds(self):
        """
        Прибавки к своим скоростям видов, кроме ходьбы (`speed_bonus_kinds`: та же `speed_bonus` записи — к её видам,
        если у героя есть своя скорость вида): {вид: [(прибавка, запись)]}. С условием записи (`build.if`) — когда оно
        выполнено (`_worn_met`), как прибавка к ходьбе.
        """
        out = {}
        for rid, (cond, kinds, n) in self.granted.get('speed_bonus_kinds', []):
            if self._worn_met(cond):
                for k in kinds:
                    out.setdefault(k, []).append((n, rid))
        return out

    @property
    def passives(self):
        """build.passive: навык → прибавка (сумма по источникам)."""
        out = {}
        for k, n in self._granted('passive'):
            out[k] = out.get(k, 0) + n
        return out

    @property
    def unarmed(self):
        """build.unarmed_damage: часть урона безоружного удара {dice, type} или None."""
        return (self._granted('unarmed_damage') or [None])[-1]

    @property
    def unarmed_empty(self):
        """build.unarmed_damage_empty: часть урона безоружного удара без оружия и щита в руках {dice, type} или None."""
        return (self._granted('unarmed_damage_empty') or [None])[-1]

    @property
    def offhand(self):
        """build.offhand: как умения меняют атаку второй рукой — {«mod», «one_handed»}."""
        return set(self._granted('offhand'))

    @property
    def natural_weapon(self):
        """
        build.natural_weapon: (запись, {name, dice, type}) — укус, когти и запись расы, что их
        дала; последнее данное или None.
        """
        return (self.granted.get('natural_weapon') or [None])[-1]

    @property
    def feature_rows(self):
        """build.attack_row записи: [(умение, строка)] — свои строки атаки умений, по порядку."""
        return self.granted.get('feature_row') or []

    @property
    def armor_dex_max(self):
        """build.armor_dex_max: категория доспеха → предел (наибольший)."""
        out = {}
        for k, n in self._granted('armor_dex_max'):
            out[k] = max(n, out.get(k, n))
        return out

    @property
    def no_disadvantage(self):
        return set(self._granted('armor_no_stealth'))

    @property
    def size(self):
        """
        Размер героя — код `form.sizes`: последний выданный — `build.size` записи или ответ выбора размера (`sizes`: вид
        2024 «Средний или Маленький»); не выдан — None. Его берут строка «Размер» листа, требования `size`, переноска.
        """
        return (self._granted('size') or [None])[-1]

    @property
    def speed(self):
        """
        build.speed: вид передвижения → футы или «равна ходьбе» (`refs.SPEED_AS_WALK`, ходьбой её делает `_speeds`);
        разновидность перекрывает расу (позднее поверх).
        """
        return dict(self._granted('speed'))

    @property
    def heavy_armor_given(self):
        """Штраф скорости тяжёлого доспеха от умений героя вместо правила группы (`heavy_armor_speed`: 0 у дварфа) —
        (кто, футов) с наименьшим штрафом, или None."""
        granted_by = self.granted.get('heavy_armor_speed') or []
        return min(granted_by, key=lambda x: x[1]) if granted_by else None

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
        for rid, (k, n) in self.granted.get('senses', []):
            by = out.setdefault(k, {})
            by[rid] = max(n, by.get(rid, 0))
        for rid, (k, n) in self.granted.get('senses_add', []):
            is_magic_item = self.refs.file.get(rid) == 'magic-items'
            before = max((m for r, (kk, m) in self.granted.get('senses', [])
                        if kk == k and r != rid and (is_magic_item or self.refs.file.get(r) == 'races')), default=0)
            if before:
                by = out.setdefault(k, {})
                by[rid] = max(by.get(rid, 0), before + n)
        return out

    def own_kinds(self, rid, field):
        """
        Виды, которые даёт сама запись `rid` полем-объектом сборки `field` (`senses`, `speed`), — множество: из
        `build.<поле>` и полей той же формы (`of: senses` в словаре сборки: `senses_add`), у скорости — и по условию
        (`speed_shown_if`, `_give_speed`) — то же правило, что у сверки данных (`dmlib.markcheck._given_keys`).
        """
        fields = [field] + [f for f, spec in self.refs.dictionary().items() if spec.get('of') == field]
        fields += ['speed_shown_if'] if field == 'speed' else []
        return {x[0] for p in fields for r, x in self.granted.get(p, []) if r == rid}

    @property
    def saves(self):
        """Владение спасбросками по порядку, без повторов."""
        out = []
        for a in self._granted('saves'):
            if a not in out:
                out.append(a)
        return out

    @property
    def hp_plus(self):
        """
        Прибавка к максимуму хитов от всех источников: `hp_plus` — доля уровня своей записи (`_level_part`), `hp_max_add`
        — числом («Дар стойкости» 2024: +40).
        """
        return sum(self._level_part(x, rid) for rid, x in self.granted.get('hp_plus', [])) + sum(self._granted('hp_max_add'))

    @property
    def mastered(self):
        """
        {id оружия: [записи]}: мастерство видов оружия, выбранных выборами `mastery` (Оружейное мастерство 2024, «Мастер
        оружия»), по порядку получения — для свойства мастерства у строк атаки этого оружия.
        """
        out = {}
        for rid, x in self.granted.get('mastery', []):
            out.setdefault(x, []).append(rid)
        return out

    @property
    def chosen_resist(self):
        """[(запись, вид урона)]: Устойчивость к виду, выбранному выбором `damage` с `resist` («Дар стойкости к
        энергии» 2024) — строкой блока «Устойчивость и уязвимости» листа."""
        return self.granted.get('resist', [])

    @property
    def half_proficiency(self):
        return self._granted('half_proficiency')

    @property
    def marks_list(self):
        """Умение → [пометки других записей] (build.marks: наследие драконов → дыхание)."""
        out = {}
        for of, marks in self._granted('marks'):
            out.setdefault(of, []).extend(marks)
        return out

    @property
    def level_marks(self):
        """
        Умение → [[{level, mark}]] (build.marks.levels); `replace` — эти пометки вместо прежних
        и последующих (круг луны — свои пределы Дикого облика).
        """
        out, instead = {}, set()
        for of, levels, replace in self._granted('marks_levels'):
            if replace:
                out[of] = [levels]
                instead.add(of)
            elif of not in instead:
                out.setdefault(of, []).append(levels)
        return out

    @property
    def cantrip_bonuses(self):
        """build.cantrip_mod: списки (классы), к урону заговоров которых — модификатор."""
        return [x for xs in self._granted('cantrip_mod') for x in xs]

    @property
    def with_expertise(self):
        """Навыки и инструменты с компетентностью."""
        return set(self._granted('expertise'))

    def expert_from(self, kind, x):
        """
        Чем дана компетентность в навыке или инструменте `x` (`kind` — вид владения) — [{id, title, source_owner,
        class}] (`_giver`) по порядку получения: записи с `expertise` в нём, у инструмента — и дающие её во всех,
        которыми герой владеет (`expertise_tools_all` изобретателя). Компетентности нет — [].
        """
        rids = [rid for rid, v in self.granted.get('expertise', []) if v == x]
        if kind == 'tools':
            rids += [rid for rid, _v in self.granted.get('expertise_tools_all', [])]
        return [self._giver(rid) for rid in dict.fromkeys(rids)]

    def _giver(self, rid):
        """
        Запись-источник для страницы: {id, title, source_owner — чья она (`source_owner`), class — класс героя, чья она
        (`record_class`), или None}.
        """
        return {'id': rid, 'title': self.refs.title(rid), 'source_owner': self.source_owner(rid),
                'class': self.record_class(rid)}

    def source_owner(self, rid):
        """
        Чья запись `rid`, коротко: подкласс, иначе класс или раса («Коллегия знаний», «Бард», «Полуэльф»); у прочих
        (предыстория, черта) — название самой записи. Подпись источника владения на странице.
        """
        rec = self.refs.records.get(rid) or {}
        return self.refs.title(rec.get('subclass') or rec.get('class') or rec.get('race') or rid)
