# -*- coding: utf-8 -*-
"""
Личность героя: таблицы личности предыстории, рост и вес строкой и блок листа «Черты и
биография» из рецепта (`bio`, `personality`).
"""

from .common import word
from .recipe import classes_line
from .recipeform import MEASURED
from .refs import RefError, form_labels
from .sheet_html import to_html


# Разделы блока «Черты и биография» — по `id` бланка (`system/templates/sheet/traits.json`, подписи — его): текст
# рецепта (ключ `bio`), личность, строки о герое.
PROSE = ('appearance', 'backstory')
CHARACTER = 'personality'
IDENTITY = 'identity'
# Личность героя (рецепт `personality`): ключ рецепта, он же роль таблицы предыстории (`role`) и `id` строки раздела
# `CHARACTER`.
PERSONALITY = ('traits', 'ideal', 'bond', 'flaw')
EXTRA = 'extra'           # роль своей таблицы предыстории; `id` её строки — с записью таблицы (`extra_row_id`)
TRAITS = 'bg.traits'      # правило «черты характера»: сколько берётся — поле `count`
# Строки раздела `IDENTITY` сверх бланка: (`id`, подпись). Размер героя (из одного счёта `given.size`) — по нему размер
# берёт бой (`dmlib.sheet.SheetCharacter.size`); биография (рецепт `bio`, `id` — его ключ) — по порядку.
SIZE = 'size'
SIZE_ROW = (SIZE, 'Размер')
APPEARANCE = (('gender', 'Пол'), ('age', 'Возраст'), ('height', 'Рост'), ('weight', 'Вес'),
             ('eyes', 'Глаза'), ('skin', 'Кожа'), ('hair', 'Волосы'))
# Пол героя (рецепт `bio.gender`; слово игрока 13.11: пока два): код рецепта → (слово строки «Пол» листа, слово шапки
# листа после расы — «Полуорк (Мужчина) · Воин 5 ур.»). Список окна «Личность» — отсюда (`/api/catalog` → `genders`);
# подзаголовок с ним разбирает движок (`dmlib.hero.parse_subtitle`: скобки пола — не подкласс).
GENDERS = {'male': ('мужской', 'Мужчина'), 'female': ('женский', 'Женщина')}


def gender_code(v):
    """
    Код пола (`GENDERS`) значения рецепта `bio.gender`: код — он сам, слово строки или шапки (любой регистр) — его код,
    своё слово поля — None. Слово на входе — рецепт, сохранённый до кода: читается как прежде.
    """
    if v in GENDERS:
        return v
    word = str(v or '').strip().lower()
    return next((code for code, words in GENDERS.items() if word in (w.lower() for w in words)), None)


IDEAL = 'bg.ideal'        # правило «идеал»: мировоззрения пометок — поле `alignment_groups` (у 2024 правила нет)
GROUPS = 'form.alignment_groups'     # подписи пометок идеала: слово заметки
# Оси таблицы мировоззрений (`alignment_table`) группами мировоззрений, по порядку: строки, столбцы.
ALIGNMENT_AXES = {'rows': ('good', 'neutral', 'evil'), 'cols': ('lawful', 'neutral', 'chaotic')}


def alignment_table(refs):
    """
    Мировоззрения таблицей три на три для страницы: ([{id, short, text, row, col}], {'rows'|'cols': [{id, title}]}).
    Место записи — её номер среди записей мировоззрений (`Refs.alignments`, порядок книги в обеих редакциях: законно-
    доброе, нейтрально-доброе, хаотично-доброе, законно-нейтральное … хаотично-злое) — строка по морали, столбец по
    отношению к закону, `ALIGNMENT_AXES`; подписи осей — слова формы `GROUPS` редакции справочников (`form_labels`:
    у 2024 «принципиальный»). Записей не девять — `RefError`: таблица не сложится.
    """
    alignments = refs.alignments()
    if len(alignments) != 9:
        raise RefError('мировоззрений в справочнике %d, а таблица три на три ждёт девять: %s'
                       % (len(alignments), ', '.join(rid for rid, _rec in alignments)))
    titles = form_labels(refs.get(GROUPS), {}, refs.edition)
    rows, cols = ALIGNMENT_AXES['rows'], ALIGNMENT_AXES['cols']
    return ([{'id': rid, 'short': rec.get('abbr', ''), 'text': rec.get('text', ''),
              'row': rows[i // 3], 'col': cols[i % 3]} for i, (rid, rec) in enumerate(alignments)],
            {axis: [{'id': g, 'title': titles[g]} for g in ids] for axis, ids in ALIGNMENT_AXES.items()})


def personality(refs, rid):
    """
    Таблицы личности предыстории по роли (`role`): {'traits'|'ideal'|'bond'|'flaw': [строки],
    'extra': {title, rows} | None, 'ideal_alignments': [код пометки на строку идеала]} — «Амплуа»,
    «Специализация» и прочие свои таблицы предыстории; страница читает строки, сверка — коды.
    Разновидность (гладиатор) — таблицами основы (`Refs.tables_owner`). Запись не из справочника предысторий —
    пустой словарь: об ошибке рецепта говорит сборка, здесь ролей у её таблиц нет.
    """
    if refs.file.get(rid) != 'backgrounds':
        return {}
    out = {k: [] for k in PERSONALITY}
    out[EXTRA], out['ideal_alignments'] = None, []
    for t in refs.tables(rid):
        lines = [row[1] for row in t['rows'] if len(row) > 1]
        out[t['role']] = {'title': t['columns'][1], 'rows': lines} if t['role'] == EXTRA else lines
        out['ideal_alignments'] += t.get('alignments') or []
    return out


def _ideal_lines(ideal):
    """Идеал рецепта — строками таблицы: список, как в блоке листа, и по строке текста, без пустых."""
    values = ideal if isinstance(ideal, list) else [ideal]
    return [x.strip() for v in values if v for x in str(v).split('\n') if x.strip()]


def body(refs, race, subrace):
    """Таблица роста и веса (`build.height`): разновидности, иначе расы; нет — None."""
    return refs.build(subrace).get('height') if subrace and refs.build(subrace).get('height') \
        else (refs.build(race).get('height') if race else None)


def centimeters(inches):
    """68 → 173: рост в сантиметрах целыми — строка листа (`height_text`) и подпись под ростом конструктора."""
    return round(int(inches) * 2.54)


def height_text(inches):
    """68 → «5 футов 8 дюймов (173 см)» — как в PHB."""
    feet, inches_left = divmod(int(inches), 12)
    parts = ['%d %s' % (feet, word(feet, ('фут', 'фута', 'футов')))] if feet else []
    if inches_left:
        parts.append('%d %s' % (inches_left, word(inches_left, ('дюйм', 'дюйма', 'дюймов'))))
    return '%s (%d см)' % (' '.join(parts), centimeters(inches))


def kilograms(pounds):
    """146 → 66: вес в килограммах целыми — строка листа (`weight_text`) и подпись над весом конструктора."""
    return round(int(pounds) * 0.4536)


def weight_text(pounds):
    """146 → «146 фунтов (66 кг)»."""
    return '%d %s (%d кг)' % (int(pounds), word(pounds, ('фунт', 'фунта', 'фунтов')), kilograms(pounds))


# Рост и вес рецепта (`bio`): строка листа, наибольшее число и слова ошибки, когда там не оно. Предел — выше всего, что
# бывает: по таблицам рас — до 98 дюймов и 496 фунтов, «Увеличение» — ещё вдвое и в восемь раз.
# Ключи — `recipeform.MEASURED` (рост, вес).
MEASURES = dict(zip(MEASURED, ((height_text, 1000, 'рост — числом дюймов'),
                               (weight_text, 10000, 'вес — числом фунтов'))))


def extra_row_id(refs, background):
    """
    `id` строки своей таблицы предыстории — с id записи таблицы («extra:Артист», у гладиатора тот же): таблица другой
    предыстории — другая строка листа.
    """
    return '%s:%s' % (EXTRA, refs.tables_owner(background))


def _identity_row(row, value):
    """Строка раздела `IDENTITY` сверх бланка: `row` — (`id`, подпись)."""
    return {'id': row[0], 'k': row[1], 'v': value}


def measure_ok(k, v):
    """Рост или вес `k` рецепта годен: число (не строка цифрами и не да/нет) от 1 до предела `MEASURES`."""
    return not isinstance(v, bool) and isinstance(v, (int, float)) and 1 <= v <= MEASURES[k][1]


class Biography:
    def _measure(self, k, v):
        """
        Рост или вес `k` рецепта строкой листа; не годен (`measure_ok`) — ошибка и None.
        """
        text, most, need = MEASURES[k]
        if not measure_ok(k, v):
            self.fault('%s от 1 до %d, а не %r' % (need, most, v), 'bio/%s' % k, where='')
            return None
        return text(v)

    @property
    def height_cm(self):
        """Рост рецепта в сантиметрах (`centimeters`) — подпись под полями роста конструктора; нет или не годен — None."""
        v = (self.r.get('bio') or {}).get('height')
        return centimeters(v) if measure_ok('height', v) else None

    @property
    def weight_kg(self):
        """Вес рецепта в килограммах (`kilograms`) — подпись над полем веса конструктора; нет или не годен — None."""
        v = (self.r.get('bio') or {}).get('weight')
        return kilograms(v) if measure_ok('weight', v) else None

    def _biography(self, bl):
        """
        Блок «Черты и биография» из рецепта: «Внешность» и «Биография» — текстом (`bio.appearance`,
        `bio.backstory`), «Характер и черты» — черты характера, идеал, привязанность, слабость и
        своя таблица предыстории («Амплуа»; `personality`), «Раса, предыстория, мировоззрение» —
        строки бланка и пол, возраст, рост, вес, глаза, кожа, волосы (`bio`); «Языки» — строкой владения листа
        без языков вещей (`OwnedLines.owned_text`). Чего в рецепте нет — как в бланке. Текст рецепта — разметкой листа
        (`sheet_html.to_html`).
        """
        r = self.r
        bio = r.get('bio') or {}
        sections = {x['id']: x for x in bl['traits']['sections']}
        for k in PROSE:
            if bio.get(k):
                sections[k]['text'] = to_html(bio[k])
        self._character(sections[CHARACTER], r.get('personality') or {})
        val = {'race': to_html(r.get('subrace') or r.get('race')),
               'class': to_html(classes_line(self.refs, r)),
               'background': to_html(r.get('background')),
               'alignment': to_html(r.get('alignment')),
               'languages': self.owned_text('languages', items=False)}
        # строки бланка — всегда (прочерком); «Размер» — сразу после «Расы» (слово игрока 17.10.2026)
        items = []
        for i in sections[IDENTITY]['items']:
            items.append(dict(i, v=val[i['id']] or '—'))
            if i['id'] == 'race' and self.size:
                items.append(_identity_row(SIZE_ROW, self.refs.label('size', [], self.size)))
        # пол, возраст и прочее — только заполненные, в конец
        for row in APPEARANCE:
            k, v = row[0], bio.get(row[0])
            if k in MEASURES and v not in (None, ''):
                v = self._measure(k, v)
            if k == 'gender' and gender_code(v):
                # пол — словом строки по коду (`GENDERS`); своё слово — как есть
                v = GENDERS[gender_code(v)][0]
            v = to_html(str(v).strip()) if v not in (None, '') else None
            if v:
                items.append(_identity_row(row, v))
        sections[IDENTITY]['items'] = items

    def _character(self, section, persona):
        """
        «Характер и черты»: строки бланка «Черты характера», «Идеал», «Привязанность», «Слабость» —
        из рецепта (черты — каждая с новой строки); своя таблица предыстории («Амплуа: Акробат»)
        — строкой после слабости. Мировоззрение и сверка с ним идеала — `_check_ideal`.
        """
        val = {}
        for k in PERSONALITY:
            v = persona.get(k)
            v = '\n'.join(x for x in v if x) if isinstance(v, list) else v
            if v:
                val[k] = to_html(v)
        tables = personality(self.refs, self.r['background']) if self.r.get('background') else {}
        own_ = tables.get(EXTRA)
        items = []
        for i in section['items']:
            items.append(dict(i, text=val[i['id']]) if i['id'] in val else i)
            if i['id'] == 'flaw' and persona.get(EXTRA) and own_:
                items.append({'id': extra_row_id(self.refs, self.r['background']), 'name': own_['title'],
                              'text': to_html(persona[EXTRA])})
        section['items'] = items
        # сколько черт характера — правило `TRAITS` предыстории 2014; у 2024 правила нет: личность — свободный ввод
        traits = len([x for x in persona['traits'] if x]) if isinstance(persona.get('traits'), list) else 0
        allowed = self.refs.field(TRAITS, 'count') if TRAITS in self.refs.records else None
        if allowed is not None and traits > allowed:
            self.remarks.append('черт характера %d — по PHB их %d' % (traits, allowed))
        self._check_ideal(_ideal_lines(persona.get('ideal')), tables)

    def _check_ideal(self, ideals, tables):
        """
        Мировоззрение героя и его идеал. Мировоззрение указано, а не из справочника (`_alignment_ok`) —
        ошибка сборки со строкой рецепта и тем, что выбрать; сверять идеал не с чем. Идеал — заметками,
        не ошибкой: строка таблицы своей предыстории, группа пометки (`alignment_groups` правила) без
        мировоззрения героя — заметка («(Злой)» у законно-доброго); не строка таблицы (страница
        разрешает дописывать) — заметка, что не сверен. `ideals` — строки идеала героя, `tables` —
        таблицы его предыстории (`personality`).
        """
        alignment = self.r.get('alignment')
        if alignment and not self._alignment_ok():
            present = ', '.join(x for x, _rec in self.refs.alignments())
            self.fault('«%s» — нет в справочнике; выбрать одно из: %s' % (alignment, present),
                       'alignment', where='мировоззрение')
            return
        lines = tables.get('ideal')
        if not (alignment and ideals and lines):
            return
        if any(x not in lines for x in ideals):
            self.remarks.append('идеал не из таблицы предыстории: мировоззрение не сверено')
        for ideal in (x for x in ideals if x in lines):
            code = tables['ideal_alignments'][lines.index(ideal)]
            if alignment not in self.refs.field(IDEAL, 'alignment_groups')[code]:
                self.remarks.append('идеал «%s» — для мировоззрения «%s», а у героя %s'
                                    % (ideal.split('.')[0], self.refs.field(GROUPS, 'values')[code], alignment.lower()))
