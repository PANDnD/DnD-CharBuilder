# -*- coding: utf-8 -*-
"""
Лист героя, вкладка «Заклинания»: способы наложения заклинания (слот, врождённое, ритуал, вещь),
их затраты и прибавки умений к урону. Метки и подписи свойств карточки — `spellprops`.
"""
from .common import signed
from .spellbonus import fits, kinds_words
from .spellways import way_fields


class SpellWays:
    def _from_class(self, x, origin, preparable):
        """
        Записи заклинательств классов, ячейками которых герой накладывает `x` обычным путём, по порядку взятия (пусто —
        []): источник без способа, чьё заклинание потом дала особенность (`_class_source`), — он один; иначе каждый класс,
        у которого `x` всегда подготовлено (`_always_classes`) или который может его подготовить (`preparable` —
        {запись: что может подготовить}, `_preparable`: подготовлено оно или нет — доступен ли способ, решает бой по
        `prepare` карточки, одна истина); кто не готовит — свой источник карточки `origin`.
        """
        class_ = self._class_source(x)
        if class_:
            return [class_]
        always = self._always_classes(x)
        return [rid for rid, sc, _s in self.spellcasting
                if self.record_class(rid) in always or x in preparable.get(rid, ())
                or (sc.get('prepare') != 'prepared' and origin == rid)]

    def _way(self, rid, fields, rec, modifier):
        """
        Способ источника `rid` для боя (`spellways.way_fields`: код `how`, уровень, цена, вторая затрата, условие,
        `needs_prepared` — класс записи) и прибавки умений героя (`_bonuses_of`). Вещь (`item_spells`): `how: item`, `title` —
        её название в листе, цена — строками её копий, `inactive` — почему при себе не действует (`items._inactive_reason`).
        Потолок роста цены без своего `spend.max` — посчитанный у героя (`_ceiling`: `spend.max_of` или своя запись).
        """
        item = self.item_spells.get(rid)
        out = way_fields(rid, fields, rec, self._spell_whose(rid), item=bool(item),
                         prepared_by=self.record_class(rid) if fields.get('needs_prepared') else None,
                         resource=(item or {}).get('resource'), inactive=(item or {}).get('inactive'),
                         ceiling=lambda spend: self._ceiling(self.refs.build(spend.get('max_of') or rid)['spend_max'],
                                                             modifier, self._pb(), spend.get('max_of') or rid))
        return dict(out, **self._bonuses_of(rec, modifier, rid))

    def _bonuses_of(self, rec, modifier, origin):
        """
        `heal_note` способа — готовая прибавка умений к лечению заклинания источника `origin` (`_damage_bonus`:
        `class_spells` зависит от источника), без запятой впереди. Число считает лист, бой только печатает её в итоге на
        ячейке. Прибавку к урону способ не несёт: её правила — полем листа `spellDamage` (`_spell_damage_rules`), бой
        решает их сам на любом способе — и у свитка.
        """
        if not (rec.get('mech') or {}).get('heals'):
            return {}
        note = self._damage_bonus(rec, modifier, origin, healing=True).lstrip(', ')
        return {'heal_note': note} if note else {}

    def _ways(self, x, rec, origin, modifier, level, preparable):
        """
        Поле карточки `casts` — как бой накладывает заклинание `x` и какие у него прибавки умений (`_bonuses_of`), по записи на
        источник: обычный путь (`_from_class`) первым — ячейкой каждого класса, который его накладывает, у готовящего с
        пометкой `needs_prepared` — id класса (`_needs_prepared`: доступен ли он, решает подготовка этим классом в `prepare`
        карточки; у всегда подготовленного этим классом — домен, фирменное — пометки нет), способы особенностей
        (`_way`: способ без ячейки «Мастерства заклинателя» — тоже с `needs_prepared` класса записи, из данных выбора),
        `or_slot` — ячейкой, если у героя есть ячейка этого уровня или выше на уровне героя `level`, и рядом с обычным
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
            return self._item_cantrip_ways(x, rec, modifier)

        def slot(rid, bonuses):
            out = {'how': 'slot', 'of': rid, 'title': self._spell_whose(rid)}
            cls = self._needs_prepared(rid)
            if cls and cls not in self._always_classes(x):
                out['needs_prepared'] = cls
            return dict(out, **bonuses)

        own = [(rid, fields) for rid, y, fields in self.ways if y == x]
        classes = self._from_class(x, origin, preparable)
        if not own and len(classes) < 2:
            src = (classes or [origin])[0]
            bonuses = self._bonuses_of(rec, modifier, src)
            return [slot(src, bonuses)] if bonuses else []
        plain_ways = [slot(r, self._bonuses_of(rec, modifier, r)) for r in classes]
        slot_ways = [slot(rid, self._bonuses_of(rec, modifier, rid)) for rid, fields in own
                   if fields.get('or_slot') and any(self.hero_slots(level)[n - 1:])]
        return plain_ways + [self._way(rid, fields, rec, modifier) for rid, fields in own] + slot_ways[:1]

    def _item_cantrip_ways(self, x, rec, modifier):
        """
        `casts` заговора `x`, который даёт только вещь (`item_spells`): способ вещи (`_way`: отказ боя, когда она не
        действует). Даёт и другой источник (класс, раса) — поля нет: заговор и так накладывается без ячейки, вопрос
        `--from` у него был бы лишним. Вещи нет — [].
        """
        if any(v['from'] not in self.item_spells for v in self.known_ones.get(x) or []):
            return []
        return [self._way(rid, fields, rec, modifier) for rid, y, fields in self.ways
                if y == x and rid in self.item_spells]

    def _needs_prepared(self, rid):
        """
        Класс, подготовка которым нужна ячейке источника `rid`, или None: `rid` — запись готовящего класса без своего
        способа (`_same_source` с его заклинательством, `_preparers`). Ячейка черты, расы, воззвания, класса, который не
        готовит, от подготовки не зависит.
        """
        return next((self.record_class(c) for c, _sc in self._preparers() if self._same_source(rid, c)), None)

    def _damage_bonus(self, rec, modifier, origin, healing=False):
        """
        Прибавка умений к урону заклинания `rec` (запись, `build.spell_damage`): «, +3 к одному броску
        (Родство со стихией)» — у заклинаний, причиняющих урон огнём, красному предку. Без
        `types` — к урону любого вида (виды — `mech.deals` записи); `dice` вместо характеристики — кость
        («, +1к8 к одному броску (Магическое огнестрельное оружие)»); `heals` — и к лечению (`healing`:
        строка «Лечение», «Учёный алхимик»); `class_spells` — только у заклинаний класса (`origin` —
        запись класса или подкласса: заклинательство, всегда подготовленные специальности), не у
        заклинаний расы и черт, у героя нескольких классов — только класса умения (`_own_class_spell`); `schools` —
        только у заклинаний этих школ («Усиленное воплощение»). Подходит ли по виду и школе — `spellbonus.fits`, одно
        решение с боем: вид прибавки только среди видов на выбор («Дыхание дракона») — условием «если огонь». Условие,
        которое сборка не решает (`if`: «пока действует: Призыв духа дикого огня»), и вид-условие — словами после
        прибавки: «, +3 к одному броску — если огонь (Родство со стихией)».
        """
        out = ''
        for _rid, rule in self.spell_damage:
            kinds = fits(rule, rec, healing)
            if kinds is None:
                continue
            # заклинание класса умения (`class_spells`: «Усиленное воплощение» волшебника — не к заклинаниям жреца
            # того же героя)
            if rule.get('class_spells') and not self._own_class_spell(origin, _rid):
                continue
            # вид на выбор и условие сверх вида, школы и класса (`if`: «пока призван дух», «через огнестрельное
            # оружие») сборка не решает — прибавка пишется с ними, а не безусловной
            cond = '; '.join(x for x in (kinds_words(self.refs.records.get, kinds),
                                         self.refs.if_words(rule['if']) if rule.get('if') else '') if x)
            out += ', %s к одному броску%s (%s)' % (_bonus_add(rule, modifier), ' — ' + cond if cond else '',
                                                    self.refs.title(rule['of']))
        return out

    def _spell_damage_rules(self, modifier):
        """
        Поле листа `spellDamage` — прибавки умений к урону и лечению заклинаний (`build.spell_damage`) для боя: по правилу
        {`of` — название умения, `add` — готовая прибавка («+3», «+1к8»: число считает лист), `types`, `schools`,
        `heals`, `if` — как у правила, `class` — класс умения у «только заклинания класса»}. Бой решает их на любом
        способе наложения, и у свитка, той же `spellbonus.fits` и только напоминает: прибавку выбирает игрок.
        """
        keys = ('types', 'schools', 'heals', 'if')
        return [dict({k: rule[k] for k in keys if rule.get(k)}, of=self.refs.title(rule['of']),
                     add=_bonus_add(rule, modifier),
                     **({'class': self.record_class(rid)} if rule.get('class_spells') else {}))
                for rid, rule in self.spell_damage]


def _bonus_add(rule, modifier):
    """Прибавка правила `build.spell_damage` строкой: кость («+1к8») или модификатор характеристики («+3», «−1»)."""
    return '+' + rule['dice'] if rule.get('dice') else signed(modifier[rule['ability']])
