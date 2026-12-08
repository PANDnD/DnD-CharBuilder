# -*- coding: utf-8 -*-
"""
Сборка, раздел «характеристики»: значения из рецепта, проверенные способом, модификаторы,
бонус мастерства и одна формула числа по полям записи (`formula_number`, у листа — `_number`); подписи характеристик
бланка и слова спасброска (`save_words`).
"""
from .common import signed, at_level
from .dice import plain_dice


ABILITIES = ('str', 'dex', 'con', 'int', 'wis', 'cha')
# Вид несделанного поля `abilities` (`kind` в `open`): покупка с неистраченными очками — требуется только у нового героя,
# при повышении характеристики сохранённого заперты (`levelup.review`, слово игрока 08.12)
UNSPENT_POINTS = 'unspent_points'
# Инициатива — проверка Ловкости (PHB, гл. 9): её число, окно и пометки проверки характеристики.
INITIATIVE_ABILITY = 'dex'
# Где лежат правила, которые ядро применяет.
GENERATION = 'abil.generation'
MODIFIERS = 'abil.modifiers'
PROFICIENCY = 'abil.proficiency'
FRACTION = 'form.fraction'      # доли уровня: на что делится и куда округляется
# округление доли числа (`divide.round` формы `form.fraction`; `fraction_of`: уровень у листа, урон в СЛ
# концентрации у боя): чужое значение — KeyError
ROUNDING = {'down': lambda lvl, by: lvl // by, 'up': lambda lvl, by: -(-lvl // by)}
# Перечень характеристик словаря: имена (`values`) и родительный падеж (`genitive`: «спасбросок Ловкости»).
ABILITY_FORM = 'form.abilities'


def row_abilities(codes):
    """
    Поле строки атаки листа `abilities` — коды характеристик, которыми строка посчитана (у оружия — равные лучшие
    `_Weapon.abilities`; у строки умения — лучшие из её `abilities`; у заговора — характеристика заклинаний его
    источника), по порядку `ABILITIES`. По нему бой решает «атакой этой характеристикой» (`if.attack_ability`).
    """
    codes = set(codes)
    return [a for a in ABILITIES if a in codes]


def save_words(refs, save, dc=None, half=False):
    """
    Слова спасброска (форма `strike_roll`) — одни для карточки заклинания, строки атаки заговора и
    пункта `on_attack` (`sheet_on_hit._on_attack_part`):
    характеристики `save` в родительном падеже (`genitive` формы `ABILITY_FORM`: «Ловкости», «Ловкости / Телосложения»),
    с СЛ `dc` — «Ловкости, СЛ 13», с `half` — ещё «, при успехе половина урона».
    """
    genitive = refs.records[ABILITY_FORM]['genitive']
    words = [' / '.join(genitive[x] for x in save)]
    if dc is not None:
        words.append('СЛ %d' % dc)
    if half:
        words.append('при успехе половина урона')
    return ', '.join(words)


def skills(refs):
    """
    Id навыков по порядку справочника: записи `skills` с характеристикой `ability`; у справочных
    статей её нет.
    """
    return [rid for rid, rec in refs.records.items() if refs.file[rid] == 'skills' and rec.get('ability')]


def level_fraction(refs, lvl, fraction=None):
    """
    Доля `fraction` уровня `lvl` (форма `form.fraction`: делитель `by`, округление `round` —
    вниз или вверх); без доли — весь уровень. Одно место счёта доли: числа записей
    (`level_part`) и строка ячеек заклинателя.
    """
    if not fraction:
        return lvl
    return fraction_of(refs.records[FRACTION]['divide'], lvl, fraction)


def fraction_of(divide, n, fraction):
    """
    Доля `fraction` числа `n` по делениям формы `form.fraction` (`divide`: делитель `by`, округление `round`) — одно
    место счёта доли у листа (уровень, `level_fraction`), боя (урон в СЛ концентрации, `dmlib.mechanics.dc_of`) и отдыха
    (запас костей хитов на длинном отдыхе, `dmlib.sheetrest._amount`).
    """
    d = divide[fraction]
    return ROUNDING[d['round']](n, d['by'])


def modifier(score, build):
    """
    Модификатор значения характеристики `score` по таблице `abil.modifiers`; значение вне 1–30 — по краю таблицы.
    `build` — сборка записи по id (`Refs.build`). Одна таблица у листа и у тех, кто листа не строит.
    """
    return build(MODIFIERS)['modifiers'][str(min(30, max(1, score)))]


def formula_number(formula, modifier, pb, level=0):
    """
    Число по формуле записи: основа + модификатор характеристики (лучший из нескольких) + доля уровня + бонус
    мастерства, не меньше `min`. Одна формула у ресурсов («Вдохновение барда» — Харизма, не меньше 1; «Магическая
    защита» — 2 × уровень + Интеллект), у числа в скобках умения (`mark_value`: «Благословение темнейшего» — Харизма +
    уровень), у бонуса к спасброскам (`save_bonus`), у СЛ умения (`save_dc`) и у числа подготовленных заклинаний — лист
    (`Abilities._number`). `modifier` — {код: модификатор}, `pb` — бонус мастерства, `level` — уже посчитанная доля
    уровня (`level_part` записи, `Abilities._level_part`); бой — число целей из листа (`mech.targets`,
    `dmlib.commands.fighters.user_number`). Поля записей — синонимы: характеристика — `ability`, `total_mod` или
    `abilities` (лучшая), `ability_times` — модификатор, умноженный на число («Хранящий заклинания предмет» — удвоенный
    Интеллект); основа — `base`, `total` или `count` (у целей); `proficiency` — плюс бонус мастерства (`pb`),
    `proficiency_times` — умноженный на число (кости «Псионической силы» — удвоенный бонус); `min` — не меньше (с
    характеристикой по умолчанию 1: модификатор бывает отрицательным), `min: None` — без нижней границы (прибавка к
    инициативе: Интеллект 8 даёт −1). С костью (`dice`) число — прибавка к броску, нижней границы по умолчанию нет:
    «1к12 − 2». Нижняя граница — `formula_floor`.
    """
    ability_ = _formula_abilities(formula)
    n = formula.get('base', formula.get('total', formula.get('count', 0))) + (max(modifier[a] for a in ability_) * formula.get('ability_times', 1) if ability_ else 0)
    n += level
    if formula.get('proficiency'):
        n += pb * formula.get('proficiency_times', 1)
    lo = formula_floor(formula)
    return n if lo is None else max(lo, n)


def _formula_abilities(formula):
    """Характеристики формулы записи (синонимы `abilities`, `ability`, `total_mod`) — коды, из них берётся лучшая."""
    return formula.get('abilities') or [x for x in (formula.get('ability'), formula.get('total_mod')) if x]


def formula_floor(formula):
    """
    Нижняя граница числа по формуле записи (`formula_number`) или None — без неё: `min` (`min: None` — без границы),
    без него — 1 при характеристике (модификатор бывает отрицательным), кроме прибавки к кости (`dice`). Одно правило у
    счёта и у слов «не меньше N» боя (`dmlib.commands.fighters.user_number`).
    """
    return formula.get('min', 1 if _formula_abilities(formula) and not formula.get('dice') else None)


def initiative_modifier(scores, build):
    """
    Модификатор инициативы по значениям характеристик `scores` ({код: значение}): проверка Ловкости (`INITIATIVE_ABILITY`,
    PHB гл. 9) — `modifier`. Существу без листа (статблок, `dmlib.statwords.initiative_bonus`) — весь бонус. Лист
    считает инициативу проверкой той же характеристики (`INITIATIVE_ABILITY`) по тем же модификаторам (`_mod` — `modifier`) и
    прибавляет свои прибавки (`_check_row`, полмастерства, «Камень удачи», `initiative`).
    """
    return modifier(scores[INITIATIVE_ABILITY], build)


def ability_captions(refs):
    """{'str': 'СИЛ', …, 'wis': 'МДР', …} — сокращения характеристик словаря (`abbr` формы `ABILITY_FORM`), как в русском
    PHB: одни у листа (`k` строк характеристик, суффиксы навыков — `skill_suffix`), боя и словаря."""
    abbr = refs.records[ABILITY_FORM]['abbr']
    return {a: abbr[a] for a in ABILITIES}


def skill_suffix(caption):
    """Сокращение характеристики в имени навыка листа: «МДР» → «Мдр» («Восприятие (Мдр)»); одно правило у сборки листа
    и сверки бланка."""
    return caption[0] + caption[1:].lower()


def ability_titles(refs):
    """{'str': 'Сила', …} — названия характеристик (`values` формы `ABILITY_FORM`): заголовки блоков печатного листа."""
    return refs.records[ABILITY_FORM]['values']


class AbilityScores:
    def _values(self, with_items=True):
        """
        {характеристика: значение} героя — из рецепта с прибавками; одно место для листа,
        модификаторов и всего, что от них считается. Не заданная в рецепте — 10 (`_base`: разложено не всё).
        `with_items` — и с надетыми магическими предметами (`_item_parts`). Они не прибавка героя: предел значения и
        требования черт их не видят.
        """
        base = self._base()
        out = {a: base[a] + self.asi[a] for a in ABILITIES}
        for a, _rid, n, _set in (self._item_parts(out) if with_items else ()):
            out[a] += n
        return out

    def _item_parts(self, own):
        """
        Что надетые магические предметы (`self.magic_items`) прибавляют к значениям `own` — [(характеристика, вещь,
        сколько, «равно N» или None)] по порядку: «значение равно N, если своё ниже» (`ability_set`: «Амулет
        здоровья») — от наибольшей вещи, потом прибавки «+N, не выше M» (`asi`, `asi_max`: «Пояс дварфов») — от порядка
        вещей в листе итог не зависит: «Молот грома» (+4) с «Рукавицами силы огра» (19) — 23. Не прибавившее — без
        строки.
        """
        out, parts, best = dict(own), [], {}   # best: характеристика → (вещь, N) наибольшая из «равно N»
        for rid in self.magic_items:
            b = self.refs.build(rid)
            for a, n in (b.get('ability_set') or {}).items():
                if n > best.get(a, (None, 0))[1]:
                    best[a] = (rid, n)
        for a in ABILITIES:
            rid, n = best.get(a, (None, 0))
            if n > out[a]:
                parts.append((a, rid, n - out[a], n))
                out[a] = n
        for rid in self.magic_items:
            b = self.refs.build(rid)
            for a, n in (b.get('asi') or {}).items():
                n = min(n, max(0, b.get('asi_max', out[a] + n) - out[a]))
                if n:
                    parts.append((a, rid, n, None))
                    out[a] += n
        return parts

    def ability_parts(self):
        """
        Из чего значения характеристик — для шага «Характеристики» конструктора: {характеристика: {parts, score, bonus}}:
        `parts` — прибавки по источникам, `score` — значение листа (`_values`): основа (`_base`) и все `value`;
        `bonus` — итог прибавок, `score` без основы (у блока характеристики — одним числом, `parts` — подсказкой). Строка `parts` — {id, title, class — источник (`_giver`), ref —
        его справочник, value, levels — уровни героя прибавок одного источника («Увеличение характеристик» 4 и 8), set — «равно N» вещи
        или None}: сначала настоящие прибавки (журнал `_add_bonus`: раса, черта, увеличение, том), потом надетые вещи
        (`_item_parts`). Прибавка, целиком съеденная пределом, строки не имеет.
        """
        def line(rid, n=0, set_=None):
            return dict(self._giver(rid), ref=self.refs.file.get(rid), value=n, levels=[], set=set_)

        rows = {a: {} for a in ABILITIES}
        for level, rid, a, n in self.journal_:
            if n:
                row = rows[a].setdefault(rid, line(rid))
                row['value'] += n
                if level not in row['levels']:
                    row['levels'].append(level)
        parts = {a: list(rows[a].values()) for a in ABILITIES}
        for a, rid, n, set_ in self._item_parts(self._values(with_items=False)):
            parts[a].append(line(rid, n, set_))
        score, base = self._values(), self._base()
        return {a: {'parts': parts[a], 'score': score[a], 'bonus': score[a] - base[a]} for a in ABILITIES}

    def _base(self):
        """
        {характеристика: значение до прибавок}: из рецепта (`base_scores`), а пока он разложен не весь — заданное числом
        как есть, прочие 10.
        """
        if self.base_scores:
            return self.base_scores
        val = self._recipe_scores()
        return {a: val.get(a, 10) for a in ABILITIES}

    def _recipe_scores(self):
        """Разложенные значения характеристик рецепта; `null` — ещё не разложено."""
        val = (self.r.get('abilities') or {}).get('scores') or {}
        return {a: n for a, n in val.items() if n is not None}

    def _mod(self):
        """{характеристика: модификатор} по значениям героя (таблица `abil.modifiers`)."""
        return {a: modifier(n, self.refs.build) for a, n in self._values().items()}

    def _pb(self):
        """Бонус мастерства героя — с прибавками магических предметов (`_proficiency`)."""
        return self._proficiency()[0]

    def level_pb(self, lvl):
        """Бонус мастерства уровня героя `lvl` по таблице (`abil.proficiency`), без вещей."""
        return at_level(self.refs.build(PROFICIENCY)['proficiency_bonus'], lvl)['value']

    def _proficiency(self):
        """
        (бонус мастерства, [строки окна у плитки «Мастерство»]): по уровню героя (ступени
        `abil.proficiency`) и прибавки действующих магических предметов (`proficiency_plus`:
        «Камень Йоун (Мастерство)» +1). Без прибавок окна нет.
        """
        n = self.level_pb(self.sheet_axis_level())
        from_items = [(rid, self.refs.build(rid)['proficiency_plus']) for rid in self.magic_items
                    if self.refs.build(rid).get('proficiency_plus')]
        if not from_items:
            return n, []
        window = ['%s по уровню героя' % signed(n)] + ['%s — %s' % (signed(k), self.refs.title(rid)) for rid, k in from_items]
        return n + sum(k for _rid, k in from_items), window

    def _level_on_axis(self, axis, rid):
        """
        Уровень оси `axis` (форма `form.axis`) у числа записи `rid`: `class` — уровень её класса (`sheet_axis_level`: у
        записи без класса героя — уровень героя по шкале, без класса — 1), `character` — уровень героя по шкале (не
        меньше 1). Оба — итоговые (не уровень, на котором сейчас применяется данное, — `self.lvl`).
        """
        return {'class': self.sheet_axis_level(rid), 'character': self.sheet_axis_level()}[axis]

    def _level_part(self, part, rid):
        """
        Сколько уровня идёт в число записи `rid` (`level_part`, форма `form.level_part`): уровень оси `axis`
        (`_level_on_axis`), его доля `fraction` (`level_fraction`) и множитель `per_level`; без части — 0.
        """
        if not part:
            return 0
        return level_fraction(self.refs, self._level_on_axis(part['axis'], rid),
                           part.get('fraction')) * part.get('per_level', 1)

    def _number(self, formula, modifier, pb, rid):
        """
        Число по формуле записи (`formula_number`) у листа: доля уровня — `level_part` (`_level_part`: уровень оси у
        записи `rid`, чьё это число).
        """
        return formula_number(formula, modifier, pb, self._level_part(formula.get('level_part'), rid))

    def scores(self):
        """
        {характеристика: значение до прибавок} из рецепта, проверенные способом. Покупка, на которой очки остались, —
        несделанное поле (слово игрока 08.12: «всё по 8» — не готово), значения при этом в счёт.
        """
        method, val = (self.r.get('abilities') or {}).get('method'), self._recipe_scores()
        if not method or sorted(val) != sorted(ABILITIES):
            self.open_field('abilities', 'значения')
            return None
        v = [val[a] for a in ABILITIES]
        budget = self._point_budget() if method == 'point_buy' else None
        if budget is None and 'budget' in self.r['abilities']:
            self.fault('свои очки (budget) — только у покупки значений (point_buy)', 'abilities', where='')
        why = self._wrong_scores(method, v, budget)
        if why:
            self.fault(why, 'abilities', where='')
        elif budget is not None and budget > self._points_spent(v):
            self.open_field('abilities', 'очки покупки: осталось %d' % (budget - self._points_spent(v)), UNSPENT_POINTS)
        return val

    def _point_budget(self):
        """
        Очки покупки значений: свои — поле рецепта `abilities.budget` (слово игрока 08.12), целое от 1 до цены шести самых
        дорогих значений; нет — правила `GENERATION` (27). Своё не такое — ошибка и очки правила.
        """
        rule = self.refs.build(GENERATION)['point_buy']
        own = (self.r.get('abilities') or {}).get('budget')
        if own is None:
            return rule['budget']
        top = 6 * max(rule['cost'].values())
        if type(own) is int and 1 <= own <= top:
            return own
        self.fault('покупка: свои очки — целое от 1 до %d, а в рецепте %r' % (top, own), 'abilities', where='')
        return rule['budget']

    def _points_spent(self, v):
        """Очки покупки, потраченные на значения `v` (все — из цен правила `GENERATION`)."""
        cost = self.refs.build(GENERATION)['point_buy']['cost']
        return sum(cost[str(x)] for x in v)

    def _wrong_scores(self, method, v, budget):
        """
        Почему значения `v` (по порядку `ABILITIES`) не по способу `method` (правило `GENERATION`; `budget` — очки
        покупки, `_point_budget`) или None.
        """
        g = self.refs.build(GENERATION)
        if method == 'standard':
            if sorted(v) != sorted(g['standard']):
                return 'стандартный набор — %s, а в рецепте %s' % (g['standard'], v)
        elif method == 'point_buy':
            cost = g['point_buy']['cost']
            if any(str(x) not in cost for x in v):
                return 'покупка: значения только %s' % ', '.join(cost)
            spent = self._points_spent(v)
            if spent > budget:
                return 'покупка: потрачено %d очков из %d' % (spent, budget)
        elif method == 'roll':
            how_many, die_faces = plain_dice(g['roll']['dice'])
            n = how_many - (g['roll'].get('drop_lowest') or 0)
            if any(not n <= x <= n * die_faces for x in v):
                return 'бросок: значения от %d до %d' % (n, n * die_faces)
        else:
            return 'способ характеристик «%s» — есть standard, point_buy, roll' % method
        return None
