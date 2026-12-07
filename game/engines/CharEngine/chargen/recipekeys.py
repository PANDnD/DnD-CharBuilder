# -*- coding: utf-8 -*-
"""
Ключи рецепта для чата (`dm char new`): незнакомые ключи — в рецепте и в его полях-записях (`unknown`: сборка их
молча пропускает), и вид полей-записей личности и биографии (`choice`: `--options personality|bio`). Форма одна —
`recipeform.FORM` (ключи, которые пишут страница и движок без вида формы, — `Fields.known`); рост и вес биографии —
`personality.MEASURES`, пол — `personality.GENDERS`; подписи ключей — как на листе и странице (бланк листа,
`personality.APPEARANCE`).
"""
from .personality import APPEARANCE, CHARACTER, EXTRA, GENDERS, MEASURES, PROSE
from .recipeform import FORM, Fields, Rows

# Поле-запись рецепта, вид которой подаёт `choice`, → место словами.
PLACES = {'personality': 'личность', 'bio': 'биография'}
# Рецепт целиком — запись формы `FORM`.
RECIPE = Fields('рецепт', FORM)


def _known(kind):
    """Ключи записи вида `kind`: её поля, обязательное поле (`need`) и известные без вида формы (`known`)."""
    return list(kind.keys) + ([kind.need] if kind.need else []) + list(kind.known)


def _unknown(kind, value, path):
    """
    Незнакомые ключи в значении `value` вида `kind` места `path` (запись — вглубь известных, список — его строки):
    [(путь ключа, ключи этой записи)].
    """
    if isinstance(kind, Fields) and isinstance(value, dict):
        known = _known(kind)
        out = [((path + '/' if path else '') + k, known) for k in value if k not in known]
        for k, sub in kind.keys.items():
            if value.get(k) is not None:
                out += _unknown(sub, value[k], '%s/%s' % (path, k) if path else k)
        return out
    if isinstance(kind, Rows) and isinstance(value, list):
        return [p for i, x in enumerate(value) for p in _unknown(kind.row, x, '%s/%d' % (path, i))]
    return []


def unknown(recipe):
    """
    Незнакомые ключи рецепта `recipe` строками ошибки: путь и какие ключи там есть. Ответы на выборы (`choices`)
    не сверяются: их путь сверяет сборка («такого выбора у героя нет»).
    """
    return ['"%s" — такого ключа в рецепте нет; есть: %s' % (path, ', '.join(known))
            for path, known in _unknown(RECIPE, recipe, '')]


def _labels(refs):
    """
    Подписи ключей личности и биографии — как на листе и странице: строки «Характер и черты» и заголовки «Внешность»,
    «Биография» бланка листа (`Refs.blank`), строки внешности `APPEARANCE`; своя таблица предыстории — словами.
    """
    sections = {x['id']: x for x in refs.blank['traits']['sections']}
    out = {i['id']: i['name'] for i in sections[CHARACTER]['items']}
    out.update({k: sections[k]['title'] for k in PROSE}, **dict(APPEARANCE))
    out[EXTRA] = 'своя таблица предыстории'
    return out


def _about(field, key, kind, label):
    """
    Ключ записи `field` словами: подпись (`_labels`) и вид значения формы; пол — коды `GENDERS`; рост и вес — мера
    `MEASURES`.
    """
    if key in MEASURES:
        words = MEASURES[key][2].split(' — ', 1)[-1]
    elif field == 'bio' and key == 'gender':
        words = '%s или своё слово' % ', '.join('%s — %s' % (k, v[0]) for k, v in GENDERS.items())
    else:
        words = kind.words.removeprefix('нужен ').removeprefix('нужна ')
    return '%s: %s' % (label[:1].lower() + label[1:], words)


def choice(refs, field):
    """
    Вид поля-записи `field` (`PLACES`) в виде выбора сборки: варианты — его ключи с подписью и видом значения, `pick`
    None (любые); иначе None.
    """
    if field not in PLACES:
        return None
    kind, labels = FORM[field], _labels(refs)
    keys = list(kind.keys.items()) + [(k, None) for k in kind.known]
    return {'path': field, 'place': PLACES[field], 'pick': None,
            'options': [{'id': k, 'about': _about(field, k, sub, labels[k])} for k, sub in keys],
            'form': '{%s}' % ', '.join('"%s": …' % k for k, _sub in keys), 'notes': ['все ключи по желанию']}
