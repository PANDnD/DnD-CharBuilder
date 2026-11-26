# -*- coding: utf-8 -*-
"""
Лист героя, строки атаки: безоружный удар, природное оружие расы и боевые искусства (`martial_arts`, `monk_weapon`) —
запись безоружного удара и предмет, что его правит, кость урона строки (своя, от умений, от боевых искусств), какое оружие
берут боевые искусства и что немонашеского в руках. Эти методы зовут через `self` строки оружия (`Attacks`:
`_weapon_context`, `_attack_sources`, `_magic`, `_feature_item`), окно строки (`sheet_hints`) и КД (`sheet_gear`).
Сами они берут через `self`: из `Attacks` — `_held_weapons`, `_magic`; из `sheet_gear` — `_held_items`, `_worn_met`, `worn_state`;
из `items.MagicItems` — `_active`, `_base_item`, `combat_items`; из `sheet.Sheet` — `_die`; из `given` — `_granted`; поля сборки
`искусства`, `безоружный`, `unarmed_empty`, `природное`.
"""
from .dice import average
from .gearrow import merged_weapon
from .items import weapon_fits


class Unarmed:
    def _unarmed_record(self):
        """id записи снаряжения безоружного удара (`build.unarmed`: «Безоружный удар»)."""
        refs = self.refs
        return next(rid for rid, rec in refs.records.items()
                    if refs.file[rid] == 'equipment' and (rec.get('build') or {}).get('unarmed'))

    def _unarmed_item(self):
        """Id действующего предмета, что правит безоружный удар (`magic_weapon.unarmed`: «Демонический доспех»), или None."""
        return next((x['id'] for x in self.combat_items if self._active(x)
                     and (self.refs.build(x['id']).get('magic_weapon') or {}).get('unarmed')), None)

    def _feature_unarmed(self, rec, w):
        """
        `build.weapon` безоружной строки умения после правки магического предмета («Демонический
        доспех»: 1к8 рубящий): вид урона — свой (силовое поле у «Рук астрального тела»), кость —
        большая из своей и правки; бонус правки идёт (`_weapon_mode_bonuses`).
        """
        own_damage = rec['build']['weapon']['damage']
        die = max((own_damage['dice'], w['damage']['dice']), key=average)
        return dict(w, damage=dict(own_damage, dice=die))

    def _weapon_dice(self, v, rec, w, martial_art):
        """
        (урон {dice, type} или None, имя строки, откуда строка — `from`). Имя — название вещи в
        листе (у вещи без названия — id записи), `from` — id записи. Природное оружие (укус,
        когти; строка с отметкой `природное`) — тот же безоружный удар своим именем, костью и
        видом урона, `from` — запись расы, что его дала; кость части урона безоружного от умений
        («Драчун» — к4 вместо 1, `_unarmed_damage`) — если больше, вид — строки (слово игрока
        04.11.2026); кость боевых искусств — если больше своей.
        """
        d, name, origin = w.get('damage'), v.get('name') or v['id'], (v.get('row') or {}).get('source') or v['id']
        if d and rec['build'].get('unarmed'):
            if v.get('природное'):
                origin, natural_weapon = self.natural_weapon
                d = dict(d, dice=natural_weapon['dice'], type=natural_weapon['type'])
                name = '%s (безоружный удар)' % natural_weapon['name']
            unarmed = self._unarmed_damage()
            if unarmed and average(unarmed['dice']) > average(d['dice']):
                d = dict(d, dice=unarmed['dice'])
        if d and martial_art and average(martial_art['dice']) > average(d['dice']):
            d = dict(d, dice=martial_art['dice'])
        return d, name, origin

    def _unarmed_damage(self):
        """
        Часть урона безоружного удара от умений ({dice, type}) или None: в руках ни оружия, ни щита (TCE «Сражение
        голыми руками»; руки размечены или пусты — `_held_items`, оружия в них нет, щит не надет;
        палочка в руке не мешает) — `unarmed_damage_empty` (1к8), иначе — `unarmed_damage` (1к6;
        что без оружия больше — пометка умения).
        """
        if self.unarmed_empty and self._held_items() is not None and not self._held_weapons() \
                and not self.worn_state['shield']:
            return self.unarmed_empty
        return self.unarmed

    def _martial_art(self, weapon, rec, w):
        """
        Боевые искусства (`martial_arts`) для этой атаки: {'dice', 'abilities'} или None.
        Безоружный удар (`unarmed`) и оружие под фильтром `weapons` (`weapon_fits`: короткий
        меч и простое рукопашное без «двуручного» и «тяжёлого») — если условие `martial_arts.if`
        выполнено; безоружный удар — без `ids` фильтра, но так же без свойств `except`; строка
        умения-оружия — и по своей категории («Психический клинок» — простое рукопашное). В
        размеченных руках оружие, которого боевые искусства не берут (`_non_monk_held`;
        PHB: «если вы безоружны или используете только монашеское оружие»), — ни у одной строки.
        Кость — бросок `die.dice` записи на уровне класса («1к4» → «1к6» с 5).
        """
        if not self.martial_arts:
            return None
        rid, ma = self.martial_arts
        if not self._worn_met(ma.get('if')) or self._non_monk_held():
            return None
        if not self._is_monk_weapon(weapon, rec, w):
            return None
        return {'dice': self._die(rid), 'abilities': ma['abilities']}

    def _is_monk_weapon(self, weapon, rec, w):
        """
        Атаку берут боевые искусства героя (`self.martial_arts`): оружие под фильтром
        `martial_arts.weapons` (`weapon_fits`), безоружный удар — без `ids` фильтра, но так
        же без свойств `except`; строка умения-оружия — и по своей категории. Или оружие,
        выбранное выбором с `monk_weapon` (оружие кенсэя), — мимо фильтра: `except` к нему не
        идёт (длинный лук, лёгкий арбалет).
        """
        if weapon in self._granted('monk_weapon'):
            return True
        row_filter = self.martial_arts[1]['weapons']
        if (rec.get('build') or {}).get('unarmed'):
            row_filter = {'except': row_filter.get('except')}
        return weapon_fits(self.refs, weapon, row_filter, w.get('properties') or [], rec.get('category'))

    def _non_monk_held(self):
        """
        [названия] оружия в размеченных руках, которого боевые искусства героя не берут
        (`_is_monk_weapon`): «Длинный меч»; без боевых искусств или руки не размечены — [].
        """
        if not self.martial_arts:
            return []
        out = []
        for v in self._held_weapons():
            rec = self.refs.records[self._base_item(v)]
            if not self._is_monk_weapon(self._base_item(v), rec, merged_weapon(rec, self._magic(v, rec))):
                out.append(v['name'])
        return out
