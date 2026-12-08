# -*- coding: utf-8 -*-
"""
Форма рецепта: вид каждого поля, которое читает сборка (`FORM`). Рецепт приходит из файла и из тела запроса; место не
того вида — ошибка сборки с его путём, а в сборку оно идёт пустым (`sift`). Есть такие — других ошибок в итоге сборки
нет и ответы лишними не считаются (`build.build`): это следствия пустых мест. Читатели сверяют значение: есть ли запись
в справочнике, в границах ли число — с границей и вид числа, которого таблица не держит (уровень тома, бросок хитов,
номер варианта, рост).
"""
from collections.abc import Callable
from dataclasses import dataclass

from .abilities import ABILITIES
from .faults import Fault
from .refs import EDITIONS

# Поле рецепта с заклинаниями, переписанными в книгу волшебника в игре (`chargen.spellbook`).
COPIED_FIELD = 'spellbook_copied'
# Поля рецепта словами: несделанное `open` (`Recipe.open_field`), запертое при повышении (`levelup`).
FIELD_TITLES = {'race': 'раса', 'subrace': 'разновидность', 'background': 'предыстория', 'classes': 'класс',
                'abilities': 'характеристики', 'tomes': 'прочитанные тома',
                COPIED_FIELD: 'переписанные в книгу заклинания'}


def open_label(x):
    """
    Выбор или несделанное `x` ответа сборки строкой: путь в кавычках — ключ ответа, в скобках место и название:
    `"race" (раса)`, `"abilities" (характеристики: значения)`, `"Воин#choices/0" (Навыки)`; слов нет — один путь.
    """
    words = ': '.join(w for w in (x.get('place'), x.get('title')) if w)
    return '"%s"%s' % (x['path'], ' (%s)' % words if words else '')


@dataclass(frozen=True)
class Leaf:
    """Значение, которое пусто только целиком: `words` — что нужно (слова ошибки), `fits(значение)` — оно ли."""
    words: str
    fits: Callable

    def inside(self, value, _path):
        return value, []


@dataclass(frozen=True)
class Fields:
    """
    Запись: `keys` — {поле: вид} (прочие поля — как есть), `need` — поле строкой, без которого записи нет, `known` —
    поля, которые пишут страница и движок, а вид их сверяет не форма (читатель или никто): незнакомым ключом
    (`recipekeys.unknown`) они не считаются.
    """
    words: str
    keys: dict
    need: str | None = None
    known: tuple = ()

    def fits(self, value):
        return isinstance(value, dict) and (self.need is None or isinstance(value.get(self.need), str))

    def inside(self, value, path):
        out, faults = dict(value), []
        for key, kind in self.keys.items():
            if value.get(key) is not None:
                out[key], wrong = _sifted(kind, value[key], '%s/%s' % (path, key) if path else key)
                faults += wrong
        return out, faults


@dataclass(frozen=True)
class Rows:
    """Список записей вида `row`; строка не того вида остаётся на месте пустой: номер прочих — путь их несделанного."""
    words: str
    row: Fields

    def fits(self, value):
        return isinstance(value, list)

    def inside(self, value, path):
        rows = [_sifted(self.row, x, '%s/%d' % (path, i)) for i, x in enumerate(value)]
        return [row or {} for row, _wrong in rows], [e for _row, wrong in rows for e in wrong]


@dataclass(frozen=True)
class Answers:
    """Ответы на выборы {путь выбора: ответ вида `answer`}; место ответа — путь его выбора."""
    words: str
    answer: Leaf

    def fits(self, value):
        return isinstance(value, dict)

    def inside(self, value, _path):
        rows = {p: (None, []) if x is None else _sifted(self.answer, x, p) for p, x in value.items()}
        return {p: x for p, (x, _wrong) in rows.items()}, [e for _x, wrong in rows.values() for e in wrong]


def _sifted(kind, value, path):
    """(значение места `path` вида `kind`, ошибки в нём); значение не того вида — None и ошибка."""
    if not kind.fits(value):
        return None, [Fault('%s, а не %r' % (kind.words, value), (path,) if path else ())]
    return kind.inside(value, path)


def _list_of(*types):
    """Проверка: список, в котором только `types`."""
    return lambda v: isinstance(v, list) and all(type(x) in types for x in v)


NOTHING = type(None)     # пустое место в списке
STRING = Leaf('нужна строка', lambda v: isinstance(v, str))
INTEGER = Leaf('нужно целое число', lambda v: type(v) is int)
TEXT = Leaf('нужен текст', lambda v: type(v) in (str, int, float))
TEXTS = Leaf('нужен текст или список строк', lambda v: TEXT.fits(v) or _list_of(str, NOTHING)(v))

# Рост и вес биографии (`bio.height`, `bio.weight`): в `FORM` их вида нет — вид и предел одной проверкой
# (`personality.MEASURES`, ключи — эти).
MEASURED = ('height', 'weight')
# Поле рецепта → вид. Пустеет наименьшее неверное место, а не поле: лист, стартовый набор и несделанное рядом с
# ошибкой — почти те же, что без неё.
FORM = {
    'name': STRING,
    'race': STRING,
    'subrace': STRING,
    'background': STRING,
    'alignment': STRING,
    'classes': Rows('нужен список записей {class, level}', Fields(
        'нужна запись {class, level} с id класса', {'subclass': STRING, 'level': INTEGER}, need='class')),
    # `rolled` — выброшенное окна «Бросок» страницы (сборка его не читает)
    'abilities': Fields('нужна запись {method, scores}', {
        'method': STRING,
        'scores': Fields('нужна запись {характеристика: значение}', {a: INTEGER for a in ABILITIES})},
        known=('rolled',)),
    'choices': Answers('нужна запись {путь выбора: ответ}', Leaf(
        'ответ — список id или номеров', _list_of(str, int, NOTHING))),
    'books': Leaf('нужен список кодов книг', _list_of(str)),
    # редакция правил — код `refs.EDITIONS` строкой («2024»); без поля — 2014 (`recipe.edition_of`)
    'edition': Leaf('нужна редакция строкой: %s' % ', '.join('«%s»' % e for e in EDITIONS),
                    lambda v: isinstance(v, str) and v in EDITIONS),
    'order': Leaf('нужен список классов по уровням героя', _list_of(str)),
    'hp_rolls': Leaf('нужен список выброшенного на кости хитов по уровням героя (null — среднее)',
                     lambda v: isinstance(v, list)),
    # уровень тома и переписанного — уровень героя (пишут страница, `dm char item --read`, `spellbook.with_copied`),
    # его границы сверяет сборка
    'tomes': Rows('нужен список записей {id, level}', Fields('нужна запись {id, level} с id тома', {}, need='id',
                                                              known=('level',))),
    COPIED_FIELD: Rows('нужен список записей {id, level}', Fields(
        'нужна запись {id, level} с id заклинания', {}, need='id', known=('level',))),
    'personality': Fields('нужна запись с полями личности', {
        'traits': TEXTS, 'ideal': TEXTS, 'bond': TEXTS, 'flaw': TEXTS, 'extra': TEXT}),
    # монеты листа вместо монет стартового набора (окно «Монеты»): код не из курса — ошибка сборки (`Sheet._held_coins`)
    'coins': Leaf('нужна запись {код монеты: сколько} с целыми не меньше нуля', lambda v: isinstance(v, dict) and all(
        type(n) is int and n >= 0 for n in v.values())),
    # тема листа — id темы набора (`sheetthemes`); нет такой — ошибка сборки (`Sheet._sheet_theme`)
    'theme': STRING,
    'bio': Fields('нужна запись с полями биографии', {
        k: TEXT for k in ('gender', 'age', 'eyes', 'skin', 'hair', 'appearance', 'backstory')}, known=MEASURED),
}


def sift(recipe):
    """
    (рецепт для сборки, ошибки его вида): места не того вида (`FORM`) — пустые, остальное как есть; сам `recipe` не
    меняется — он возвращается в ответе и пишется рядом с листом.
    """
    value, faults = _sifted(Fields('рецепт — запись с полями', FORM), recipe, '')
    return value or {}, faults


def recipe_field(recipe, name):
    """
    Поле `name` рецепта, пустое, где вид не тот (`FORM`); нет его или не того вида целиком — None. Тем, кто читает поле
    рецепта без сборки (уровень героя, папка, повышение, бой): весь рецепт им не нужен, а ошибку вида называет сборка.
    """
    value = recipe.get(name)
    return None if value is None else _sifted(FORM[name], value, name)[0]


def broken(recipe, name):
    """
    Поле `name` рецепта есть, а вид не тот целиком (рецепт не записью — тоже): дописывать в него не к чему, рецепт
    остаётся как есть — ошибку назовёт сборка.
    """
    return not isinstance(recipe, dict) or (recipe.get(name) is not None and recipe_field(recipe, name) is None)
