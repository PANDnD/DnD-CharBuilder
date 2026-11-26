# -*- coding: utf-8 -*-
"""
Условие записи справочника — ключ `if`: объект признаков `{<признак>: <значение>, …, "text": "…"?}`
(решение Р1 плана «справочники одной формой», шаг 1.3). Признаки — ключи формы `form.if` словаря
механики: подпись, вид значения, перечень и кто проверяет признак (`checked_by`: `build` — сборка
листа, `fight` — бой, `none` — никто, только подпись; двое — `build|fight`). Признаки между собой — «и», список
значений признака — «или»; `text` — дословно то, чего признаками не сказать. Хозяин имени формы и
служебного ключа — этот модуль; подпись условия мастеру (`words`) — одна для движка (`dm get`, бой —
через `mechanics.if_words`) и листа конструктора; правило вещи «только надетой» (`worn_rules`) — одно у листа и боя.
Движок не импортирует: записи по id даёт читатель.
"""

FORM = 'form.if'
# Служебный ключ признака формы: кто его проверяет, и его значения — сборка листа, бой, никто.
# Проверку описания признаков ведёт словарь движка (`mechcheck.check_all`) — с этим ключом сверх
# общих служебных; значение не из `CHECKERS` — замечание.
CHECKED_BY = 'checked_by'
NOBODY = 'none'         # признак, который никто не проверяет: только подпись (свет, чувство)
CHECKERS = ('build', 'fight', NOBODY)
# Признак проверяют двое — имена через этот знак, как виды словаря (`values|ids`): «build|fight» («атакой этой
# характеристикой»: сборка — пометкой строки оружия, бой — по кодам строки). Разбор — `checkers`.
CHECKERS_SEP = '|'
# Служебный ключ числового признака формы: шаблон подписи с одним `%s` под число («в пределах %s фт»);
# без него — «<подпись признака>: <число>». Проверка — там же, где `checked_by`.
PHRASE = 'phrase'
# Ключ самой формы: тег записей, чей заголовок в подписи — со строчной (состояния: в книге
# «очарован»; умения — с заглавной, «Ярость»). Тег — в словаре: движок, его хозяин, ifform не даёт.
LOWER_TAG = 'lower_tag'
TEXT = 'text'           # признак «условие словами»: дословно, последним
# Условие строкой — старой формы нет: замечание `dm validate` (`mechcheck._check`) и отказ читателя
# (`form_of`) — этими словами.
STRING_FAULT = 'условие строкой «%s» — оберни в {"text": …}'


def checkers(spec):
    """
    Кто проверяет признак формы с описанием `spec` (`checked_by`) — кортеж имён: одно или несколько через
    `CHECKERS_SEP`; ключа нет или он не строка — пустой. Годны ли имена, говорит сверка словаря
    (`mechcheck.if_form_faults`).
    """
    who = spec.get(CHECKED_BY) if isinstance(spec, dict) else None
    return tuple(who.split(CHECKERS_SEP)) if isinstance(who, str) else ()


def form_of(cond):
    """
    Условие `cond` — объект признаков, как есть; иное (строка — старая форма, её не читают) —
    ValueError: «условие строкой — оберни в {"text": …}, `dm validate` назовёт все места». Одна
    проверка формы у всех читателей условия этого модуля.
    """
    if not isinstance(cond, dict):
        raise ValueError((STRING_FAULT % cond) + ', `dm validate` назовёт все места')
    return cond


def words(cond, lookup):
    """
    Подпись условия мастеру — из словаря: признаки в порядке объекта через «, »; признак со
    своими значениями (и перечень формы со своими подписями поверх каждого значения, `_own_phrases`) —
    их подписью-фразой («на солнечном свету»), признак с перечнем формы или
    ссылкой на запись — «<подпись признака>: <значения>» («от чего: яд или иллюзия»), несколько
    значений — «a, b или c»; число — шаблоном признака (`phrase`: «в пределах 5 фт»), без него —
    «<подпись>: <число>»; `text` — дословно последним. `lookup(id)` — запись по id: словарь
    механики раскрытым (форма `form.if`) и записи справочников (подпись id — заголовок без
    уточнения в скобках; у записи с тегом формы `lower_tag` — со строчной: «очарован», прочие — как
    в книге: «Ярость»).
    """
    form = lookup(FORM) or {}
    features = form.get('keys') or {}
    parts = [_feature_words(k, features.get(k) or {}, v, lookup, form.get(LOWER_TAG))
             for k, v in form_of(cond).items() if k != TEXT]
    return ', '.join(parts + ([cond[TEXT]] if cond.get(TEXT) else []))


def unchecked(cond, checked=None):
    """
    Что в условии `cond` не проверено тем, кто проверяет `checked` — {признак: значения, которые он
    проверяет} (None вместо значений — любое): признак проверен, когда все его значения из этих.
    None — условия нет или проверено всё; иначе — оставшиеся признаки, `text` остаётся всегда.
    Одна проверка «условное ли правило» для боя и листа: правило с непроверенным условием сами не
    применяют — называют мастеру.
    """
    if not cond:
        return None
    checked = checked or {}
    return {k: v for k, v in form_of(cond).items() if k == TEXT or not _is_checked(v, checked, k)} or None


def _is_checked(value, checked, key):
    """Проверен ли признак `key` со значением `value` (одно или список): все значения — из
    `checked[key]` (None — любое); признака там нет — нет."""
    if key not in checked:
        return False
    allowed = checked[key]
    return allowed is None or all(x in allowed for x in (value if isinstance(value, list) else [value]))


def value_words(cond, lookup):
    """
    Подписи значений каждого признака условия, без подписи самого признака: {признак: подпись} —
    «яд или иллюзия» у `from`, «нежить» у `target_type`, «на солнечном свету» у `light`, у
    логического и числа — их фраза («от немагических атак», «в пределах 5 фт»); `text` — нет. По
    ним проверка справочников сверяет, что `text` не повторяет признак рядом.
    """
    form = lookup(FORM) or {}
    features = form.get('keys') or {}
    out = {}
    for k, v in form_of(cond).items():
        spec = features.get(k) or {}
        if k == TEXT:
            continue
        if spec.get('kind') in ('bool', 'number'):
            out[k] = _feature_words(k, spec, v, lookup, form.get(LOWER_TAG))
        else:
            out[k] = _values_words(spec, v, lookup, form.get(LOWER_TAG))
    return out


def _feature_words(key, spec, value, lookup, lower_tag):
    """Подпись признака `key` условия по его описанию в форме `spec` (`words`); описания нет —
    имя признака. `lower_tag` — тег записей, чей заголовок со строчной (`LOWER_TAG` формы)."""
    kind, names, label = spec.get('kind'), spec.get('values') or {}, spec.get('label') or key
    if kind == 'bool':
        return names.get('true' if value else 'false') or '%s: %s' % (label, 'да' if value else 'нет')
    if kind == 'number' and spec.get(PHRASE):
        return spec[PHRASE] % value
    shown = _values_words(spec, value, lookup, lower_tag)
    if _own_phrases(spec, lookup):
        return shown
    return '%s: %s' % (label, shown)


def _own_phrases(spec, lookup):
    """
    Значения признака `spec` подписаны своими фразами («кроме нанесённых посеребрённым оружием»), а не словами
    перечня: свои подписи без перечня формы и ссылки, или перечень формы (`of`) со своими подписями поверх
    каждого его значения (`except_material` на форме `weapon_materials`: коды — формы, фразы — признака).
    `lookup(id)` — запись формы `form.<имя>`.
    """
    names = spec.get('values') or {}
    if not names or spec.get('ref'):
        return False
    of = spec.get('of')
    if not of:
        return True
    base = {}
    for name in of if isinstance(of, list) else [of]:
        base.update((lookup('form.%s' % name) or {}).get('values') or {})
    return all(names[k] != base.get(k) for k in names)


def _values_words(spec, value, lookup, lower_tag):
    """Значения признака (одно или список) подписями — своими (`values` описания `spec`) или
    заголовками записей по id, через «или» (`_or`)."""
    names = spec.get('values') or {}
    return _or([str(names.get(x) or _title(x, lookup, lower_tag))
                for x in (value if isinstance(value, list) else [value])])


def _or(shown):
    """Значения через «или»: «a», «a или b», «a, b или c»."""
    return ' или '.join(x for x in (', '.join(shown[:-1]), ''.join(shown[-1:])) if x)


def _title(rid, lookup, lower_tag):
    """Подпись id записи: заголовок без уточнения в скобках; у записи с тегом `lower_tag` — со
    строчной («Очарован (Charmed)» → «очарован»), прочие — как есть («Ярость»); записи нет — сам id."""
    rec = lookup(rid) if isinstance(rid, str) else None
    if not rec:
        return str(rid)
    title = str(rec.get('title') or rid).split(' (')[0]
    if lower_tag and lower_tag in (rec.get('tags') or []):
        return title[:1].lower() + title[1:]
    return title


# Признак условия правила строки механики вещи и его значение «надет» (`if.item: worn`): правило — только у надетой
# вещи, когда сама вещь действует и не надетой («Доспех уязвимости»: настроен — уязвимость, надет — и сопротивление).
ITEM = 'item'
WORN = 'worn'


def worn_rules(m, worn):
    """
    Механика вещи `m` по отметке «надет» (`worn`: True, False): правила списков механики (`damage`, `immune`, `rolls`…)
    с признаком `if.item: worn` — у надетой вещи без этого признака (условие решено: в подписи его нет, бой правило
    применяет сам), у ненадетой — выпадают, опустевший список — тоже. `worn` None — не знаем (снимок боя старше
    поля): механика как есть, признак остаётся непроверенным — правило условное, его называют мастеру. Механика без
    таких правил — она же.
    Одно правило у листа (`sheet._standing_mech`) и боя (`dmlib.sheetfight`).
    """
    if worn is None or not has_worn_rules(m):
        return m
    out = {}
    for k, v in m.items():
        if not isinstance(v, list):
            out[k] = v
            continue
        rows = []
        for x in v:
            if not _worn_only(x):
                rows.append(x)
            elif worn:
                rest = {a: b for a, b in x['if'].items() if a != ITEM}
                rows.append(dict({a: b for a, b in x.items() if a != 'if'}, **({'if': rest} if rest else {})))
        if rows:
            out[k] = rows
    return out


def has_worn_rules(m):
    """У механики `m` есть правило «только надетой» (`if.item: worn`) — ей нужна отметка «надет» (`worn_rules`)."""
    return any(_worn_only(x) for v in (m or {}).values() if isinstance(v, list) for x in v)


def _worn_only(rule):
    """Правило `rule` — только у надетой вещи: признак условия `item` со значением «надет»."""
    return isinstance(rule, dict) and isinstance(rule.get('if'), dict) and rule['if'].get(ITEM) == WORN
