# -*- coding: utf-8 -*-
"""
Лист героя: окна чисел (`hint`). Число в листе — полное; окно у числа (стол — значком ⓘ, `dm sheet` — строкой)
говорит, из чего оно: основа и строка на источник («основа +7», «+2 — Указка»). Прибавок нет — окна нет. Только то,
что действует всегда и без условия: что включается на время, в числа не входит.

Окна: «СЛ спасброска» и «Атака заклинанием» «Заклинательства», строка заклинаний особенности и строки
заговоров-атак — бонусы вещей к заклинаниям (`build.spell_bonus`, `_from_items`), у атаки — и укрытие, которое атаки
заклинанием игнорируют (`build.cover_ignore`, `_cover_ignore_lines`; поле листа для боя — `coverIgnore`,
`_cover_ignore_rows`); строка оружия и заговора-клинка —
бонус магического оружия (`magic_weapon.bonus`) и прибавки вещей и умений (`build.weapon_bonus`: «Наручи стрельбы из
лука», «Дуэлянт»); «Инициатива» — `build.initiative` («Бдительный»); пассивные — `build.passive` («Внимательный»);
к проверкам — половина мастерства без владения (`half_proficiency`) и бонусы ко всем проверкам (`build.check_bonus`);
к спасброскам — бонусы ко всем (`build.save_bonus`). В окне блока, кроме чисел, — что герой может включить на время
(`_can_include`: «Ярость»): строка подписана сама и в числа не входит.
"""
from .abilities import INITIATIVE_ABILITY, ability_captions
from .common import signed
from .refs import costs
from .refcosts import cost_words
from .sheet_attacks import ONE_HAND, mode_kinds, proficiency_bonus
from .sheet_html import name_html

# Код вида атаки «атака заклинанием» (`build.cover_ignore.from`, код движка `source.SPELL_ATTACK`): окно числа
# «Атака заклинанием» называет укрытие, которое такие атаки игнорируют.
SPELL_ATTACK = 'spell_attack'

# Правило пассивных проверок (PHB, гл. 7): основа — `build.passive_base` этой записи.
PASSIVE_RULE = 'skill.passive'


def contribution(n, name, to_what=''):
    """Строка окна на источник: «+2 — Указка», «+1 ко всем — Камень удачи», «+1 к атаке и урону — Оружие, +1»;
    название (вещи листа, записи) — полем показа (`name_html`)."""
    return '%s%s — %s' % (signed(n), ' ' + to_what if to_what else '', name_html(name))


class NumberWindows:
    def _spells_window(self, num, field, class_, display=str):
        """
        Поле окна числа заклинаний: {'hint': [основа, строка на вещь]} — когда в числе `num` бонусы вещей к
        заклинаниям класса `class_` (`field`: `attack` или `dc_bonus`); `display` — как писать основу (СЛ — числом,
        атаку — со знаком). У атаки — и укрытие, которое атаки заклинанием игнорируют (`_cover_ignore_lines`). Без
        вещей и укрытия — пусто.
        """
        items = self._from_items(field, class_)
        cover = self._cover_ignore_lines(SPELL_ATTACK) if field == 'attack' else []
        if not (items or cover):
            return {}
        return {'hint': (['основа %s' % display(num - sum(n for n, _name in items))] if items else [])
                + [contribution(n, name) for n, name in items] + cover}

    def _spell_row_window(self, dc, attack, class_):
        """
        Поле окна строки заклинаний особенности («Дьявольское наследие (тифлинг) — ХАР +0, СЛ 11, атака +5»): основа
        обоих чисел и строка на вещь — «+2 к атаке — Указка»; укрытие, которое атаки заклинанием игнорируют
        (`_cover_ignore_lines`); без бонусов вещей и укрытия — пусто.
        """
        dc_bonuses, attack_bonus = self._from_items('dc_bonus', class_), self._from_items('attack', class_)
        cover = self._cover_ignore_lines(SPELL_ATTACK)
        if not (dc_bonuses or attack_bonus or cover):
            return {}
        base_text = ['основа — СЛ %d, атака %s' % (dc - sum(n for n, _i in dc_bonuses), signed(attack - sum(n for n, _i in attack_bonus)))] \
            if dc_bonuses or attack_bonus else []
        return {'hint': base_text + [contribution(n, name, 'к СЛ') for n, name in dc_bonuses]
                + [contribution(n, name, 'к атаке') for n, name in attack_bonus] + cover}

    def _cover_ignore_rows(self):
        """
        Поле листа `coverIgnore` — укрытие, которое атаки героя игнорируют (`build.cover_ignore` умений, черт и
        действующих вещей, `granted`), для боя (`engine/dmlib/commands/coverignore.py`): [{`of` — откуда (имя вещи в
        листе, название записи), `from` — вид атаки (все коды), `cover` — id степеней `cover.rules`}] по порядку, без
        повторов (две копии одной вещи — одна строка).
        """
        out = []
        for name, rule in self._granted('cover_ignore'):
            row = {'of': name, 'from': list(rule['from']), 'cover': list(rule['cover'])}
            if row not in out:
                out.append(row)
        return out

    def _cover_ignore_words(self, kind, shown=True):
        """
        Укрытие, которое атаки вида `kind` (код `from`: `spell_attack`, `ranged_weapon_attack`) игнорируют, словами —
        [«половинное не мешает — Указка»]: степени — подписями формы `build.cover_ignore`, прочие коды вида — в скобках
        («половинное и три четверти не мешают (дальнобойная атака) — Меткие заклинания»); `shown` — сам `kind` место уже
        называет (окно «Атаки заклинанием»), иначе и он в скобках.
        """
        out = []
        for row in self._cover_ignore_rows():
            if kind not in row['from']:
                continue
            cover = ' и '.join(self.refs.label('cover_ignore', ['cover'], x) for x in row['cover'])
            more = [self.refs.label('cover_ignore', ['from'], x) for x in row['from'] if x != kind or not shown]
            out.append('%s не %s%s — %s' % (cover, 'мешает' if len(row['cover']) == 1 else 'мешают',
                                             ' (%s)' % ', '.join(more) if more else '', name_html(row['of'])))
        return out

    def _cover_ignore_lines(self, kind):
        """Строки окна об укрытии, которое атаки вида `kind` игнорируют (`_cover_ignore_words`): «укрытие половинное не
        мешает — Указка»."""
        return ['укрытие ' + x for x in self._cover_ignore_words(kind)]

    def _all_window(self, bonus_rows):
        """Строки окна бонусов ко всем проверкам или спасброскам ([(число, название)]): «+1 ко всем — Камень удачи»;
        бонус в ноль (у «Души изобретения» нет настроенных вещей) окну не нужен."""
        return [contribution(n, name, 'ко всем') for n, name in bonus_rows if n]

    def _halves(self, pb, only=None):
        """
        [(число, строка окна)] половины мастерства к проверкам без владения (`half_proficiency`): «+1 к проверкам без
        владения — Мастер на все руки», «+2 к проверкам СИЛ, ЛОВ, ТЕЛ без владения — Выдающийся атлет». Источников
        несколько — у характеристики идёт больший (`_half_proficiency`), при равных — первый по порядку; строка — только за
        то, что источник дал. `only` — одна характеристика (инициатива, пассивная): «+1 половина мастерства — …».
        """
        half_pb, taken_, out = self._half_proficiency(pb), set(), []
        captions = ability_captions(self.refs)
        for rid, x in self.granted.get('half_proficiency', []):
            n = self._half(x, pb)
            own = [a for a in x['abilities'] if (only is None or a == only) and a not in taken_ and half_pb.get(a) == n]
            if not (n and own):
                continue
            taken_.update(own)
            if only:
                to_what = 'половина мастерства'
            elif len(own) == len(captions):
                to_what = 'к проверкам без владения'
            else:
                to_what = 'к проверкам %s без владения' % ', '.join(captions[a] for a in own)
            out.append((n, contribution(n, self.refs.title(rid), to_what)))
        return out

    def _can_include(self, superseded, roll_kind):
        """
        Строки окна блока о том, что герой может включить на время (`_standing_mech` с `temporary`: срок `until`
        или `duration`), — преимущество и помеха его `rolls` броска `roll_kind` (`save` или `check`) на себя: «Можно
        включить: преимущество СИЛ — Ярость (бонусное действие)»; к чему — навык правила (он первым, как у постоянных
        пометок `_rolls`), его характеристики или ничего (ко всем). Строка целиком, с подписью: и в окне стола, и в
        строке `dm sheet` читается сама.
        """
        captions, out = ability_captions(self.refs), []
        for _rid, name, m in self._standing_mech(superseded, temporary=True):
            cost_text = cost_words(costs(m), lambda key, value: self.refs.label('cost', [key], value, field='mech'),
                                 sep=', ')
            for r in m.get('rolls') or []:
                if r.get('roll') != roll_kind or r.get('whose') != 'self' \
                        or r.get('effect') not in ('advantage', 'disadvantage'):
                    continue
                to_what = self.refs.short(r['skill']) if r.get('skill') \
                    else ', '.join(captions[a] for a in r['ability']) if r.get('ability') else ''
                out.append('Можно включить: %s%s — %s%s%s' % (
                    'преимущество' if r['effect'] == 'advantage' else 'помеха', ' ' + to_what if to_what else '',
                    name, ' (%s)' % cost_text if cost_text else '',
                    ', ' + self.refs.if_words(r['if']) if r.get('if') else ''))
        return out

    def _checks_window(self, pb, checks, superseded):
        """
        Окно блока «Характеристики и навыки» (`checksHint`, на столе — «Проверки»): прибавки к проверкам — половина
        мастерства без владения и бонусы ко всем проверкам, — и что герой может включить на время (`_can_include`:
        «Ярость» — преимущество СИЛ).
        """
        return [s for _n, s in self._halves(pb)] + self._all_window(checks[1]) + self._can_include(superseded, 'check')

    def _check_bonus_parts(self, pb, a, is_proficient, checks):
        """[(число, строка окна)] прибавок к проверке характеристики `a` сверх модификатора и мастерства: половина
        мастерства (только без владения, `is_proficient`) и бонусы ко всем проверкам (`_check_bonuses`)."""
        return ([] if is_proficient else self._halves(pb, a)) + [(n, contribution(n, name, 'ко всем')) for n, name in checks[1] if n]

    @staticmethod
    def _sum_window(base_text, bonuses):
        """Окно числа из основы и прибавок [(число, строка)]: строка основы и строки прибавок; прибавок нет — пусто."""
        return [base_text] + [s for _n, s in bonuses] if bonuses else []

    def _initiative_window(self, modifier, pb, checks):
        """
        Окно плитки «Инициатива»: основа — модификатор Ловкости, прибавки умений (`initiative_bonuses`: «Бдительный»
        +5), половина мастерства к проверке Ловкости, бонусы ко всем проверкам; прибавок нет — пусто.
        """
        bonuses = [(n, contribution(n, self.refs.title(rid))) for rid, n in self.initiative_bonuses(modifier, pb) if n]
        bonuses += self._check_bonus_parts(pb, INITIATIVE_ABILITY, False, checks)
        return self._sum_window('основа %s' % signed(modifier[INITIATIVE_ABILITY]), bonuses)

    def _passive_base(self):
        """Основа пассивного значения — `build.passive_base` правила `PASSIVE_RULE` (PHB: 10); нет — `RefError`. Одно
        число у пассивных листа (`_sheet_skills`) и их окна (`_passive_window`)."""
        return self.refs.field(PASSIVE_RULE, 'build.passive_base')

    def _passive_window(self, skill, passive, pb, checks):
        """
        Окно пассивного значения навыка `skill` (`passive` — его число): основа — основа правила (`_passive_base`)
        + навык без прибавок, прибавки
        умений (`build.passive`: «Внимательный» +5), половина мастерства (навык без владения) и бонусы ко всем
        проверкам; прибавок нет — пусто.
        """
        bonuses = [(n, contribution(n, self.refs.title(rid))) for rid, (k, n) in self.granted.get('passive', []) if k == skill and n]
        bonuses += self._check_bonus_parts(pb, self.refs.records[skill]['ability'],
                                            skill in self.proficiencies['skills'], checks)
        return self._sum_window('основа %d (%d + навык)' % (passive - sum(n for n, _s in bonuses),
                                                             self._passive_base()), bonuses)

    def _weapon_window(self, wpn, pb):
        """
        Поле окна строки оружия: {'hint': [основа, строка на источник]} — когда в атаке и уроне есть прибавки сверх
        характеристики и мастерства: бонус магического оружия (у безоружного удара — предмета, что его правит:
        «Демонический доспех») и прибавки умений и вещей (`weapon_bonus`: «Боевой стиль: Стрельба», «Наручи стрельбы
        из лука»), что идут в основном режиме. Основа — props «Атака» и «Урон» без прибавок: у «Двумя руками» и
        «Метнуть» свои прибавки умений, потому и сказано, что это основная строка. Кости сверх в окно не идут: они
        видны в уроне. Прибавок нет — пусто.
        """
        plus = (wpn.magic or {}).get('bonus') or 0
        kinds = mode_kinds(ONE_HAND, wpn.ranged, wpn.thrown, wpn.one_handed, wpn.two_handed)
        lines = []
        if plus:
            whose_item = self._unarmed_item() if wpn.unarmed else wpn.v['id']
            lines.append(contribution(plus, self.refs.title(whose_item), 'к атаке и урону' if wpn.d else 'к атаке'))
        for rid, wb in wpn.bonuses:
            aa, uu, _beyond = self._mode_bonuses([(rid, wb)], kinds, bool(plus))
            uu = uu if wpn.d else 0
            if aa and aa == uu:
                lines.append(contribution(aa, self.refs.title(rid), 'к атаке и урону'))
            elif aa or uu:
                lines.append('%s — %s' % (', '.join('%s к %s' % (signed(n), what) for n, what in ((aa, 'атаке'), (uu, 'урону'))
                                                     if n), self.refs.title(rid)))
        if not lines:
            return {}
        base_text = 'основная строка без прибавок — атака %s' % signed(proficiency_bonus(wpn.is_proficient, pb) + wpn.ab_mod)
        return {'hint': [base_text + (', к урону %s' % signed(wpn.ab_mod) if wpn.d else '')] + lines}
