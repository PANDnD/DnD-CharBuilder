# -*- coding: utf-8 -*-
"""
Рост заклинания от уровня ячейки — формы словаря `slot_growth` (`per_slot` всякого объекта `mech`) и `slot_steps`
(`by_slot` объектов): итог объекта на ячейке выше уровня заклинания (`at_slot`; кости и число раз части урона и
лечения — `part_at`), объект на каждой строке ступеней (`steps_at`), слова роста (`growth_words`),
нужна ли концентрация на ячейке (`concentration_at` — по форме длительности, `concentration_words`). Одна функция на всех, кто считает и пишет
итог на ячейке: лист и урон строкой (`sheet_spells`, `damage`) зовут их сами, бой
и описание механики — через обёртки `mechanics.upcast`, `mechanics.at_slot`, `mechanics.upcast_grows`,
`mechanics.damage_at` и загрузчик ядра
конструктора, как разворот затрат `refs.costs`.
"""
from .common import на_уровне
from .dice import add_dice, простые_кости
from .refs import costs

FORM = 'form.slot_growth'
STEPS = 'form.slot_steps'
# Ключи роста объекта: рост от ячейки (форма `slot_growth`) и ступени (форма `slot_steps`). Хозяин имён — этот модуль;
# показ механики (`shown.spec_lines`) пишет их словами (`growth_words`), сверка словаря (`growthcheck.growth_faults`) ищет по ним.
GROWTH_KEY = 'per_slot'
STEPS_KEY = 'by_slot'
GROWTH_KEYS = (GROWTH_KEY, STEPS_KEY)
LEVEL_KEY = 'by_level'      # рост по уровню персонажа (заговор, `mech.deals.by_level`): с ростом от ячейки не бывает
DICE_KEY = 'dice'           # кости: растут сложением костей; правки их роста (`every`, `max`) — не растущие ключи формы


def base_level(rec):
    """
    Уровень, над которым растёт счёт записи `rec` по ячейке (рост `per_slot`, ступени `by_slot`): уровень заклинания
    (`spell_level`: код «0»…«9»; негодный — 0, его называет словарь); у записи без уровня с ячейкой без заклинания в
    затрате (`cost.slot`: кара) — 1, наименьшая ячейка: «2к8 за ячейку 1 уровня, +1к8 за уровень ячейки выше»; прочие — 0.
    Одно правило у листа (пометка «Мистической кары»), боя и сверки роста (`dmlib.mechanics.base_level`).
    """
    rec = rec or {}
    m = rec.get('mech')
    # `mech` не объектом (строкой, списком) — замечание сверки формы, не падение
    if 'spell_level' not in rec and any(isinstance(x, dict) and x.get('slot')
                                        for x in costs(m if isinstance(m, dict) else None)):
        return 1
    level = str(rec.get('spell_level') or 0)
    return int(level) if level.isdigit() else 0


def plain(obj):
    """Объект без роста и ступеней ячейки (`GROWTH_KEYS`) — основа, с которой сливаются строки ступеней."""
    return {k: v for k, v in obj.items() if k not in GROWTH_KEYS}


def _row(steps, at):
    """Строки ступеней `steps` (`by_slot`, `by_level`), слитые до `at` (`common.на_уровне`), без `level` строки."""
    row = на_уровне(steps, at)
    row.pop('level', None)
    return row


def steps_at(obj):
    """
    [(ячейка, объект)] — объект `obj` на ячейке каждой строки своих ступеней `by_slot` (форма `slot_steps`), по
    возрастанию ячеек: основа (`plain`) со строками до этой (`_row`), без роста `per_slot`. Ячейка строки — любая, какая
    есть: годна ли она (выше уровня заклинания), говорит сверка таблицы. Одно слияние на слова ступеней и сверки формы.
    """
    rows = obj.get(STEPS_KEY) or []
    return [(level, dict(plain(obj), **_row(rows, level))) for level in sorted({row['level'] for row in rows})]


def at_slot(obj, slot, base, lookup, level=None):
    """
    Объект формы `obj` (часть урона, лечение, цели, порог, запас, длительность — всякий объект с ростом) на ячейке
    `slot` у заклинания уровня `base` и на уровне персонажа `level` — без ключей роста (`plain`, `LEVEL_KEY`). Одна
    функция итога на лист, бой и сверки; `lookup` — записи словаря механики по id (растущие ключи — `one_of` формы
    `slot_growth`). По порядку:
    - ступень уровня персонажа — строка `by_level` на `level` (заговор: кости, лучи «Мистического заряда»; None — нет);
    - ступень ячейки — строки `by_slot` (форма `slot_steps`, `common.на_уровне`): ключи строки вместо своих;
    - рост `per_slot` (форма `slot_growth`) на столько уровней, на сколько ячейка выше заклинания, у каждого растущего
      ключа, который есть в объекте (None — не растёт):
      - `dice` — прибавка за каждый уровень выше, а с `every` — за каждые `every` уровней, целыми шагами вниз (порог
        «N уровня или выше» — не первая ячейка роста): сумма слагаемыми (`dice.add_dice`), «10к6+40» + «3к6» × 2 →
        «16к6+40», «2к8» + «1к6» × 2 → «2к8+2к6», число — к числу строкой, как пишет лист («Доспех агатиса»: «15»);
        `max` — потолок: кости той же грани больше потолка — потолок («Град шипов»: не больше 6к10);
      - прочие (`count`, `amount`, `feet`, `cr_max`, `spell_level`, `add`) — прибавка за каждый уровень выше: число к
        числу числом, и дробное («Волшебная стрела»: 3 + 1 × N дротиков; ПО ½ + 1 × N), кости — сложением костей.
    `slot` None или не выше `base` — ступени ячейки и рост не применяются.
    """
    out = plain(obj)
    by_level = out.pop(LEVEL_KEY, None)
    if level is not None:
        out.update(_row(by_level, level))
    above = slot - base if slot is not None else 0
    if above <= 0:
        return out
    out.update(_row(obj.get(STEPS_KEY), slot))
    growth = obj.get(GROWTH_KEY) or {}
    for k in lookup(FORM)['one_of']:
        if growth.get(k) and out.get(k) is not None:
            out[k] = _grown(k, out[k], growth[k], above, growth)
    return out


def _grown(k, value, plus, above, growth):
    """Значение ключа `k` после роста `plus` на `above` уровней ячейки выше (`at_slot`); `growth` — весь рост объекта."""
    if k == DICE_KEY:
        steps = above // growth.get('every', 1)
        if not steps:
            return value
        grown = add_dice(value, plus, steps)
        top, got = простые_кости(growth.get('max')), простые_кости(grown)
        return growth['max'] if top and got and top[1] == got[1] and got[0] > top[0] else grown
    if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (value, plus)):
        return value + plus * above
    return add_dice(value, plus, above)


def part_at(part, slot, base, lookup, level=None):
    """
    (кости, сколько раз) части урона или лечения `part` на ячейке `slot` у заклинания уровня `base` и на уровне
    персонажа `level` (ступень `by_level` заговора) — `at_slot` (`lookup` — записи словаря механики). `slot` None или не
    выше `base` — без роста от ячейки.
    """
    out = at_slot(part, slot, base, lookup, level)
    return out.get(DICE_KEY), out.get('count')


def concentration_at(rec, slot):
    """
    Нужна ли концентрация заклинанию `rec` на ячейке `slot` — по форме длительности `mech.duration`: её ступени `by_slot`
    (форма `slot_steps`, строка ключ не снимает) поверх её `concentration`. `slot` None — основа формы; формы нет — None.
    Одно правило у боя, листа, списка конструктора, `lore` и сверок.
    """
    form = (rec.get('mech') or {}).get('duration')
    if not isinstance(form, dict):
        return None
    return на_уровне(form.get('by_slot'), slot or 0).get('concentration', form.get('concentration'))


def concentration_words(slot, lookup, no_slot=False):
    """
    «на ячейке 6 концентрация не нужна» — слова формы `slot_steps`; `no_slot` — наложено без ячейки (особенность, вещь,
    свиток): «как заклинание 6 уровня — концентрация не нужна», как у урона и длительности.
    """
    return lookup(STEPS)['words']['no_concentration_slotless' if no_slot else 'no_concentration'] % slot


def grows(part):
    """У части размечен рост от ячейки (`GROWTH_KEYS`)."""
    return any(part.get(k) for k in GROWTH_KEYS)


def growth_words(part, lookup, keys, value_of=None):
    """
    Рост объекта `part` словами строки — `words` форм словаря (`lookup` — записи словаря механики по id), одни на лист и
    бой: `per_slot` — «+1к10 за уровень ячейки выше», «+1к8 за каждые 2 уровня ячейки выше», «+1к10 за уровень ячейки
    выше, не больше 6к10»; прочий растущий ключ (`one_of` формы, кроме `dice`) — подписью этого ключа у объекта (`keys` —
    описания ключей объекта): «число ударов: +1 за уровень ячейки выше», «срок: +1 час за уровень ячейки выше»;
    `by_slot` — «с ячейки 3 — 3к8, с 5 — 4к8», «с ячейки 4 — 10 минут, с 9 — пока не рассеется». `value_of(ключ, значение,
    объект)` — значение ключа словами у объекта (показ механики `chargen.shown`: подпись перечня, мера числа и мера
    соседнего ключа); без него — как есть (лист и урон: там только кости и числа). Роста нет — пустая строка.
    """
    value_of = value_of or (lambda _k, v, _obj: str(v))
    return '; '.join(x for x in (_slot_growth_words(part.get('per_slot'), lookup, keys, value_of, part),
                                 _slot_steps_words(part, lookup, keys, value_of)) if x)


def _slot_steps_words(part, lookup, keys, value_of):
    """
    Ступени объекта `part` (`by_slot`, форма `slot_steps`) словами: первая строка — полно, прочие — коротко. Значение
    строки — кости (`dice`), иначе её ключи (`_row_words`) у объекта на ячейке строки (`steps_at`): «с ячейки 4 — 10 минут,
    с 5 — (8 часов, концентрация: нет, вплоть до: нет), с 9 — пока не рассеется».
    """
    steps = part.get(STEPS_KEY) or []
    words = lookup(STEPS)['words'] if steps else {}
    merged = dict(steps_at(part))
    return ', '.join(words['step' if i else 'step_first']
                     % (row['level'], row['dice'] if 'dice' in row else _row_words(row, merged[row['level']], keys,
                                                                                    value_of))
                     for i, row in enumerate(steps))


def _row_words(row, merged, keys, value_of):
    """
    Ключи строки ступени словами (без `level`; в скобках, когда их несколько) — значение `value_of` у слитого объекта
    `merged`: число с мерой соседнего ключа (`unit_key`) и сама мера — без подписи («10 минут», «пока не рассеется»;
    мера при числе в строке уже в числе), прочие — «подпись: значение».
    """
    measures = {spec['unit_key']: k for k, spec in keys.items() if spec.get('unit_key')}
    pairs = []
    for k, v in row.items():
        if k == 'level' or k in measures and measures[k] in row:
            continue
        spec = keys.get(k) or {}
        text = value_of(k, v, merged)
        pairs.append(text if spec.get('unit_key') or k in measures else '%s: %s' % (spec.get('label', k), text))
    return pairs[0] if len(pairs) == 1 else '(%s)' % ', '.join(pairs)


def _slot_growth_words(growth, lookup, keys, value_of, part):
    """
    Рост `growth` (`per_slot`, форма `slot_growth`) объекта `part` словами: `dice` — своими словами формы, прочий
    растущий ключ — подписью ключа объекта из `keys` (слово `key`), прибавка — `value_of` у объекта («+1 час» — мерой
    основы); нет роста — пустая строка.
    """
    if not growth:
        return ''
    form = lookup(FORM)
    words, out = form['words'], []
    if growth.get('dice'):
        s = (words['every'] % (growth['dice'], growth['every']) if growth.get('every')
             else words['dice'] % growth['dice'])
        out.append(s + (words['max'] % growth['max'] if growth.get('max') else ''))
    for k in form.get('one_of') or []:
        if k != 'dice' and growth.get(k):
            out.append(words['key'] % ((keys.get(k) or {}).get('label', k), value_of(k, growth[k], part)))
    return '; '.join(out)
