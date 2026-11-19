# -*- coding: utf-8 -*-
"""
Лист героя, блок «По ходу атаки или перемещения» (`features` с `cost: on_attack`, `basic`): кости по условию от
магического оружия (`magic_weapon.on_hit`) и строк умений-оружия (`attack_row.on_hit`), от магических боеприпасов
наготове и урон по условию заговоров-клинков. Строки атаки, которые этот блок продолжает, — `sheet_attacks.py`; отсюда — только
пункты и их название (`on_hit_name`: одно правило на сборку листа и ответ `dm char item`).
"""
from . import spending
from .damage import spell_line, часть
from .gearrow import merged_weapon
from .ifform import unchecked
from .slots import item_charges, place_marks, split_mark
from .abilities import спасброски


def on_hit_name(refs, rid, name):
    """
    Название пункта `on_attack` вещи листа с записью `rid` и названием `name` (без «×N»): заголовок записи,
    когда вещь названа как запись, иначе «<заголовок> (<название>)» — «Убийца драконов (Меч отца)». Пометка
    места и номер правила стопки — не своё название (`split_mark`; номер служебный — снимается всегда):
    «Булава кары (правая рука)», «Булава кары №2» — «Булава кары», «Булава деда №2 (правая рука)» — «Булава
    кары (Булава деда)». Пункты с одним названием сборка сводит в один (`_при_атаке`). Одно правило на сборку
    листа и ответ `dm char item` (движок сводит по нему ключи переименованной вещи).
    """
    title = refs.title(rid)
    plain = name and split_mark(name, place_marks(refs), lambda _p: True)[0]
    return title if plain in (None, '', title) else '%s (%s)' % (title, plain)


class OnHit:
    def _при_атаке(self, клинки=()):
        """
        Пункты блока «По ходу атаки или перемещения» от магического оружия и строк умений-оружия — кости по условию
        (`magic_weapon.on_hit`, `attack_row.on_hit`; слово игрока 21.10.2026: не в строке):
        «Убийца драконов (Меч отца)» — «+3к6 рубящий, цель: драконы»; от заговоров-клинков — урон по
        условию (`_пункт_клинка`). `basic` — в «Умения класса» не идут; `from` — id предмета, умения
        или заклинания: обновление листа пересобирает их, как строки атаки. Вид `weapon` — вид
        урона строки.
        """
        out, стреляют = [], set()
        for v, rec in self._чем_атаковать() + self._оружие_умений():
            магия = self._магия(v, rec)
            w = merged_weapon(rec, магия)
            стреляют.add(w.get('ammo'))
            # строка умения-оружия («Метатель молний») — свои кости по условию
            if (v.get('row') or {}).get('on_hit'):
                out.append(self._пункт_при_атаке(v, v['row']['on_hit'], w.get('damage', {}).get('type')))
            if not (магия or {}).get('on_hit') or rec['build'].get('unarmed'):
                continue
            out.append(self._пункт_при_атаке(v, магия['on_hit'], w.get('damage', {}).get('type')))
        # магические боеприпасы наготове («Стрела убийства») — если есть чем ими стрелять (шаг 8.1ж)
        for v, правка in self._боеприпасы():
            if правка.get('on_hit') and self._основа(v) in стреляют:
                out.append(self._пункт_при_атаке(v, правка['on_hit'], None))
        # заговоры-клинки: урон по условию — только у клинка со строкой (шаг 8.2б-3)
        out += [self._пункт_клинка(x, б) for x, _src, б, _ор in клинки
                if any(unchecked(d.get('if')) for d, _s in б['parts'])]
        # две вещи одной записи под одним названием пункта («Булава кары» в руке и в сумке) — один пункт
        first = {}
        for x in out:
            first.setdefault(x['name'], x)
        return list(first.values())

    def _пункт_при_атаке(self, v, on_hit, вид):
        """
        Пункт `on_attack` вещи: «Стрела убийства (Стрелы на дракона)» — «+6к10 колющий, по
        существу вида, против которого сделана, спасбросок Телосложения, СЛ 17, при успехе половина
        урона». Каждая часть `on_hit` — по порядку: кости и вид, условие `if`, спасбросок цели
        `strike` (слова `спасброски`), режим «(броском)»; части — через «; ». `вид` — вид урона
        строки оружия (для `type: weapon`).
        """
        заряды = item_charges(self.refs, v['id'])
        ресурс = (v['id'], заряды) if заряды else None
        return {'name': on_hit_name(self.refs, v['id'], v.get('name')),
                'text': '; '.join(self._часть_при_атаке(x, вид, ресурс) for x in on_hit),
                'star': False, 'cost': ['on_attack'], 'basic': True, 'from': v['id']}

    def _часть_при_атаке(self, x, вид, ресурс=None):
        """
        Часть `on_hit` словами пункта `on_attack` — порядок в `_пункт_при_атаке`; часть с ценой (`spend`, тратит
        `combat use --with <вещь>` после попадания) — цена последней, в единице заряда вещи (`ресурс` — (id записи,
        `build.resource`), `_затрата`), кости за каждую единицу цены (`spend.dice`) — «за 1 <единица>»: «+1к6 силовое
        поле за 1 зар., при попадании, 1–3 зар.».
        """
        st = x.get('strike')
        цена = x.get('spend')
        кости = часть(self.refs.records.get, dict(x, dice=spending.hit_dice(x, 1)) if цена else x, у_оружия=вид)
        if цена and цена.get('dice'):
            кости = spending.EACH_UNIT % (кости, self._единица(цена, ресурс))
        return '+%s, %s%s%s%s' % (кости, self.refs.if_words(x['if']),
                                  ', спасбросок ' + спасброски(self.refs, st['save'], dc=st['dc'], half=st.get('half'))
                                  if st else '',
                                  ' (броском)' if x.get('mode') == 'thrown' else '',
                                  ', ' + self._затрата(цена, ресурс=ресурс) if цена else '')

    def _пункт_клинка(self, x, б):
        """
        Пункт `on_attack` заговора-клинка — его урон по условию (части `deals` с `if`), текстом
        карточки, не прибавкой: «Громовой клинок» — «2к8 звук (если цель добровольно переместится
        …)», «Клинок зелёного пламени» — «3 огонь (второму существу …)». `б` — `_боевое`.
        """
        части = [(d, s) for d, s in б['parts'] if unchecked(d.get('if'))]
        return {'name': self.refs.title(x), 'text': spell_line(self.refs.records.get, части),
                'star': False, 'cost': ['on_attack'], 'basic': True, 'from': x}
