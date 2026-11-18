# -*- coding: utf-8 -*-
"""
Строка владения листа («Доспехи», «Оружие», «Инструменты», «Языки»): названия через запятую, у каждого — пометки в
скобках («Первичный (Ауран)», «Воровские инструменты (компетентность)», «Средний доспех (не из металла)»), пометки ко
всей строке — после названий через «; » («…; говорит только «Имитированием»» кенку). Одно правило на лист, строку «Языки»
биографии и карточку расы конструктора.
"""
from .shown import EMPTY

# Строки блока «Владение снаряжением» листа по порядку: подпись → вид владения сборки (`владения`).
OWNED_LINES = (('Доспехи', 'armor'), ('Оружие', 'weapons'), ('Инструменты', 'tools'), ('Языки', 'languages'))
LINE_TITLES = {kind: title for title, kind in OWNED_LINES}   # вид владения → подпись строки
# Пометки не к строке владения, а к плитке табло (вид → «к чему» в ошибке сборки): оговорка к чувству — в окне плитки
# чувства, к скорости — в окне «Скорости» (`Лист._оговорки`); `of` — вид, который даёт сама запись (`own_kinds`).
TILE_MARKS = {'senses': 'чувству', 'speed': 'скорости'}
# Пометка компетентности у инструмента строки «Инструменты»: по ней `dm check` удваивает бонус мастерства
# (`sheetfind.owned_tools`).
EXPERT_MARK = 'компетентность'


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
    порядку. Одно чтение формы на сборку (`Источники.источник`, `Предметы._предметы_в_деле`) и карточку расы сервера;
    оговорки к чувству и скорости (`TILE_MARKS`) читают окна их плиток (`Лист._оговорки`), строк владения у них нет.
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
    """Строки владения героя — часть сборки (`Сборка`)."""

    def owned_text(self, kind, items=True):
        """
        Строка владения вида `kind` (`OWNED_LINES`): чем герой владеет, языки — и от действующих вещей
        (`языки_вещей`). Пометки в скобках: компетентность в инструменте (воровские инструменты плута; во всех,
        которыми владеет, — `expertise_tools_all` изобретателя), затем пометки записей к строке (`line_marks`:
        диалект языка — «Первичный (Акван)», доспех друида — «Средний доспех (не из металла)»; от вещи — только к
        тому, что дала вещь, `Предметы._предметы_в_деле`), пометки ко всей строке — после названий.
        `items=False` — без языков вещей: строка «Языки» биографии (`Биография`) — её `update` сверяет со сборкой
        без вещей листа, язык надетой вещи там выглядел бы правкой игрока, и строка больше не обновлялась бы.
        """
        names = self.владения[kind] + (self.языки_вещей if kind == 'languages' and items else [])
        marks = {}
        if kind == 'tools':
            doubled = set(self.удвоено) | (set(names) if self._данное('expertise_tools_all') else set())
            marks = {x: [EXPERT_MARK] for x in names if x in doubled}
        for x, texts in marks_by_name(self._данное('line_marks'), kind).items():
            marks.setdefault(x, []).extend(t for t in texts if t not in marks[x])
        return owned_line(names, marks)

    def check_line_marks(self):
        """
        Пометка к названию строки владения (`line_marks` с `of`) — к тому, чем герой владеет: иначе ошибка сборки
        (разновидность заменила языки основы, а пометка основы осталась). Пометки вещей сюда не доходят без своего
        названия в строке (`Предметы._предметы_в_деле`). Оговорка к чувству или скорости (`field: senses`, `speed`;
        `of` — вид) — к виду, который даёт сама запись-источник (`own_kinds`): её строка в окне плитки.
        """
        for rid, (kind, name, _texts) in self.дано.get('line_marks', []):
            if name is None:
                continue
            if kind in TILE_MARKS:
                if name not in self.own_kinds(rid, kind):
                    self.ошибки.append('%s: оговорка к %s «%s» — запись этого не даёт' % (rid, TILE_MARKS[kind], name))
                continue
            names = self.владения[kind] + (self.языки_вещей if kind == 'languages' else [])
            if name not in names:
                self.ошибки.append('%s: пометка к «%s» строки «%s» — герой этим не владеет'
                                   % (rid, name, LINE_TITLES[kind]))
