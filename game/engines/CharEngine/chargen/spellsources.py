# -*- coding: utf-8 -*-
"""
Сборка, раздел «откуда заклинание»: источники каждой карточки заклинаний героя — для колонки «Выбрано всего» шага
«Заклинания» конструктора (`spell_sources` ответа сборки). Карточка листа (`sheet_spells`) называет один источник
(`of`, `source`) — здесь все, и у выбранного — на каком уровне класса взято.
"""


class SpellSources:
    def spell_sources(self):
        """
        {название карточки: [{title, class, at, kind}]} — чем герою дано заклинание, по порядку получения: `title` —
        подпись источника, как у карточки (`_card_source`; выбранное заклинательством класса у героя одного
        класса-заклинателя — ''), `class` — класс героя записи-источника (раса, черта, вещь — None), `at` — уровень оси
        записи, на котором выбрано (`at` выбора; дано без выбора — None). `kind`: `choice` — выбором, `given` — записью без выбора,
        `always` — всегда подготовлено, `book` — в книге волшебника, `copied` — переписано в неё в игре (`at` — уровень
        героя). Заклинание только из списка готовящего класса (жрец) — []. Уровни — из принятых сборкой ответов
        (`picked_at`) и записей книги (`copied_at`): отвергнутое источником не бывает. Забытое заменой источником не
        считается: источники — по итогу сборки.
        """
        return {self.refs.title(x): self._spell_sources_of(x) for x in self._available()}

    def _spell_sources_of(self, x):
        """Источники заклинания `x` (`spell_sources`)."""
        known = [v['from'] for v in self.known_ones.get(x) or []]
        always = self.always_prepared.get(x) or []
        out = [self._spell_source(x, rid, 'choice' if (rid, x) in self.picked_at else 'given') for rid in known]
        out += [self._spell_source(x, rid, 'always') for rid in always]
        if x in self.copied_at:
            out.append(dict(self._spell_source(x, self.spellbook[x], 'copied'), at=self.copied_at[x]))
        elif x in self.spellbook:
            out.append(self._spell_source(x, self.spellbook[x], 'book'))
        # выбранное из книги ради способа наложения («Мастерство заклинателя»): ни известным, ни в книгу не записано
        out += [self._spell_source(x, rid, 'choice') for rid in dict.fromkeys(r for r, y, _f in self.ways if y == x)
                if (rid, x) in self.picked_at and rid not in known + always]
        return out

    def _spell_source(self, x, rid, kind):
        """
        Строка источника `rid` заклинания `x` (`spell_sources`). Данное самим заклинательством класса («Волшебная рука»
        ловкача) подписи и уровня не имеет — подписано его названием.
        """
        title = self._card_source(rid) or (self.refs.title(rid) if kind == 'given' else '')
        return {'title': title, 'class': self.record_class(rid), 'at': self.picked_at.get((rid, x)), 'kind': kind}
