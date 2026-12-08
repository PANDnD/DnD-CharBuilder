# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: требования черт и выборов (`_met`), проверка условий,
компетентности и оружия на выбор, владение.
"""
from .sources import EXPERTISE_FIELDS
from .spells import spell_fits


class SourceRequires:
    def _forbidden(self, fid, lvl):
        """
        Почему черту не взять на уровне `lvl`, или None. Требование (`requires`) — без
        того, что даёт сама черта; характеристик ещё нет — их не проверить.
        """
        rec, b = self.refs.records.get(fid) or {}, self.refs.build(fid)
        if b.get('unsupported'):
            return 'пока нельзя: ' + b['unsupported']
        if not self._met(b.get('requires') or {}, fid, lvl):
            return 'требование — %s' % (rec.get('prereq') or 'не выполнено')
        return None

    def _met(self, req, fid, lvl):
        """
        Выполнено ли требование `req` черты `fid` (или условие настройки предмета — `_attune_condition`)
        на уровне героя `lvl`: все ключи вместе, характеристики — все названные (`_ability_faults`), `any` — хотя бы одно
        требование из списка («Безумное проклятие»: «Сглаз» или умение-проклятие; «Ритуальный заклинатель»: Интеллект
        или Мудрость). Уровень класса (`class_level`) — класса записи `fid` на этом уровне
        героя (`axis_level`); уровень героя (`level`) — сам `lvl`; умение (`feature`) — `_has_feature`; известный
        заговор (`cantrip`) — `_knows_cantrip`.
        """
        # требование записи класса (воззвания) — только герою этого класса к уровню `lvl`: «Адепт таинств»
        # волшебнику даёт лишь воззвания без требований
        whose = (self.refs.records.get(fid) or {}).get('class')
        if req and whose and whose not in self.hero_classes(lvl):
            return False
        if self._ability_faults(req.get('abilities'), fid, lvl):
            return False
        for kind in ('armor', 'weapons'):
            for x in req.get(kind) or []:
                if not self._was_proficient(kind, x, fid, lvl):
                    return False
        has_caster = any(from_lvl <= lvl for _r, _sc, from_lvl in self.spellcasting)
        if req.get('spellcasting') and not has_caster:
            return False
        # «хотя бы одно заклинание» («Боевой заклинатель»): заклинательство класса или заклинание,
        # известное не позже уровня `lvl` от другого источника — расы (тифлинг-воин), черты, умения;
        # своим заговором запись требование не выполняет («Меткие заклинания»), заклинанием вещи — тоже: вещь
        # заклинателем не делает (`item_spells`)
        if req.get('casts_spell') and not has_caster and not any(
                v['from'] != fid and v['from'] not in self.item_spells and v['level'] <= lvl
                for vs in self.known_ones.values() for v in vs):
            return False
        # раса или разновидность героя («Магия свирфнеблинов» — глубинному гному)
        if req.get('race') and not {self.r.get('race'), self.r.get('subrace')} & set(req['race']):
            return False
        # размер героя («Низкорослое проворство»: дварф или Маленькая раса — через `any`)
        if req.get('size') and self.size not in req['size']:
            return False
        # класс героя («требуется настройка бардом») — любой из его классов на этом уровне
        if req.get('class') and not set(self.hero_classes(lvl)) & set(req['class']):
            return False
        # мировоззрение героя; не указано — не знает, не «нет» (не из справочника — ошибка
        # сборки, `_check_ideal`); `text` — проверяет мастер, здесь не проверяется. Мировоззрение — только
        # требованию с ним: `_alignment_ok` просматривает справочник, а проверок требований в сборке тысячи
        if req.get('alignment') and (alignment := self._alignment_ok()) and alignment not in req['alignment']:
            return False
        # уровень героя на этом месте (черты 2024 — с 4-го, Эпические дары — с 19-го)
        if req.get('level') and lvl < req['level']:
            return False
        # воззвания: уровень класса, умение (договор), известное заклинание — полученные не
        # позже уровня выбора: договор 3 уровня не открывает воззвание, взятое на 2-м
        if req.get('class_level') and self.axis_level(fid, lvl) < req['class_level']:
            return False
        if req.get('feature') and not self._has_feature(req['feature'], lvl):
            return False
        if req.get('cantrip') and not self._knows_cantrip(req['cantrip'], fid, lvl):
            return False
        # известное заклинание — по самому раннему из источников; заклинание вещи героем не известно (`item_spells`)
        if req.get('spell') and min((v['level'] for v in self.known_ones.get(req['spell']) or []
                                     if v['from'] not in self.item_spells), default=lvl + 1) > lvl:
            return False
        return not req.get('any') or any(self._met(x, fid, lvl) for x in req['any'])

    def _has_feature(self, rid, lvl):
        """
        Умение `rid` есть у героя к уровню `lvl`: в списке умений или заменено в листе своим выбором (`folded`:
        «Следопыт: Боевой стиль» — выбранной чертой стиля, а требование черт стиля называет само умение).
        """
        return any(u[0] == rid and u[4] <= lvl for u in self.features_) or self.folded.get(rid, lvl + 1) <= lvl

    def _knows_cantrip(self, want, fid, lvl):
        """
        Требование «известный заговор» (`requires.cantrip`: воззвания 2024 — «заговор колдуна, наносящий урон»): к
        уровню `lvl` герой знает заговор от источника класса записи `fid` (`_known_by_class`), с уроном (`damage`:
        `mech.deals` или урон удара), с броском атаки (`attack`: `mech.strike.attack`), если названо.
        """
        for x in self.known_ones:
            rec = self.refs.records.get(x) or {}
            if int(rec.get('spell_level') or 0) or not spell_fits(rec, want):
                continue
            if self._known_by_class(x, fid, lvl):
                return True
        return False

    def _known_by_class(self, x, fid, lvl):
        """
        Герой знает заклинание `x` к уровню `lvl` от источника того же класса, что запись `fid` (воззвание колдуна —
        заговор колдуна, а не «Посвящённого в магию»; запись без класса — от любого), не от вещи (`item_spells`). Одно
        правило на требование `requires.cantrip` (`_knows_cantrip`) и выбор `known_spells: only` (`_check_known_spells`).
        """
        whose = self.record_class(fid)
        return any(v['level'] <= lvl and v['from'] not in self.item_spells
                   and (whose is None or self.record_class(v['from']) == whose) for v in self.known_ones.get(x) or [])

    def _ability_faults(self, abilities, fid, level):
        """
        Невыполненные характеристики требования `abilities` ({характеристика: не ниже}: все названные) на уровне героя
        `level` — значение рецепта с прибавками журнала не позже этого уровня, кроме прибавок самой записи `fid`; вещи
        не в счёт. → [(характеристика, нужно, есть)]; характеристик в рецепте нет — проверить нечем, пусто.
        """
        if not abilities or self.base_scores is None:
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
        уровня, кроме прибавок записи `fid`; вещи не в счёт. Характеристики в рецепте должны быть (`base_scores`).
        """
        return self.base_scores[a] + sum(n for l, src, aa, n in self.journal_ if aa == a and l <= level and src != fid)

    def _was_proficient(self, kind, x, fid, lvl):
        """
        Владел ли герой `x` к уровню `lvl` — не от самой черты `fid`. Вещь — ею или её категорией
        (`Refs.proficiency_ids`: воину с воинским оружием хватает для «Длинного меча»). Категория
        оружия в требовании (`requires.weapons`: «Воинское рукопашное оружие») — ещё и любым её
        оружием (`Refs.expand`): эльфу-волшебнику с длинным мечом хватает для «Посвящённого в
        боевое искусство». Только требованию: в строке атаки владение категорией — вся категория.
        """
        ids = self.refs.proficiency_ids(x)
        if kind == 'weapons':
            ids += [y for y in self.refs.expand('equipment', [x]) if y not in ids]
        return any(src != fid and l <= lvl for y in ids for src, l in self.origin_levels.get((kind, y), []))

    def _reachable(self, req, fid, lvl, seen=()):
        """
        Можно ли выполнить требование `req` записи `fid` на уровне героя `lvl` другими выборами (`_met` — выполнено
        ли при этих). Нельзя: запись класса, которого у героя к `lvl` нет («Адепт таинств» волшебника); уровень класса
        (`class_level`) или героя (`level`) выше уровня на этом выборе; умение (`feature`), которое класс даёт позже (`_feature_reachable`:
        договор колдуна — с 3-го). `any` — хватит одного достижимого. Прочее (заклинание, характеристики, владения,
        раса) — ответы рецепта: достижимо.
        """
        whose = (self.refs.records.get(fid) or {}).get('class')
        if req and whose and whose not in self.hero_classes(lvl):
            return False
        if req.get('class_level') and self.axis_level(fid, lvl) < req['class_level']:
            return False
        if req.get('level') and lvl < req['level']:
            return False
        if req.get('feature') and not self._feature_reachable(req['feature'], lvl, seen):
            return False
        return not req.get('any') or any(self._reachable(x, fid, lvl, seen) for x in req['any'])

    def _feature_reachable(self, rid, lvl, seen=()):
        """
        Можно ли получить умение `rid` к уровню героя `lvl`: умение класса или подкласса (любого: подкласс — тоже
        выбор) — со своего `level`, вариант выбора умения — с уровня выбора (`Refs.feature_givers`: самый ранний);
        уровень — на оси его класса у героя (класса нет — нельзя). Своё требование умения — тоже достижимо
        («Знак дурного предзнаменования» — с 5-го уровня колдуна).
        """
        if rid in seen:
            return False
        rec = self.refs.records.get(rid) or {}
        givers = [(rid, rec['level'])] if rec.get('level') is not None else self.refs.feature_givers(rid)
        if not any(self.record_class(g) and self.axis_level(g, lvl) >= n for g, n in givers):
            return False
        return self._reachable(self.refs.build(rid).get('requires') or {}, rid, lvl, seen + (rid,))

    def _could_take(self, fid, lvl):
        """Вариант-умение `fid`, которое на уровне героя `lvl` можно взять при других выборах: поддержан и его
        требование достижимо (`_reachable`)."""
        b = self.refs.build(fid)
        return not b.get('unsupported') and self._reachable(b.get('requires') or {}, fid, lvl)

    def _check_requirements(self):
        """
        Требования вариантов черт и умений на выбор (`requirements`: выбор и уровень героя, на котором он сделан):
        невыполненное — `unavailable` с причиной (`_forbidden`), выбранное невыполненное — ошибка. Умения на выбор
        (воззвания) показываются с причиной, только если их можно взять на этом уровне другими выборами
        (`_could_take`: не выбран «Мистический заряд», договор взят на 3-м); не хватает уровня класса или умение
        класс даёт позже — варианта нет (слово игрока 06.12). Черты — все, с причиной. Страница ставит
        недоступные в конец.
        """
        for oo, lvl in self.requirements:
            for o in oo['options']:
                why = self._forbidden(o['id'], lvl)
                if why:
                    o['unavailable'] = why
            for x in oo['value'] or []:
                why = next((o.get('unavailable') for o in oo['options'] if o['id'] == x), None)
                if why:
                    self.fault('«%s» — %s' % (x, why), oo['path'])
            # выбранное недоступное остаётся — с ошибкой выше
            if oo['kind'] == 'classes':
                taken_ = oo['value'] or []
                oo['options'] = [o for o in oo['options'] if not o.get('unavailable') or o['id'] in taken_
                                 or self._could_take(o['id'], lvl)]

    def _check_conditions(self):
        """
        Варианты по условию (`options_if`) — по итогу сборки, на нынешнем уровне героя (`hero_level`; выбор
        в игре действует сейчас: договор взят на 3, воззвание — на 5). Условие не выполнено —
        вариантов группы нет, выбранный из них — ошибка с подсказкой
        (слово игрока 22.10.2026).
        """
        keys_ = self._choice_keys()
        for oo, rid, groups, base_choice in self.conditional_choices:
            taken_ = oo['value'] or []
            # вариант, который есть и без условия, не скрывается
            unconditional = {x for k in self.kinds(base_choice) for x in self.refs.expand(keys_[k], base_choice[k])}
            for group in groups:
                req = group.get('requires') or {}
                if self._met(req, rid, self.hero_level()):
                    continue
                missing = {x for k, v in group.items() if k != 'requires'
                       for x in self.refs.expand(keys_[k], v)} - unconditional
                oo['options'] = [o for o in oo['options'] if o['id'] not in missing or o['id'] in taken_]
                need = ('нужно «%s»' % self.refs.title(req['feature']) if req.get('feature')
                         else 'требование не выполнено')
                for x in taken_:
                    if x in missing:
                        self.fault('«%s» — %s: выбери другое (в конструкторе или `dm char pick`)'
                                   % (self.refs.title(x), need), oo['path'], where=oo['title'] or None)

    @staticmethod
    def _is_expertise(ch):
        """Выбор компетентности: в навыках (`expertise`) и (или) инструментах (`expertise_tools`)."""
        return any(k in ch for k in EXPERTISE_FIELDS)

    def _check_expertise(self):
        """
        Компетентность — только в том, чем герой владеет (навык или инструмент — по ключу
        варианта): прочее из вариантов убирается. Ответ не из вариантов уже отверг `choice()` (повтор выбранного
        другим выбором компетентности — «нет среди вариантов» и заметка «уже есть у героя»): второй ошибки нет,
        компетентности тоже.
        """
        for oo in self.expertise:
            offered = {o['id'] for o in oo['options']}
            present = {o['id'] for o in oo['options'] if o['id'] in self.proficiencies[EXPERTISE_FIELDS[o['ref']]]}
            oo['options'] = [o for o in oo['options'] if o['id'] in present]
            if len(oo['value'] or []) != oo['pick'] or any(x not in offered for x in oo['value']):
                continue
            foreign = [x for x in oo['value'] if x not in present]
            if foreign:
                self.fault('компетентность — только во владении, а %s нет'
                           % (self._answer_names(foreign, oo['kind'].split('+')) or 'выбранного'), oo['path'])
            else:
                for x in oo['value']:
                    self._grant('expertise', oo['source'], x)

    def _check_weapon_choices(self):
        """
        Выбор оружия расы считается до класса: в конце из вариантов убирается оружие, которым
        герой владеет от другого источника (и категорией). Не осталось ни одного — выбора нет
        (ни в открытых, ни среди всех), заметка. Ответ рецепта, который теперь лишний, —
        заметка, не ошибка: верен был, когда делался, и вреда от него нет. Выбор из известного
        (`known_weapons: only`) — наоборот, `_only_known`.
        """
        def has_without(x, own_rid):
            return any(rid != own_rid for k in self.refs.proficiency_ids(x)
                       for rid in self.origin.get(('weapons', k), []))

        for oo in self.weapon_choices:
            if oo.get('known_weapons') == 'only':
                self._only_known(oo)
                continue
            oo['options'] = [o for o in oo['options'] if not has_without(o['id'], oo['source'])]
            name = oo['title'] or oo['path']
            if not oo['options']:
                self.all_choices = [x for x in self.all_choices if x is not oo]
                self.opened_choices = [x for x in self.opened_choices if x is not oo]
                self.remarks.append('%s: выбирать не из чего, всё уже есть' % name)
                continue
            overflow = [x for x in oo['value'] or [] if has_without(x, oo['source'])]
            if overflow:
                self.remarks.append('%s: «%s» есть и без этого выбора — его можно поменять'
                                    % (name, '», «'.join(self.refs.title(x) for x in overflow)))

    def _only_known(self, oo):
        """Выбор из известного оружия (`known_weapons: only`: оружие «Проклятого воителя») — только то, которым герой
        владеет (и категорией): `_only_having`."""
        self._only_having(oo, lambda x: self._is_proficient('weapons', x),
                          'герой не владеет ни одним из этого оружия', 'герой им не владеет')

    def _check_known_spells(self):
        """Выбор из известных заклинаний (`known_spells: only`: воззвание 2024 к своему заговору) — только то, что герой
        знает от источника класса записи (`_known_by_class`: «Разряд агонии» — заговор колдуна): `_only_having`."""
        lvl = self.hero_level()
        for oo in self.known_spell_choices:
            self._only_having(oo, lambda x, oo=oo: self._known_by_class(x, oo['source'], lvl),
                              'герой не знает ни одного из этих заклинаний', 'герой его не знает')

    def _only_having(self, oo, has, nothing, missing):
        """
        Выбор только из того, что у героя есть (`has(x)`), — по итогу сборки: в вариантах только оно; не осталось ни
        одного — выбора нет (ни в открытых, ни среди всех), заметка «выбирать не из чего — `nothing`», как у
        `_check_weapon_choices`; выбранное без него — ошибка «`missing`» с подсказкой `dm char pick`.
        """
        oo['options'] = [o for o in oo['options'] if has(o['id'])]
        if not oo['options']:
            self.all_choices = [x for x in self.all_choices if x is not oo]
            self.opened_choices = [x for x in self.opened_choices if x is not oo]
            self.remarks.append('%s: выбирать не из чего — %s' % (oo['title'] or oo['path'], nothing))
            return
        for x in oo['value'] or []:
            if not has(x):
                self.fault('«%s» — %s: выбери другое (в конструкторе или `dm char pick`)' % (self.refs.title(x), missing),
                           oo['path'], where=oo['title'] or None)

    def _add_proficiency(self, kind, x, rid):
        self.origin.setdefault((kind, x), []).append(rid)
        self.origin_levels.setdefault((kind, x), []).append((rid, self.lvl))
        if x not in self.proficiencies[kind]:
            self.proficiencies[kind].append(x)
