# -*- coding: utf-8 -*-
"""
Строка владения листа («Доспехи», «Оружие», «Языки»): названия через запятую, у каждого — пометки в скобках
(«Первичный (Ауран)», «Средний доспех (не из металла)»), пометки ко всей строке — после названий через «; » («…; говорит
только «Имитированием»» кенку). Одно правило на лист, строку «Языки» биографии и карточку расы конструктора.
Инструменты — не строкой, а списком листа `tools` (`OwnedLines.tool_rows`): название, бонус мастерства, компетентность,
пометки проверок.
"""
from .common import check_bonuses, signed
from .shown import EMPTY

# Вид владения сборки (`proficiencies`) → его подпись: строки владения и сообщения сверки пометок.
LINE_TITLES = {'armor': 'Доспехи', 'weapons': 'Оружие', 'tools': 'Инструменты', 'languages': 'Языки'}
# Блок «Владение снаряжением» листа (`spells.extra`): ключ `id`, по которому его находят «Обновить», итог и печать
# конструктора (среди блоков `extra` бывают свои блоки листа — «Как играть …»), и заголовок.
OWNED_BLOCK_ID = 'owned'
OWNED_BLOCK_TITLE = 'Владение снаряжением'
# Строки этого блока по порядку: вид владения, он же `id` строки (подпись — `LINE_TITLES`). Инструментов строкой нет —
# они списком `tools` блока листа (`OwnedLines.tool_rows`).
OWNED_LINES = ('armor', 'weapons', 'languages')
# Пометки не к строке владения, а к плитке табло (вид → «к чему» в ошибке сборки): оговорка к чувству — в окне плитки
# чувства, к скорости — в окне «Скорости» (`Sheet._provisos`); `of` — вид, который даёт сама запись (`own_kinds`).
TILE_MARKS = {'senses': 'чувству', 'speed': 'скорости'}
# Пометка строки инструмента у редакции, где навык и инструмент вместе дают Преимущество (`Edition.tool_skill_advantage`,
# 2024: «Умение в инструментах»): условие решает мастер — стол рисует контур ▲, `dm sheet` — «преимущество — если …».
TOOL_SKILL_MARK = {'effect': 'advantage', 'conditional': True,
                   'text': 'в проверке участвует и навык, которым владеете (Умение в инструментах)'}


def owned_name(name, marks=()):
    """Название с пометками в скобках через запятую: «Первичный» и ['Акван'] → «Первичный (Акван)»."""
    return '%s (%s)' % (name, ', '.join(marks)) if marks else name


def owned_line(names, marks):
    """
    Строка владения: `names` по порядку, у каждого его пометки (`marks`: название → [пометки]) — `owned_name`; пометки
    ко всей строке (`marks[None]`) — после названий через «; »; без названий — прочерк (`shown.EMPTY`).
    """
    line = ', '.join(owned_name(x, marks.get(x)) for x in names)
    return '; '.join([line] + list(marks.get(None) or ())) if line else EMPTY


def is_line_mark(mark):
    """Пометка `build.marks` — к строке владения или к чувству (есть `field`), а не к умению."""
    return bool(mark.get('field'))


def line_marks(marks):
    """
    Пометки записи к строкам владения, чувствам и скоростям — из её `build.marks` (`marks`) те, что с `field`
    (`is_line_mark`; прочие — пометки к умению): [(вид строки, название или None — ко всей строке, [пометки])] по
    порядку. Одно чтение формы на сборку (`Sources.source`, `MagicItems._magic_items_in_play`) и карточку расы сервера;
    оговорки к чувству и скорости (`TILE_MARKS`) читают окна их плиток (`Sheet._provisos`), строк владения у них нет.
    """
    return [(m['field'], m.get('of'), m.get('marks') or []) for m in marks or [] if is_line_mark(m)]


def marks_by_name(marks, kind):
    """
    Пометки `line_marks` строки вида `kind`: {название: [пометки]} (None — ко всей строке), от всех записей по
    порядку; та же пометка от двух источников (умение, данное снова) — один раз.
    """
    out = {}
    for field, name, texts in marks:
        if field == kind:
            got = out.setdefault(name, [])
            got += [x for x in texts if x not in got]
    return out


class OwnedLines:
    """Строки владения героя — часть сборки (`Builder`)."""

    def proficiency_sources(self):
        """
        {вид: {id: [{id, title, source_owner, class}]}} — кто дал каждое владение (`proficiencies`), по порядку
        получения, запись — один раз (`_giver`: `class` — класс героя; раса, предыстория, черта — None). Владение только
        от вещи (`_magic_items_in_play`) — [].
        """
        return {kind: {x: [self._giver(rid) for rid in dict.fromkeys(self.origin.get((kind, x), []))] for x in names}
                for kind, names in self.proficiencies.items()}

    def owned_text(self, kind, items=True):
        """
        Строка владения вида `kind` (`OWNED_LINES`): чем герой владеет, языки — и от действующих вещей
        (`item_languages`). Пометки записей к строке в скобках (`line_marks`: диалект языка — «Первичный (Акван)»,
        доспех друида — «Средний доспех (не из металла)»; от вещи — только к тому, что дала вещь,
        `MagicItems._magic_items_in_play`), пометки ко всей строке — после названий.
        `items=False` — без языков вещей: строка «Языки» биографии (`Biography`) — её `update` сверяет со сборкой
        без вещей листа, язык надетой вещи там выглядел бы правкой игрока, и строка больше не обновлялась бы.
        """
        names = self.proficiencies[kind] + (self.item_languages if kind == 'languages' and items else [])
        return owned_line(names, marks_by_name(self._granted('line_marks'), kind))

    def tool_rows(self, pb, proficient_marks):
        """
        Инструменты, которыми герой владеет, — список листа `tools`, по строке на инструмент, как навыки:
        {name — название с пометками записей в скобках (`line_marks` к инструменту), proficiency — бонус мастерства к
        проверке им знаком (`common.check_bonuses`: при компетентности — дважды), exp — компетентность (воровские
        инструменты плута; все, которыми владеет, — `expertise_tools_all` изобретателя), rolls — пометки проверок с
        владением (`proficient_marks`: нижняя граница «Надёжного таланта»; у редакции с `Edition.tool_skill_advantage`,
        2024, — ещё условное ▲ `TOOL_SKILL_MARK`: навык проверки тоже с владением)}. Полного числа проверки нет:
        характеристику по задаче называет мастер. Нет инструментов — []. Оба бонуса инструмента (с владением, с
        компетентностью) — `tool_checks` ответа сборки.
        """
        marks = marks_by_name(self._granted('line_marks'), 'tools')
        mods = {k: signed(n) for k, n in check_bonuses(pb).items()}
        rolls = list(proficient_marks) + ([dict(TOOL_SKILL_MARK)] if self.refs.edition_rules.tool_skill_advantage else [])
        out = []
        for x in self.proficiencies['tools']:
            experts = self.expert_from('tools', x)
            self.tool_checks[x] = {'mods': mods, 'expert_from': experts}
            row = {'name': owned_name(x, marks.get(x)), 'proficiency': mods['expert' if experts else 'proficient']}
            if experts:
                row['exp'] = True
            if rolls:
                row['rolls'] = [dict(r) for r in rolls]
            out.append(row)
        return out

    def check_line_marks(self):
        """
        Пометка к названию строки владения (`line_marks` с `of`) — к тому, чем герой владеет: иначе ошибка сборки
        (разновидность заменила языки основы, а пометка основы осталась). Пометки вещей сюда не доходят без своего
        названия в строке (`MagicItems._magic_items_in_play`). Оговорка к чувству или скорости (`field: senses`, `speed`;
        `of` — вид) — к виду, который даёт сама запись-источник (`own_kinds`): её строка в окне плитки.
        """
        for rid, (kind, name, _texts) in self.granted.get('line_marks', []):
            if name is None:
                continue
            if kind in TILE_MARKS:
                if name not in self.own_kinds(rid, kind):
                    self.fault('%s: оговорка к %s «%s» — запись этого не даёт' % (rid, TILE_MARKS[kind], name))
                continue
            names = self.proficiencies[kind] + (self.item_languages if kind == 'languages' else [])
            if name not in names:
                self.fault('%s: пометка к «%s» строки «%s» — герой этим не владеет' % (rid, name, LINE_TITLES[kind]))
