# -*- coding: utf-8 -*-
"""
Что даёт запись по полю `build`: обход вложенных значений (`build_items`), порог крита, замены восстановления,
свои ресурсы записи (названия, счётчики, кто их делает) и кость умения (`die_key`, `die_of_faults`). Общие функции
ядра справочников — `refs`.
"""
import re

from .refs import build_path


def crit_threshold(crits, book):
    """
    Порог крита атак оружием по `build.crit` умений героя (`crits`; пустые — мимо): наименьший («Улучшенные
    критические попадания» Чемпиона — 19, «Превосходные» — 18), нет — книга `book` (правило `CRIT_RULE`). Одно правило
    у строк листа конструктора (`sheet_weapon_marks._crit_threshold`) и листа спутника из карточки в бою
    (`dmlib.commands.attackwith._sheet_crit`: его строки собраны не конструктором).
    """
    return min([x for x in crits if x] or [book])


def regain_replaces(build, x):
    """
    Событие `x` восполнения (`build.regain`) записи со сборкой `build` — «замена»: восполняет свой ресурс записи
    (`build.resource.id`; у списка — первый) в событие его кода восстановления (`build.resource.restore`) — ресурс
    восстанавливается на `amount`, а не целиком («Волшебная палочка снарядов»: на рассвете 1к6+1). Иначе — «добавка»:
    событие сверх восстановления («Совершенство» — 4 ци при броске инициативы). Одно правило у листа
    (`sheet_resources._resource_row`, `_regain_rows`), сверки формы (`dmlib.formcheck.regain_faults`) и набора справочников
    (`refcheck_resources.item_build_read`).
    """
    own = build.get('resource') if isinstance(build, dict) and isinstance(build.get('resource'), dict) else {}
    res = x.get('resource') if isinstance(x, dict) else None
    first = res[0] if isinstance(res, list) and res else res
    return first is not None and first == own.get('id') and x.get('when') == own.get('restore')


def build_items(build):
    """
    [(шаги пути, ключ, значение)] каждого ключа объектов сборки `build` вглубь — и в выборах `choices`; путь ключа —
    `build_path(*шаги, ключ)`. Один обход для проверок ссылок и форм внутри `build` (`die_of_faults`,
    `dmlib.mechcheck.die_steps_faults`).
    """
    out = []

    def walk(x, steps):
        if isinstance(x, dict):
            for k, v in x.items():
                out.append((steps, k, v))
                walk(v, steps + (k,))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, steps + (i,))
    walk(build, ())
    return out


def resource_title(res, whose, copy=None):
    """
    Название своего ресурса записи (`build.resource` — `res`): своё `name`, иначе `whose` — название того, что ресурс
    даёт (заголовок умения, вещь листа, как её назвал герой), с подписью ограниченного свойства `label` через
    двоеточие: «Клинок удачи: исполнение желаний», «Меч деда: исполнение желаний». `copy` — номер копии вещи в стопке: в скобках
    сразу после названия, до подписи («Посох деда (2): удар», как у отделённой «Посох ударов №2: удар»). Одно правило
    у листа (`SheetResources._resource_name`, строки зарядов вещей `items._item_resources`) и ответа боя
    (`fight_costs._resource_title`); ресурс способа и выбора заклинаний называет себя сам (`name`, `part_resource`),
    кроме ресурса заклинания вещи с подписью `label` (вид бусины: «Ожерелье молитвенных чёток: Лечения») — он
    называется вещью и подписью, как свой ресурс записи.
    """
    number = ' (%d)' % copy if copy else ''
    if res.get('name'):
        return res['name'] + number
    return '%s%s: %s' % (whose, number, res['label']) if res.get('label') else whose + number


def spell_resource_name(spell_title, whose):
    """
    Название ресурса «раз в отдых» заклинания: «Заклинание (источник)» — «Щит (Псионика гитцераев)», «Изготовление
    (Лира строительства)». Одна формула у листа (особенность и выбор — `spells._resource_title`, вещь — `part_resource`)
    и ответа боя (`fight_costs._resource_title` через `part_resource`).
    """
    return '%s (%s)' % (spell_title, whose)


def part_resource(build, res, whose, title=lambda spell: spell):
    """
    Свой счётчик свойства записи со сборкой `build` (`res` из `resources_made`, не свой ресурс записи) — для названия
    строки `resource_title`, одно правило листа (`items._item_part_resources`) и ответа боя
    (`fight_costs._resource_title`): у заклинания (`spells.spells[].resource`) — своё имя «Заклинание (источник)»
    (`spell_resource_name`; `whose` — вещь листа или умение, `title` — заголовок заклинания по id) и всего 1 («раз в
    отдых»), с подписью `label` — подпись после вещи, одна на все заклинания этого ресурса (вид бусины: «Ожерелье
    молитвенных чёток: Лечения»; «всего» запаса при находке ставит лист, `items._stocked`); у варианта
    (`options[].resource`) — подпись «Вариант» после вещи, с `label` данных через запятую: «Посох грома и молнии: Удар
    молнии», «Костяные козлы: Козёл путешествия, часы в облике». Иначе — `res` как есть.
    """
    for x in (build.get('spells') or {}).get('spells') or []:
        if (x.get('resource') or {}).get('id') == res['id']:
            if res.get('label'):
                return dict(res, total=1)
            return dict(res, name=spell_resource_name(title(x['spell']), whose), total=1)
    for x in build.get('options') or []:
        if (x.get('resource') or {}).get('id') == res['id']:
            return dict(res, label=', '.join([x['name']] + ([res['label']] if res.get('label') else [])))
    return res


def numbered_ids(rid, n):
    """
    Id ресурса листа для `n` его копий: одна — сам `rid`, больше — `<rid>_1` … `<rid>_n`. Одно правило у ресурса выбора
    двух и больше (`resources_made`) и копий магической вещи (`items._item_resources`); обратно — `numbered_base`.
    """
    return [rid] if n == 1 else ['%s_%d' % (rid, k) for k in range(1, n + 1)]


def numbered_base(sid):
    """Id ресурса, копией которого может быть `sid` листа (`numbered_ids`): «staff_2» → «staff»; без номера — сам."""
    return re.sub(r'_\d+$', '', sid)


def resources_made(build):
    """
    Ресурсы героя, которые заводит сборка `build` записи, — под теми id, под какими их заводит лист: объекты под ключом
    `resource` с `id` вглубь (`build_items`) — ресурс записи, ресурс способа заклинания (`build.spells.spells[].resource`:
    «Восставший труп» у «Воззвание: Бессмертный раб») и ресурс выбора (`choices[].resource`): при выборе одного — свой
    id («Тайный арканум» — `arcanum_6`), двух и больше — `<id>_1`, `<id>_2` по числу `pick`, голого id в листе нет
    (`sources`, заклинание выбора). Один и тот же ресурс (равный объект) в двух местах сборки — один: бусина «Лечения»
    Ожерелья молитвенных чёток — ресурс двух заклинаний, строка одна; разные объекты под одним id остаются оба (их
    называет сверка, `dmlib.spellsourcecheck.item_faults`). Одно правило «кто заводит ресурс» — для `resource_makers`,
    обновления листа (`update`), боя (`dmlib.mechanics.resource_owner`) и сверок набора справочников.
    """
    out = []
    for steps, k, v in build_items(build):
        if k != 'resource' or not isinstance(v, dict) or not isinstance(v.get('id'), str):
            continue
        pick = _at(build, steps).get('pick', 1) if 'choices' in steps else 1
        made = [v] if pick == 1 else [dict(v, id=x) for x in numbered_ids(v['id'], pick)]
        out += [x for x in made if x not in out]
    return out


def _at(build, steps):
    """Объект сборки `build` по шагам пути (`build_items`): ключи и номера."""
    for s in steps:
        build = build[s]
    return build


def resource_makers(records):
    """{id ресурса: [(id записи, объект ресурса)]} — кто заводит каждый ресурс (`resources_made`) среди `records`."""
    out = {}
    for rid, rec in records.items():
        for res in resources_made((rec or {}).get('build')):
            out.setdefault(res['id'], []).append((rid, res))
    return out


# Ключи кости формы `build.die`: бросок или вид кости; ступени `progression` — тем же ключом. Хозяин — этот модуль.
DIE_KEYS = ('dice', 'die')


def die_key(d, keys=DIE_KEYS):
    """
    Ключ кости верхнего уровня записи `d` (форма `build.die`) — первый из `keys`, что есть, или None. Пометка числом
    (`mark_value`) — только бросок: `keys` ('dice',). Читают лист (`sheet_dice._die_at_level`) и проверка ступеней
    (`dmlib.mechcheck.die_steps_faults`).
    """
    return next((k for k in keys if isinstance(d, dict) and d.get(k)), None)


def die_of_faults(rid, build, records, missing=True):
    """
    Битые ссылки `die_of` в сборке `build` записи `rid` (вглубь, и в выборах `choices`: `build_items`): [(путь,
    текст)], путь — от `build` до самого `die_of` («build.mark_value[0].die_of», `build_path`). Запись, чей бросок
    умения берётся на уровне класса (урон строки атаки `attack_row.damage`, пометка числом `mark_value`), — без
    броска `die.dice`: вид кости (`die.die`) и кость ресурса (`die.resource`) броском не станут; `missing` — и
    записи нет в `records` ({id: запись}; у `dm validate` её называет вид `id` словаря, там `missing` False). Одна
    проверка на двоих: ошибка сборки при приёме записи (`sources.Sources.источник`) и замечание `dm validate`
    (`mechcheck.check_record`). `build` записи не объект (кандидат `dm validate`) — тоже без броска, а не трасса.
    """
    out = []
    for steps, k, v in build_items(build):
        if k != 'die_of' or not isinstance(v, str):
            continue
        here = build_path(*steps, k)
        if v not in records:
            if missing:
                out.append((here, '%s: %s — записи «%s» нет' % (rid, here, v)))
            continue
        its = records[v].get('build')
        if die_key(its.get('die') if isinstance(its, dict) else None, ('dice',)) is None:
            out.append((here, '%s: %s — у записи «%s» нет броска умения (die.dice)' % (rid, here, v)))
    return out
