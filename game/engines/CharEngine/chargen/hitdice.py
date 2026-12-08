# -*- coding: utf-8 -*-
"""
Кости хитов в листе — одна строка ресурса `HIT_DICE` с частями по виду кости (`parts`: [{die, left, total}], от
большей кости к меньшей; воин 4 / плут 2 — к10 ×4 и к8 ×2, у одного вида — одна часть). Остаток и всего строки —
суммы частей (`with_sums`): их читают общие читатели ресурсов листа. Строка (`hit_dice_row`), части по костям уровней
героя (`dice_parts`) и перенос остатка при «Обновить» (`carried_parts`) — здесь; движок берёт суммы этой же функцией
(`mechanics.chargen_module('hitdice')`).
"""
from .dice import die_faces
from .refs import REST_LONG, RefError

# Id строки костей хитов бланка листа (`system/templates/sheet/sheet.json`); движок знает её по своему имени
# (`dmlib.hitdice`).
HIT_DICE = 'hitdice'


def dice_parts(dice):
    """
    Части строки костей хитов по кости класса каждого уровня героя `dice` («к10», …): по виду кости — сколько уровней
    дали её, все не потрачены; от большей кости к меньшей. → [{'die', 'left', 'total'}].
    """
    counts = {}
    for d in dice:
        counts[d] = counts.get(d, 0) + 1
    return [{'die': d, 'left': n, 'total': n} for d, n in sorted(counts.items(), key=lambda x: -die_faces(x[0]))]


def with_sums(row):
    """
    Остаток и всего строки костей хитов `row` — суммы её частей (`parts`); одна функция у конструктора, «Обновить» и
    движка (трата, длинный отдых). Меняет `row`, → её же.
    """
    parts = row.get('parts') or []
    row['left'] = sum(p['left'] for p in parts)
    row['total'] = sum(p['total'] for p in parts)
    return row


def hit_dice_row(refs, blank, dice):
    """
    Строка костей хитов листа: бланк `blank` (ресурс `HIT_DICE`), части по костям уровней героя `dice`
    (`dice_parts`), остаток и всего — суммы (`with_sums`); восполнение — по правилу длинного отдыха `REST_LONG`
    (`build.regain` с этим ресурсом: доля всего запаса `fraction`, не меньше `min`) элементом `regain`, словами
    `restoreAmount` и подписью «длинный отдых: половина, с округлением вниз, не меньше 1» (2024 — «длинный отдых: все»,
    `refs.regain_amount_words`); движок возвращает её по частям, от большей кости (`dmlib.hitdice`). Правила нет —
    `RefError`.
    """
    x = next((x for x in refs.field(REST_LONG, 'build.regain') if x.get('resource') == blank['id']), None)
    if x is None or not x.get('fraction'):
        raise RefError('у записи «%s» нет build.regain ресурса «%s» с долей `fraction`' % (REST_LONG, blank['id']))
    row = with_sums(dict(blank, parts=dice_parts(dice), **refs.restore_fields(x['when'])))
    row['restoreAmount'] = refs.regain_amount_words(x)
    row['restoreLabel'] = '%s: %s' % (row['restoreLabel'], row['restoreAmount'])
    row['regain'] = [{k: x[k] for k in ('when', 'fraction', 'min') if k in x}]
    return row


def parts_words(parts):
    """Части словами строки изменений «Обновить»: «к10 ×4, к8 ×2»; частей нет — «—»."""
    return ', '.join('%s ×%d' % (p['die'], p['total']) for p in parts) or '—'


def carried_parts(row, old):
    """
    Остаток строки костей хитов нового листа `row` по старой строке `old` («Обновить»): часть того же вида —
    старый остаток и прирост всего, в пределах [0, всего]; новый вид — полная. Меняет `row` (части и суммы,
    `with_sums`).
    """
    was = {p['die']: p for p in old.get('parts') or []}
    for p in row['parts']:
        o = was.get(p['die'])
        if o is not None:
            p['left'] = max(0, min(p['total'], o.get('left', 0) + p['total'] - o.get('total', 0)))
    with_sums(row)
