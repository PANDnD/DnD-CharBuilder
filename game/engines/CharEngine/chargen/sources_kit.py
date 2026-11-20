# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: умение и стартовое снаряжение записи — состав набора, вещи, доли набора.
"""
from .gearrow import needs_attunement
from .sheet_html import to_html
from .slots import _named, add_to_stack, kit_contents, record_of, record_text, название


# Часть пути выбора стартового снаряжения: `<запись>#equipment/<строка>[/options/k][/choices/i]` (`снаряжение`); по
# ней повышение уровня запирает выбор снаряжения и без ответа (`levelup`).
STARTING_EQUIPMENT = '#equipment/'


def _kit_row(v):
    """
    Вещь стартового набора сборки — строкой листа для правила стопки: название с «×N», свой текст, ссылка на запись,
    у копии изобретателя — отметка `infusion`.
    """
    return dict({'name': _named(v['name'], v['count']), 'text': v['text']},
                **({'ref': {'id': v['id']}} if v['id'] else {}), **({'infusion': True} if v.get('копия') else {}))


class SourceKit:
    def умение(self, rid, имя=None, откуда=None):
        """
        Умение в список; `откуда` — чьё оно, первым в скобках: «Тёмное зрение (дварф)». Уровень,
        на котором получено, — для требований выборов прежних уровней (договор колдуна).
        """
        rec = self.refs.get(rid)
        self.умения.append([rid, имя or rec.get('title') or rid, rec.get('text') or '',
                            [откуда] if откуда else [], self.ур])

    def снаряжение(self, rid):
        for i, c in enumerate(self.refs.build(rid).get('equipment') or []):
            self.состав(c, '%s%s%d' % (rid, STARTING_EQUIPMENT, i))

    def состав(self, c, путь):
        """
        Состав строки снаряжения (`build.contents`) — в вещи и монеты: вариант из `options`
        (с `optional` — по желанию), записи с количеством, вещи без записи, выборы. `same_as` —
        то, что выбрано в другом выборе записи; выбрано там не из этого списка (гильдейский
        купец взял язык, а не ремесленный инструмент) — этот выбор задаётся сам. Вещи — с путём выбора, который их
        дал (`путь` строки или варианта, `путь/choices/i` выбора): доли набора (`kit_shares`).
        """
        if c.get('options'):
            for k in self.выбор_варианта(путь, c):
                self.состав(c['options'][k], '%s/options/%d' % (путь, k))
        for ref in ('equipment', 'tools'):
            for rid, n in (c.get(ref) or {}).items():
                self._вещь(rid, ref, n, путь)
        # свободная вещь набора («Карта города»): текст записи — в набор разметкой листа, одной у листа и у долей набора
        for it in c.get('items') or []:
            self._to_kit({'id': None, 'ref': None, 'name': it['name'], 'count': it.get('count', 1),
                          'text': to_html(it.get('text'))}, путь)
        for a, n in (c.get('coins') or {}).items():
            self.монеты[a] = self.монеты.get(a, 0) + n
        ключи = self._ключи_выбора()
        for i, ch in enumerate(c.get('choices') or []):
            k = next((k for k in ch if k in ключи), None)
            if ch.get('same_as'):
                # Тот же выбор, что уже сделан в этой записи: второй раз не спрашивается.
                было = self.выборы.get('%s#%s' % (путь.split('#')[0], ch['same_as']))
                if было is None or set(было) & set(self.refs.expand(ключи[k], ch[k])):
                    for x in было or []:
                        self._вещь(x, ключи[k], 1, '%s/choices/%d' % (путь, i))
                    continue
            значение = self.выбор('%s/choices/%d' % (путь, i), ch)
            for x in значение or []:
                self._вещь(x, ключи[k], 1, '%s/choices/%d' % (путь, i))

    def _вещь(self, rid, ref, n, path):
        """
        Вещь записи `rid` (справочник `ref`: снаряжение, инструменты) — `n` штук в стартовый набор (`_to_kit`) от выбора
        `path`. Набор снаряжения (`slots.kit_contents`: «Набор путешественника») — не вещь: в набор ложатся его вещи,
        каждая своей записью, числом из состава на `n`.
        """
        parts = kit_contents(self.refs, rid, n)
        for x, k in parts:
            self._вещь(x, self.refs.file[x], k, path)
        if not parts:
            self._to_kit({'id': rid, 'ref': ref, 'name': rid, 'count': n, 'text': ''}, path)

    def kit_shares(self):
        """
        Доли стартового набора по выборам — строки листа с путём выбора, который их дал (`from`: строка снаряжения
        записи, вариант `…/options/k`, выбор `…/choices/i`; копия изобретателя — id умения): название с «×N», описание
        (своё или записи), ссылка, надето и настроено ли в наборе, `infusion` у копии. По ним сервер конструктора
        меняет список при смене набора (`inventory.follow_kit`): выбор, чьи доли не изменились, вещей не трогает.
        """
        return [dict({'from': path, 'name': _named(row['name'], row['count']),
                      'text': row['text'] or record_text(self.refs, row['id']), 'worn': bool(v.get('worn'))},
                     **({'attuned': bool(v.get('attuned'))}
                        if row['id'] and needs_attunement(self.refs.records.get(row['id']) or {}) else {}),
                     **({'ref': {'id': row['id']}} if row['id'] else {}),
                     **({'infusion': True} if row.get('копия') else {}))
                for path, row, v in self.shares]

    def _to_kit(self, row, path):
        """
        Вещь стартового набора (`{id, ref, name, count, text}`; `id` нет у вещи без записи) — тем же правилом стопки,
        что `dm char item --add` (`slots.add_to_stack`, шаг 7.2), одним на записи и свободные `items`: набор
        прогоняется строками листа (`_kit_row`), и из ответа правила берётся, куда легла вещь. Та же вещь (название и
        запись, своё — текст не из записи) ложится в строку числом; строка без записи, в которую легла запись, получает
        её («Набор для грима» предыстории и инструмент класса); иначе — своей строкой под свободным названием («Кинжал
        №2» со своим текстом рядом с «Кинжалом»). Копия изобретателя в стопку не идёт (`slots._stackable`). Свободная
        вещь, чьё название — запись снаряжения (`slots.record_of`, то же у `slots.renamed`), — эта запись со своим
        текстом: «Священный символ» Прислужника. Доля выбора `path` — в `shares` (`kit_shares`).
        """
        rid = row['id'] or record_of(self.refs, {'name': row['name']})
        if rid != row['id']:
            row = dict(row, id=rid, ref=self.refs.file[rid])
        probes = [_kit_row(v) for v in self.вещи]
        rows, _name, _moved = add_to_stack(self.refs, probes, _kit_row(row))
        if len(rows) == len(probes):
            # легла в стопку: строка, которую правило поменяло
            i = next(i for i, (a, b) in enumerate(zip(probes, rows)) if a != b)
            self.вещи[i]['count'] += row['count']
            got, v = rows[i], self.вещи[i]
        else:
            got, v = rows[-1], dict(row, name=название(rows[-1]))
            self.вещи.append(v)
        rid = (got.get('ref') or {}).get('id')
        if rid and not v['id']:
            v.update(id=rid, ref=self.refs.file.get(rid))
        self.shares.append((path, dict(row, id=row['id'] or rid), v))
