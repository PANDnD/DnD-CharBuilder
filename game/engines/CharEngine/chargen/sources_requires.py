# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: требования черт и выборов (`_выполнено`), проверка условий,
компетентности и оружия на выбор, владение.
"""
from .sources import КОМПЕТЕНТНОСТЬ


class SourceRequires:
    def _нельзя(self, fid, ур):
        """
        Почему черту не взять на уровне `ур`, или None. Требование (`requires`) — без
        того, что даёт сама черта; характеристик ещё нет — их не проверить.
        """
        rec, b = self.refs.records.get(fid) or {}, self.refs.build(fid)
        if b.get('unsupported'):
            return 'пока нельзя: ' + b['unsupported']
        if not self._выполнено(b.get('requires') or {}, fid, ур):
            return 'требование — %s' % (rec.get('prereq') or 'не выполнено')
        return None

    def _выполнено(self, req, fid, ур):
        """
        Выполнено ли требование `req` черты `fid` (или условие настройки предмета — `_условие_настройки`)
        на уровне героя `ур`: все ключи вместе, характеристики — все названные (`_ability_faults`), `any` — хотя бы одно
        требование из списка («Безумное проклятие»: «Сглаз» или умение-проклятие; «Ритуальный заклинатель»: Интеллект
        или Мудрость). Уровень класса (`class_level`) — класса записи `fid` на этом уровне
        героя (`axis_level`).
        """
        # требование записи класса (воззвания) — только герою этого класса к уровню `ур`: «Адепт таинств»
        # волшебнику даёт лишь воззвания без требований
        чей = (self.refs.records.get(fid) or {}).get('class')
        if req and чей and чей not in self.hero_classes(ур):
            return False
        if self._ability_faults(req.get('abilities'), fid, ур):
            return False
        for вид in ('armor', 'weapons'):
            for x in req.get(вид) or []:
                if not self._владел(вид, x, fid, ур):
                    return False
        заклинатель = any(с <= ур for _r, _sc, с in self.колдовство)
        if req.get('spellcasting') and not заклинатель:
            return False
        # «хотя бы одно заклинание» («Боевой заклинатель»): заклинательство класса или заклинание,
        # известное не позже уровня `ур` от другого источника — расы (тифлинг-воин), черты, умения;
        # своим заговором запись требование не выполняет («Меткие заклинания»), заклинанием вещи — тоже: вещь
        # заклинателем не делает (`item_spells`)
        if req.get('casts_spell') and not заклинатель and not any(
                v['from'] != fid and v['from'] not in self.item_spells and v['level'] <= ур
                for vs in self.известные.values() for v in vs):
            return False
        # раса или разновидность героя («Магия свирфнеблинов» — глубинному гному)
        if req.get('race') and not {self.r.get('race'), self.r.get('subrace')} & set(req['race']):
            return False
        # размер героя («Низкорослое проворство»: дварф или Маленькая раса — через `any`)
        if req.get('size') and self.size not in req['size']:
            return False
        # класс героя («требуется настройка бардом») — любой из его классов на этом уровне
        if req.get('class') and not set(self.hero_classes(ур)) & set(req['class']):
            return False
        # мировоззрение героя; не указано — не знает, не «нет» (не из справочника — ошибка
        # сборки, `_сверка_идеала`); `text` — проверяет мастер, здесь не проверяется. Мировоззрение — только
        # требованию с ним: `_мировоззрение` просматривает справочник, а проверок требований в сборке тысячи
        if req.get('alignment') and (мир := self._мировоззрение()) and мир not in req['alignment']:
            return False
        # воззвания: уровень класса, умение (договор), известное заклинание — полученные не
        # позже уровня выбора: договор 3 уровня не открывает воззвание, взятое на 2-м
        if req.get('class_level') and self.axis_level(fid, ур) < req['class_level']:
            return False
        if req.get('feature') and not any(u[0] == req['feature'] and u[4] <= ур for u in self.умения):
            return False
        # известное заклинание — по самому раннему из источников; заклинание вещи героем не известно (`item_spells`)
        if req.get('spell') and min((v['level'] for v in self.известные.get(req['spell']) or []
                                     if v['from'] not in self.item_spells), default=ур + 1) > ур:
            return False
        return not req.get('any') or any(self._выполнено(x, fid, ур) for x in req['any'])

    def _ability_faults(self, abilities, fid, level):
        """
        Невыполненные характеристики требования `abilities` ({характеристика: не ниже}: все названные) на уровне героя
        `level` — значение рецепта с прибавками журнала не позже этого уровня, кроме прибавок самой записи `fid`; вещи
        не в счёт. → [(характеристика, нужно, есть)]; характеристик в рецепте нет — проверить нечем, пусто.
        """
        if not abilities or self.база is None:
            return []
        out = []
        for a, need in abilities.items():
            have = self._ability_value(a, fid, level)
            if have < need:
                out.append((a, need, have))
        return out

    def _ability_value(self, a, fid, level):
        """
        Значение характеристики `a` для требования на уровне героя `level`: рецепт с прибавками журнала не позже этого
        уровня, кроме прибавок записи `fid`; вещи не в счёт. Характеристики в рецепте должны быть (`база`).
        """
        return self.база[a] + sum(n for l, src, aa, n in self.журнал if aa == a and l <= level and src != fid)

    def _владел(self, вид, x, fid, ур):
        """
        Владел ли герой `x` к уровню `ур` — не от самой черты `fid`. Вещь — ею или её категорией
        (`Refs.proficiency_ids`: воину с воинским оружием хватает для «Длинного меча»). Категория
        оружия в требовании (`requires.weapons`: «Воинское рукопашное оружие») — ещё и любым её
        оружием (`Refs.expand`): эльфу-волшебнику с длинным мечом хватает для «Посвящённого в
        боевое искусство». Только требованию: в строке атаки владение категорией — вся категория.
        """
        ids = self.refs.proficiency_ids(x)
        if вид == 'weapons':
            ids += [y for y in self.refs.expand('equipment', [x]) if y not in ids]
        return any(src != fid and l <= ур for y in ids for src, l in self.откуда_ур.get((вид, y), []))

    def _проверить_требования(self):
        for о, ур in self.требования:
            for o in о['options']:
                why = self._нельзя(o['id'], ур)
                if why:
                    o['unavailable'] = why
            for x in о['value'] if isinstance(о['value'], list) else []:
                why = next((o.get('unavailable') for o in о['options'] if o['id'] == x), None)
                if why:
                    self.ошибки.append('%s: «%s» — %s' % (о['path'], x, why))
            # Умения на выбор (воззвания) — недоступных не показывать (слово игрока); черты —
            # с причиной. Выбранное недоступное остаётся — с ошибкой выше.
            if о['kind'] == 'classes':
                взято = о['value'] if isinstance(о['value'], list) else []
                о['options'] = [o for o in о['options'] if not o.get('unavailable') or o['id'] in взято]

    def _проверить_условия(self):
        """
        Варианты по условию (`options_if`) — по итогу сборки, на нынешнем уровне героя (`hero_level`; выбор
        в игре действует сейчас: договор взят на 3, воззвание — на 5). Условие не выполнено —
        вариантов группы нет (как недоступных воззваний), выбранный из них — ошибка с подсказкой
        (слово игрока 22.10.2026).
        """
        ключи = self._ключи_выбора()
        for о, rid, группы, основа in self.условия:
            взято = о['value'] if isinstance(о['value'], list) else []
            # вариант, который есть и без условия, не скрывается
            без_условия = {x for k in self.виды(основа) for x in self.refs.expand(ключи[k], основа[k])}
            for группа in группы:
                req = группа.get('requires') or {}
                if self._выполнено(req, rid, self.hero_level()):
                    continue
                нет = {x for k, v in группа.items() if k != 'requires'
                       for x in self.refs.expand(ключи[k], v)} - без_условия
                о['options'] = [o for o in о['options'] if o['id'] not in нет or o['id'] in взято]
                нужно = ('нужно «%s»' % self.refs.title(req['feature']) if req.get('feature')
                         else 'требование не выполнено')
                for x in взято:
                    if x in нет:
                        self.ошибки.append('%s: «%s» — %s: выбери другое (в конструкторе или `dm char pick`)'
                                           % (о['title'] or о['path'], self.refs.title(x), нужно))

    @staticmethod
    def _компетентность(ch):
        """Выбор компетентности: в навыках (`expertise`) и (или) инструментах (`expertise_tools`)."""
        return any(k in ch for k in КОМПЕТЕНТНОСТЬ)

    def _проверить_компетентность(self):
        """
        Компетентность — только в том, чем герой владеет (навык или инструмент — по ключу
        варианта): прочее из вариантов убирается.
        """
        for о in self.компетентность:
            есть = {o['id'] for o in о['options'] if o['id'] in self.владения[КОМПЕТЕНТНОСТЬ[o['ref']]]}
            о['options'] = [o for o in о['options'] if o['id'] in есть]
            if not isinstance(о['value'], list) or len(о['value']) != о['pick']:
                continue
            чужие = [x for x in о['value'] if x not in есть]
            if чужие:
                self.ошибки.append('%s: компетентность — только во владении, а «%s» нет'
                                   % (о['path'], '», «'.join(self.refs.title(x) for x in чужие)))
            else:
                for x in о['value']:
                    self._дать('expertise', о['source'], x)

    def _проверить_оружие_на_выбор(self):
        """
        Выбор оружия расы считается до класса: в конце из вариантов убирается оружие, которым
        герой владеет от другого источника (и категорией). Не осталось ни одного — выбора нет
        (ни в открытых, ни среди всех), заметка. Ответ рецепта, который теперь лишний, —
        заметка, не ошибка: верен был, когда делался, и вреда от него нет. Выбор из известного
        (`known_weapons: only`) — наоборот, `_только_известное`.
        """
        def есть_без(x, свой):
            return any(rid != свой for k in self.refs.proficiency_ids(x)
                       for rid in self.откуда.get(('weapons', k), []))

        for о in self.оружие_на_выбор:
            if о.get('known_weapons') == 'only':
                self._только_известное(о)
                continue
            о['options'] = [o for o in о['options'] if not есть_без(o['id'], о['source'])]
            имя = о['title'] or о['path']
            if not о['options']:
                self.все = [x for x in self.все if x is not о]
                self.открыто = [x for x in self.открыто if x is not о]
                self.заметки.append('%s: выбирать не из чего, всё уже есть' % имя)
                continue
            лишнее = [x for x in (о['value'] if isinstance(о['value'], list) else [])
                      if есть_без(x, о['source'])]
            if лишнее:
                self.заметки.append('%s: «%s» есть и без этого выбора — его можно поменять'
                                    % (имя, '», «'.join(self.refs.title(x) for x in лишнее)))

    def _только_известное(self, о):
        """
        Выбор из известного (`known_weapons: only`: оружие «Проклятого воителя») — по итогу
        сборки: в вариантах только оружие, которым герой владеет (и категорией); не осталось ни
        одного — выбора нет (ни в открытых, ни среди всех), заметка, как у `_проверить_оружие_на_выбор`;
        выбранное без владения — ошибка с подсказкой `dm char pick`.
        """
        о['options'] = [o for o in о['options'] if self._владеет('weapons', o['id'])]
        if not о['options']:
            self.все = [x for x in self.все if x is not о]
            self.открыто = [x for x in self.открыто if x is not о]
            self.заметки.append('%s: выбирать не из чего — герой не владеет ни одним из этого оружия'
                                % (о['title'] or о['path']))
            return
        for x in о['value'] if isinstance(о['value'], list) else []:
            if not self._владеет('weapons', x):
                self.ошибки.append('%s: «%s» — герой им не владеет: выбери другое (в конструкторе или `dm char pick`)'
                                   % (о['title'] or о['path'], self.refs.title(x)))

    def _владение(self, вид, x, rid):
        self.откуда.setdefault((вид, x), []).append(rid)
        self.откуда_ур.setdefault((вид, x), []).append((rid, self.ур))
        if x not in self.владения[вид]:
            self.владения[вид].append(x)
