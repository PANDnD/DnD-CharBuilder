# -*- coding: utf-8 -*-
"""
Сборка, раздел «характеристики»: значения из рецепта, проверенные способом, модификаторы,
бонус мастерства и одна формула числа по полям записи (`_число`); подписи характеристик
бланка и слова спасброска (`спасброски`).
"""
from .common import знак, на_уровне
from .dice import простые_кости


ХАРАКТЕРИСТИКИ = ('str', 'dex', 'con', 'int', 'wis', 'cha')
# Инициатива — проверка Ловкости (PHB, гл. 9): её число, окно и пометки проверки характеристики.
ИНИЦИАТИВА = 'dex'
# Где лежат правила, которые ядро применяет.
ГЕНЕРАЦИЯ = 'abil.generation'
МОДИФИКАТОРЫ = 'abil.modifiers'
МАСТЕРСТВО = 'abil.proficiency'
ДОЛЯ = 'form.fraction'      # доли уровня: на что делится и куда округляется
# округление доли числа (`divide.round` формы `form.fraction`; `fraction_of`: уровень у листа, урон в СЛ
# концентрации у боя): чужое значение — KeyError
ОКРУГЛЕНИЕ = {'down': lambda ур, by: ур // by, 'up': lambda ур, by: -(-ур // by)}
# Перечень характеристик словаря: имена (`values`) и родительный падеж (`genitive`: «спасбросок Ловкости»).
ФОРМА = 'form.abilities'


def спасброски(refs, save, dc=None, half=False):
    """
    Слова спасброска (форма `strike_roll`) — одни для карточки заклинания, строки атаки заговора и
    пункта `on_attack` (`sheet_on_hit._часть_при_атаке`):
    характеристики `save` в родительном падеже (`genitive` формы `ФОРМА`: «Ловкости», «Ловкости / Телосложения»),
    с СЛ `dc` — «Ловкости, СЛ 13», с `half` — ещё «, при успехе половина урона».
    """
    род = refs.records[ФОРМА]['genitive']
    слова = [' / '.join(род[x] for x in save)]
    if dc is not None:
        слова.append('СЛ %d' % dc)
    if half:
        слова.append('при успехе половина урона')
    return ', '.join(слова)


def навыки(refs):
    """
    Id навыков по порядку справочника: записи `skills` с характеристикой `ability`; у справочных
    статей её нет.
    """
    return [rid for rid, rec in refs.records.items() if refs.file[rid] == 'skills' and rec.get('ability')]


def доля_уровня(refs, ур, fraction=None):
    """
    Доля `fraction` уровня `ур` (форма `form.fraction`: делитель `by`, округление `round` —
    вниз или вверх); без доли — весь уровень. Одно место счёта доли: числа записей
    (`level_part`) и строка ячеек заклинателя.
    """
    if not fraction:
        return ур
    return fraction_of(refs.records[ДОЛЯ]['divide'], ур, fraction)


def fraction_of(divide, n, fraction):
    """
    Доля `fraction` числа `n` по делениям формы `form.fraction` (`divide`: делитель `by`, округление `round`) — одно
    место счёта доли у листа (уровень, `доля_уровня`), боя (урон в СЛ концентрации, `dmlib.mechanics.dc_of`) и отдыха
    (запас костей хитов на длинном отдыхе, `dmlib.sheetrest._amount`).
    """
    d = divide[fraction]
    return ОКРУГЛЕНИЕ[d['round']](n, d['by'])


def modifier(score, build):
    """
    Модификатор значения характеристики `score` по таблице `abil.modifiers`; значение вне 1–30 — по краю таблицы.
    `build` — сборка записи по id (`Refs.build`). Одна таблица у листа и у тех, кто листа не строит.
    """
    return build(МОДИФИКАТОРЫ)['modifiers'][str(min(30, max(1, score)))]


def initiative_modifier(scores, build):
    """
    Модификатор инициативы по значениям характеристик `scores` ({код: значение}): проверка Ловкости (`ИНИЦИАТИВА`,
    PHB гл. 9) — `modifier`. Существу без листа (статблок, `dmlib.statwords.initiative_bonus`) — весь бонус. Лист
    считает инициативу проверкой той же характеристики (`ИНИЦИАТИВА`) по тем же модификаторам (`_мод` — `modifier`) и
    прибавляет свои прибавки (`_проверка`, полмастерства, «Камень удачи», `инициатива`).
    """
    return modifier(scores[ИНИЦИАТИВА], build)


def подписи_характеристик(refs):
    """{'str': 'СИЛ', …, 'wis': 'МДР', …} — сокращения характеристик словаря (`abbr` формы `ФОРМА`), как в русском
    PHB: одни у листа (`k` строк характеристик, суффиксы навыков — `skill_suffix`), боя и словаря."""
    abbr = refs.records[ФОРМА]['abbr']
    return {a: abbr[a] for a in ХАРАКТЕРИСТИКИ}


def skill_suffix(подпись):
    """Сокращение характеристики в имени навыка листа: «МДР» → «Мдр» («Восприятие (Мдр)»); одно правило у сборки листа
    и сверки бланка."""
    return подпись[0] + подпись[1:].lower()


def ability_titles(refs):
    """{'str': 'Сила', …} — названия характеристик (`values` формы `ФОРМА`): заголовки блоков печатного листа."""
    return refs.records[ФОРМА]['values']


class Характеристики:
    def _значения(self, с_вещами=True):
        """
        {характеристика: значение} героя — из рецепта с прибавками; одно место для листа,
        модификаторов и всего, что от них считается. Без значений в рецепте — по 10.
        `с_вещами` — и с надетыми магическими предметами (`self.предметы`): прибавка «+N, не
        выше M» (`asi`, `asi_max`: «Пояс дварфов») и «значение равно N, если своё ниже»
        (`ability_set`: «Амулет здоровья»). Они не прибавка героя: предел значения и требования
        черт их не видят. Сначала все «равно N», потом прибавки — от порядка вещей в листе итог
        не зависит: «Молот грома» (+4) с «Рукавицами силы огра» (19) — 23.
        """
        база = self.база or {a: 10 for a in ХАРАКТЕРИСТИКИ}
        out = {a: база[a] + self.asi[a] for a in ХАРАКТЕРИСТИКИ}
        вещи = [self.refs.build(rid) for rid in (self.предметы if с_вещами else ())]
        for b in вещи:
            for a, n in (b.get('ability_set') or {}).items():
                out[a] = max(out[a], n)
        for b in вещи:
            for a, n in (b.get('asi') or {}).items():
                out[a] = max(out[a], min(out[a] + n, b.get('asi_max', out[a] + n)))
        return out

    def _мод(self):
        """{характеристика: модификатор} по значениям героя (таблица `abil.modifiers`)."""
        return {a: modifier(n, self.refs.build) for a, n in self._значения().items()}

    def _мб(self):
        """Бонус мастерства героя — с прибавками магических предметов (`_мастерство`)."""
        return self._мастерство()[0]

    def _мастерство(self):
        """
        (бонус мастерства, [строки окна у плитки «Мастерство»]): по уровню героя (ступени
        `abil.proficiency`) и прибавки действующих магических предметов (`proficiency_plus`:
        «Камень Йоун (Мастерство)» +1). Без прибавок окна нет.
        """
        n = на_уровне(self.refs.build(МАСТЕРСТВО)['proficiency_bonus'], self.sheet_axis_level())['value']
        от_вещей = [(rid, self.refs.build(rid)['proficiency_plus']) for rid in self.предметы
                    if self.refs.build(rid).get('proficiency_plus')]
        if not от_вещей:
            return n, []
        окно = ['%s по уровню героя' % знак(n)] + ['%s — %s' % (знак(k), self.refs.title(rid)) for rid, k in от_вещей]
        return n + sum(k for _rid, k in от_вещей), окно

    def _уровень_оси(self, axis, rid):
        """
        Уровень оси `axis` (форма `form.axis`) у числа записи `rid`: `class` — уровень её класса (`sheet_axis_level`: у
        записи без класса героя — уровень героя по шкале, без класса — 1), `character` — уровень героя по шкале (не
        меньше 1). Оба — итоговые (не уровень, на котором сейчас применяется данное, — `self.ур`).
        """
        return {'class': self.sheet_axis_level(rid), 'character': self.sheet_axis_level()}[axis]

    def _часть_уровня(self, часть, rid):
        """
        Сколько уровня идёт в число записи `rid` (`level_part`, форма `form.level_part`): уровень оси `axis`
        (`_уровень_оси`), его доля `fraction` (`доля_уровня`) и множитель `per_level`; без части — 0.
        """
        if not часть:
            return 0
        return доля_уровня(self.refs, self._уровень_оси(часть['axis'], rid),
                           часть.get('fraction')) * часть.get('per_level', 1)

    def _число(self, ф, мод, мб, rid):
        """
        Число по формуле записи: основа + модификатор характеристики (лучший из нескольких) +
        доля уровня + бонус мастерства, не меньше `min`. Одна формула у ресурсов
        («Вдохновение барда» — Харизма, не меньше 1; «Магическая защита» — 2 × уровень +
        Интеллект), у числа в скобках умения (`mark_value`: «Благословение темнейшего» — Харизма
        + уровень), у бонуса к спасброскам (`save_bonus`), у СЛ умения (`save_dc`) и у числа
        подготовленных заклинаний. Поля записей — синонимы: характеристика — `ability`,
        `total_mod` или `abilities` (лучшая), `ability_times` — модификатор, умноженный на число
        («Хранящий заклинания предмет» — удвоенный Интеллект); основа — `base` или `total`; доля
        уровня — `level_part` (`_часть_уровня`: уровень оси у записи `rid`, чьё это число); `proficiency` — плюс бонус
        мастерства (`мб`),
        `proficiency_times` — умноженный на число (кости «Псионической силы» — удвоенный бонус);
        `min` — не меньше (с характеристикой по умолчанию 1: модификатор бывает отрицательным),
        `min: None` — без нижней границы (прибавка к инициативе: Интеллект 8 даёт −1). С костью
        (`dice`) число — прибавка к броску, нижней границы по умолчанию нет: «1к12 − 2».
        """
        хар = ф.get('abilities') or [x for x in (ф.get('ability'), ф.get('total_mod')) if x]
        n = ф.get('base', ф.get('total', 0)) + (max(мод[a] for a in хар) * ф.get('ability_times', 1) if хар else 0)
        n += self._часть_уровня(ф.get('level_part'), rid)
        if ф.get('proficiency'):
            n += мб * ф.get('proficiency_times', 1)
        lo = ф.get('min', 1 if хар and not ф.get('dice') else n)
        return n if lo is None else max(lo, n)

    def значения(self):
        """{характеристика: значение до прибавок} из рецепта, проверенные способом."""
        ab = self.r.get('abilities') or {}
        способ, знач = ab.get('method'), ab.get('scores') or {}
        if not способ or sorted(знач) != sorted(ХАРАКТЕРИСТИКИ):
            self.открыто.append({'path': 'abilities', 'title': 'характеристики', 'kind': 'abilities'})
            return None
        g = self.refs.build(ГЕНЕРАЦИЯ)
        v = [знач[a] for a in ХАРАКТЕРИСТИКИ]
        if способ == 'standard':
            if sorted(v) != sorted(g['standard']):
                self.ошибки.append('стандартный набор — %s, а в рецепте %s' % (g['standard'], v))
        elif способ == 'point_buy':
            цена = g['point_buy']['cost']
            if any(str(x) not in цена for x in v):
                self.ошибки.append('покупка: значения только %s' % ', '.join(цена))
            elif sum(цена[str(x)] for x in v) > g['point_buy']['budget']:
                self.ошибки.append('покупка: потрачено %d очков из %d'
                                   % (sum(цена[str(x)] for x in v), g['point_buy']['budget']))
        elif способ == 'roll':
            сколько, грани = простые_кости(g['roll']['dice'])
            n = сколько - (g['roll'].get('drop_lowest') or 0)
            if any(not isinstance(x, int) or not n <= x <= n * грани for x in v):
                self.ошибки.append('бросок: значения от %d до %d' % (n, n * грани))
        else:
            self.ошибки.append('способ характеристик «%s» — есть standard, point_buy, roll' % способ)
        return знач
