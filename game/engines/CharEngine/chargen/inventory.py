# -*- coding: utf-8 -*-
"""
Список вещей героя и стартовый набор, из которого он пошёл (шаг 7.9): что с ним, когда рецепт сменил набор
(`follow_kit`, правило долей, — его зовёт сервер конструктора: новый и открытый герой; повышение и пересчёт листа
движком набор не пересчитывают); копии изобретателя — разницей наборов (`follow_copies`, ещё и пересчёт листа
движком: `update`); что поменялось в списке — `diff_lines`.

Вещи — строки листа (`equipment`: `name`, `ref`, `worn`, `attuned`, `quest`, `text`, `infusion`); набор — `equipment`
листа, собранного из рецепта без вещей листа.
"""
from .attach import add_item, attach_lines, attach_place, detached, settle
from .castparts import foci_named
from .gearrow import is_weapon
from .itemrecord import item_record
from .slots import (attack_groups, item_resources, item_spell_build,
                    own_part, record_of, stack_key, take_away, take_to_wear, place_of, has_room)
from .stackcount import item_words, sheet_item, title_, with_count


def record_ref(refs, x):
    """
    Запись, к которой сводится вещь листа: её ссылка (`ref`), а без ссылки — запись её названия (`slots.record_of`)
    или None. «Священный символ» без ссылки и со ссылкой на «Священный символ» — одна вещь; ссылка на другую
    запись (`--ref`) — другая.
    """
    if x.get('ref'):
        return x['ref']
    rid = record_of(refs, x)
    return {'id': rid} if rid else None


def named_in_sheet(refs, items):
    """
    Что из списка вещей лист называет своими числами: оружие (запись вещи или её основа — `itemrecord.item_record` —
    оружие, `is_weapon`) — его вещь для строки атаки (`slots.attack_groups`): имя строки атаки, название первой
    строки снаряжения (`item` строки) и есть ли копия вне рук («Второй рукой»); надетое — название строки (окно КД и
    надетое); вещь со строками ресурса (`slots.item_resources` — то же правило, по которому лист заводит её строки:
    заряды и свои счётчики свойств) — её вещь (группа строки атаки: по ней лист называет строки), сколько в ней штук
    и запас при находке (`ref.stock` строк: сменился — «всего» другое);
    вещь с заклинаниями
    (`slots.item_spell_build` — то же правило, по которому лист делает её источником заклинаний и заводит строки ресурсов
    её заклинаний по копиям) — так же; фокусировки и носители закреплённого — их читают плитка «Фокусировка» и метка
    строк снаряжения (`castparts.foci_named`). Без сборки листа: по нему
    `dm char item` решает, пересчитывать ли лист — набор поменялся (новая вещь оружия или со строками ресурса, вещь
    ушла, сменилось название, надетое сменило название, появилась или ушла запасная копия, сменилось число штук вещи
    со строками ресурса или заклинаниями) — пересчёт; отделить из стопки со своим описанием или звездой — набор тот же.
    """
    out = {title_(x) for x in items if x.get('worn')} | foci_named(refs, items)
    for g in attack_groups(refs, items):
        rid = sheet_item(g['rows'][0])[0]
        if any(is_weapon(r.record) for r in item_record(refs, g['rows'][0])):
            out |= {('attack', g['name']), g['first'], ('spare', g['name'], g['spare'] > 0)}
        count = sum(sheet_item(x)[1] for x in g['rows'])
        if item_resources(refs, rid):
            # запас — по копиям, не по строкам: отделить копию из стопки — набор тот же
            stocks = tuple(sorted(tuple(sorted(((x.get('ref') or {}).get('stock') or {}).items()))
                                  for x in g['rows'] for _ in range(sheet_item(x)[1])))
            out.add(('charges', g['name'], g['first'], count, stocks))
        if item_spell_build(refs, rid):
            out.add(('spells', g['name'], g['first'], count))
    return out


def follow_kit(refs, items, was, new):
    """
    Список вещей `items`, пошедший от стартового набора `was`, когда рецепт на странице конструктора дал набор `new`
    (сменили вариант снаряжения или предысторию) → вещи (копии). Наборы — доли по выборам (`build` → `kit`,
    `sources_kit.kit_shares`: строки с путём выбора `from`) прежнего и нового рецепта; правило долей — слово игрока
    11.11.2026, доли нигде не хранятся, их даёт сборка рецепта:
    - выбор, чьи доли не изменились (тот же ответ), вещей не трогает: тот же набор, та же броня не возвращают
      убранное и потраченное;
    - вещь (`_groups`: название, запись, своё) изменившихся выборов получает max(0, есть − a) + b, где a — её доля в
      старых ответах изменившихся выборов, b — в новых. «Есть» делится: сначала доли неизменных выборов (u: сколько
      есть, но не больше u), остаток — изменившимся и своим: свои сверх старой доли остаются (10 факелов набора и 2
      своих, набор без факелов — 2), убранную целиком новый ответ кладёт снова (исследователь подземелий →
      путешественник после «убрал все факелы» — 10). Вещь только неизменных выборов (броня при смене рюкзака) не
      трогается.
    Два прохода: сначала все убыли (`_take`, сначала ненадетое), потом прибыли строкой нового ответа правилом стопки
    (`_give`) — доспех нового ответа видит место старого уже свободным. Копии изобретателя — своим правилом
    (`follow_copies`). Список — без прикреплений (`attach.detached`: доли набора знают эмблему и щит разными строками),
    в конце прикрепления заново (`attach.settle`). Только на странице конструктора (новый и открытый герой — «в
    конструкторе правила те же», слово игрока): пересчёт листа движком (`update`) и повышение уровня набор не
    пересчитывают.
    """
    out = detached(refs, follow_copies(items, _copies(was), _copies(new))[0])
    near = list(items) + list(was) + list(new)
    old, fresh = _by_choice(refs, was, near), _by_choice(refs, new, near)
    changed = sorted(p for p in set(old) | set(fresh) if _counts(old.get(p, {})) != _counts(fresh.get(p, {})))
    same = set(old) - set(changed)

    def share(groups, paths, key):
        return sum(_n(groups[p].get(key, [])) for p in paths if p in groups)
    wants = {}
    for key in dict.fromkeys(k for p in changed for g in (old.get(p, {}), fresh.get(p, {})) for k in g):
        a, b, u = share(old, changed, key), share(fresh, changed, key), share(old, same, key)
        have = _n(_groups(refs, _things(out), near).get(key, []))
        kept = min(have, u)
        wants[key] = (have, kept + max(0, have - kept - a) + b)
    for key, (have, want) in wants.items():
        if want < have:
            out = _take(refs, out, _groups(refs, _things(out), near).get(key, []), have - want)
    for key, (have, want) in wants.items():
        if want > have:
            give = next(r for p in changed for r in fresh.get(p, {}).get(key, []))
            out = _give(refs, out, give, want - have)
    return settle(refs, out)[0]


def _by_choice(refs, shares, near):
    """Доли набора без копий изобретателя по выборам: {путь `from`: {вещь `_groups`: [строки]}}."""
    out = {}
    for x in _things(shares):
        out.setdefault(x.get('from'), []).append(x)
    return {p: _groups(refs, rows, near) for p, rows in out.items()}


def _counts(groups):
    """Сколько каждой вещи в долях выбора `{вещь: [строки]}` — для сравнения старого и нового ответа."""
    return {k: _n(rows) for k, rows in groups.items()}


def _things(rows):
    """Строки списка без копий изобретателя: их ведёт `follow_copies`."""
    return [x for x in rows if not x.get('infusion')]


def _copies(rows):
    """Копии изобретателя среди строк."""
    return [x for x in rows if x.get('infusion')]


def _take(refs, items, rows, k):
    """`k` штук вещи из её строк `rows` списка `items` (`slots.take_away`), сначала ненадетые. → новый список."""
    for x in sorted(rows, key=lambda x: bool(x.get('worn'))):
        if k <= 0:
            break
        m = min(k, sheet_item(x)[1])
        items = take_away(refs, items, x['name'], m)[0]
        k -= m
    return items


def _give(refs, items, row, k):
    """
    `k` штук вещи строки нового набора `row` в список `items` правилом стопки и прикреплений (`attach.add_item`).
    Надетая в наборе (доспех, щит, одежда, амулет) ложится надетой одной штукой своей строкой (`slots.take_to_wear`,
    остальные — стопкой), только если её месту (`slots.place_of`) в списке хватает места (`slots.has_room`);
    прикрепляемая (эмблема) — отметкой как есть, носитель ей ищет `attach.add_item`. → новый список.
    """
    place = place_of(refs, row)
    wear = bool(row.get('worn')) and has_room(refs, items, row, place)
    row = list_row(row)
    added = add_item(refs, items, dict(with_count(row, title_(row), k), worn=wear and bool(attach_place(refs, row))))
    if not wear or attach_place(refs, row):
        return added.items
    out, got = take_to_wear(refs, added.items, added.name)
    next(x for x in out if x['name'] == got)['worn'] = True
    return out


def list_row(x):
    """Строка списка вещей из строки доли набора (`sources_kit.kit_shares`): без пути выбора `from`; прочая строка — как
    есть. Одно место «доля → строка списка»."""
    return {f: v for f, v in x.items() if f != 'from'}


def follow_copies(items, was, new):
    """
    Копии изобретателя («Копия магического предмета», `infusion` у вещи) — вещи списка, как прочие (шаг 7.9б: одна
    истина — список листа); рецепт меняет их только разницей своих наборов `was → new` (сменили инфузию): копия,
    которой в новом наборе нет, уходит из списка (своя — по `infusion` и записи, не найденная вещь с тем же
    названием; не нашлась — её меняли в игре, убирать нечего, строка об этом), копия нового набора ложится
    ненадетой и ненастроенной — надеть и настроить — слово игрока, — если в списке ещё нет копии на ту же запись
    (`--ref` у копии раньше смены инфузии): иначе строка «уже в снаряжении», второй не будет. Прочие копии списка —
    как есть: `--ref` у копии действует, уничтоженная в игре сама не возвращается (при новой инфузии — приходит).
    Одно на страницу конструктора (`follow_kit`) и пересчёт листа движком (`update._gear`). → (вещи, строки изменений).
    """
    def ids(rows):
        return [(x.get('ref') or {}).get('id') for x in rows if x.get('infusion')]
    gone, came = ids(was), ids(new)
    for rid in ids(new):
        if rid in gone:
            gone.remove(rid)
            came.remove(rid)
    out, changes = list(items), []
    for rid in gone:
        hit = next((x for x in out if x.get('infusion') and (x.get('ref') or {}).get('id') == rid), None)
        if hit is None:
            changes.append('копия изобретателя %s ушла из рецепта, а в снаряжении её нет — меняли в игре; '
                           'убирать нечего' % rid)
            continue
        out.remove(hit)
        changes.append('копия изобретателя ушла: %s' % rid)
    fresh = {(x.get('ref') or {}).get('id'): x for x in new if x.get('infusion')}
    for rid in came:
        if any(x.get('infusion') and (x.get('ref') or {}).get('id') == rid for x in out):
            changes.append('копия изобретателя %s уже в снаряжении' % rid)
            continue
        out.append(dict(list_row(fresh[rid]), worn=False, **({'attuned': False} if 'attuned' in fresh[rid] else {})))
        changes.append('копия изобретателя: %s — в снаряжении; надеть и настроить — dm char item "%s" --wear, --attune'
                       % (rid, rid))
    return out, changes


def _groups(refs, rows, near):
    """
    Строки списка по вещам: {(тождество `slots.stack_key` — название без пометки места и номера правила стопки,
    запись, основа, запас при находке `ref.stock`; `infusion`; своё `slots.own_part` — текст не записи и звезда): [строки]}, в порядке списка.
    Номер «№k» снимается по соседям `near` — строкам обеих сторон сравнения: «Палка №2» без «Палки» в новом списке —
    та же вещь, что «Палка» старого. Одноимённые копия изобретателя и найденная вещь — разные вещи (`infusion`), вещь со
    ссылкой на чужой счётчик и без неё — тоже (`counter`).
    """
    out = {}
    for x in rows:
        out.setdefault((stack_key(refs, x, near), x.get('infusion') or None, own_part(refs, x),
                        tuple(sorted((x.get('counter') or {}).items()))), []).append(x)
    return out


def _n(rows):
    """Сколько штук в строках (сумма чисел строк, `stackcount.sheet_item`)."""
    return sum(sheet_item(x)[1] for x in rows)


def _shown(x):
    """
    Строка в строках изменений словами для модели (`stackcount.item_words`: «Кинжал [2 шт.]»); копия изобретателя — с
    пометкой: одноимённая найденная — другая вещь.
    """
    return item_words(x) + (' (копия изобретателя)' if x.get('infusion') else '')


def _record_label(refs, x):
    """Запись вещи листа словами (`record_ref`): id записи, с основой — «Оружие, +1 (Кинжал)»; нет — «без записи»."""
    ref = record_ref(refs, x)
    if ref is None:
        return 'без записи'
    return ref['id'] + (' (%s)' % ref['of'] if ref.get('of') else '')


def _kin(refs, a, was, b, now):
    """Группы `was` (ключ `a`) и `now` (ключ `b`) — одна вещь в разных строках: та же `infusion`, название или запись."""
    if a[1] != b[1]:
        return False
    rec = record_ref(refs, was[0])
    return a[0][0] == b[0][0] or (rec is not None and rec == record_ref(refs, now[0]))


def _marks(was, now, name, old_name):
    """
    Надето/снято, настроено/настройка снята: одна строка с обеих сторон — её отметки (переименование и пометка места —
    не «снято + надето»); несколько — по названиям без числа (`stackcount.title_`; число в стопке — не другая строка),
    старые — под новым именем вещи `name`.
    """
    lines = []
    for mark, on, off in (('worn', 'надето: %s', 'снято: %s'), ('attuned', 'настроено: %s', 'настройка снята: %s')):
        if len(was) == 1 and len(now) == 1:
            if bool(was[0].get(mark)) != bool(now[0].get(mark)):
                lines.append((on if now[0].get(mark) else off) % title_(now[0]))
            continue

        def renamed(x):
            return name + title_(x)[len(old_name):] if title_(x).startswith(old_name) else title_(x)
        before = [renamed(x) for x in was if x.get(mark)]
        after = [title_(x) for x in now if x.get(mark)]
        lines += [on % x for x in after if x not in before] + [off % x for x in before if x not in after]
    return lines


def _pair_lines(refs, was, now, a, b, counts):
    """
    Строки изменений одной вещи: строки `was` (группа с ключом `a`) стали строками `now` (ключ `b`) — переименована,
    сменила запись или своё, число в стопке (`counts` — было, стало; None — без строки числа: перенос между
    строками), надето/снято и настроено/настройка снята (`_marks`).
    """
    lines, name = [], b[0][0]
    if a[0][0] != name:
        lines.append('вещи: переименовано «%s» → «%s»' % (a[0][0], name))
    if was and now and a[0][1:] != b[0][1:]:
        lines.append('вещи: запись «%s»: %s → %s' % (name, _record_label(refs, was[0]), _record_label(refs, now[0])))
    row = _own_row(was, now, name)
    if a[2][0] != b[2][0]:
        lines.append('вещи: описание «%s» изменено' % row)
    if a[2][1] != b[2][1]:
        lines.append(('вещи: «%s» — сюжетная' if b[2][1] else 'вещи: «%s» — больше не сюжетная') % row)
    if counts and counts[0] != counts[1]:
        lines.append('вещи: «%s» %d → %d' % ((name,) + tuple(counts)))
    return lines + _marks(was, now, name, a[0][0])


def _own_row(was, now, name):
    """
    Чьё своё (описание, звезда) поменялось: отдельная строка под своим названием («Кинжал №2», отделённый из стопки
    со своим описанием, или вернувшийся в неё) — она; иначе вещь `name`.
    """
    for rows in (now, was):
        if len(rows) == 1 and title_(rows[0]) != name:
            return title_(rows[0])
    return name


def _pair_groups(refs, before, after):
    """
    Пары групп «было → стало»: {ключ новой: ключ старой}. Тот же ключ; вторым кругом непарные — то же название
    (другая запись или своё) или та же запись под другим названием (переименование).
    """
    lost = [k for k in before if k not in after]
    pairs = {k: k for k in after if k in before}
    for k in after:
        if k in pairs:
            continue
        rec = record_ref(refs, after[k][0])
        m = next((j for j in lost if j[0][0] == k[0][0] and j[1] == k[1]), None) or next(
            (j for j in lost if j[1] == k[1] and rec is not None and record_ref(refs, before[j][0]) == rec), None)
        if m is not None:
            lost.remove(m)
            pairs[k] = m
    return pairs


class _Moves:
    """
    Перенос штук между строками одной вещи (`_kin`): непарная новая группа взята из парной, у которой число упало не
    меньше чем на её число (отделили и переименовали надетую, отделили со своим описанием), — или непарная старая
    влилась в парную, у которой выросло. Донор — строка, пропавшая из парной по названию, того же числа (нет —
    пусто). Парная теряет перенесённое из числа и донора из отметок.
    """

    def __init__(self, refs, before, after, pairs):
        self.refs, self.before, self.after, self.pairs = refs, before, after, pairs
        self.taken = {p: [0, 0] for p in pairs}     # ключ новой парной → [ушло штук, пришло штук]
        self.used = {p: ([], []) for p in pairs}    # → (строки старой, строки новой), ушедшие в перенос
        self.out, self.into = {}, {}                # непарная новая / старая → (парная, строки-доноры)
        for k in [k for k in after if k not in pairs]:
            self._place(k, after[k], out=True)
        for j in [j for j in before if j not in pairs.values()]:
            self._place(j, before[j], out=False)

    def _place(self, k, rows, out):
        """Найти парную, из которой ушла (`out`) или в которую влилась группа `k`, и донора в ней."""
        for p, j in self.pairs.items():
            old, new = self.before[j], self.after[p]
            if not _kin(self.refs, j, old, k, rows):
                continue
            side, other = (old, new) if out else (new, old)
            if _n(side) - _n(other) - self.taken[p][0 if out else 1] < _n(rows):
                continue
            used = self.used[p][0 if out else 1]
            names = {title_(x) for x in other}
            donor = next((x for x in side if not any(x is u for u in used) and title_(x) not in names
                          and sheet_item(x)[1] == _n(rows)), None)
            donors = [donor] if donor else []
            used += donors
            self.taken[p][0 if out else 1] += _n(rows)
            (self.out if out else self.into)[k] = (p, donors)
            return

    def paired(self, p):
        """Строки парной `p` без перенесённого: (строки старой, строки новой, (было штук, стало штук))."""
        old, new = self.before[self.pairs[p]], self.after[p]
        gone, came = self.used[p]
        return ([x for x in old if not any(x is u for u in gone)], [x for x in new if not any(x is u for u in came)],
                (_n(old) - self.taken[p][0], _n(new) - self.taken[p][1]))


def diff_lines(refs, old, new):
    """
    Что в списке вещей стало другим (`old` → `new`) — строками изменений обновления листа. Строки сводятся к вещам
    (`_groups`): та же вещь с обеих сторон — что у неё поменялось (`_pair_lines`: число в стопке одной строкой,
    «Стрелы» 20 → 19; отделённый надетый экземпляр с пометкой места — «надето», не «убрано + добавлено»). Вещи без
    пары — вторым кругом (`_pair_groups`): то же название, другая запись или своё (`--ref`, `--text` — запись
    называется: она меняет КД и атаки); та же запись под другим названием — переименование. Третьим (`_Moves`) —
    перенос штук между строками одной вещи: переименованная надетая из стопки — «переименовано», отделённая со своим
    описанием — «описание изменено», без строки числа. Остальное — «убрано» / «добавлено» названием строки. Вещи — по
    спискам без прикреплений (`attach.detached`), прикрепления — своими строками (`attach.attach_lines`).
    """
    lines = attach_lines(old, new)
    old, new = detached(refs, old), detached(refs, new)
    near = list(old) + list(new)
    before, after = _groups(refs, old, near), _groups(refs, new, near)
    pairs = _pair_groups(refs, before, after)
    moves = _Moves(refs, before, after, pairs)
    for k, rows in after.items():
        if k in pairs:
            was, now, counts = moves.paired(k)
            lines += _pair_lines(refs, was, now, pairs[k], k, counts)
        elif k in moves.out:
            p, donors = moves.out[k]
            lines += _pair_lines(refs, donors, rows, pairs[p], k, None)
        else:
            lines += ['вещи: добавлено «%s»' % _shown(x) for x in rows]
    for j, rows in before.items():
        if j in pairs.values():
            continue
        if j in moves.into:
            p, donors = moves.into[j]
            lines += _pair_lines(refs, rows, donors, j, p, None)
        else:
            lines += ['вещи: убрано «%s»' % _shown(x) for x in rows]
    return lines


def with_tables(gear_item, refs):
    """
    Вещь листа с таблицами своей записи (`ref`): правка справочника доходит до листа. Вещь без ссылки
    и со ссылкой на запись, которой уже нет, — как есть.
    """
    rid = (gear_item.get('ref') or {}).get('id')
    if not rid or rid not in refs.records:
        return gear_item
    return dict({k: v for k, v in gear_item.items() if k != 'tables'}, **refs.tables_field(rid))
