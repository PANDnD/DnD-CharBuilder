# -*- coding: utf-8 -*-
"""
Что можно выбрать в верхних полях рецепта — раса, разновидность, предыстория, класс (`ids`): одно правило на каталог
страницы (`server.core.catalog`), сборку (разновидность расы — `Recipe`, классы мультикласса —
`Multiclass.class_offers`) и движок. Движку — выбор поля целиком (`choice`): варианты, вид значения в рецепте и
пометки, как у выбора сборки (`dm char new --options <поле>`, отказ со списком несделанного).
"""
from .abilities import ABILITIES, GENERATION, ability_titles
from .dice import plain_dice
from .kinds import class_head, is_background, is_race, is_subrace
from .recipeform import FIELD_TITLES, recipe_field

# Поле рецепта → (справочник, вид записи `kinds`: (id, запись) → да или нет).
KINDS = {
    'race': ('races', lambda _rid, rec: is_race(rec)),
    'subrace': ('races', lambda _rid, rec: is_subrace(rec)),
    'background': ('backgrounds', lambda _rid, rec: is_background(rec)),
    'classes': ('classes', class_head),
}
# Вид значения-id в рецепте словами для модели (и у подкласса — `classes/<i>/subclass`).
ID = '"<id>"'
# Поле рецепта, у которого есть выбор (`choice`), → вид значения в рецепте словами для модели.
FORMS = {
    'name': '"<имя>"',
    'race': ID,
    'subrace': ID,
    'background': ID,
    'classes': '[{"class": "<id>", "level": N}]',
    'abilities': '{"method": "<способ>", "scores": {%s}}; у покупки можно "budget": N — свои очки вместо правил'
                 % ', '.join('"%s": N' % a for a in ABILITIES),
    'books': '["<код>", …]',
    'alignment': ID,
}
# Поле словами — как у несделанного сборки (`FIELD_TITLES`), и у полей, которых сборка не ждёт.
PLACES = dict(FIELD_TITLES, name='имя', books='книги', alignment='мировоззрение')


def ids(refs, field, books, race=None):
    """
    Id записей, которые можно взять в поле рецепта `field` (`KINDS`) при книгах `books`, по порядку справочников:
    размечены для сборки (`build`), видны при книгах (`Refs.hidden`), того вида. Разновидности — расы `race`.
    """
    ref, kind = KINDS[field]
    return [rid for rid, rec in refs.records.items()
            if refs.file.get(rid) == ref and rec.get('build') and not refs.hidden(rid, books) and kind(rid, rec)
            and (field != 'subrace' or rec.get('base') == race)]


def _ability_methods(refs):
    """Способы значений характеристик (правило `GENERATION`) вариантами: id — `method` рецепта, `about` — словами."""
    g = refs.build(GENERATION)
    cost = g['point_buy']['cost']
    how_many, faces = plain_dice(g['roll']['dice'])
    drop = g['roll'].get('drop_lowest') or 0
    kept = how_many - drop
    return [
        {'id': 'standard', 'about': 'стандартный набор: %s — каждое значение одной характеристике'
                                    % ', '.join(str(x) for x in g['standard'])},
        {'id': 'point_buy', 'about': 'покупка: %d очков, значения %s–%s; цена: %s' % (
            g['point_buy']['budget'], min(cost, key=int), max(cost, key=int),
            ', '.join('%s — %s' % (k, v) for k, v in sorted(cost.items(), key=lambda kv: int(kv[0]))))},
        {'id': 'roll', 'about': 'бросок: %s%s, значения %d–%d' % (
            g['roll']['dice'], ', меньшая кость не в счёт' if drop == 1 else
            ', %d меньших не в счёт' % drop if drop else '', kept, kept * faces)},
    ]


def _about(refs, field, rid):
    """
    Вариант расы, разновидности или класса словами — что важно при выборе (у расы текста в справочнике нет): раса и
    разновидность — прибавка характеристик и особенности, класс — кратко, кость хитов, основная характеристика.
    Предыстория — None: её описание — текст записи (`info.brief` у вызывающего).
    """
    rec = refs.records[rid]
    if field in ('race', 'subrace'):
        traits = [refs.title(x) for x in rec.get('traits') or [] if isinstance(x, str) and x in refs.records]
        return ' '.join(x for x in (rec.get('asi') or '', 'Особенности: %s.' % ', '.join(traits) if traits else '')
                        if x) or None
    if field == 'classes':
        parts = [rec.get('summary'), 'кость хитов %s' % refs.build(rid).get('hit_die'),
                 'основная характеристика: %s' % rec.get('primary_ability') if rec.get('primary_ability') else '']
        return '; '.join(x for x in parts if x)
    return None


def _options(refs, field, recipe, books):
    """Варианты поля `field` ([{id, title?, about?}]) и пометки к нему; поле, у которого их нет, — (None, ())."""
    if field in KINDS:
        own = ids(refs, field, books, recipe_field(recipe, 'race'))
        book_note = 'книги рецепта: %s; другие книги — поле books' % ', '.join(books)
        return [{'id': x, 'title': refs.title(x), 'about': _about(refs, field, x)} for x in own], (book_note,)
    if field == 'abilities':
        titles = ability_titles(refs)
        return _ability_methods(refs), ('scores: %s' % ', '.join('%s — %s' % (a, titles[a]) for a in ABILITIES),
                                        'значения — до прибавок расы, их добавит движок')
    if field == 'books':
        return [{'id': k, 'title': v} for k, v in refs.selectable.items()], (
            'без поля — %s' % ', '.join(refs.default_books),)
    if field == 'alignment':
        return [{'id': rid} for rid, _rec in refs.alignments()], ()
    return None, ()


def choice(refs, recipe, field):
    """
    Выбор поля рецепта `field` (`FORMS`) в виде выбора сборки: {path, place, pick, options, form, notes}.
    Книги — рецепта (без поля — книги редакции справочников `Refs.default_books`, как собирает ядро); `pick` None —
    сколько угодно (книги). Разновидность
    без расы в рецепте и поле без вариантов (имя: в `FORMS` — только вид значения) — None.
    """
    if field not in FORMS or (field == 'subrace' and not recipe_field(recipe, 'race')):
        return None
    books = list(recipe_field(recipe, 'books') or refs.default_books)
    options, notes = _options(refs, field, recipe, books)
    if options is None:
        return None
    return {'path': field, 'place': PLACES[field], 'pick': None if field == 'books' else 1, 'options': options,
            'form': FORMS[field], 'notes': list(notes)}
