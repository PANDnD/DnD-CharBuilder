# -*- coding: utf-8 -*-
"""
Лист героя, блок «По ходу атаки или перемещения» (`features` с `cost: on_attack`, `basic`): кости по условию от
магического оружия (`magic_weapon.on_hit`) и строк умений-оружия (`attack_row.on_hit`), от магических боеприпасов
наготове и урон по условию заговоров-клинков. Строки атаки, которые этот блок продолжает, — `sheet_attacks.py`; отсюда — только
пункты и их название (`on_hit_name`: одно правило на сборку листа и ответ `dm char item`).
"""
from . import spending
from .damage import spell_line, part
from .gearrow import merged_weapon
from .ifform import unchecked
from .itemrecord import counted_id
from .slots import item_charges, place_marks, split_mark
from .abilities import save_words


def on_hit_name(refs, rid, name):
    """
    Название пункта `on_attack` вещи листа с записью `rid` и названием `name` (ключ строки, без числа): заголовок записи,
    когда вещь названа как запись, иначе «<заголовок> (<название>)» — «Убийца драконов (Меч отца)». Пометка
    места и номер правила стопки — не своё название (`split_mark`; номер служебный — снимается всегда):
    «Булава кары (правая рука)», «Булава кары №2» — «Булава кары», «Булава деда №2 (правая рука)» — «Булава
    кары (Булава деда)». Пункты с одним названием сборка сводит в один (`_on_attack`). Одно правило на сборку
    листа и ответ `dm char item` (движок сводит по нему ключи переименованной вещи).
    """
    title = refs.title(rid)
    plain = name and split_mark(name, place_marks(refs), lambda _p: True)[0]
    return title if plain in (None, '', title) else '%s (%s)' % (title, plain)


class OnHit:
    def _on_attack(self, blades=()):
        """
        Пункты блока «По ходу атаки или перемещения» от магического оружия и строк умений-оружия — кости по условию
        (`magic_weapon.on_hit`, `attack_row.on_hit`; слово игрока 21.10.2026: не в строке):
        «Убийца драконов (Меч отца)» — «+3к6 рубящий, цель: драконы»; от заговоров-клинков — урон по
        условию (`_blade_item`). `basic` — в «Умения класса» не идут; `from` — id предмета, умения
        или заклинания: обновление листа пересобирает их, как строки атаки. Вид `weapon` — вид
        урона строки.
        """
        out, firing = [], set()
        for v, rec in self._attack_sources() + self._feature_weapons():
            magic = self._magic(v, rec)
            w = merged_weapon(rec, magic)
            firing.add(w.get('ammo'))
            # строка умения-оружия («Метатель молний») — свои кости по условию
            if (v.get('row') or {}).get('on_hit'):
                out.append(self._on_attack_item(v, v['row']['on_hit'], w.get('damage', {}).get('type')))
            if not (magic or {}).get('on_hit') or rec['build'].get('unarmed'):
                continue
            out.append(self._on_attack_item(v, magic['on_hit'], w.get('damage', {}).get('type')))
        # магические боеприпасы наготове («Стрела убийства») — если есть чем ими стрелять (шаг 8.1ж)
        for v, weapon_edit in self._ammo():
            if weapon_edit.get('on_hit') and counted_id(self.refs, v) in firing:
                out.append(self._on_attack_item(v, weapon_edit['on_hit'], None))
        # заговоры-клинки: урон по условию — только у клинка со строкой (шаг 8.2б-3)
        out += [self._blade_item(x, bb) for x, _src, bb, _wpn in blades
                if any(unchecked(d.get('if')) for d, _s in bb['parts'])]
        # две вещи одной записи под одним названием пункта («Булава кары» в руке и в сумке) — один пункт
        first = {}
        for x in out:
            first.setdefault(x['name'], x)
        return list(first.values())

    def _on_attack_item(self, v, on_hit, kind):
        """
        Пункт `on_attack` вещи: «Стрела убийства (Стрелы на дракона)» — «+6к10 колющий, по
        существу вида, против которого сделана, спасбросок Телосложения, СЛ 17, при успехе половина
        урона». Каждая часть `on_hit` — по порядку: кости и вид, условие `if`, спасбросок цели
        `strike` (слова `save_words`), режим «(броском)»; части — через «; ». `kind` — вид урона
        строки оружия (для `type: weapon`).
        """
        charges = item_charges(self.refs, v['id'])
        resource = (v['id'], charges) if charges else None
        return {'name': on_hit_name(self.refs, v['id'], v.get('name')),
                'text': '; '.join(self._on_attack_part(x, kind, resource) for x in on_hit),
                'star': False, 'cost': ['on_attack'], 'basic': True, 'from': v['id']}

    def _on_attack_part(self, x, kind, resource=None):
        """
        Часть `on_hit` словами пункта `on_attack` — порядок в `_on_attack_item`; часть с ценой (`spend`, тратит
        `combat use --with <вещь>` после попадания) — цена последней, в единице заряда вещи (`resource` — (id записи,
        `build.resource`), `_spend`), кости за каждую единицу цены (`spend.dice`) — «за 1 <единица>»: «+1к6 силовое
        поле за 1 зар., при попадании, 1–3 зар.».
        """
        st = x.get('strike')
        cost = x.get('spend')
        dice = part(self.refs.records.get, dict(x, dice=spending.hit_dice(x, 1)) if cost else x, of_weapon=kind)
        if cost and cost.get('dice'):
            dice = spending.EACH_UNIT % (dice, self._unit(cost, resource))
        return '+%s, %s%s%s%s' % (dice, self.refs.if_words(x['if']),
                                  ', спасбросок ' + save_words(self.refs, st['save'], dc=st['dc'], half=st.get('half'))
                                  if st else '',
                                  ' (броском)' if x.get('mode') == 'thrown' else '',
                                  ', ' + self._spend(cost, resource=resource) if cost else '')

    def _blade_item(self, x, bb):
        """
        Пункт `on_attack` заговора-клинка — его урон по условию (части `deals` с `if`), текстом
        карточки, не прибавкой: «Громовой клинок» — «2к8 звук (если цель добровольно переместится
        …)», «Клинок зелёного пламени» — «3 огонь (второму существу …)». `bb` — `_fight_props`.
        """
        parts = [(d, s) for d, s in bb['parts'] if unchecked(d.get('if'))]
        return {'name': self.refs.title(x), 'text': spell_line(self.refs.records.get, parts),
                'star': False, 'cost': ['on_attack'], 'basic': True, 'from': x}
