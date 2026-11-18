# -*- coding: utf-8 -*-
"""
Личность героя: таблицы личности предыстории, рост и вес строкой и блок листа «Черты и
биография» из рецепта (`bio`, `personality`).
"""

from .common import слово
from .recipe import classes_line
from .sheet_html import to_html


# Личность героя (рецепт `personality`): ключ рецепта, он же роль таблицы предыстории (`role`), и
# строка блока «Черты и биография» → «Характер и черты».
ЛИЧНОСТЬ = (('traits', 'Черты характера'), ('ideal', 'Идеал'), ('bond', 'Привязанность'), ('flaw', 'Слабость'))
EXTRA = 'extra'           # роль своей таблицы предыстории
TRAITS = 'bg.traits'      # правило «черты характера»: сколько берётся — поле `count`
# Биография (рецепт `bio`) — строки раздела «Раса, предыстория, мировоззрение» по порядку.
# Строка размера героя в том же разделе (из одного счёта `given.size`); по ней размер героя берёт бой
# (`dmlib.sheet.SheetCharacter.size`).
SIZE_ROW = 'Размер'
ВНЕШНОСТЬ = (('gender', 'Пол'), ('age', 'Возраст'), ('height', 'Рост'), ('weight', 'Вес'),
             ('eyes', 'Глаза'), ('skin', 'Кожа'), ('hair', 'Волосы'))
# Пол героя (рецепт `bio.gender`; слово игрока 13.11: пока два): значение рецепта → слово шапки листа после расы
# («Полуорк (Мужчина) · Воин 5 ур.»). Список окна «Личность» — отсюда (`/api/catalog` → `genders`); подзаголовок с ним
# разбирает движок (`dmlib.hero.parse_subtitle`: скобки пола — не подкласс).
GENDERS = {'мужской': 'Мужчина', 'женский': 'Женщина'}
IDEAL = 'bg.ideal'        # правило «идеал»: мировоззрения пометок — поле `alignment_groups`
GROUPS = 'form.alignment_groups'     # подписи пометок идеала: слово заметки


def личность(refs, rid):
    """
    Таблицы личности предыстории по роли (`role`): {'traits'|'ideal'|'bond'|'flaw': [строки],
    'extra': {title, rows} | None, 'ideal_alignments': [код пометки на строку идеала]} — «Амплуа»,
    «Специализация» и прочие свои таблицы предыстории; страница читает строки, сверка — коды.
    Разновидность (гладиатор) — таблицами основы (`base`). Запись не из справочника предысторий —
    пустой словарь: об ошибке рецепта говорит сборка, здесь ролей у её таблиц нет.
    """
    if refs.file.get(rid) != 'backgrounds':
        return {}
    out = {k: [] for k, _с in ЛИЧНОСТЬ}
    out[EXTRA], out['ideal_alignments'] = None, []
    for t in refs.tables(rid):
        строки = [row[1] for row in t['rows'] if len(row) > 1]
        out[t['role']] = {'title': t['columns'][1], 'rows': строки} if t['role'] == EXTRA else строки
        out['ideal_alignments'] += t.get('alignments') or []
    return out


def _строки_идеала(идеал):
    """Идеал рецепта — строками таблицы: список, как в блоке листа, и по строке текста, без пустых."""
    значения = идеал if isinstance(идеал, list) else [идеал]
    return [x.strip() for v in значения if v for x in str(v).split('\n') if x.strip()]


def тело(refs, race, subrace):
    """Таблица роста и веса (`build.height`): разновидности, иначе расы; нет — None."""
    return refs.build(subrace).get('height') if subrace and refs.build(subrace).get('height') \
        else (refs.build(race).get('height') if race else None)


def рост_строкой(дюймы):
    """68 → «5 футов 8 дюймов (173 см)» — как в PHB."""
    фт, дм = divmod(int(дюймы), 12)
    части = ['%d %s' % (фт, слово(фт, ('фут', 'фута', 'футов')))] if фт else []
    if дм:
        части.append('%d %s' % (дм, слово(дм, ('дюйм', 'дюйма', 'дюймов'))))
    return '%s (%d см)' % (' '.join(части), round(int(дюймы) * 2.54))


def вес_строкой(фунты):
    """146 → «146 фунтов (66 кг)»."""
    return '%d %s (%d кг)' % (int(фунты), слово(фунты, ('фунт', 'фунта', 'фунтов')), round(int(фунты) * 0.4536))


class Биография:
    def _биография(self, bl):
        """
        Блок «Черты и биография» из рецепта: «Внешность» и «Биография» — текстом (`bio.appearance`,
        `bio.backstory`), «Характер и черты» — черты характера, идеал, привязанность, слабость и
        своя таблица предыстории («Амплуа»; `personality`), «Раса, предыстория, мировоззрение» —
        строки бланка и пол, возраст, рост, вес, глаза, кожа, волосы (`bio`); «Языки» — строкой владения листа
        без языков вещей (`OwnedLines.owned_text`). Чего в рецепте нет — как в бланке. Текст рецепта — разметкой листа
        (`sheet_html.to_html`).
        """
        r = self.r
        био, лич = r.get('bio') or {}, r.get('personality') or {}
        разделы = bl['traits'].get('sections') or []
        for x in разделы:
            if x.get('type') == 'prose' and x.get('title') in ('Внешность', 'Биография'):
                текст = био.get('appearance' if x['title'] == 'Внешность' else 'backstory')
                if текст:
                    x['text'] = to_html(текст)
            elif x.get('type') == 'list' and x.get('title') == 'Характер и черты':
                self._характер(x, лич)
        раздел = next((x for x in разделы if x.get('type') == 'kv'), None)
        if not раздел:
            return
        знач = {'Раса': r.get('subrace') or r.get('race'),
                'Класс': classes_line(self.refs, r),
                'Предыстория': r.get('background'),
                'Мировоззрение': r.get('alignment'),
                'Языки': self.owned_text('languages', items=False)}
        if self.size:
            знач[SIZE_ROW] = self.refs.label('size', [], self.size)
        for k, подпись in ВНЕШНОСТЬ:
            v = био.get(k)
            if k == 'height' and v:
                v = рост_строкой(v)
            elif k == 'weight' and v:
                v = вес_строкой(v)
            знач[подпись] = to_html(str(v).strip()) if v not in (None, '') else None
        # строки бланка — всегда (прочерком), пол, возраст и прочее — только заполненные
        items = [dict(i, v=знач[i['k']] or '—') if i.get('k') in знач else i for i in раздел['items']]
        есть = {i.get('k') for i in items}
        # «Размер» — сразу после «Расы» (слово игрока 17.10.2026), прочее новое — в конец
        if знач.get(SIZE_ROW) and SIZE_ROW not in есть:
            после = next((n + 1 for n, i in enumerate(items) if i.get('k') == 'Раса'), len(items))
            items.insert(после, {'k': SIZE_ROW, 'v': знач[SIZE_ROW]})
            есть.add(SIZE_ROW)
        items += [{'k': k, 'v': v} for k, v in знач.items() if k not in есть and v]
        раздел['items'] = items

    def _характер(self, раздел, лич):
        """
        «Характер и черты»: строки бланка «Черты характера», «Идеал», «Привязанность», «Слабость» —
        из рецепта (черты — каждая с новой строки); своя таблица предыстории («Амплуа: Акробат»)
        — строкой после слабости. Мировоззрение и сверка с ним идеала — `_сверка_идеала`.
        """
        знач = {}
        for k, имя in ЛИЧНОСТЬ:
            v = лич.get(k)
            v = '\n'.join(x for x in v if x) if isinstance(v, list) else v
            if v:
                знач[имя] = to_html(v)
        items = [dict(i, text=знач[i['name']]) if i.get('name') in знач else i for i in раздел['items']]
        есть = {i.get('name') for i in items}
        items += [{'name': k, 'text': v} for k, v in знач.items() if k not in есть]
        таблицы = личность(self.refs, self.r['background']) if self.r.get('background') else {}
        своя = таблицы.get('extra')
        if лич.get('extra') and своя:
            после = next((n + 1 for n, i in enumerate(items) if i.get('name') == 'Слабость'), len(items))
            items.insert(после, {'name': своя['title'], 'text': to_html(лич['extra'])})
        раздел['items'] = items
        traits = len([x for x in лич['traits'] if x]) if isinstance(лич.get('traits'), list) else 0
        allowed = self.refs.field(TRAITS, 'count')
        if traits > allowed:
            self.заметки.append('черт характера %d — по PHB их %d' % (traits, allowed))
        self._сверка_идеала(_строки_идеала(лич.get('ideal')), таблицы)

    def _сверка_идеала(self, идеалы, таблицы):
        """
        Мировоззрение героя и его идеал. Мировоззрение указано, а не из справочника (`_мировоззрение`) —
        ошибка сборки со строкой рецепта и тем, что выбрать; сверять идеал не с чем. Идеал — заметками,
        не ошибкой: строка таблицы своей предыстории, группа пометки (`alignment_groups` правила) без
        мировоззрения героя — заметка («(Злой)» у законно-доброго); не строка таблицы (страница
        разрешает дописывать) — заметка, что не сверен. `идеалы` — строки идеала героя, `таблицы` —
        таблицы его предыстории (`личность`).
        """
        мир = self.r.get('alignment')
        if мир and not self._мировоззрение():
            есть = ', '.join(x for x, _rec in self.refs.alignments())
            self.ошибки.append('мировоззрение «%s» — нет в справочнике; выбрать одно из: %s' % (мир, есть))
            return
        строки = таблицы.get('ideal')
        if not (мир and идеалы and строки):
            return
        if any(x not in строки for x in идеалы):
            self.заметки.append('идеал не из таблицы предыстории: мировоззрение не сверено')
        for идеал in (x for x in идеалы if x in строки):
            код = таблицы['ideal_alignments'][строки.index(идеал)]
            if мир not in self.refs.field(IDEAL, 'alignment_groups')[код]:
                self.заметки.append('идеал «%s» — для мировоззрения «%s», а у героя %s'
                                    % (идеал.split('.')[0], self.refs.field(GROUPS, 'values')[код], мир.lower()))
