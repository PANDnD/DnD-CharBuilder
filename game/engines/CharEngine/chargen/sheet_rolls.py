# -*- coding: utf-8 -*-
"""
Лист героя: пометки на броски (`mech.rolls`: по месту листа и по строке оружия), бонусы ко всем проверкам и
спасброскам (`build.check_bonus`, `build.save_bonus`) и ауры носителя. Примесь `Builder`, данные у неё общие.
"""
from .common import at_level, word
from .damage import KINDS
from .ifform import unchecked
from .sheet import (ATTACK_ABILITY_CHECKED, CRIT_EXTRA, DICE_FORMS, EXPERTISE, FLOOR_EFFECTS, MONK_WEAPON_CHECKED,
                    OWN_ROW_CHECKED, PROFICIENT_CHECKED)


MARK_EFFECTS = ('advantage', 'disadvantage') + FLOOR_EFFECTS
# Пометки проверок сверх общих: отмена помехи по причине (`no_disadvantage`, `cause`: «Аспект зверя: Орёл» — тусклый
# свет); у атак её нет («Дикие чувства» решает бой); компетентность по условию.
CHECK_MARK_EFFECTS = MARK_EFFECTS + ('no_disadvantage', EXPERTISE)
# Пометки, что ставятся по строке оружия (`sheet_weapon_marks._own_row_marks`), — {бросок: эффекты}: свой урон — по
# режиму (переброс малых костей «Сражение большим оружием», число — `up_to`; кости только крита «Свирепые атаки», число
# — `count` на уровне героя), своя атака — по оружию (переброс промаха «Безошибочная точность», только монашеским
# оружием — `MONK_WEAPON_CHECKED`). По строке ставится и ▲▼ атаки с условием «атакой этой характеристикой»
# (`ATTACK_ABILITY_CHECKED`: доспех без владения — Силой или Ловкостью) и «своей строкой» записи (`OWN_ROW_CHECKED`:
# «Меч мести» — помеха другим оружием).
ROW_MARK_EFFECTS = {'damage': ('reroll_below', CRIT_EXTRA), 'attack': ('reroll',)}
ROW_CHECKED = dict(MONK_WEAPON_CHECKED, **ATTACK_ABILITY_CHECKED, **OWN_ROW_CHECKED)
# Ключи правила, которые пометка строки несёт бою: граница кости, режим, когда, сколько раз.
ROW_MARK_KEYS = ('up_to', 'mode', 'when', 'times')



class SheetRolls:
    def _rolls(self, superseded, val):
        """
        Постоянные пометки героя на свои броски (`mech.rolls`) — по месту в листе:
        {'skill': {навык: [пометка]}, 'save' и 'check': {характеристика: [пометка]}, 'attack',
        'initiative', 'saves' и 'proficient': [пометка], 'skill_proficient' и 'check_proficient': {навык и характеристика:
        [пометка]}, 'block': {строка DEFENSES: [(условие, название)]}, 'check_all': [пометка] — проверки любой
        характеристики, 'row': [пометка строки оружия]}.
        Пометка — {'effect', 'text': «условие (название)»}, с условием (`if`) ещё
        `conditional: True`: стол рисует её пиктограммой с подсказкой, безусловную —
        закрашенной, условную — контуром. Проверка с навыком (`skill`) — у навыка, с
        характеристикой — у характеристики и у всех её навыков (`_sheet_skills`), проверки Ловкости — и у плитки
        «Инициатива» (`_sheet_board`); спасбросок с
        характеристикой — у её спасброска;
        атака — у строк атак; инициатива — у плитки «Инициатива» («Дикий инстинкт»).
        Спасбросок без характеристики — у заголовка блока «Спасброски» («от яда»), проверка
        без навыка и характеристики — строкой блока «Устойчивость и уязвимости» («для создания
        подделки») и пометкой в 'check_all' — у плитки «Инициатива» (инициатива — проверка Ловкости, условная — как
        условная). Нижняя граница проверки (`_roll_floor`) — пометка с `min`; с владением (`if.proficient`, решает
        сборка) — в 'proficient': у навыков с владением и у инструментов (`_sheet_skills`, `_sheet_spells`); с
        владением и навыком или характеристикой — в 'skill_proficient' и 'check_proficient': только у навыков с
        владением. Компетентность по условию (`EXPERTISE`) — тем же путём, прибавку ей кладёт `_sheet_skills`.
        Пометки, что ставятся по строке оружия (`ROW_MARK_EFFECTS`, атака с `if.attack_ability`; `_row_mark`), —
        в 'row'. У проверки ещё отмена
        помехи (`CHECK_MARK_EFFECTS`): «Помехи от тусклого света нет (Аспект зверя: Орёл)» — у навыка.
        """
        out = {'skill': {}, 'save': {}, 'check': {}, 'attack': [], 'initiative': [], 'saves': [], 'block': {},
               'proficient': [], 'skill_proficient': {}, 'check_proficient': {}, 'row': [], 'check_all': []}
        for rid, name, m in self._standing_mech(superseded):
            for r in m.get('rolls') or []:
                roll_kind = r.get('roll')
                per_row = set(r.get('if') or {}) & {'attack_ability', *OWN_ROW_CHECKED}
                if r.get('whose') == 'self' and (r.get('effect') in ROW_MARK_EFFECTS.get(roll_kind, ())
                                                 or roll_kind == 'attack' and r.get('effect') in MARK_EFFECTS
                                                 and per_row):
                    out['row'].append(self._row_mark(r, name, rid))
                    continue
                usable = CHECK_MARK_EFFECTS if roll_kind == 'check' else MARK_EFFECTS
                if r.get('whose') != 'self' or r.get('effect') not in usable \
                        or roll_kind not in ('attack', 'initiative', 'save', 'check'):
                    continue
                condition = unchecked(r.get('if'), PROFICIENT_CHECKED if roll_kind == 'check' else None)
                # «с владением» решает сборка, и только у проверки (место — навыки и инструменты с владением): у
                # прочих бросков признак остаётся в тексте условием; в тексте — только то, что решает мастер
                with_proficiency = roll_kind == 'check' and (r.get('if') or {}).get('proficient')
                mark = {'effect': r['effect'],
                           'text': '%s (%s)' % (self.refs.if_words(condition), name) if condition else name}
                if r['effect'] == 'no_disadvantage':
                    mark['text'] = 'Помехи %s нет (%s)' % (
                        self.refs.label('rolls', ['cause'], r.get('cause'), field='mech'), mark['text'])
                if condition:
                    mark['conditional'] = True
                if r['effect'] in FLOOR_EFFECTS:
                    mark['min'] = self._roll_floor(r, val)
                if roll_kind in ('attack', 'initiative'):
                    out[roll_kind].append(mark)
                elif roll_kind == 'check' and r.get('skill'):
                    out['skill_proficient' if with_proficiency else 'skill'].setdefault(r['skill'], []).append(mark)
                elif r.get('ability'):
                    for a in r['ability']:
                        out['check_proficient' if with_proficiency else roll_kind].setdefault(a, []).append(mark)
                elif roll_kind == 'save':
                    out['saves'].append(mark)
                elif (r.get('if') or {}).get('proficient'):
                    out['proficient'].append(mark)
                else:
                    out['block'].setdefault('check_' + r['effect'], []).append(
                        (self.refs.if_words(r['if']) if r.get('if') else 'все', name))
                    # проверка любой характеристики — и инициатива (проверка Ловкости): пометкой у плитки
                    out['check_all'].append(mark)
        return out

    def _row_mark(self, r, name, rid):
        """
        Пометка, что ставится по строке оружия (`ROW_MARK_EFFECTS`: «Сражение большим оружием», «Безошибочная точность»;
        атака с `if.attack_ability`: «Доспех без владения») — {'roll', 'effect', 'name', 'text'} и ключи правила для боя
        (`ROW_MARK_KEYS`). Признаки строки (`ROW_CHECKED`) решает строка — `monk_weapon: True`, `attack_ability`: [коды],
        `own_row` с id записи-владельца `rid` (`of`), `sheet_weapon_marks._own_row_marks`; прочее условие — бою
        (`if`: «в свой ход») и в тексте с `conditional`, как у прочих пометок. У костей только крита (`CRIT_EXTRA`) —
        `count`: число костей на уровне класса записи (`levels`, иначе `count` правила, иначе одна).
        """
        condition = unchecked(r.get('if'), ROW_CHECKED)
        mark = dict({k: r[k] for k in ROW_MARK_KEYS if r.get(k) is not None},
                       roll=r['roll'], effect=r['effect'], name=name,
                       text='%s (%s)' % (self.refs.if_words(condition), name) if condition else name)
        if r['effect'] == CRIT_EXTRA:
            mark['count'] = self.crit_count(r, rid)
        if (r.get('if') or {}).get('monk_weapon'):
            mark['monk_weapon'] = True
        if (r.get('if') or {}).get('attack_ability'):
            mark['attack_ability'] = list(r['if']['attack_ability'])
        if 'own_row' in (r.get('if') or {}):
            mark['own_row'], mark['of'] = r['if']['own_row'], rid
        if condition:
            mark['if'] = condition
            mark['conditional'] = True
        return mark

    def crit_count(self, r, rid):
        """
        Число костей только крита правила `r` (`CRIT_EXTRA`) записи `rid` на уровне класса записи (`sheet_axis_level`):
        `levels`, иначе `count` правила, иначе одна. Одно число у пометки строки оружия (`_row_mark`) и подписи умения
        (`crit_labels`).
        """
        return at_level(r.get('levels'), self.sheet_axis_level(rid)).get('count') or r.get('count') or 1

    def crit_labels(self, rid):
        """
        Подписи костей только крита записи `rid` (`mech.rolls`, `CRIT_EXTRA`) у названия умения (`sheet_dice._with_die`):
        «+2 кости на крите» («Сильный критический удар»); условие сверх атаки оружием-предметом —
        через тире: вид урона — «+1 кость на крите — колющий урон» («Пронзатель»), прочее — словами формы `if`.
        """
        out = []
        for r in ((self.refs.records.get(rid) or {}).get('mech') or {}).get('rolls') or []:
            if r.get('effect') != CRIT_EXTRA or r.get('whose') != 'self':
                continue
            n = self.crit_count(r, rid)
            cond = dict(r.get('if') or {})
            cond['from'] = [x for x in cond.get('from') or [] if x != 'item_weapon_attack']
            cond = {k: v for k, v in cond.items() if v}
            # только вид урона — его подписью: «колющий урон»; прочее условие — словами формы `if`
            kinds = (self.refs.records.get(KINDS) or {}).get('values') or {}
            only_kinds = list(cond) == ['from'] and all(x in kinds for x in cond['from'])
            said = ('%s урон' % ', '.join(kinds[x] for x in cond['from']) if only_kinds
                    else self.refs.if_words(cond) if cond else '')
            # режим («рукопашной атакой») — не здесь: его говорит текст умения и пометка строки оружия
            out.append('+%d %s на крите%s' % (n, word(n, DICE_FORMS), ' — %s' % said if said else ''))
        return out

    @staticmethod
    def _roll_floor(r, val):
        """Число нижней границы проверки: `d20_min` — `min` записи, `total_min` — значение характеристики героя."""
        return r['min'] if r['effect'] == 'd20_min' else val[r['ability'][0]]

    def _bonus_rows(self, field, superseded, modifier):
        """
        Бонусы ко всем броскам одного вида от постоянной механики героя — [(число, название)]:
        `save_bonus` ко всем спасброскам («Аура защиты»: модификатор Харизмы, не меньше +1),
        `check_bonus` ко всем проверкам характеристик («Камень удачи»: +1). Число — модификатор
        характеристики или число записи и за каждый настроенный предмет («Душа изобретения»).
        """
        out = []
        for rid, name, _m in self._standing_mech(superseded):
            sb = self.refs.build(rid).get(field)
            if sb:
                out.append((self._bonus_value(sb, modifier, rid), name))
        return out

    def _bonus_value(self, sb, modifier, rid):
        """Число бонуса записи `rid` (`save_bonus`, `check_bonus`) — одно место для чисел листа и ауры
        союзникам (`_aura`)."""
        return (self._number(sb, modifier, 0, rid) if set(sb) & {'ability', 'base'} else 0) \
            + sb.get('per_attuned', 0) * self._attunement()['used']

    def _aura(self, rid, modifier):
        """
        Аура умения (`build.aura`) у строки листа — {'feet': радиус на уровне класса записи,
        'saveBonus': бонус к спасброскам союзникам, если у записи есть `save_bonus`}; без ауры
        или ниже первого уровня радиуса — None. Бой движка берёт её в `combat save` союзника.
        """
        b = self.refs.build(rid)
        feet = at_level((b.get('aura') or {}).get('levels'), self.sheet_axis_level(rid)).get('feet')
        if not feet:
            return None
        aura = {'feet': feet}
        if b.get('save_bonus'):
            aura['saveBonus'] = self._bonus_value(b['save_bonus'], modifier, rid)
        return aura
