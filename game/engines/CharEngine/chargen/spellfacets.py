# -*- coding: utf-8 -*-
"""
Фильтры выбора заклинаний конструктора (слово игрока 10.12): у заклинания каталога — коды значений по полям записи
(`facets`), у каталога — фильтры с подписями (`spell_filters`). Отбирает страница: заклинание проходит фильтр, если
среди его кодов этого фильтра есть выбранный. Уровня и названия здесь нет: по уровню список уже разложен, по названию
— поиск.
"""
import re

from .books import TITLES, split
from .common import capital, key
from .refs import costs
from .shown import form_values
from .spellprops import COMPONENT_CODES, COMPONENT_LETTERS, PROPS, conc_fields

# Фильтр → подпись, в порядке окна.
FILTERS = {'school': 'Школа', 'cast': 'Время накладывания', 'strike': 'Как достаёт цель', 'save': 'Спасбросок',
           'damage': 'Урон', 'heals': 'Лечение', 'conc': 'Концентрация', 'ritual': 'Ритуал',
           'components': 'Компоненты', 'range': 'Дистанция', 'duration': 'Длительность', 'area': 'Область или цели',
           'summons': 'Призыв', 'classes': 'Класс', 'source': 'Книга'}

# Подписи значений, которых нет в словарях справочника, — по порядку окна.
WORDS = {'strike': {'attack': 'Бросок атаки', 'save': 'Спасбросок', 'none': 'Без броска'},
         'damage': {'any': 'Любой урон'},
         'heals': {'hp': 'Восстанавливает хиты', 'hp_temp': 'Временные хиты'},
         'conc': {'yes': 'С концентрацией', 'no': 'Без концентрации'},
         'ritual': {'yes': 'Ритуал', 'no': 'Не ритуал'},
         'range': {'distance': 'На расстоянии'},
         'area': {'area': 'Область', 'targets': PROPS['targets']},
         'summons': {'yes': 'Призывает существ'}}

# Затраты, которые фильтр «Время накладывания» берёт видом; затрата `time` — своим сроком («10 минут»).
CAST_TYPES = ('action', 'bonus', 'reaction')
# Дистанция записи (`mech.range`), которая остаётся своим кодом; прочая (футы, «Видимость», «Неограниченная») — «На
# расстоянии».
OWN_RANGES = ('self', 'touch', 'special')
# Срок накладывания в минутах — по началу слова меры: «1 минута», «8 часов», «24 часа».
TIME_UNITS = (('мин', 1), ('час', 60), ('д', 1440))


def facets(rec):
    """Коды фильтров заклинания `rec`: {фильтр `FILTERS`: [коды]}; фильтр без значения у заклинания — не пишется."""
    m = rec.get('mech') or {}
    st = m.get('strike') or {}
    out = {'school': [rec.get('school')],
           'cast': list(dict.fromkeys(c['time'] if c.get('type') == 'time' else c.get('type') for c in costs(m))),
           'strike': [x for x, on in (('attack', st.get('attack') or st.get('weapon')), ('save', st.get('save'))) if on]
           or ['none'],
           'save': list(st.get('save') or []),
           'damage': _damage(m),
           'heals': [x for x, on in (('hp', m.get('heals')), ('hp_temp', m.get('hp_temp') or m.get('hp_temp_pool')))
                     if on],
           'conc': ['yes' if conc_fields(rec) else 'no'],
           'ritual': ['yes' if rec.get('ritual') else 'no'],
           'components': ['no_' + COMPONENT_CODES[k] for _t, k in COMPONENT_LETTERS
                          if not (rec.get('components') or {}).get(k)],
           'range': [_range(m.get('range'))],
           'duration': [(m.get('duration') or {}).get('unit')],
           'area': ['area'] if m.get('area') else ['targets'] if m.get('targets') else [],
           'summons': ['yes'] if m.get('summons') else [],
           'classes': list(rec.get('classes') or []),
           'source': split(rec.get('source'))}
    return {k: v for k, v in out.items() if any(v)}


def _damage(m):
    """Урон заклинания: «любой» (`any`) и виды частей `mech.deals` (`type` или `types` на выбор); урона нет — []."""
    deals = m.get('deals') or []
    kinds = [t for d in deals for t in ([d['type']] if d.get('type') else d.get('types') or [])]
    return ['any', *dict.fromkeys(kinds)] if deals else []


def _range(r):
    """Код дистанции `mech.range`: на себя, касание, особая — своим кодом, прочая — «На расстоянии» (`distance`)."""
    return r if r in OWN_RANGES else 'distance'


def spell_filters(refs, cards):
    """
    Фильтры окна по заклинаниям каталога `cards` ({id: карточка с `facets`}): {фильтр: {'title', 'values': [{id,
    label}]}} — только значения, которые есть у заклинаний. Порядок значений — словаря (`_labels`), коды не из словаря
    (сроки накладывания, классы, книги) — после них, своим порядком (`_order`); подпись — словаря, иначе код с заглавной.
    """
    labels = _labels(refs)
    out = {}
    for f, title in FILTERS.items():
        seen = dict.fromkeys(c for card in cards.values() for c in card['facets'].get(f, ()))
        known = labels.get(f, {})
        codes = [c for c in known if c in seen] + sorted((c for c in seen if c not in known), key=_order(f))
        if codes:
            out[f] = {'title': title, 'values': [{'id': c, 'label': capital(known.get(c, c))} for c in codes]}
    return out


def _labels(refs):
    """Подписи значений фильтров по порядку: словари справочника (`form.*`, `mech.cost`), свои слова (`WORDS`), книги."""
    lookup = refs.records.get
    letters = form_values('spell_components', lookup)
    distance = {x: refs.label('spell_range', ['range'], x) for x in OWN_RANGES}
    out = {'school': form_values('schools', lookup),
           'cast': {t: refs.label('cost', ['type'], t, field='mech') for t in CAST_TYPES},
           'save': form_values('abilities', lookup),
           'damage': dict(WORDS['damage'], **form_values('damage_types', lookup)),
           'components': {'no_' + COMPONENT_CODES[k]: 'без %s (%s)' % (t, letters.get(t, t))
                          for t, k in COMPONENT_LETTERS},
           # на себя и касание, «На расстоянии», особая — от ближней к дальней
           'range': {'self': distance['self'], 'touch': distance['touch'], **WORDS['range'],
                     'special': distance['special']},
           'duration': form_values('duration_units', lookup),
           'source': TITLES}
    return {**WORDS, **out}


def _order(f):
    """Порядок кодов не из словаря: сроки накладывания — по длительности, прочие — по алфавиту."""
    return _minutes if f == 'cast' else key


def _minutes(time):
    """Срок накладывания в минутах («10 минут» — 10, «8 часов» — 480); не разобран — в конец, по алфавиту."""
    found = re.match(r'(\d+)\s*(\D+)', time)
    unit = found and next((n for stem, n in TIME_UNITS if found[2].startswith(stem)), None)
    return (0, int(found[1]) * unit, '') if unit else (1, 0, key(time))
