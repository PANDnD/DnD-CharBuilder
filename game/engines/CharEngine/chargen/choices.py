# -*- coding: utf-8 -*-
"""
Сборка, раздел «выборы»: выбор героя по пути в рецепте и его варианты; замена выбранного
прежде (заклинание, приём, воззвание) — и то, что забытое уносит с собой (`_забыть`).
"""
import re

from .common import ключ
from .items import оружие_подходит


class Выборы:
    def _ключи_выбора(self):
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

    def _откуда(self, путь):
        """
        Какая запись даёт выбор и из какого она справочника; снаряжение ли это; `class` — класс героя, чья это запись
        (`record_class`: умение класса или подкласса, голова класса), иначе None (раса, предыстория, черта) — по нему
        страница кладёт выбор в блок своего класса.
        """
        rid, _, при = путь.split('#')[0].partition('@')
        return {'source': rid, 'source_ref': self.refs.file.get(rid), 'equipment': '#equipment' in путь,
                'level': int(при) if при else None, 'class': self.record_class(rid)}

    def _значения_выбора(self):
        """Ключи выбора со списком значений, а не записей: характеристики, вид урона."""
        spec = (self.refs.dictionary().get('choices') or {}).get('keys') or {}
        return {k: s.get('values') or {} for k, s in spec.items() if s.get('kind') == 'values'}

    def виды(self, ch):
        """Ключи списка выбора: справочников (их может быть несколько) или одного списка значений."""
        ключи, значения = self._ключи_выбора(), self._значения_выбора()
        return [k for k in ch if k in ключи or k in значения]

    def выбор(self, путь, ch, уже=(), открыть=True, доп=None):
        """
        Ответ рецепта на выбор `ch` — [значения] или None, если не сделан или неверен.
        `уже` — что у героя уже есть: среди вариантов этого не предлагается; известное заклинание, которого
        нет в `уже`, — вариантом с `known_from` ([{id, title}] источников, что его уже дали). Ключей
        справочников может быть несколько («три навыка или инструмента»): варианты — из всех,
        у каждого `ref` — его ключ. `открыть=False` — выбор только показать (не он сейчас
        действует: черта вместо прибавки). Записи невключённых книг рецепта (`books`) среди
        вариантов не бывает — здесь, одним местом для всех выборов; кроме выбора из книги волшебника
        (`#prepared`, «Мастерство заклинателя»): что в ней, — уже у героя, переписанное в игре
        (`spellbook_copied`) бывает и из невключённой книги.
        """
        ключи, значения = self._ключи_выбора(), self._значения_выбора()
        виды = self.виды(ch)
        кто = self._откуда(путь)['source']
        if 'spell_list' in ch:
            # Заклинания из списков классов — записи справочника заклинаний; круги — по классу источника.
            виды = ['spells']
            варианты = [{'id': x, 'title': self.refs.title(x), 'ref': 'spells'}
                        for x in self._заклинания(ch, кто) if x not in уже]
        elif 'spellbook' in ch:
            # Из книги волшебника — заклинания этого уровня (Мастерство заклинателя).
            виды = ['spells']
            варианты = [{'id': x, 'title': self.refs.title(x), 'ref': 'spells'}
                        for x in sorted(self.книга, key=ключ)
                        if int(self.refs.records[x].get('spell_level') or 0) == ch['spellbook'] and x not in уже]
        elif 'spell_class' in ch:
            # Класс, чей список заклинаний (черта): те, у кого размечено заклинательство; с
            # `ritual`, `attack` — у кого в списке такие есть (Меткие заклинания: у барда и жреца
            # заговоров с броском атаки нет).
            виды = ['spell_class']
            варианты = [{'id': c, 'title': c, 'ref': 'classes'} for c in ch['spell_class']
                        if self._заклинатель(c) and c not in уже and not (
                            (ch.get('ritual') or ch.get('attack'))
                            and not self._заклинания(dict(ch, spell_list=[c]), кто))]
        elif not виды or (len(виды) > 1 and any(k in значения for k in виды)):
            self.ошибки.append('%s: выбор без списка или со списком значений и ещё одним' % путь)
            return None
        elif виды[0] in значения:
            # `["all"]` (значение `plus` ключа) — все коды словаря в его порядке, кроме самого `all`
            # (местность следопыта — любая среда `form.environments`)
            коды = [x for x in значения[виды[0]] if x != 'all'] if ch[виды[0]] == ['all'] else ch[виды[0]]
            варианты = [{'id': x, 'title': значения[виды[0]].get(x, x), 'ref': виды[0]}
                        for x in коды if x not in уже]
        else:
            # `except` — без оружия с этими свойствами, как `except` фильтра оружия
            # («Тренировка войны и песни»: одноручное — без двуручного)
            кроме = {'except': ch['except']} if ch.get('except') else None
            варианты = [{'id': x, 'title': self.refs.title(x), 'ref': k}
                        for k in виды for x in self.refs.expand(ключи[k], ch[k]) if x not in уже
                        and оружие_подходит(self.refs, x, кроме)]
            # Умение, которое можно взять несколько раз («Копия магического предмета»), — и
            # дважды в одном выборе: страница даёт отметить его снова.
            for o in варианты:
                if self.refs.build(o['id']).get('repeatable'):
                    o['repeatable'] = True
        # Записи невключённых книг — не варианты; ответ рецепта с такой — ошибка с причиной.
        # Значения (гуманоиды «Избранного врага») — не записи, хоть «Орк» и зовётся как раса VGM.
        # Выбор из книги волшебника — из того, что в ней уже есть: книгой рецепта не прячется. Подготовка — только
        # у того, кто готовит из книги (жрец рядом с волшебником готовит из списка: там книги рецепта действуют).
        from_book = 'spellbook' in ch or (bool((доп or {}).get('prepared'))
                                          and bool((self.refs.build(кто).get('spellcasting') or {}).get('spellbook')))
        hidden = {o['id']: why for o in варианты
                  if o['ref'] not in значения and not (from_book and o['id'] in self.книга)
                  and (why := self.refs.hidden(o['id'], self.books))}
        варианты = [o for o in варианты if o['id'] not in hidden]
        # Заклинание, которое герой уже знает от другого источника (раса, черта, вещь), — среди вариантов
        # с пометкой: у источников могут быть разные характеристика и способ наложения.
        # Источники того же, кто выбирает (`_same_source`: список «что забыть» замены), не помечаются.
        for o in варианты:
            другие = [v['from'] for v in self.известные.get(o['id']) or []
                      if o['ref'] == 'spells' and not self._same_source(v['from'], кто)]
            if другие:
                o['known_from'] = [{'id': x, 'title': self._чьё_заклинание(x)} for x in другие]
        ids = [o['id'] for o in варианты]
        pick = ch.get('pick', 1)
        значение = self.выборы.get(путь)
        self.использовано.add(путь)
        о_выборе = dict(self._откуда(путь), path=путь, title=ch.get('title') or '', pick=pick,
                        kind='+'.join(виды), repeat=bool(ch.get('repeat')), options=варианты,
                        value=значение, via=self.через[-1] if self.через else None, **(доп or {}))
        # меняется в игре (`dm char pick`) — только такие выборы команда правит
        if ch.get('in_game'):
            о_выборе['in_game'] = True
        # выбор оружия и то, чем герой владеет: `only` — только из него (варианты сверяет
        # `_только_известное` в конце сборки), `show` — и с ним (оружие кенсэя, без сверки)
        if ch.get('known_weapons'):
            о_выборе['known_weapons'] = ch['known_weapons']
        # к умению привязывают магическое оружие листа (`dm char item --bind`)
        if (ch.get('attack_row') or {}).get('bind'):
            о_выборе['bind'] = True
        # Уровень — из ключа («…@8#…») или поля выбора (`level`: компетентность на 10); `at` —
        # уровень оси записи, на котором выбор дан (дополнительные тайны магии — 6 уровня класса; у записи без класса —
        # уровень героя, `axis_level`): по нему страница раскладывает выборы заклинаний по уровням.
        о_выборе['level'] = о_выборе['level'] or ch.get('level')
        о_выборе['at'] = о_выборе['level'] or self.axis_level(кто, self.ур)
        self.все.append(о_выборе)
        if значение is None:
            if открыть:
                self.открыто.append(о_выборе)
            return None
        # `up_to` — сколько угодно до `pick` (подготовленные заранее)
        if о_выборе.get('up_to') and isinstance(значение, list) and len(значение) <= pick:
            pass
        elif not isinstance(значение, list) or len(значение) != pick:
            self.ошибки.append('%s: нужно выбрать %d, а выбрано %s' % (путь, pick, значение))
            return None
        blocked = [x for x in значение if x in hidden]
        if blocked:
            self.ошибки.append('%s: %s' % (путь, '; '.join('«%s» — %s' % (x, hidden[x]) for x in blocked)))
            return None
        чужие = [x for x in значение if x not in ids]
        if чужие:
            if all(x in уже for x in чужие):
                self._given_before(путь, ch, виды, чужие)
            self.ошибки.append('%s: «%s» нет среди вариантов' % (путь, '», «'.join(map(str, чужие))))
            return None
        повторы = {x for x in значение if значение.count(x) > 1}
        if not ch.get('repeat') and any(not o.get('repeatable') for o in варианты if o['id'] in повторы):
            self.ошибки.append('%s: одно и то же выбрано дважды' % путь)
            return None
        return значение

    def _given_before(self, путь, ch, виды, given):
        """
        Ответ на выбор `путь`, которого нет среди вариантов только потому, что его уже дал источник раньше в
        сборке (класс выбрал «Историю», потом предыстория «Благородный» дала её сама: сборка идёт раса →
        предыстория → класс): был верен, когда делался. Заметка — что дано и кем; ответ снимает
        `build_without_stale(given=True)`, выбор открывается заново (по книге вместо повтора — другое).
        """
        givers = [self.refs.title(rid) for k in виды for x in given for rid in self.откуда.get((k, x), [])]
        owner = self.refs.title(self._откуда(путь)['source'])
        self.given_before[путь] = '%s: «%s» уже есть у героя%s — ответ снят, выберите заново' % (
            '%s — %s' % (owner, ch['title'][:1].lower() + ch['title'][1:]) if ch.get('title') else owner,
            '», «'.join(self.refs.title(x) for x in given),
            ' (даёт %s)' % ', '.join(dict.fromkeys(givers)) if givers else '')

    def выбор_варианта(self, путь, c):
        """
        Номера выбранных вариантов `options` состава; `optional` — выбор по желанию: без ответа
        не ждёт его, ни один вариант не берётся (знамя или подарок рыцаря).
        """
        pick = c.get('pick', 1)
        значение = self.выборы.get(путь)
        self.использовано.add(путь)
        n = len(c.get('options') or [])
        о_выборе = dict(self._откуда(путь), path=путь, title=c.get('title') or 'Снаряжение',
                        pick=pick, kind='options', repeat=False,
                        options=[{'id': i, 'title': self._состав_словами(o), 'contents': o}
                                 for i, o in enumerate(c['options'])],
                        value=значение, optional=bool(c.get('optional')))
        self.все.append(о_выборе)
        if значение is None:
            if not c.get('optional'):
                self.открыто.append(о_выборе)
            return []
        if (not isinstance(значение, list) or len(значение) != pick
                or not all(isinstance(i, int) and 0 <= i < n for i in значение)):
            self.ошибки.append('%s: нужно %d номер(а) варианта от 0 до %d, а не %s'
                               % (путь, pick, n - 1, значение))
            return []
        return значение

    def _состав_словами(self, c):
        части = []
        for ref in ('equipment', 'tools'):
            for rid, n in (c.get(ref) or {}).items():
                части.append(rid + (' ×%d' % n if n != 1 else ''))
        for it in c.get('items') or []:
            части.append(it['name'])
        for ch in c.get('choices') or []:
            части.append('%s (выбор)' % (ch.get('title') or 'на выбор'))
        return ', '.join(части)

    def _замена(self, rid, sc, ур):
        """
        Замена одного известного заклинания (не заговора) на уровне класса `ур`. Новое — своих
        школ (`schools`), а вместо взятого «любой школы» — любой школы, и оно снова такое: что
        забывается, видно по ответу рецепта ещё до замены (неверный ответ отвергнет `_заменить`).
        Заменить можно заклинание, у которого есть источник из известных этого класса (`known`, `_same_source` с
        `rid`: у героя нескольких классов чародей не забывает заклинание колдуна); замена снимает только этот
        источник — то же заклинание от расы, черты или другого класса остаётся (`_forget_source`).
        """
        def своё(x):
            return next((v for v in self.известные.get(x) or [] if v['known'] and self._same_source(v['from'], rid)),
                        None)

        можно = sorted((x for x in self.известные
                        if своё(x) and int(self.refs.records[x].get('spell_level') or 0) > 0),
                       key=lambda x: (int(self.refs.records[x]['spell_level']), ключ(x)))
        путь = '%s@%d#replace' % (rid, ур)
        ответ = self.выборы.get(путь)
        любой = isinstance(ответ, list) and bool(ответ) and ответ[0] in можно and своё(ответ[0])['any']

        def забыть(x):
            self._forget_source(x, своё(x)['from'])

        self._заменить(путь, sc['replace'].get('title') or 'Заменить заклинание', 'spells', можно,
                       self._список_класса(sc) if любой else self._своих_школ(sc),
                       self._own_spells(rid), забыть, lambda x: self._выучить(x, rid, True, любой), self.refs.title)

    def _заменить_выбранное(self, rid, при, b, ур, key_level):
        """
        Замена одного выбранного этой записью прежде (приём, воззвание) на уровне героя `ур` — новое берётся и его
        требования проверяются на нём; в ключе замены — уровень оси записи `key_level` (класса у записи класса, героя у
        черты): «Воин: Боевое превосходство@7#replace», «Адепт метамагии@8#replace».
        Варианты нового — все варианты её выборов того же вида; забытое уносит с собой то, что
        дало (`_забыть`). `replace.given` — данное без выбора, его тоже можно забыть («Родство
        со стихией»).
        """
        ключи = self._ключи_выбора()
        выборы = b.get('choices') or []
        вид = self.виды(выборы[0])[0]
        варианты = []
        for ch in выборы:
            варианты += [x for x in self.refs.expand(ключи[вид], ch.get(вид) or []) if x not in варианты]
        # забыть можно только взятое этой записью — её выборами и прежними заменами: воззвание
        # черты «Адепт таинств» замена воззваний колдуна не трогает, и наоборот
        своё = re.compile(r'%s(@\d+)?(#\d+)?#(choices/\d+|replace/new)$' % re.escape(rid))
        мои = {x for p, v in self.выборы.items() if своё.match(p) and isinstance(v, list) for x in v}
        известно = list(dict.fromkeys(u[0] for u in self.умения if u[0] in варианты))
        есть = [x for x in b['replace'].get('given') or [] if any(u[0] == x for u in self.умения)] \
            + [x for x in известно if x in мои]

        def забыть(x):
            # из взятых несколько раз («Копия магического предмета») забывается последняя
            последняя = max(i for i, u in enumerate(self.умения) if u[0] == x)
            self.умения.pop(последняя)
            if not any(u[0] == x for u in self.умения):
                self._забыть(x)

        уже = [x for x in известно if not self.refs.build(x).get('repeatable')]
        # путь — с уровнем замены вместо уровня взятия: «Адепт метамагии@8#replace» у черты с 4-го
        путь = '%s@%d%s#replace' % (rid, key_level, re.sub(r'^@\d+', '', при))
        self._заменить(путь, b['replace']['title'], вид, есть, {вид: варианты},
                       уже, забыть, lambda x: self.взять_умение(x, rid, при, ур), self.refs.title, требования=ур)

    def _заменить(self, путь, title, вид, есть, новое, уже, забыть, взять, имя, требования=None):
        """
        Замена — одна на всё (заклинание, приём, воззвание): по желанию, `путь` — что забыть
        (из `есть`, выпадающим списком), `путь/new` — что вместо (выбор `новое`, кроме `уже` и
        забытого). `забыть(x)` и `взять(x)` — что сделать с забытым и новым. `требования` —
        уровень, на котором проверить требования вариантов нового (воззвания).
        """
        if not есть:
            return
        x = self.выбор(путь, {'title': title, 'pick': 1, вид: есть}, открыть=False, доп={'optional': True})
        if not x:
            return
        забыть(x[0])
        self.через.append(путь)
        новые = self.выбор(путь + '/new', dict(новое, title='Вместо «%s»' % имя(x[0]), pick=1), list(уже) + x)
        if требования and self.все and self.все[-1]['path'] == путь + '/new':
            self.требования.append((self.все[-1], требования))
        for y in новые or []:
            взять(y)
        self.через.pop()

    def _забыть(self, rid):
        """
        Всё, что дала запись, которую заменили (воззвание, приём), — по метке источника: простое
        из `дано`, прибавки характеристик по журналу, заклинания и способы их наложения, владения,
        ресурсы, списки с источником первым в паре и словари «значение → источник». Новый
        накопитель сборки обязан иметь метку и попасть сюда — это сторожит тест.
        """
        for поле in self.дано:
            self.дано[поле] = [(r, v) for r, v in self.дано[поле] if r != rid]
        for _l, src, a, n in self.журнал:
            if src == rid:
                self.asi[a] -= n
        self.журнал = [x for x in self.журнал if x[1] != rid]
        # забытая запись снимается как источник; заклинание уходит, когда источников не осталось
        for x in list(self.известные):
            self._forget_source(x, rid)
        self.врождённые.pop(rid, None)
        self.класс_черты.pop(rid, None)
        for k in [k for k in self.взято if k[0] == rid]:
            self.взято.pop(k)
        if self.искусства and self.искусства[0] == rid:
            self.искусства = None
        for имя in ('ресурсы', 'способы', 'бонусные', 'дистанция', 'ac', 'прибавки', 'атаки', 'сл', 'к_урону',
                    'колдовство', 'доп_классы'):
            setattr(self, имя, [x for x in getattr(self, имя) if x[0] != rid])
        for имя in ('книга', 'мод_урона', 'доп_список'):
            setattr(self, имя, {x: r for x, r in getattr(self, имя).items() if r != rid})
        # всегда подготовленные — списком источников: опустевшие уходят
        self.всегда = {x: [r for r in rs if r != rid] for x, rs in self.всегда.items() if [r for r in rs if r != rid]}
        self.компетентность = [о for о in self.компетентность if о['source'] != rid]
        self.оружие_на_выбор = [о for о in self.оружие_на_выбор if о['source'] != rid]
        self.требования = [(о, ур) for о, ур in self.требования if о['source'] != rid]
        self.условия = [x for x in self.условия if x[0]['source'] != rid]
        self.откуда_ур = {k: [(r, l) for r, l in v if r != rid] for k, v in self.откуда_ур.items()}
        for (вид, x), откуда in list(self.откуда.items()):
            if rid in откуда:
                откуда[:] = [r for r in откуда if r != rid]
                if not откуда and x in self.владения[вид]:
                    self.владения[вид].remove(x)
