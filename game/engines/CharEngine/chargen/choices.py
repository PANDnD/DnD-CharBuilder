# -*- coding: utf-8 -*-
"""
Сборка, раздел «выборы»: выбор героя по пути в рецепте и его варианты; замена выбранного
прежде (заклинание, приём, воззвание) — и то, что забытое уносит с собой (`_forget`).
"""
import re

from .common import key
from .items import weapon_fits
from .multiclass import MULTICLASS_ROOT
from .sources import retaken
from .sources_kit import STARTING_EQUIPMENT


def sheet_tail(n):
    """Хвост числа `n` штук в названии варианта снаряжения для страницы — вид листа игрока «×N» (`itemTitle`)."""
    return ' ×%d' % n if n != 1 else ''


def contents_words(c, count_tail=sheet_tail):
    """
    Вариант состава снаряжения `c` (`equipment`, `tools` — {id записи: сколько}, `items`, `choices`) словами: записи с
    числом хвостом `count_tail` — у страницы «Кинжал ×2» (`sheet_tail`), модели — «Кинжал [2 шт.]»
    (`stackcount.count_words`), свои вещи (`count` — тем же хвостом), вложенные выборы.
    """
    parts = []
    for ref in ('equipment', 'tools'):
        for rid, n in (c.get(ref) or {}).items():
            parts.append(rid + count_tail(n))
    for it in c.get('items') or []:
        parts.append(it['name'] + count_tail(it.get('count', 1)))
    for ch in c.get('choices') or []:
        parts.append('%s (выбор)' % (ch.get('title') or 'на выбор'))
    return ', '.join(parts)


class Choices:
    def _choice_keys(self):
        """
        {ключ выбора: справочник его записей}; у списка строк «с уровня N» (`magic_items`:
        `level`, `items`) справочник — у `items`.
        """
        spec = self.refs.dictionary().get('choices') or {}
        out = {}
        for k, s in (spec.get('keys') or {}).items():
            ref = s.get('ref') or (((s.get('keys') or {}).get('items') or {}).get('ref'))
            if ref:
                out[k] = ref
        return out

    def _origin(self, path):
        """
        Какая запись даёт выбор, из какого она справочника и чья (`source_owner`); снаряжение ли это (`equipment`),
        владения ли класса, взятого не первым (`multiclass`); `class` — класс героя, чья это запись (`record_class`:
        умение класса или подкласса, голова класса), иначе None (раса, предыстория, черта) — по нему страница кладёт
        выбор в блок своего класса. Признаки выбора из его пути — только здесь: страница путь не разбирает.
        """
        rid, _, at = path.split('#')[0].partition('@')
        return {'source': rid, 'source_ref': self.refs.file.get(rid), 'source_owner': self.source_owner(rid),
                'equipment': STARTING_EQUIPMENT in path, 'multiclass': '#' + MULTICLASS_ROOT in path,
                'level': int(at) if at else None, 'class': self.record_class(rid)}

    def _choice_values(self):
        """Ключи выбора со списком значений, а не записей: характеристики, вид урона."""
        spec = (self.refs.dictionary().get('choices') or {}).get('keys') or {}
        return {k: s.get('values') or {} for k, s in spec.items() if s.get('kind') == 'values'}

    def kinds(self, ch):
        """Ключи списка выбора: справочников (их может быть несколько) или одного списка значений."""
        keys_, values = self._choice_keys(), self._choice_values()
        return [k for k in ch if k in keys_ or k in values]

    def choice(self, path, ch, already=(), to_open=True, extra_=None):
        """
        Ответ рецепта на выбор `ch` — [значения] или None, если не сделан или неверен.
        `already` — что у героя уже есть: среди вариантов этого не предлагается; известное заклинание, которого
        нет в `already`, — вариантом с `known_from` ([{id, title}] источников, что его уже дали). Ключей
        справочников может быть несколько («три навыка или инструмента»): варианты — из всех,
        у каждого `ref` — его ключ. `to_open=False` — выбор только показать (не он сейчас
        действует: черта вместо прибавки). Записи невключённых книг рецепта (`books`) среди
        вариантов не бывает — здесь, одним местом для всех выборов; кроме выбора из книги волшебника
        (`#prepared`, «Мастерство заклинателя»): что в ней, — уже у героя, переписанное в игре
        (`spellbook_copied`) бывает и из невключённой книги.
        """
        keys_, values = self._choice_keys(), self._choice_values()
        kinds = self.kinds(ch)
        who = self._origin(path)['source']
        if 'spell_list' in ch:
            # Заклинания из списков классов — записи справочника заклинаний; круги — по классу источника. Из известных
            # (`known_spells: only`) варианты сужает сверка в конце сборки (`_check_known_spells`): заговоры класса
            # герой узнаёт позже, чем открывается выбор воззвания.
            # В книгу волшебника (`spellbook_add`) — без уже вписанного в неё.
            kinds = ['spells']
            options = [{'id': x, 'title': self.refs.title(x), 'ref': 'spells'}
                        for x in self._spells(ch, who) if x not in already
                        and not (ch.get('spellbook_add') and x in self.spellbook)]
        elif 'spellbook' in ch:
            # Из книги волшебника — заклинания этого уровня (Мастерство заклинателя).
            kinds = ['spells']
            options = [{'id': x, 'title': self.refs.title(x), 'ref': 'spells'}
                        for x in sorted(self.spellbook, key=key)
                        if int(self.refs.records[x].get('spell_level') or 0) == ch['spellbook'] and x not in already]
        elif 'spell_class' in ch:
            # Класс, чей список заклинаний (черта): те, у кого размечено заклинательство; с
            # `ritual`, `attack` — у кого в списке такие есть (Меткие заклинания: у барда и жреца
            # заговоров с броском атаки нет).
            kinds = ['spell_class']
            options = [{'id': c, 'title': c, 'ref': 'classes'} for c in ch['spell_class']
                        if self._caster_of(c) and c not in already and not (
                            (ch.get('ritual') or ch.get('attack'))
                            and not self._spells(dict(ch, spell_list=[c]), who))]
        elif not kinds or (len(kinds) > 1 and any(k in values for k in kinds)):
            self.fault('выбор без списка или со списком значений и ещё одним', path)
            return None
        elif kinds[0] in values:
            # `["all"]` (значение `plus` ключа) — все коды словаря в его порядке, кроме самого `all`
            # (местность следопыта — любая среда `form.environments`)
            codes = [x for x in values[kinds[0]] if x != 'all'] if ch[kinds[0]] == ['all'] else ch[kinds[0]]
            options = [{'id': x, 'title': values[kinds[0]].get(x, x), 'ref': kinds[0]}
                        for x in codes if x not in already]
        else:
            # `except` — без оружия с этими свойствами, как `except` фильтра оружия
            # («Тренировка войны и песни»: одноручное — без двуручного)
            except_ = {'except': ch['except']} if ch.get('except') else None
            options = [{'id': x, 'title': self.refs.title(x), 'ref': k}
                        for k in kinds for x in self.refs.expand(keys_[k], ch[k]) if x not in already
                        and weapon_fits(self.refs, x, except_)]
            # Умение, которое можно взять несколько раз («Копия магического предмета»), — и
            # дважды в одном выборе: страница даёт отметить его снова.
            for o in options:
                if retaken(self.refs.build(o['id'])):
                    o['retake'] = True
        # Записи невключённых книг — не варианты; ответ рецепта с такой — ошибка с причиной.
        # Значения (гуманоиды «Избранного врага») — не записи, хоть «Орк» и зовётся как раса VGM.
        # Выбор из книги волшебника — из того, что в ней уже есть: книгой рецепта не прячется. Подготовка — только
        # у того, кто готовит из книги (жрец рядом с волшебником готовит из списка: там книги рецепта действуют).
        from_book = 'spellbook' in ch or (bool((extra_ or {}).get('prepared'))
                                          and bool((self.refs.build(who).get('spellcasting') or {}).get('spellbook')))
        hidden = {o['id']: why for o in options
                  if o['ref'] not in values and not (from_book and o['id'] in self.spellbook)
                  and (why := self.refs.hidden(o['id'], self.books))}
        options = [o for o in options if o['id'] not in hidden]
        # Заклинание, которое герой уже знает от другого источника (раса, черта, вещь), — среди вариантов
        # с пометкой: у источников могут быть разные характеристика и способ наложения.
        # Источники того же, кто выбирает (`_same_source`: список «что забыть» замены), не помечаются.
        for o in options:
            other_sources = [v['from'] for v in self.known_ones.get(o['id']) or []
                      if o['ref'] == 'spells' and not self._same_source(v['from'], who)]
            if other_sources:
                o['known_from'] = [{'id': x, 'title': self._spell_whose(x)} for x in other_sources]
        ids = [o['id'] for o in options]
        value = self.choices.get(path)
        self.used_paths.add(path)
        choice_info = dict(self._origin(path), path=path, title=ch.get('title') or '', pick=ch.get('pick', 1),
                        kind='+'.join(kinds), repeat=bool(ch.get('repeat')), options=options,
                        value=value, via=self.via[-1] if self.via else None, **(extra_ or {}))
        self._choice_marks(path, ch, choice_info)
        pick = choice_info['pick']
        # Уровень — из ключа («…@8#…») или поля выбора (`level`: компетентность на 10); `at` —
        # уровень оси записи, на котором выбор дан (дополнительные тайны магии — 6 уровня класса; у записи без класса —
        # уровень героя, `axis_level`): по нему страница раскладывает выборы заклинаний по уровням.
        choice_info['level'] = choice_info['level'] or ch.get('level')
        choice_info['at'] = choice_info['level'] or self.axis_level(who, self.lvl)
        self.all_choices.append(choice_info)
        if value is None:
            if to_open:
                self.opened_choices.append(choice_info)
            return None
        # `up_to` — сколько угодно до `pick` (подготовленные заранее); `pick_min` — не меньше его и до `pick`
        if choice_info.get('up_to') and len(value) <= pick:
            pass
        elif choice_info.get('pick_min') and choice_info['pick_min'] <= len(value) <= pick:
            pass
        elif len(value) != pick:
            self.fault(self._wrong_count(value, pick, kinds, bool(choice_info.get('up_to'))), path)
            return None
        blocked = [x for x in value if x in hidden]
        if blocked:
            self.fault('; '.join('%s — %s' % (self._answer_names([x], kinds), hidden[x]) for x in blocked), path)
            return None
        foreign = [x for x in value if x not in ids]
        if foreign:
            if all(x in already for x in foreign):
                self._given_before(path, ch, kinds, foreign)
            self.fault('%s нет среди вариантов' % (self._answer_names(foreign, kinds) or 'выбранного'), path)
            return None
        repeats = {x for x in value if value.count(x) > 1}
        if not ch.get('repeat') and any(not o.get('retake') for o in options if o['id'] in repeats):
            self.fault('одно и то же выбрано дважды', path)
            return None
        if ch.get('repeat_max') and any(value.count(x) > ch['repeat_max'] for x in repeats):
            self.fault('одно значение — не больше %d раз' % ch['repeat_max'], path)
            return None
        # выбор заклинаний по желанию — что забыть или подготовить, а не взять; из известных — тоже не взять
        if kinds == ['spells'] and not choice_info.get('optional') and ch.get('known_spells') != 'only':
            self.picked_at.update({(who, x): choice_info['at'] for x in value})
        return value

    def _choice_marks(self, path, ch, choice_info):
        """
        Пометки описания выбора `choice_info` (выбор `ch` по пути `path`) для страницы и команд: что меняется в игре, кем
        задан ответ, сколько раз одно значение, сколько выбрать по Бонусу мастерства, оружие и то, чем владеет, привязка
        оружия, прибавка, компетентность сразу.
        """
        # меняется в игре (`dm char pick`) — только такие выборы команда правит
        if ch.get('in_game'):
            choice_info['in_game'] = True
        # ответ задала запись (черта предыстории 2024 — `feat_set`): игрок его не меняет
        if path in self.set_by:
            choice_info['set_by'] = self.set_by[path]
        # при `repeat` — одно значение не чаще стольких раз (предыстория 2024: +2 и +1, не +3)
        if ch.get('repeat_max'):
            choice_info['repeat_max'] = ch['repeat_max']
        # число — Бонус мастерства (`pick_proficiency`, «Ритуальный заклинатель»): на уровне взятия — сколько нужно, с
        # ростом бонуса — можно добавить (книга: «можете»), до бонуса нынешнего уровня героя; при повышении не заперт
        # (`levelup._fixed`)
        if ch.get('pick_proficiency'):
            pick_min, choice_info['pick'] = self.level_pb(self.lvl), self.level_pb(self.hero_level())
            choice_info['grows'] = True
            if pick_min < choice_info['pick']:
                choice_info['pick_min'] = pick_min
        # выбор оружия и то, чем герой владеет: `only` — только из него (варианты сверяет
        # `_only_known` в конце сборки), `show` — и с ним (оружие кенсэя, без сверки)
        if ch.get('known_weapons'):
            choice_info['known_weapons'] = ch['known_weapons']
        # к умению привязывают магическое оружие листа (`dm char item --bind`)
        if (ch.get('attack_row') or {}).get('bind'):
            choice_info['bind'] = True
        # прибавка выбранной характеристике; спасбросок вместо повтора — без неё
        if ch.get('bonus'):
            choice_info['bonus'] = ch['bonus']
        # навыки сразу с компетентностью («Благословение знаний»): варианты — и имеющиеся (`_already`)
        if ch.get('expert'):
            choice_info['expert'] = True

    def _answer_names(self, value, kinds):
        """
        Выбранное `value` названиями («Атлетика (Сила)», «Магия (Интеллект)») — для слов ошибки: у кода списка значений
        (`kinds` — ключи списка выбора) — подпись словаря, у записи — её название. Пустое место и номер — не названия.
        """
        values = self._choice_values()
        titles = {x: title for k in kinds for x, title in values.get(k, {}).items()}
        return ', '.join('«%s»' % (titles.get(x) or self.refs.title(x)) for x in value if isinstance(x, str) and x)

    def _wrong_count(self, value, pick, kinds, up_to):
        """Ответ `value` не тем числом, что нужно (`pick`, с `up_to` — до стольких), — словами: сколько выбрано и что
        (`_answer_names`)."""
        names = self._answer_names(value, kinds)
        return '%s %d, а выбрано %d%s' % ('можно выбрать до' if up_to else 'нужно выбрать', pick, len(value),
                                          ': ' + names if names else '')

    def _given_before(self, path, ch, kinds, given):
        """
        Ответ на выбор `path`, которого нет среди вариантов только потому, что его уже дал источник раньше в
        сборке (класс выбрал «Историю», потом предыстория «Благородный» дала её сама: сборка идёт раса →
        предыстория → класс): был верен, когда делался. Заметка — что дано и кем; ответ снимает
        `build_without_stale(given=True)`, выбор открывается заново (по книге вместо повтора — другое).
        """
        givers = [self.refs.title(rid) for k in kinds for x in given for rid in self.origin.get((k, x), [])]
        owner = self.refs.title(self._origin(path)['source'])
        self.given_before[path] = '%s: «%s» уже есть у героя%s — ответ снят, выберите заново' % (
            '%s — %s' % (owner, ch['title'][:1].lower() + ch['title'][1:]) if ch.get('title') else owner,
            '», «'.join(self.refs.title(x) for x in given),
            ' (даёт %s)' % ', '.join(dict.fromkeys(givers)) if givers else '')

    def option_choice(self, path, c):
        """
        Номера выбранных вариантов `options` состава; `optional` — выбор по желанию: без ответа
        не ждёт его, ни один вариант не берётся (знамя или подарок рыцаря).
        """
        pick = c.get('pick', 1)
        value = self.choices.get(path)
        self.used_paths.add(path)
        n = len(c.get('options') or [])
        choice_info = dict(self._origin(path), path=path, title=c.get('title') or 'Снаряжение',
                        pick=pick, kind='options', repeat=False, via=self.via[-1] if self.via else None,
                        options=[{'id': i, 'title': contents_words(o), 'contents': o}
                                 for i, o in enumerate(c['options'])],
                        value=value, optional=bool(c.get('optional')))
        self.all_choices.append(choice_info)
        if value is None:
            if not c.get('optional'):
                self.opened_choices.append(choice_info)
            return []
        if len(value) != pick or not all(isinstance(i, int) and 0 <= i < n for i in value):
            self.fault('нужно %d номер(а) варианта от 0 до %d, а не %s' % (pick, n - 1, value), path)
            return []
        return value

    def _replacement(self, rid, sc, lvl, cantrips=False):
        """
        Замена одного известного заклинания (не заговора) на уровне класса `lvl`. Новое — своих
        школ (`schools`), а вместо взятого «любой школы» — любой школы, и оно снова такое: что
        забывается, видно по ответу рецепта ещё до замены (неверный ответ отвергнет `_offer_replace`).
        `cantrips` — замена одного заговора класса (`cantrip_replace`, 2024): новое — из заговоров списка класса, путь
        `…#cantrip_replace`.
        Заменить можно заклинание, у которого есть источник из известных этого класса (`known`, `_same_source` с
        `rid`: у героя нескольких классов чародей не забывает заклинание колдуна); замена снимает только этот
        источник — то же заклинание от расы, черты или другого класса остаётся (`_forget_source`).
        """
        def own_one(x):
            return next((v for v in self.known_ones.get(x) or [] if v['known'] and self._same_source(v['from'], rid)),
                        None)

        allowed = sorted((x for x in self.known_ones
                        if own_one(x) and (int(self.refs.records[x].get('spell_level') or 0) == 0) == cantrips),
                       key=lambda x: (int(self.refs.records[x]['spell_level'] or 0), key(x)))
        field = 'cantrip_replace' if cantrips else 'replace'
        path = '%s@%d#%s' % (rid, lvl, field)
        answer = self.choices.get(path)
        any_ = bool(answer) and answer[0] in allowed and own_one(answer[0])['any']

        def forget(x):
            self._forget_source(x, own_one(x)['from'])

        if cantrips:
            new = self._class_spell_list(sc, ['cantrip'])
        else:
            new = self._class_spell_list(sc) if any_ else self._own_schools(sc)
        self._offer_replace(path, sc[field].get('title') or 'Заменить заклинание', 'spells', allowed, new,
                       self._own_spells(rid), forget, lambda x: self._learn(x, rid, True, any_), self.refs.title)

    def _replace_chosen(self, rid, at, b, lvl, key_level):
        """
        Замена одного выбранного этой записью прежде (приём, воззвание) на уровне героя `lvl` — новое берётся и его
        требования проверяются на нём; в ключе замены — уровень оси записи `key_level` (класса у записи класса, героя у
        черты): «Воин: Боевое превосходство@7#replace», «Адепт метамагии@8#replace».
        Варианты нового — все варианты её выборов того же вида; забытое уносит с собой то, что
        дало (`_forget`). `replace.given` — данное без выбора, его тоже можно забыть («Родство
        со стихией»).
        """
        keys_ = self._choice_keys()
        choices = b.get('choices') or []
        kind = self.kinds(choices[0])[0]
        options = []
        for ch in choices:
            options += [x for x in self.refs.expand(keys_[kind], ch.get(kind) or []) if x not in options]
        # забыть можно только взятое этой записью — её выборами и прежними заменами: воззвание
        # черты «Адепт таинств» замена воззваний колдуна не трогает, и наоборот
        own_one = re.compile(r'%s(@\d+)?(#\d+)?#(choices/\d+|replace/new)$' % re.escape(rid))
        mine = {x for p, v in self.choices.items() if own_one.match(p) for x in v or []}
        known = list(dict.fromkeys(u[0] for u in self.features_ if u[0] in options))
        present = [x for x in b['replace'].get('given') or [] if any(u[0] == x for u in self.features_)] \
            + [x for x in known if x in mine]

        def forget(x):
            # из взятых несколько раз («Копия магического предмета») забывается последняя
            last_one = max(i for i, u in enumerate(self.features_) if u[0] == x)
            self.features_.pop(last_one)
            if not any(u[0] == x for u in self.features_):
                self._forget(x)

        already = [x for x in known if not retaken(self.refs.build(x))]
        # путь — с уровнем замены вместо уровня взятия: «Адепт метамагии@8#replace» у черты с 4-го
        path = '%s@%d%s#replace' % (rid, key_level, re.sub(r'^@\d+', '', at))
        self._offer_replace(path, b['replace']['title'], kind, present, {kind: options},
                       already, forget, lambda x: self.take_feature(x, rid, at, lvl), self.refs.title, requirements=lvl)

    def _offer_replace(self, path, title, kind, present, new, already, forget, take, name, requirements=None):
        """
        Замена — одна на всё (заклинание, приём, воззвание): по желанию, `path` — что забыть
        (из `present`, выпадающим списком), `путь/new` — что вместо (выбор `new`, кроме `already` и
        забытого; `replaces` — id забытого). `забыть(x)` и `взять(x)` — что сделать с забытым и новым. `requirements` —
        уровень, на котором проверить требования вариантов нового (воззвания). Выбор помечен `replace`: у героя, собранного
        сразу на высоком уровне, замен прошлых уровней не спрашивают (`dm char new`).
        """
        if not present:
            return
        x = self.choice(path, {'title': title, 'pick': 1, kind: present}, to_open=False,
                        extra_={'optional': True, 'replace': True})
        if not x:
            return
        forget(x[0])
        self.via.append(path)
        fresh = self.choice(path + '/new', dict(new, title='Вместо «%s»' % name(x[0]), pick=1), list(already) + x,
                            extra_={'replaces': x[0]})
        if requirements and self.all_choices and self.all_choices[-1]['path'] == path + '/new':
            self.requirements.append((self.all_choices[-1], requirements))
        for y in fresh or []:
            take(y)
        self.via.pop()

    def _forget(self, rid):
        """
        Всё, что дала запись, которую заменили (воззвание, приём), — по метке источника: простое
        из `granted`, прибавки характеристик по журналу, заклинания и способы их наложения, владения,
        ресурсы, списки с источником первым в паре и словари «значение → источник». Новый
        накопитель сборки обязан иметь метку и попасть сюда — это сторожит тест.
        """
        for field in self.granted:
            self.granted[field] = [(r, v) for r, v in self.granted[field] if r != rid]
        for _l, src, a, n in self.journal_:
            if src == rid:
                self.asi[a] -= n
        self.journal_ = [x for x in self.journal_ if x[1] != rid]
        # забытая запись снимается как источник; заклинание уходит, когда источников не осталось
        for x in list(self.known_ones):
            self._forget_source(x, rid)
        self.innate.pop(rid, None)
        self.spell_classes.pop(rid, None)
        self.folded.pop(rid, None)
        for taken in (self.taken_, self.picked_at):
            for k in [k for k in taken if k[0] == rid]:
                taken.pop(k)
        if self.martial_arts and self.martial_arts[0] == rid:
            self.martial_arts = None
        for name in ('resources', 'ways', 'bonus_actions', 'spell_ranges', 'ac', 'bonuses', 'attacks', 'save_dc', 'spell_damage',
                    'spellcasting', 'spell_list_add_classes'):
            setattr(self, name, [x for x in getattr(self, name) if x[0] != rid])
        for name in ('spellbook', 'spell_mods', 'spell_list_add'):
            setattr(self, name, {x: r for x, r in getattr(self, name).items() if r != rid})
        # всегда подготовленные — списком источников: опустевшие уходят
        self.always_prepared = {x: [r for r in rs if r != rid] for x, rs in self.always_prepared.items() if [r for r in rs if r != rid]}
        self.expertise = [oo for oo in self.expertise if oo['source'] != rid]
        self.weapon_choices = [oo for oo in self.weapon_choices if oo['source'] != rid]
        self.known_spell_choices = [oo for oo in self.known_spell_choices if oo['source'] != rid]
        self.requirements = [(oo, lvl) for oo, lvl in self.requirements if oo['source'] != rid]
        self.conditional_choices = [x for x in self.conditional_choices if x[0]['source'] != rid]
        self.origin_levels = {k: [(r, l) for r, l in v if r != rid] for k, v in self.origin_levels.items()}
        for (kind, x), origin in list(self.origin.items()):
            if rid in origin:
                origin[:] = [r for r in origin if r != rid]
                if not origin and x in self.proficiencies[kind]:
                    self.proficiencies[kind].remove(x)
