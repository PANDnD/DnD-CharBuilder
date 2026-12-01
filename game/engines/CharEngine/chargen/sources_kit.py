# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: умение и стартовое снаряжение записи — состав набора, вещи, доли набора.
"""
from .gearrow import needs_attunement
from .sheet_html import to_html
from .slots import add_to_stack, kit_contents, record_of, record_text
from .stackcount import title_, with_count


# Часть пути выбора стартового снаряжения: `<запись>#equipment/<строка>[/options/k][/choices/i]` (`starting_kit`); поле
# `equipment` выбора — по ней (`choices._origin`).
STARTING_EQUIPMENT = '#equipment/'


def _kit_row(v):
    """
    Вещь стартового набора сборки — строкой листа для правила стопки: название с числом (`with_count`), свой текст,
    ссылка на запись, у копии изобретателя — отметка `infusion`.
    """
    return with_count(dict({'text': v['text']}, **({'ref': {'id': v['id']}} if v['id'] else {}),
                           **({'infusion': True} if v.get('copy') else {})), v['name'], v['count'])


class SourceKit:
    def feature(self, rid, name=None, origin=None):
        """
        Умение в список; `origin` — чьё оно, первым в скобках: «Тёмное зрение (дварф)». Уровень,
        на котором получено, — для требований выборов прежних уровней (договор колдуна).
        """
        rec = self.refs.get(rid)
        self.features_.append([rid, name or rec.get('title') or rid, rec.get('text') or '',
                            [origin] if origin else [], self.lvl])

    def starting_kit(self, rid):
        for i, c in enumerate(self.refs.build(rid).get('equipment') or []):
            self.contents(c, '%s%s%d' % (rid, STARTING_EQUIPMENT, i))

    def contents(self, c, path):
        """
        Состав строки снаряжения (`build.contents`) — в вещи и монеты: вариант из `options`
        (с `optional` — по желанию), записи с количеством, вещи без записи, выборы. `same_as` —
        то, что выбрано в другом выборе записи; выбрано там не из этого списка (гильдейский
        купец взял язык, а не ремесленный инструмент) — этот выбор задаётся сам. Выбор внутри варианта — с `via`
        варианта. Вещи — с путём выбора, который их
        дал (`path` строки или варианта, `путь/choices/i` выбора): доли набора (`kit_shares`).
        """
        if c.get('options'):
            chosen = self.option_choice(path, c)
            self.via.append(path)
            for k in chosen:
                self.contents(c['options'][k], '%s/options/%d' % (path, k))
            self.via.pop()
        for ref in ('equipment', 'tools'):
            for rid, n in (c.get(ref) or {}).items():
                self._item(rid, ref, n, path)
        # свободная вещь набора («Карта города»): текст записи — в набор разметкой листа, одной у листа и у долей набора
        for it in c.get('items') or []:
            self._to_kit({'id': None, 'ref': None, 'name': it['name'], 'count': it.get('count', 1),
                          'text': to_html(it.get('text'))}, path)
        for a, n in (c.get('coins') or {}).items():
            self.coins[a] = self.coins.get(a, 0) + n
        keys_ = self._choice_keys()
        for i, ch in enumerate(c.get('choices') or []):
            k = next((k for k in ch if k in keys_), None)
            if ch.get('same_as'):
                # Тот же выбор, что уже сделан в этой записи: второй раз не спрашивается.
                before = self.choices.get('%s#%s' % (path.split('#')[0], ch['same_as']))
                if before is None or set(before) & set(self.refs.expand(keys_[k], ch[k])):
                    for x in before or []:
                        self._item(x, keys_[k], 1, '%s/choices/%d' % (path, i))
                    continue
            value = self.choice('%s/choices/%d' % (path, i), ch)
            for x in value or []:
                self._item(x, keys_[k], 1, '%s/choices/%d' % (path, i))

    def _item(self, rid, ref, n, path):
        """
        Вещь записи `rid` (справочник `ref`: снаряжение, инструменты) — `n` штук в стартовый набор (`_to_kit`) от выбора
        `path`. Набор снаряжения (`slots.kit_contents`: «Набор путешественника») — не вещь: в набор ложатся его вещи,
        каждая своей записью, числом из состава на `n`.
        """
        parts = kit_contents(self.refs, rid, n)
        for x, k in parts:
            self._item(x, self.refs.file[x], k, path)
        if not parts:
            self._to_kit({'id': rid, 'ref': ref, 'name': rid, 'count': n, 'text': ''}, path)

    def kit_shares(self):
        """
        Доли стартового набора по выборам — строки листа с путём выбора, который их дал (`from`: строка снаряжения
        записи, вариант `…/options/k`, выбор `…/choices/i`; копия изобретателя — id умения): название с числом
        (`with_count`), описание (своё или записи), ссылка, надето и настроено ли в наборе, `infusion` у копии. По ним
        сервер конструктора меняет список при смене набора (`inventory.follow_kit`): выбор, чьи доли не изменились,
        вещей не трогает.
        """
        return [with_count(dict({'from': path, 'text': row['text'] or record_text(self.refs, row['id']),
                                 'worn': bool(v.get('worn'))},
                                **({'attuned': bool(v.get('attuned'))}
                                   if row['id'] and needs_attunement(self.refs.records.get(row['id']) or {}) else {}),
                                **({'ref': {'id': row['id']}} if row['id'] else {}),
                                **({'infusion': True} if row.get('copy') else {})), row['name'], row['count'])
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
        rid = row['id'] or record_of(self.refs, name=row['name'])
        if rid != row['id']:
            row = dict(row, id=rid, ref=self.refs.file[rid])
        probes = [_kit_row(v) for v in self.gear_items]
        rows, _name, _moved = add_to_stack(self.refs, probes, _kit_row(row))
        if len(rows) == len(probes):
            # легла в стопку: строка, которую правило поменяло
            i = next(i for i, (a, b) in enumerate(zip(probes, rows)) if a != b)
            self.gear_items[i]['count'] += row['count']
            got, v = rows[i], self.gear_items[i]
        else:
            got, v = rows[-1], dict(row, name=title_(rows[-1]))
            self.gear_items.append(v)
        rid = (got.get('ref') or {}).get('id')
        if rid and not v['id']:
            v.update(id=rid, ref=self.refs.file.get(rid))
        self.shares.append((path, dict(row, id=row['id'] or rid), v))
