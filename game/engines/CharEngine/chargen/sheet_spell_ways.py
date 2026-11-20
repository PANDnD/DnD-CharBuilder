# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: способы наложения заклинания (слот, врождённое, ритуал, вещь),
их затраты и прибавки умений к урону. Метки и подписи свойств карточки — `spellprops`.
"""
from .common import знак
from .spellways import way_fields


class SpellWays:
    def _от_класса(self, x, откуда, preparable):
        """
        Записи заклинательств классов, ячейками которых герой накладывает `x` обычным путём, по порядку взятия (пусто —
        []): источник без способа, чьё заклинание потом дала особенность (`_class_source`), — он один; иначе каждый класс,
        у которого `x` всегда подготовлено (`_always_classes`) или который может его подготовить (`preparable` —
        {запись: что может подготовить}, `_preparable`: подготовлено оно или нет — доступен ли способ, решает бой по
        `prepare` карточки, одна истина); кто не готовит — свой источник карточки `откуда`.
        """
        класс = self._class_source(x)
        if класс:
            return [класс]
        always = self._always_classes(x)
        return [rid for rid, sc, _с in self.колдовство
                if self.record_class(rid) in always or x in preparable.get(rid, ())
                or (sc.get('prepare') != 'prepared' and откуда == rid)]

    def _способ(self, rid, поля, rec, мод):
        """
        Способ источника `rid` для боя (`spellways.way_fields`: код `how`, уровень, цена, вторая затрата, условие,
        `needs_prepared` — класс записи) и прибавки умений героя (`_прибавки`). Вещь (`item_spells`): `how: item`, `title` —
        её название в листе, цена — строками её копий, `inactive` — почему при себе не действует (`items._inactive_reason`).
        Потолок роста цены без своего `spend.max` — посчитанный у героя (`_потолок`: `spend.max_of` или своя запись).
        """
        item = self.item_spells.get(rid)
        out = way_fields(rid, поля, rec, self._чьё_заклинание(rid), item=bool(item),
                         prepared_by=self.record_class(rid) if поля.get('needs_prepared') else None,
                         resource=(item or {}).get('resource'), inactive=(item or {}).get('inactive'),
                         ceiling=lambda spend: self._потолок(self.refs.build(spend.get('max_of') or rid)['spend_max'],
                                                             мод, self._мб(), spend.get('max_of') or rid))
        return dict(out, **self._прибавки(rec, мод, rid))

    def _прибавки(self, rec, мод, откуда):
        """
        `damage_note`, `heal_note` способа — готовые прибавки умений к урону и лечению заклинания источника `откуда` (`_к_урону`:
        `class_spells` зависит от источника), без запятой впереди. Число считает лист, бой только печатает их в итоге на ячейке.
        """
        m = rec.get('mech') or {}
        out = {'damage_note': self._к_урону(rec, мод, откуда) if m.get('deals') else '',
               'heal_note': self._к_урону(rec, мод, откуда, лечение=True) if m.get('heals') else ''}
        return {k: v.lstrip(', ') for k, v in out.items() if v}

    def _способы(self, x, rec, откуда, мод, уровень, preparable):
        """
        Поле карточки `casts` — как бой накладывает заклинание `x` и какие у него прибавки умений (`_прибавки`), по записи на
        источник: обычный путь (`_от_класса`) первым — ячейкой каждого класса, который его накладывает, у готовящего с
        пометкой `needs_prepared` — id класса (`_needs_prepared`: доступен ли он, решает подготовка этим классом в `prepare`
        карточки; у всегда подготовленного этим классом — домен, фирменное — пометки нет), способы особенностей
        (`_способ`: способ без ячейки «Мастерства заклинателя» — тоже с `needs_prepared` класса записи, из данных выбора),
        `or_slot` — ячейкой, если у героя есть ячейка этого уровня или выше на уровне героя `уровень`, и рядом с обычным
        путём: ячейка черты («Затронутый феями») от подготовки не зависит.
        Ячейка у всех `or_slot` одна и та же — способ ячейкой черты один, первый: иначе вопрос об источнике не имел бы ответа.
        Строится для заклинания карточки: способ забытого источника без самого заклинания сюда не попадёт. Заговорам платить
        нечем и итога на ячейке у них нет — поле только у заговора вещи (`_item_cantrip_ways`); заклинанию без особенности,
        без прибавок и с одним классом (`[]`) поле не нужно: бой считает его обычным (`PLAIN_WAY` движка). Накладывают
        ячейкой два класса и больше (жрец готовит, волшебник — из книги; бард знает, жрец готовит) — ячейка каждого
        своей записью: у каждого свои числа и своя подготовка.
        """
        n = int(rec.get('spell_level') or 0)
        if not n:
            return self._item_cantrip_ways(x, rec, мод)

        def ячейка(rid, прибавки):
            out = {'how': 'slot', 'of': rid, 'title': self._чьё_заклинание(rid)}
            cls = self._needs_prepared(rid)
            if cls and cls not in self._always_classes(x):
                out['needs_prepared'] = cls
            return dict(out, **прибавки)

        свои = [(rid, поля) for rid, y, поля in self.способы if y == x]
        классы = self._от_класса(x, откуда, preparable)
        if not свои and len(классы) < 2:
            src = (классы or [откуда])[0]
            прибавки = self._прибавки(rec, мод, src)
            return [ячейка(src, прибавки)] if прибавки else []
        обычный = [ячейка(r, self._прибавки(rec, мод, r)) for r in классы]
        ячейкой = [ячейка(rid, self._прибавки(rec, мод, rid)) for rid, поля in свои
                   if поля.get('or_slot') and any(self.hero_slots(уровень)[n - 1:])]
        return обычный + [self._способ(rid, поля, rec, мод) for rid, поля in свои] + ячейкой[:1]

    def _item_cantrip_ways(self, x, rec, мод):
        """
        `casts` заговора `x`, который даёт только вещь (`item_spells`): способ вещи (`_способ`: отказ боя, когда она не
        действует). Даёт и другой источник (класс, раса) — поля нет: заговор и так накладывается без ячейки, вопрос
        `--from` у него был бы лишним. Вещи нет — [].
        """
        if any(v['from'] not in self.item_spells for v in self.известные.get(x) or []):
            return []
        return [self._способ(rid, поля, rec, мод) for rid, y, поля in self.способы
                if y == x and rid in self.item_spells]

    def _needs_prepared(self, rid):
        """
        Класс, подготовка которым нужна ячейке источника `rid`, или None: `rid` — запись готовящего класса без своего
        способа (`_same_source` с его заклинательством, `_preparers`). Ячейка черты, расы, воззвания, класса, который не
        готовит, от подготовки не зависит.
        """
        return next((self.record_class(c) for c, _sc in self._preparers() if self._same_source(rid, c)), None)

    def _к_урону(self, rec, мод, откуда, лечение=False):
        """
        Прибавка умений к урону заклинания `rec` (запись, `build.spell_damage`): «, +3 к одному броску
        (Родство со стихией)» — у заклинаний, причиняющих урон огнём, красному предку. Без
        `types` — к урону любого вида (виды — `mech.deals` записи); `dice` вместо характеристики — кость
        («, +1к8 к одному броску (Магическое огнестрельное оружие)»); `heals` — и к лечению (`лечение`:
        строка «Лечение», «Учёный алхимик»); `class_spells` — только у заклинаний класса (`откуда` —
        запись класса или подкласса: заклинательство, всегда подготовленные специальности), не у
        заклинаний расы и черт, у героя нескольких классов — только класса умения (`_own_class_spell`); `schools` —
        только у заклинаний этих школ («Усиленное воплощение»).
        """
        out = ''
        deals = (rec.get('mech') or {}).get('deals') or []
        for _rid, пр in self.к_урону:
            if лечение and not пр.get('heals'):
                continue
            if пр.get('schools') and rec.get('school') not in пр['schools']:
                continue
            виды = {d.get('type') for d in deals} | {t for d in deals for t in d.get('types') or []}
            if not лечение and пр.get('types') and not виды & set(пр['types']):
                continue
            # заклинание класса умения (`class_spells`: «Усиленное воплощение» волшебника — не к заклинаниям жреца
            # того же героя)
            if пр.get('class_spells') and not self._own_class_spell(откуда, _rid):
                continue
            n = '+' + пр['dice'] if пр.get('dice') else знак(мод[пр['ability']])
            out += ', %s к одному броску (%s)' % (n, self.refs.title(пр['of']))
        return out
