# -*- coding: utf-8 -*-
"""
Запись справочника для показа: ключи, которые в записи не хранятся, а собираются из других её
ключей, и подписи ключей. Сборщик — на файл справочника (`COLLECTORS`); у записи
любого файла, что наследует основу, — сборка с основой и текст основы (`_base_keys`). Одна сборка на всех:
показ записи движком (`dm get`, `dm fields`, подача в сцене) и `lore` (`get`, поиск) зовут этот
модуль, своих копий у них нет. Здесь же механика и сборка записи словами по словарю (`describe`):
её печатает движок (`dm get`, бой). Из `chargen` берёт только такие же чистые сборки — строку
снаряжения (`gearrow`), подпись условия (`ifform`), рост от ячейки (`upcast`); движок не
импортирует: записи по id и словари даёт читатель (`lookup`, `Readers`).
"""
from collections import namedtuple

from . import ifform, upcast
from .gearrow import gear_row
from .common import word
from .refs import UNIT_KINDS, VALUE_KINDS, object_keys, of_names, record_inherited_build, record_texts, unfold

# Общие ключи записи справочника — описание словаря механики (раздел `reference`); его
# подписи и `when` — по умолчанию для всех справочников. Хозяин имени — этот модуль.
COMMON = 'doc.record'
# Что из описания ключа идёт в показ — и всё, что общий ключ может переопределить в `fields`.
SHOWN = ('label', 'when', 'note')
# Вид значения для показа: вид и ключи объекта или списка объектов (`of` формы раскрыт) — у общего
# ключа из словаря, у своего — из `fields`; переопределить их нельзя.
SHAPE = ('kind', 'keys')
# Перечень словаря механики (раздел `forms`) по имени формы.
FORM = 'form.%s'
# Поле длительности словаря механики (`mech.duration`): его форму берут и другие ключи (`of`: срок области
# `area.duration`) — показ словами срока (`duration_words`).
DURATION = 'duration'
# `when` описания ключа: `later` (по запросу) — только с --full, иначе лишь упоминается; ключа нет — сразу. Хозяин —
# этот модуль.
WHEN_LATER = 'later'
# Пустое значение в строке показа (None, пустая ячейка таблицы).
EMPTY = '—'


def common_keys(lookup):
    """Описание общих ключей записи справочника: {ключ: описание} из `doc.record` словаря."""
    return (lookup(COMMON) or {}).get('keys') or {}


def form_values(form, lookup):
    """{код: подпись} перечня `form.<form>` словаря механики; формы нет — пусто."""
    return (lookup(FORM % form) or {}).get('values') or {}


def labels(fields, common, lookup):
    """
    Подписи ключей записи для показа: {ключ: {label, when, note, …}}. `common` — общие ключи записи
    (`common_keys`) у справочника, пусто — у файла приключения; поверх них — словарь полей файла
    `fields`: свой ключ как есть, у общего — переопределение показа по признаку. Описание в
    `fields` — объект или краткая строка-подпись (как в `docform.field_spec`). Вид значения
    (`SHAPE`): у общего ключа — `kind` и `keys` словаря. Формы раскрывает `refs.unfold`, вглубь
    по `keys`: у ключа со списком значений (`refs.VALUE_KINDS`) — `values` своим или из перечня (`of`
    на форму или список форм, с `only` и `plus`, свой `values` при `of` — подписи поверх перечня),
    по ним текст для человека печатает код подписью (`shown_value`); у объекта или списка объектов
    — `keys` формы и свои поверх (список формы `slot_steps` со своим ключом: `level` формы и свой).
    """
    out = {k: {a: v[a] for a in SHOWN + SHAPE if a in v} for k, v in common.items()}
    for k, v in fields.items():
        out[k] = dict(out.get(k) or {}, **(v if isinstance(v, dict) else {'label': v}))
    forms = _Forms(lookup)
    for k, v in out.items():
        spec = unfold(dict(common.get(k) or {}, **(fields[k] if isinstance(fields.get(k), dict) else {})),
                          forms)
        if spec.get('kind') in VALUE_KINDS and spec.get('values'):
            v['values'] = spec['values']
        if spec.get('keys'):
            v['keys'] = spec['keys']
    return out


class _Forms:
    """
    Формы словаря механики по имени для `refs.unfold`: запись `form.<имя>` через `lookup`, когда
    её спросят (`get`) — вложенный ключ ссылается на свою форму, заранее их не перечислить. Формы нет — None.
    """

    def __init__(self, lookup):
        self.lookup = lookup

    def get(self, name, default=None):
        found = self.lookup(FORM % name)
        return default if found is None else found


def key_label(fields, key, lookup):
    """
    Подпись ключа `key` записи справочника для показа — из `labels` (общие ключи словаря и его
    `fields`); подписи нет — сам ключ. Заголовок «На больших уровнях» в листе и конструкторе.
    """
    return (labels(fields, common_keys(lookup), lookup).get(key) or {}).get('label', key)


def shown_value(spec, value):
    """
    Значение ключа в тексте для человека: у ключа, чьё описание из `labels` несёт `values`
    (свои или из перечня формы), код — подписью, список кодов — поэлементно; без `values` — как
    есть. Хранится и уходит в машинный вывод (`--json`) код.
    """
    names = (spec or {}).get('values')
    if not names:
        return value
    if isinstance(value, list):
        return [names.get(x, x) for x in value]
    return names.get(value, value)


def field_text(spec, value, readers, full=False):
    """
    Значение ключа записи одной строкой для человека (`dm get`, подача сцены, `lore`) по описанию `spec`
    из `labels`. Объект с ключами описания — `object_line`: виден один ключ — значение без подписи
    («компоненты: В, С»), несколько — «подпись: значение» через «; »; список объектов — объект за объектом
    через « · », с подписями. Ключ с `when: later` без `full` не печатается; скрыты все — поле идёт в
    «ещё есть» (`later`, решает читатель). Прочее — код подписью (`shown_value`) и запасной показ `plain_text`.
    """
    keys = (spec or {}).get('keys')
    if keys and isinstance(value, dict):
        return object_line(value, keys, readers, full, alone=True)
    if keys and isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
        return ' · '.join(object_line(x, keys, readers, full) for x in value)
    return plain_text(shown_value(spec, value))


def later(spec, value, full=False):
    """
    Поле записи без `full` идёт в «ещё есть», а не в строку: у описания `spec` `when: later` — или у значения
    (объекта, списка объектов) все ключи `later` (`field_text` их не печатает, поле не пропадает молча).
    Одно условие у `dm get` (`brief_record`, подача сцены) и `lore get`.
    """
    return not full and ((spec or {}).get('when') == WHEN_LATER or _keys_later(spec, value))


def _keys_later(spec, value):
    """Все ключи значения по описанию `spec` — с `when: later`; рост от ячейки не в счёт."""
    keys = (spec or {}).get('keys')
    items = value if isinstance(value, list) else [value]
    if not keys or not items or not all(isinstance(x, dict) for x in items):
        return False
    present = [k for x in items for k in x if k not in upcast.GROWTH_KEYS]
    return bool(present) and all((keys.get(k) or {}).get('when') == WHEN_LATER for k in present)


def plain_text(x, top=True):
    """
    Запасной показ значения без описания ключей одной строкой. Верхний уровень: список — через « · » (тот же
    знак `dmlib.commands.base._split_text` читает как границу пункта: напечатанное возвращается во ввод),
    объект — «ключ: значение» через «; ». Вглубь у вложенного своя граница, не сливающаяся с « · » и «; »
    вокруг: список — «[a · b]», объект — «{ключ: значение; …}». Да/нет — «да»/«нет», как у `value_text`;
    пусто (None, а вглубь и пустая строка — ячейка таблицы) — «—». Список кодов поля верхнего уровня идёт
    здесь через « · »; внутри объекта с ключами описания тот же список печатает `value_text` — через «, ».
    """
    if isinstance(x, (list, tuple)):
        line = ' · '.join(plain_text(i, False) for i in x)
        return line if top else '[%s]' % line
    if isinstance(x, dict):
        line = '; '.join('%s: %s' % (k, plain_text(v, False)) for k, v in x.items())
        return line if top else '{%s}' % line
    if isinstance(x, bool):
        return 'да' if x else 'нет'
    if x is None or x == '' and not top:
        return EMPTY
    return str(x)


def spell_type(rec, lookup):
    """
    «Что это» заклинания одной строкой: «Заговор» или «N уровень», школа подписью перечня
    `form.schools`, пометка ритуала — из `spell_level`, `school` и `ritual` записи; в записи
    строка не хранится.
    """
    level = str(rec.get('spell_level'))
    school = rec.get('school')
    out = '%s, %s' % ('Заговор' if level == '0' else '%s уровень' % level,
                      form_values('schools', lookup).get(school, school))
    return out + ' (ритуал)' if rec.get('ritual') else out


def _spell_keys(rec, lookup):
    """Сборщик справочника заклинаний: «что это» (`type`) — после школы."""
    return (('school', 'type', spell_type(rec, lookup)),)


def _gear_keys(rec, lookup):
    """
    Сборщик справочника снаряжения: строка таблицы книги (`gearrow`) по столбцам таблиц PHB —
    урон, КД, сила, скрытность после стоимости, свойства после веса (нет веса — после стоимости).
    """
    row = gear_row(rec, lookup)
    props = 'weight' if 'weight' in rec else 'price'
    return tuple(('price' if k != 'properties' else props, k, v) for k, v in row.items())


# Ключ показа с текстом основы записи, что наследует основу (`build.inherit_base`); в записи не хранится, подпись —
# общий ключ записи словаря (`doc.record`). Хозяин имени — этот модуль.
BASE_TEXT = 'base_text'
# Звено текста основы: название основы и её текст; звенья цепочки — через пустую строку.
BASE_WORDS = 'Основа «%s»: %s'


def _base_keys(rec, lookup, rid):
    """
    Собранные ключи записи любого справочника, что наследует основу (`build.inherit_base`: «Меч ответа
    (Возразитель)», предыстория «Пират»): сборка — с основой (`refs.record_inherited_build`) на месте своей, текст
    основы по цепочке (`refs.record_texts`) — ключом `BASE_TEXT` после текста, звено — «Основа «X»: …». `rid` — id
    записи или None: на себя основа не ссылается. Без наследования — ничего: `base` прочих разновидностей только
    называет основу. Форма — как у сборщика `COLLECTORS`.
    """
    build = rec.get('build')
    if not (isinstance(build, dict) and build.get('inherit_base')):
        return ()
    rid = rec.get('id') if rid is None else rid
    out = (('build', 'build', record_inherited_build(rec, lookup, (rid,) if isinstance(rid, str) else ())),)
    bases = [BASE_WORDS % (name, text) for name, text in record_texts(rec, lookup, rid=rid) if name is not None]
    return out + ((('text', BASE_TEXT, '\n\n'.join(bases)),) if bases else ())


# Собранные для показа ключи записи: {id файла: сборщик}. Сборщик берёт запись и поиск записи по id и отдаёт ((после
# какого ключа, ключ, значение), …); ключ, что в записи есть, — замена на месте.
COLLECTORS = {'reference.spells': _spell_keys, 'reference.equipment': _gear_keys}


def shown(fid, rec, lookup, rid=None):
    """
    Запись файла `fid` для показа: собранные ключи (`COLLECTORS` файла и основа записи любого файла — `_base_keys`)
    стоят на своём месте — сразу после названного ключа, а если его в записи нет, в конце; ключ, что в записи есть,
    заменён на месте (`build` с основой). Ничего не собрано — сама запись. `lookup(id)` — запись справочника по id или
    None: группа записи, основа, словарь механики. `rid` — id записи, когда в ней его нет (`lore`, раздел файла).
    """
    collected = list(_base_keys(rec, lookup, rid))
    if fid in COLLECTORS:
        collected += COLLECTORS[fid](rec, lookup)
    if not collected:
        return rec
    after, tail, replaced = {}, {}, {}
    for prev, k, v in collected:
        if k in rec:
            replaced[k] = v
        elif prev in rec:
            after.setdefault(prev, []).append((k, v))
        else:
            tail[k] = v
    out = {}
    for k, v in rec.items():
        out[k] = replaced.get(k, v)
        out.update(after.get(k, ()))
    out.update(tail)
    return out


# --------------------------------------------------------------------------
# механика и сборка словами
# --------------------------------------------------------------------------

# Виды значений, что печатаются одной строкой «подпись: значение»; прочие (object, list, map, mech,
# rows) — вложенно, по ключам описания.
SIMPLE_KINDS = ('value', 'values', 'values|ids', 'number', 'number|value', 'numbers', 'table', 'text', 'texts',
                'text|texts', 'dice', 'die', 'bool', 'id', 'ids', 'counts', 'if')

# Чем показ механики берёт данные читателя: `mech()` — словарь механики {поле: описание} (вложенная
# механика, вид `mech`), `lookup(id)` — запись словаря механики раскрытым или канона (подпись условия,
# слова роста от ячейки), `title(id)` — заголовок записи канона или None (id с заголовком).
Readers = namedtuple('Readers', 'mech lookup title')


def refs_readers(refs):
    """Читатели показа (`Readers`) из справочников конструктора `refs`: словарь механики, запись по id, заголовок."""
    return Readers(lambda: refs.dictionary('mech'), refs.records.get, lambda rid: (refs.records.get(rid) or {}).get('title'))


def describe(m, dictionary_, readers, indent='', growth_only=()):
    """
    Механика или сборка `m` словами по подписям словаря `dictionary_` ({поле: описание}), без кода под
    каждое поле: «броски: его — спасбросок, автопровал, СИЛ, ЛОВ». Поле не из словаря — «поле: значение»
    как есть. `growth_only` — поля, чью основу уже сказала книжная строка записи (`dm get`): у них виден только
    рост от ячейки (`_growth_line`), роста нет — поля нет. Строки.
    """
    out = []
    for name, value in (m or {}).items():
        spec = dictionary_.get(name)
        if spec is None:
            out.append('%s%s: %s' % (indent, name, value))
            continue
        signature = str(spec.get('title') or name).split(' — ', 1)[-1]
        if name in growth_only:
            out += _growth_line(value, spec, signature, indent, dictionary_, readers)
            continue
        out += spec_lines(value, spec, signature, indent, dictionary_, readers)
    return out


def _growth_line(v, spec, signature, indent, dictionary_, readers):
    """
    Только рост от ячейки объекта `v` (`per_slot`, ступени `by_slot`) строкой под подписью `signature`: «длительность:
    срок: +1 час за уровень ячейки выше»; основа объекта нужна словам роста (мера), но в строку не идёт. Роста нет или
    значение не объект — [].
    """
    if not (isinstance(v, dict) and any(k in v for k in upcast.GROWTH_KEYS)):
        return []
    base = [k for k in v if k not in upcast.GROWTH_KEYS]
    return ['%s%s: %s' % (indent, signature, object_line(v, object_keys(spec, dictionary_), readers, skip=base))]


def with_heading(rid, title):
    """
    «cond.incapacitated (Недееспособный)»; у кого id и есть название — один id, у тёзки с
    уточнением в id («Щит (заклинание)», заголовок «Щит») — тоже: название в id уже есть.
    `title(id)` — заголовок записи или None.
    """
    t = title(rid)
    if not t or t == rid or str(rid).startswith(t + ' ('):
        return str(rid)
    return '%s (%s)' % (rid, t)


def _count_tail(n, spec):
    """
    Число `n` при записи вида counts: шаблоном описания `phrase` (`ifform.PHRASE`: «Внимательность +5», «Средний
    доспех — до 3»), без него — штуки: « ×N», одна — без числа.
    """
    phrase = spec.get(ifform.PHRASE)
    return phrase % n if phrase else ' ×%s' % n if n != 1 else ''


FEET = 'фт'   # мера футов в словаре (`unit`) — её число печатает `feet_text`
INCH_PARTS = {0.25: '¼', 0.5: '½', 0.75: '¾'}   # доли дюйма у толщины тоньше фута — с точностью до четверти


def feet_text(feet):
    """
    Футы числом для показа и ответа: от фута — «60 фт», «2,5 фт» (запятая); тоньше фута — дюймами, как в книге,
    с точностью до четверти дюйма: 1/12 → «1 дюйм», 1/48 → «¼ дюйма», 0,5 → «6 дюймов». Одно место у показа записи
    (`value_text`) и ответа карты (толщина стены).
    """
    inches = round(feet * 48) / 4 if 0 < feet < 1 else 0
    if not inches:
        return '%s %s' % (('%g' % feet).replace('.', ','), FEET)
    whole, part = int(inches), INCH_PARTS.get(inches - int(inches), '')
    return '%s%s %s' % (whole or '', part, 'дюйма' if part else word(whole, ('дюйм', 'дюйма', 'дюймов')))


def value_text(v, spec, readers):
    """Значение простого вида (`SIMPLE_KINDS`) по описанию `spec` одной строкой."""
    kind = spec.get('kind')
    # мера числа (`unit`: «фт») — к числу, не к значению перечня: «60 фт», «Касание»; футы — `feet_text`
    if spec.get('unit') and kind in UNIT_KINDS and not isinstance(v, (str, bool)):
        return feet_text(v) if spec['unit'] == FEET else '%s %s' % (v, spec['unit'])
    if kind in ('value', 'number|value'):
        return str((spec.get('values') or {}).get(v, v))
    if kind == 'values':
        # Пустой список — тоже ответ: у тяжёлого доспеха модификатор в КД не идёт.
        return ', '.join(str((spec.get('values') or {}).get(x, x)) for x in v or []) or 'нет'
    if kind == 'bool':
        return 'да' if v else 'нет'
    if kind in ('id', 'ids'):
        return ', '.join(with_heading(rid, readers.title) for rid in ([v] if kind == 'id' else (v or [])))
    if kind == 'values|ids':
        names = spec.get('values') or {}
        return ', '.join(str(names[x]) if x in names else with_heading(x, readers.title) for x in v or [])
    if kind == 'counts':
        return ', '.join(with_heading(rid, readers.title) + _count_tail(n, spec) for rid, n in (v or {}).items())
    if kind in ('numbers', 'texts') or kind == 'text|texts' and isinstance(v, list):
        return ', '.join(str(x) for x in v or [])
    if kind == 'table':
        return '; '.join('%s → %s' % (k, x) for k, x in (v or {}).items())
    if kind == 'if':
        return ifform.words(v, readers.lookup)
    return str(v)


def object_line(x, keys, readers, full=True, skip=(), alone=False):
    """
    Объект одной строкой по ключам описания `keys`: «подпись: значение» через «; » (подпись по соседнему ключу —
    `_labelled`); рост от ячейки — словами (`upcast.growth_words`, растущий ключ — подписью из `keys`) сразу после
    растущего ключа, ступени — в конце. Ключ простого вида — `value_text`, с ключами описания — вложенно в
    «{…}» или «[… · …]», прочий — запасным показом (`plain_text`): не теряется. `skip` — ключи, что
    печатаются отдельно (вложенные строки `spec_lines`); ключ с `when: later` без `full` не
    печатается. `alone` — виден один ключ: его значение без подписи; флаг (bool) — с подписью всегда: голое «да»
    ничего не говорит («сколько угодно: да», решения чата 2, п. 41).
    """
    keys = _labelled(keys, x, readers)
    pairs = []
    measured = {spec['unit_key'] for k, spec in keys.items() if spec.get('unit_key') and k in x
                and _unit_words(keys, k, x, readers)}
    for k, v in x.items():
        spec = keys.get(k) or {}
        if k in skip or k in upcast.GROWTH_KEYS or k in measured or not full and spec.get('when') == WHEN_LATER:
            continue
        pairs.append((k, spec.get('label', k), keyed_text(k, v, x, keys, readers, full)))
    growth = upcast.growth_words(x, readers.lookup, keys, lambda k, v, obj: keyed_text(k, v, obj, keys, readers, full))
    if alone and len(pairs) == 1 and not growth and not isinstance(x[pairs[0][0]], bool):
        return pairs[0][2]
    lines = ['%s: %s' % (label, text) for _k, label, text in pairs]
    if growth:
        # рост — сразу после ключа, который растёт («радиус: 20 фт; радиус: +5 фт за уровень ячейки выше»),
        # ступени — в конце
        grown = x.get(upcast.GROWTH_KEY) if isinstance(x.get(upcast.GROWTH_KEY), dict) else {}
        at = next((i + 1 for i, (k, _l, _t) in enumerate(pairs) if k in grown), len(lines))
        lines.insert(at, growth)
    return '; '.join(lines)


def _form_words(spec, readers):
    """`words` формы перечня, на которую ссылается описание ключа `spec` (`of`); нет — {}."""
    forms = [readers.lookup('form.%s' % name) or {} for name in of_names(spec)]
    return next((f.get('words') for f in forms if f.get('words')), None) or {}


def _labelled(keys, obj, readers):
    """
    Описания ключей объекта `obj` с подписью по соседнему ключу (`label_by`: размер области `feet` — по форме `shape`,
    слово формы её перечня: «радиус», «ребро», «длина»); слова нет — подпись описания.
    """
    out = dict(keys)
    for k, spec in keys.items():
        by = spec.get('label_by')
        word = _form_words(keys.get(by) or {}, readers).get(obj.get(by)) if by else None
        if isinstance(word, str):
            out[k] = dict(spec, label=word)
    return out


def _unit_words(keys, k, obj, readers):
    """
    Слова меры числа `k` объекта `obj` при числе (`unit_key` его описания — соседний ключ меры, `words` формы её
    перечня): «минута, минуты, минут»; меры нет или у неё слов нет (мера без числа) — None.
    """
    measure = (keys.get(k) or {}).get('unit_key')
    return _form_words(keys.get(measure) or {}, readers).get(obj.get(measure)) if measure else None


def keyed_text(k, v, obj, keys, readers, full=True):
    """
    Значение ключа `k` объекта `obj` словами (`keys` — описания ключей объекта): число с мерой соседнего ключа
    (`unit_key`) — со словом меры при числе («10 минут», `common.word`); сама мера при таком числе — числом с мерой
    (ступень «с ячейки 4» сменила только меру — «1 час», не «час»); иначе — `key_text`.
    """
    number = next((n for n, spec in keys.items() if spec.get('unit_key') == k and n in obj), None)
    if number is not None and _unit_words(keys, number, obj, readers):
        k, v = number, obj[number]
    forms = _unit_words(keys, k, obj, readers)
    if forms and isinstance(v, int) and not isinstance(v, bool):
        return '%s %s' % (v, word(v, forms))
    return key_text(v, keys.get(k) or {}, readers, full)


def duration_words(form, readers):
    """
    Длительность `form` (форма `mech.duration` на ячейке — без ключей роста) словами срока, без концентрации и «вплоть
    до»: число с мерой — «8 часов», мера без числа или без слов при числе — её подпись («пока не рассеется»), особая —
    её `text`. Слова те же, что у строки ступени `dm get` (`upcast._row_words` через `keyed_text`); зовёт бой
    (`mechanics.duration_words`).
    """
    if form.get('text'):
        return form['text']
    mech = readers.mech()
    return keyed_text('unit', form.get('unit'), form, object_keys(mech[DURATION], mech), readers)


def key_text(v, spec, readers, full=True):
    """Значение ключа внутри объекта (`object_line`): простое — `value_text`, по ключам — вложенно, прочее — запасным показом."""
    keys = spec.get('keys')
    if spec.get('kind') in SIMPLE_KINDS:
        return value_text(v, spec, readers)
    if keys and isinstance(v, dict):
        return '{%s}' % object_line(v, keys, readers, full)
    if keys and isinstance(v, list) and all(isinstance(x, dict) for x in v):
        return '[%s]' % ' · '.join(object_line(x, keys, readers, full) for x in v)
    return plain_text(shown_value(spec, v), False)


def spec_lines(v, spec, signature, indent, dictionary_, readers):
    """
    Значение `v` поля или ключа с описанием `spec` строками под подписью `signature`: простое — одной
    строкой; механика (`mech`) — вложенно по словарю механики, её свои ключи (`keys`) — по своему описанию;
    объект без вложенных ключей — одной строкой `object_line`; иначе объект за объектом с « · », вложенные ключи —
    глубже тем же правилом.
    """
    kind = spec.get('kind')
    if kind in SIMPLE_KINDS:
        return ['%s%s: %s' % (indent, signature, value_text(v, spec, readers))]
    if kind == 'mech':
        # свои ключи вложенной механики (`keys`: «без спасброска» части в области) — по своему описанию, прочее — по
        # словарю механики
        own = spec.get('keys') or {}
        mine = [x for k, ks in own.items() if k in v
                for x in spec_lines(v[k], ks, ks.get('label') or k, indent + '  ', dictionary_, readers)]
        return ['%s%s:' % (indent, signature)] + mine + describe(
            {k: x for k, x in v.items() if k not in own}, readers.mech(), readers, indent + '  ')
    if spec.get('of') == DURATION and isinstance(v, dict):
        # ключ формы длительности (срок области `area.duration`) — словами срока, как длительность: «10 минут», не
        # «срок: 10 минут» под своей подписью
        return ['%s%s: %s' % (indent, signature, duration_words(v, readers))]
    spec_keys = object_keys(spec, dictionary_)
    elements = v if isinstance(v, list) else [v]
    nested = [k for k, ks in spec_keys.items() if ks.get('kind') not in SIMPLE_KINDS
              and k not in upcast.GROWTH_KEYS]
    if len(elements) == 1 and not any(k in elements[0] for k in nested):
        return ['%s%s: %s' % (indent, signature, object_line(elements[0], spec_keys, readers, skip=nested))]
    out = ['%s%s:' % (indent, signature)]
    for x in elements:
        if not isinstance(x, dict):
            out.append('%s  · %s' % (indent, x))
            continue
        line = object_line(x, spec_keys, readers, skip=nested)
        # Точка — начало элемента, даже когда в нём одни вложенные ключи:
        # иначе он читается продолжением соседнего.
        out.append(('%s  · %s' % (indent, line)) if line else '%s  ·' % indent)
        for k in nested:
            if k in x:
                out += spec_lines(x[k], spec_keys[k], spec_keys[k].get('label', k), indent + '    ',
                                  dictionary_, readers)
    return out
