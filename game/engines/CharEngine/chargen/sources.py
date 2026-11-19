# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: что даёт герою запись справочника (поля `build`) — прибавки,
владения, умения, снаряжение, требования черт и компетентность.
"""
from .abilities import навыки, спасброски
from .refs import TOOLS_GENERAL, build_path, die_of_faults, numbered_ids
from .gearrow import needs_attunement
from .ownedline import is_line_mark, line_marks
from .sheet_html import to_html
from .slots import _named, add_to_stack, kit_contents, record_of, record_text, название
from .spells import уровни_замены

# Часть пути выбора стартового снаряжения: `<запись>#equipment/<строка>[/options/k][/choices/i]` (`снаряжение`); по
# ней повышение уровня запирает выбор снаряжения и без ответа (`levelup`).
STARTING_EQUIPMENT = '#equipment/'

# Ключи выбора компетентности → какие владения героя она удваивает.
КОМПЕТЕНТНОСТЬ = {'expertise': 'skills', 'expertise_tools': 'tools'}


def инструменты(refs):
    """
    Записи справочника инструментов, кроме справочных статей раздела «общее»; категории
    («Игровой набор») выбор раскрывает в свои записи.
    """
    return [rid for rid in refs.records if refs.file[rid] == 'tools' and refs.section[rid] != TOOLS_GENERAL]


# Вид владения, повтор которого — выбор другого того же вида, → «любой» этого вида.
ЛЮБЫЕ = {'skills': навыки, 'tools': инструменты}

# Справочники, выбранное из которых — пометка в скобках у умения, а не источник: магический
# предмет «Копии магического предмета» — не умение, а вещь (в стартовом снаряжении).
ПОМЕТКОЙ = ('magic-items',)

# Поля `build`, которые запись отдаёт в `дано` как есть (`Источники._дать_поля`): значением — если оно есть;
# списком — каждый элемент (`attack_ability_add`: характеристика атаки оружием под фильтр, «Проклятый воитель»;
# `magic_attacks`: пометка «Магическое» у атак оружием под фильтр, «Звериная душа»); парами — (ключ, значение) словаря.
ДАРЫ_ЗНАЧЕНИЕМ = ('initiative', 'unarmed_damage', 'unarmed_damage_empty', 'offhand', 'natural_weapon', 'size')
ДАРЫ_СПИСКОМ = ('attack_ability_add', 'magic_attacks', 'armor_no_stealth')
ДАРЫ_ПАРАМИ = ('passive', 'armor_dex_max', 'senses', 'senses_add')
# числа записи значением — после владений (`_числа_записи`): кость хитов, хиты сверх, порог крита, полмастерства
ДАРЫ_ЧИСЛАМИ = ('hit_die', 'hp_plus', 'crit', 'half_proficiency')


class Источники:
    def источник(self, rid, откуда=None, при='', кроме=()):
        """
        Применить `build` записи: владения, прибавки, выборы, ресурсы. `при` —
        «@8» у умения, которое даётся снова (`levels`): у его выборов свой ключ; черта,
        взятая этим выбором, получает тот же. `кроме` — поля `build`, которые заменила
        разновидность (`replaces`; id особенностей расы там же отсекает `_раса`).
        """
        b = self.refs.build(rid)
        broken = self._битый_die_of(rid, b)
        self._характеристики_записи(rid, b, кроме)
        self._дары_записи(rid, b, broken)
        self._владения_записи(rid, b, при)
        self._числа_записи(rid, b)
        self._пометки_записи(rid, b)
        self._заклинания_записи(rid, b, при)
        self._выборы_записи(rid, b, при)

    def _выборы_записи(self, rid, b, при):
        """
        Выборы записи (`choices`) и замены выбранного прежде (`replace`) по уровням: каждый выбор открывается
        (`_открыть_выбор`), ответ на действующий принимается (`_принять_выбор`).
        Выбор «вместо» другого (черта вместо увеличения характеристик): действует тот, на который есть ответ; пока нет
        ни одного, ждут ответа на основной. Замена выбранного прежде (`replace`: приёмы на 7/10/15, воззвание — на
        каждом уровне с 3-го) — на своём уровне, перед новыми выборами этого уровня; у черты — только после уровня, на
        котором она взята.
        """
        ключи = self._ключи_выбора()
        выборы = b.get('choices') or []
        замены = {ch['instead_of']: i for i, ch in enumerate(выборы) if ch.get('instead_of')}
        события = [(ch.get('level') or 0, 1, i) for i, ch in enumerate(выборы)]
        увеличения = self._уровни_увеличения() if (b.get('replace') or {}).get('asi') else ()
        события += [(n, 0, None) for n in уровни_замены(b.get('replace'), self.ур_класса, self.ур, увеличения)]
        for _n, _k, i in sorted(события):
            if i is None:
                self._заменить_выбранное(rid, при, b, _n)
                continue
            открыт = self._открыть_выбор(rid, b, при, i, выборы[i], замены)
            if открыт:
                self._принять_выбор(rid, b, при, i, ключи, *открыт)

    def _открыть_выбор(self, rid, b, при, i, ch, замены):
        """
        Выбор `i` записи в сборку: ступени по уровню, списки от класса другого выбора (`spell_list_from`), «вместо»
        (`instead_of`, `замены`), условные варианты, повтор уже взятого; открытый выбор — в сверки конца сборки
        (условия вариантов, требования черт и классов, компетентность, оружие). → (путь, выбор, ответ), если ответ
        есть и выбор действует; иначе None.
        """
        ch = self._ступени(ch)
        if (ch.get('level') or 0) > self.ур_класса:
            return None
        путь = '%s%s#choices/%d' % (rid, при, i)
        if ch.get('spell_list_from'):
            # Списки — класс, выбранный другим выбором этой записи; не выбран — выбора нет.
            класс = self.выборы.get('%s%s#%s' % (rid, при, ch['spell_list_from']))
            if not класс:
                return None
            ch = dict(ch, spell_list=класс)
        доп, действует = None, True
        if ch.get('instead_of'):
            основной = '%s%s#%s' % (rid, при, ch['instead_of'])
            доп, действует = {'instead_of': основной}, self.выборы.get(путь) is not None
        elif 'choices/%d' % i in замены:
            другой = '%s%s#choices/%d' % (rid, при, замены['choices/%d' % i])
            if self.выборы.get(другой) is not None:
                действует = False
                if self.выборы.get(путь) is not None:
                    self.ошибки.append('%s и %s: выбирается одно из двух' % (путь, другой))
        основа, ch = ch, self._с_условными(ch)
        уже = self._уже(rid, i, ch, b)
        # раскрытый до любых навыков (инструментов) выбор — и варианты, и вид ответа ниже
        ch = self._другое_при_повторе(ch, уже)
        значение = self.выбор(путь, ch, уже, открыть=действует, доп=доп)
        if ch.get('options_if') and self.все and self.все[-1]['path'] == путь:
            self.условия.append((self.все[-1], rid, ch['options_if'], основа))
        if 'feats' in ch and self.все and self.все[-1]['path'] == путь:
            self.требования.append((self.все[-1], self.ур))
        if 'classes' in ch and self.все and self.все[-1]['path'] == путь:
            self.требования.append((self.все[-1], ch.get('level') or self.ур))
        if self._компетентность(ch) and self.все and self.все[-1]['path'] == путь:
            # Владения могут прийти позже на том же уровне (навыки коллегии знаний):
            # варианты и ответ сверяются с ними в конце сборки.
            self.компетентность.append(self.все[-1])
        if 'weapons' in ch and (self._даёт_владение(ch) or ch.get('known_weapons') == 'only') \
                and ch.get('known_weapons') != 'show' and self.все and self.все[-1]['path'] == путь:
            # Класс приходит после расы: оружие, которое он даст, сверяется в конце сборки;
            # выбор из известного — тоже: владение может прийти позже; выбор и с известным
            # (`known_weapons: show`: оружие кенсэя) — нет: то, чем герой владеет, в нём остаётся
            self.оружие_на_выбор.append(self.все[-1])
        if not значение or not действует:
            return None
        return путь, ch, значение

    def _принять_выбор(self, rid, b, при, i, ключи, путь, ch, значение):
        """
        Ответ `значение` на действующий выбор `i` записи: взятое повторяемой записью, класс черты, заклинания,
        характеристики, пометка у умения (`ПОМЕТКОЙ`, значения выбора), компетентность, оружие и владения; выбранное
        умение, черта, заклинание — новый источник (`взять_умение`).
        """
        if b.get('repeatable'):
            self.взято.setdefault((rid, i), []).extend(значение)
        if 'spell_class' in ch:
            self.класс_черты[rid] = значение[0]
            self._пометить(rid, [значение[0].lower()])
            return
        if 'spell_list' in ch or 'spells' in ch or 'spellbook' in ch:
            for n, x in enumerate(значение):
                if 'spellbook' not in ch:
                    self._выучить(x, rid, bool(ch.get('known')))
                if ch.get('prepared'):
                    self.всегда[x] = rid
                # только ритуалом из ритуальной книги; раз в отдых без ячейки — ресурсом с
                # названием заклинания и источником, у двух — свой каждому
                res = ch.get('resource')
                if res:
                    res = dict(res, id=numbered_ids(res['id'], len(значение))[n])
                    self.ресурсы.append((rid, dict(res, name=self._имя_ресурса(x, rid), total=1)))
                self._как_накладывать(x, rid, ritual_only=ch.get('ritual_only'), book=ch.get('ritual_only'),
                                      resource=res, at_will=ch.get('at_will'), or_slot=ch.get('or_slot'),
                                      needs_prepared=ch.get('needs_prepared'))
            return
        if self._компетентность(ch):
            return
        if 'abilities' in ch:
            for a in значение:
                self._прибавить(a, ch.get('bonus') or 0, rid)
                if ch.get('max'):
                    self._дать('ability_cap', rid, (a, ch['max'], 'min'))
                if ch.get('save'):
                    self._дать('saves', rid, a)
                # характеристика заклинаний черты — та, которую она увеличила (Телепат); на месте: в
                # `врождённые` — своя копия выдачи (`_врождённые`), её же держит событие позднего заклинания
                if (b.get('spells') or {}).get('ability_from') == 'choices/%d' % i:
                    self.врождённые[rid]['ability'] = a
            return
        значения = self._значения_выбора()
        вид = self.виды(ch)[0]
        if ключи.get(вид) in ПОМЕТКОЙ:
            # выбранное — не источник, а пометка у умения: «Копия магического предмета
            # (Сумка хранения)»; сам предмет с описанием — в стартовые вещи (надеть и
            # настроить — лист), у умения вместо правила выбора из таблиц — ссылка на него
            предметы = [x for x in значение if self.refs.file.get(x) == 'magic-items']
            self._пометить(rid, [self.refs.title(x) for x in значение],
                           ' '.join('Копия «%s» — описание в «Снаряжении».' % x for x in предметы) or None)
            for x in предметы:
                v = {'id': x, 'ref': 'magic-items', 'name': x, 'count': 1, 'text': record_text(self.refs, x),
                     'копия': True}
                self.вещи.append(v)
                self.shares.append((rid, dict(v), v))
            return
        if ch.get('expert'):
            # навыки с компетентностью сразу (Благословение знаний)
            for x in значение:
                self._дать('expertise', rid, x)
        if вид in значения:
            # Вид урона и прочие значения — в скобках у названия умения в листе. Умение,
            # которое даётся снова (`levels`: избранный враг на 6 и 14), выбранного прежде
            # второй раз не предлагает.
            self._пометить(rid, [значения[вид].get(x, x) for x in значение])
            if not b.get('repeatable'):
                self.взято.setdefault((rid, i), []).extend(значение)
            return
        for x in значение:
            вид = next(k for k in self.виды(ch) if x in self.refs.expand(ключи[k], ch[k]))
            if вид == 'weapons':
                # вид оружия, выбранный записью, — признак фильтра `chosen` («Проклятый воитель»);
                # с `monk_weapon` выбранное этим выбором — монашеское оружие (оружие кенсэя)
                self._дать('chosen_weapons', rid, x)
                if ch.get('monk_weapon'):
                    self._дать('monk_weapon', rid, x)
            if вид in self.владения and not self._даёт_владение(ch):
                # не владение, а строка атаки от умения («Оружие договора (длинный меч)») или
                # выбор из известного (`known_weapons: only`) — только признак выше
                if ch.get('attack_row'):
                    self._дать('attack_row', rid, (x, ch['attack_row']))
                continue
            if вид in self.владения:
                self._владение(вид, x, rid)
                continue
            # Выбрано умение, черта, заклинание — это новый источник. Умение, всё
            # дело которого — выбор («Боевой стиль», «Черта» варианта человека), в листе
            # заменяет выбранное; умение с чем-то ещё («Боевое превосходство» — кости)
            # остаётся.
            if set(b) == {'choices'}:
                self.умения = [u for u in self.умения if u[0] != rid]
            self.через.append(путь)
            self.взять_умение(x, rid, при, ch.get('level') or self.ур)
            self.через.pop()

    def _битый_die_of(self, rid, b):
        """
        Битый `die_of` записи (записи нет или у неё нет броска умения `die.dice`) — ошибка сборки; запись, взятая
        снова (`levels`), не повторяет ошибку; строку атаки и пометку числом с ним лист не строит
        (`broken_die_of`). → [(путь, текст)].
        """
        broken = die_of_faults(rid, b, self.refs.records)
        self.ошибки += [text for _path, text in broken if text not in self.ошибки]
        self.broken_die_of |= {(rid, path) for path, _text in broken}
        return broken

    def _характеристики_записи(self, rid, b, кроме):
        """
        Прибавки записи к характеристикам (`asi`, если разновидность их не заменила — `кроме`) с пределом `asi_max`;
        предел выше 20 — новый предел значения; том или руководство (`asi_max_raise`) поднимает и предел — с этого
        уровня.
        """
        if 'asi' not in кроме:
            for a, n in (b.get('asi') or {}).items():
                self._прибавить(a, n, rid, b.get('asi_max'))
                # предел выше 20 — новый предел значения (Дикий чемпион — 24)
                if (b.get('asi_max') or 0) > 20:
                    self._дать('ability_cap', rid, (a, b['asi_max'], 'max'))
        # том или руководство: и предел характеристики выше на столько же — с этого уровня
        if b.get('asi_max_raise'):
            for a in b.get('asi') or {}:
                self._дать('ability_raise', rid, (a, b['asi_max_raise'], self.ур))

    def _дары_записи(self, rid, b, broken):
        """
        Что запись даёт герою до владений: поля `build` в `дано` таблицами (`ДАРЫ_ЗНАЧЕНИЕМ`, `ДАРЫ_СПИСКОМ`,
        `ДАРЫ_ПАРАМИ`), скорости, боевые искусства, бонусные действия, своя строка атаки умения (с битым `die_of` —
        нет), подъёмная сила на размер больше, штраф скорости тяжёлого доспеха. Поля `дано` друг от друга не зависят
        (`_дать` дописывает в список своего поля), порядок между разными полями не важен.
        """
        self._дать_поля(rid, b, ДАРЫ_ЗНАЧЕНИЕМ, ДАРЫ_СПИСКОМ, ДАРЫ_ПАРАМИ)
        # Прибавка к скорости с условием записи (`build.if`: Быстрое передвижение — не в тяжёлом
        # доспехе) — после КД, когда видно, что надето; по уровню (`speed_levels`) — так же.
        if b.get('speed_bonus') and b.get('if'):
            self._дать('speed_if', rid, (b['if'], [{'level': 1, 'bonus': b['speed_bonus']}]))
        elif b.get('speed_bonus'):
            self._дать('speed_bonus', rid, b['speed_bonus'])
        if b.get('speed_levels'):
            self._дать('speed_if', rid, (b.get('if'), b['speed_levels']))
        # та же прибавка — и к своим скоростям этих видов, если они есть («Превосходная мобильность»: лазание, плавание)
        if b.get('speed_bonus') and b.get('speed_bonus_kinds'):
            self._дать('speed_bonus_kinds', rid, (b.get('if'), b['speed_bonus_kinds'], b['speed_bonus']))
        self._give_speed(rid, b.get('speed'))
        if b.get('martial_arts'):
            self.искусства = (rid, b['martial_arts'])
        self.бонусные += [(rid, x) for x in b.get('bonus_actions') or []]
        # своя строка атаки умения («Луч сияющего солнца») — отдельно от строк выбора оружия
        # (`attack_row` выбора: строка от выбранного оружия); с битым `die_of` строки нет — ошибка выше
        if b.get('attack_row') and not any(path.startswith(build_path('attack_row') + '.') for path, _text in broken):
            self._строка_умения_данные(rid, b['attack_row'])
        if b.get('carry_size_up'):
            self._дать('carry_size_up', rid)
        # 0 — тоже дар (дварф: штрафа нет), поэтому `in`, а не значение
        if 'heavy_armor_speed' in b:
            self._дать('heavy_armor_speed', rid, b['heavy_armor_speed'])

    def _дать_поля(self, rid, b, значением=(), списком=(), парами=()):
        """
        Поля `build` записи — в `дано` как есть: `значением` — значение поля, если оно есть; `списком` — каждый
        элемент списка; `парами` — каждая пара словаря (ключ, значение).
        """
        for k in значением:
            if b.get(k):
                self._дать(k, rid, b[k])
        for k in списком:
            for x in b.get(k) or []:
                self._дать(k, rid, x)
        for k in парами:
            for x, n in (b.get(k) or {}).items():
                self._дать(k, rid, (x, n))

    def _владения_записи(self, rid, b, при):
        """
        Владения записи (навыки, инструменты и прочие виды `владения`), спасброски, компетентность `expert`.
        Навык или инструмент, который у героя уже есть, — выбор другого того же вида (PHB, гл. 4; из названного
        `on_repeat`, если есть); после всей выдачи записи, чтобы выбор не предложил её же следующее владение.
        Навык с компетентностью (`expert`: «Выживальщик» — «если ещё не владеете») — не повтор: владение остаётся,
        компетентность — в нём же. Спасбросок, который уже есть, — повтор, только если запись называет, из чего
        выбрать (`on_repeat.saves`: «Железный разум»); иначе второй раз ничего не даёт.
        """
        повторы = []
        for вид in self.владения:
            for i, x in enumerate(b.get(вид) or []):
                if вид in ЛЮБЫЕ and x in self.владения[вид] and not (вид == 'skills' and b.get('expert')):
                    повторы.append((вид, i, x))
                else:
                    self._владение(вид, x, rid)
        for i, a in enumerate(b.get('saves') or []):
            if a in self.saves and 'saves' in (b.get('on_repeat') or {}):
                повторы.append(('saves', i, a))
            else:
                self._дать('saves', rid, a)
        for вид, i, x in повторы:
            self._вместо_повтора(вид, i, x, rid, при, b)
        if b.get('expert'):
            for x in b.get('skills') or []:
                self._дать('expertise', rid, x)

    def _числа_записи(self, rid, b):
        """
        Числа и запасы записи: кость хитов, хиты сверх, порог крита, полмастерства (`ДАРЫ_ЧИСЛАМИ`), ресурс, КД,
        прибавка к оружию, атаки за действие, компетентность во всех инструментах, СЛ в табло, заклинательство и
        врождённые заклинания.
        """
        self._дать_поля(rid, b, ДАРЫ_ЧИСЛАМИ)
        if b.get('resource'):
            self.ресурсы.append((rid, b['resource']))
        if b.get('ac'):
            self.ac.append((rid, b['ac']))
        if b.get('weapon_bonus'):
            self.прибавки.append((rid, b['weapon_bonus']))
        if b.get('attacks'):
            self.атаки.append((rid, b['attacks']))
        if b.get('expertise_tools_all'):
            self._дать('expertise_tools_all', rid)
        if b.get('save_dc') and not b['save_dc'].get('in_feature') and b['save_dc'].get('level', 1) <= self.ур_героя:
            # СЛ в табло; `in_feature` — в скобках у умения («Пугающее присутствие (СЛ 14)»)
            self.сл.append((rid, b['save_dc']))
        if b.get('spellcasting'):
            self.колдовство.append((rid, b['spellcasting'], self.ур))
        if b.get('spells'):
            self._врождённые(rid, b['spells'])

    def _пометки_записи(self, rid, b):
        """
        Пометки записи (`marks`): к строке владения («Первичный (Ауран)») и к чувству («если может слышать») —
        `ownedline.line_marks`; прочие — к умению, по уровню (`levels`; `replace` — вместо прежних).
        """
        for x in line_marks(b.get('marks')):
            self._дать('line_marks', rid, x)
        for m in b.get('marks') or []:
            if is_line_mark(m):
                continue
            if m.get('marks'):
                self._дать('marks', rid, (m['of'], m['marks']))
            if m.get('levels'):
                # `replace` — эти пометки вместо прежних (круг луны — свои пределы Дикого облика)
                self._дать('marks_levels', rid, (m['of'], m['levels'], bool(m.get('replace'))))

    def _заклинания_записи(self, rid, b, при):
        """
        Заклинания записи без выбора: прибавка к урону заклинаний с уровня класса, заклинания класса (заговор «Свет»
        домена света; известное — другим, `learn_other`), в книгу волшебника, всегда подготовленные (домен) — с уровня
        класса; модификатор к урону заговоров и заклинаний, дополнительные списки, дистанция.
        """
        if b.get('spell_damage') and b['spell_damage'].get('level', 0) <= self.ур_класса:
            self.к_урону.append((rid, b['spell_damage']))
        for i, x in enumerate(b.get('learn') or []):
            if x not in self.известные:
                self._выучить(x, rid, False)
            elif b.get('learn_other'):
                self._вместо_известного(rid, '%s%s#learn/%d' % (rid, при or '', i), x)
        for x in b.get('spellbook_add') or []:
            self.книга.setdefault(x, rid)
        for стр in b.get('always_prepared') or []:
            if стр['level'] <= self.ур_класса:
                for x in стр['spells']:
                    self.всегда.setdefault(x, rid)
        self._дать_поля(rid, b, ('cantrip_mod',))
        for x in b.get('spell_mod') or []:
            self.мод_урона[x] = rid
        for x in b.get('spell_list_add') or []:
            self.доп_список.setdefault(x, rid)
        if b.get('spell_list_add_classes'):
            self.доп_классы.append((rid, b['spell_list_add_classes']))
        if b.get('spell_range') and rid not in [r for r, _п in self.дистанция]:
            self.дистанция.append((rid, b['spell_range']))

    def _join_pools(self):
        """
        Ресурс, который прибавляется к чужому запасу (`build.resource.adds_to` — id по порядку: кость «Воинского
        адепта» при костях превосходства мастера — ещё одна кость его запаса, PHB): есть у героя своя строка одного из
        них — его единицы идут к первой такой (`pool_adds`), своей строки нет; ни одной — своя строка как есть.
        Своя строка — у ресурса без `adds_to`; прибавляемый, которому прибавиться не к чему, тоже своя, и к ней идут те, что
        называют его (адепт без мастера — своя строка, к ней — «Превосходная техника»): сначала свои — те, чьи `adds_to`
        не называют другого прибавляемого. Отдельным проходом после сбора всех источников.
        """
        own = {res['id'] for _rid, res in self.ресурсы if not res.get('adds_to')}
        pending = [x for x in self.ресурсы if x[1].get('adds_to')]
        joined = set()
        while pending:
            moved = False
            for rid, res in list(pending):
                target = next((i for i in res['adds_to'] if i in own), None)
                if target:
                    self.pool_adds.setdefault(target, []).append((rid, res))
                    joined.add(id(res))
                    pending.remove((rid, res))
                    moved = True
            if moved:
                continue
            ids = {res['id'] for _rid, res in pending}
            alone = [x for x in pending if not ids & set(x[1]['adds_to'])] or pending[:1]
            for x in alone:
                own.add(x[1]['id'])
                pending.remove(x)
        self.ресурсы = [x for x in self.ресурсы if id(x[1]) not in joined]

    def _строка_умения_данные(self, rid, row):
        """
        Своя строка атаки записи (`build.attack_row`) — в `дано` (`feature_row`), если в ней есть
        всё, чем её считать: урон `damage` с костью (`dice` или `die_of` — запись с броском умения
        `die.dice`; запись без броска — ошибка сборки при приёме записи, `источник`, строка сюда не
        доходит) и характеристика `abilities`.
        Строке-оружию (`category` — категория оружия) характеристика не нужна — она от категории;
        безоружному удару (`unarmed`) не нужен и урон — он от безоружного удара. Словарь требовать
        их не может — форма общая с выбором оружия; чего нет — ошибка сборки, строки нет.
        """
        нужно = ('damage',) if row.get('category') else () if row.get('unarmed') else ('damage', 'abilities')
        нет = [k for k in нужно if not row.get(k)]
        # категория — категория оружия (характеристика атаки `attack_ability`), не вид оружия
        if row.get('category') and not self.refs.build(row['category']).get('attack_ability'):
            нет.append('категории оружия (`category` «%s» — не категория)' % row['category'])
        урон = row.get('damage') or {}
        # кость: своя (`dice`), кость умения (`die_of`); у безоружного удара может не быть никакой
        if урон and not урон.get('dice') and not урон.get('die_of') and not row.get('unarmed'):
            нет.append('кости (`damage.dice` или `damage.die_of`)')
        if нет:
            self.ошибки.append('%s: строка атаки умения (`attack_row`) без %s' % (rid, ', '.join(нет)))
            return
        self._дать('feature_row', rid, row)

    def взять_умение(self, x, rid, при, ур):
        """
        Умение (черта), выбранное записью `rid`, — в список и источником. Взятое снова
        (`repeatable`) — со своими выборами: «…#2#choices/0» у второй копии, если пути первой
        заняты (черта на 4 и на 6 уровне и так различается: «@4», «@6»). Уровень источника
        `ур` — уровень выбора («Ещё две инфузии» на 6, замена — на своём): от него ступени
        вариантов (`_ступени`) и требования.
        """
        копия, n = '', 1
        while any(p.startswith('%s%s%s#' % (x, при, копия)) for p in self.использовано):
            n += 1
            копия = '#%d' % n
        self.умение(x, x)
        прежний, self.ур = self.ур, ур
        self.источник(x, rid, при + копия)
        self.ур = прежний

    def _класс_героя(self):
        """Класс героя (мультикласса конструктор пока не собирает)."""
        return ((self.r.get('classes') or [{}])[0]).get('class')

    def _мировоззрение(self):
        """Мировоззрение героя — id записи мировоззрения (`Refs.alignments`) — или None: в рецепте его
        нет или оно не из справочника («Хаотично-добрая»)."""
        мир = self.r.get('alignment')
        return мир if мир in dict(self.refs.alignments()) else None

    def _уровни_увеличения(self):
        """Уровни класса героя с «Увеличением характеристик» — умение, которое даётся снова и даёт черту."""
        for rid, _rec in self.refs.where('classes', {'class': self._класс_героя()}):
            b = self.refs.build(rid)
            if b.get('levels') and any('feats' in ch for ch in b.get('choices') or []):
                return b['levels']
        return []

    def _ступени(self, ch):
        """
        Список вариантов строками «с уровня N» (`[{level, items}]`: копируемые предметы — с
        2-го, 6-го, 10-го, 14-го уровня класса) — плоским списком строк, достигнутых на уровне
        `self.ур`, на котором дан этот выбор.
        """
        for k in self.виды(ch):
            if ch[k] and isinstance(ch[k][0], dict):
                ch = dict(ch, **{k: [x for стр in ch[k] if стр['level'] <= self.ур for x in стр['items']]})
        return ch

    def _вместо_повтора(self, вид, i, x, rid, при, b):
        """
        Повтор навыка, инструмента или спасброска `x` (`build.<вид>[i]` записи `rid`) — выбор другого того же вида,
        кроме имеющихся: `"Народный герой#skills/0"`; из названного записью на повтор (`build.on_repeat.<вид>`,
        категория — её записи: инструменты изобретателя — только ремесленника), без него — из любых (`ЛЮБЫЕ`).
        Спасбросок — выбором характеристики (ключ выбора `abilities`, без прибавки), ответ — владение спасброском
        (`"…Железный разум#saves/0"`). Выбирать не из чего — заметка, открытого выбора нет. Выбранное — владение от
        этой записи; сам повтор второй раз в `откуда` не пишется.
        """
        названо = (b.get('on_repeat') or {}).get(вид)
        if вид == 'saves':
            что = 'спасбросок ' + спасброски(self.refs, [x])
            ключ, варианты, уже = 'abilities', названо, self.saves
        else:
            что = self.refs.short(x)
            ключ, варианты = вид, self.refs.expand(вид, названо) if названо else ЛЮБЫЕ[вид](self.refs)
            уже = self._уже(rid, None, {вид: варианты}, b)
        if not [y for y in варианты if y not in уже]:
            self.заметки.append('%s: «%s» уже есть, вместо повтора выбирать не из чего' % (self.refs.short(rid), что))
            return
        значение = self.выбор('%s%s#%s/%d' % (rid, при, вид, i), {ключ: варианты, 'title': 'Вместо повтора: ' + что},
                              уже, доп={'instead': x})
        for y in значение or []:
            if вид == 'saves':
                self._дать('saves', rid, y)
            else:
                self._владение(вид, y, rid)

    @staticmethod
    def _даёт_владение(ch):
        """
        Выбор оружия даёт владение — кроме выбора строки атаки (`attack_row`: оружие договора —
        не владение, а строка) и выбора из известного (`known_weapons: only`: оружие «Проклятого
        воителя» — из того, которым герой владеет): тогда оружие, которым герой уже владеет, тоже
        среди вариантов.
        """
        return not (ch.get('attack_row') or ch.get('known_weapons') == 'only')

    def _с_условными(self, ch):
        """
        Варианты по условию (`options_if`: луки и арбалеты договора — с «Улучшенным оружием
        договора») — в списки выбора; условие проверяет `_проверить_условия` в конце сборки.
        """
        for группа in ch.get('options_if') or []:
            for k, v in группа.items():
                if k != 'requires':
                    было = list(ch.get(k) or [])
                    ch = dict(ch, **{k: было + [x for x in v if x not in было]})
        return ch

    def _другое_при_повторе(self, ch, уже):
        """
        PHB, гл. 4 «Предыстории»: владение одним и тем же из двух разных источников — можно
        выбрать другое того же вида. Выбор навыков или инструментов, где без имеющихся у героя
        вариантов меньше, чем `pick` («Низкорослое проворство» у того, кто владеет и Акробатикой,
        и Атлетикой), — из любых навыков (инструментов), как у повтора в `_вместо_повтора`.
        Свободные варианты считаются по всем видам выбора вместе: «навык или язык» самурая, где
        все навыки уже есть, — из языков, без раскрытия навыков (XGE: «или вместо этого язык»).
        Выбор с компетентностью (`expert`) не раскрывается: повтора владения у него нет, имеющиеся
        навыки остаются в вариантах (`_уже`).
        """
        if ch.get('expert') or not any(вид in ch for вид in ЛЮБЫЕ):
            return ch
        ключи = self._ключи_выбора()
        свободно = [x for k in self.виды(ch) if k in ключи
                    for x in self.refs.expand(ключи[k], ch[k]) if x not in уже]
        if len(свободно) >= ch.get('pick', 1):
            return ch
        return dict(ch, **{вид: любые(self.refs) for вид, любые in ЛЮБЫЕ.items() if вид in ch})

    def _уже(self, rid, i, ch, b):
        """
        Что второй раз не предлагается: Полуэльфу — язык кроме Общего и Эльфийского, второй
        боевой стиль — кроме первого, приёмы — кроме изученных, черта — кроме взятых (если её
        нельзя брать снова), оружие — кроме того, которым герой уже владеет (и категорией; что
        дадут источники позже — класс после расы, — убирает `_проверить_оружие_на_выбор`); с
        `known_weapons: show` (оружие кенсэя) — кроме выбранного этой записью прежде, известное
        остаётся; заклинание — кроме тех, что уже даёт этот источник (`_own_spells`; другого — с пометкой
        `known_from`), компетентность — кроме выбранной прежде и уже
        выданной к этому месту сборки (`expert`: «Благословение знаний», «Выживальщик» — для
        черт «Эксперт в навыке», «Вундеркинд»). Выборы компетентности плута и барда, и те, что
        с `level` 6 и 10, собираются вместе с записью 1-го уровня и выданное подклассом позже
        («Выживальщик» скаута) не видят. Сам выбор с `expert` («Благословение знаний»)
        предлагает и навыки во владении: компетентность — в имеющемся, без второго владения.
        Повторяемая черта во второй раз — без выбранного в первый.
        """
        виды = self.виды(ch)
        уже = []
        for k in виды:
            if k == 'weapons' and not self._даёт_владение(ch):
                continue
            if k == 'weapons' and ch.get('known_weapons') == 'show':
                уже += sorted(self._выбранное_оружие(rid))
            elif k == 'weapons':
                уже += [x for x in self.refs.expand('equipment', ch[k]) if self._владеет(k, x)]
            elif k == 'skills' and ch.get('expert'):
                continue
            elif k in self.владения:
                уже += self.владения[k]
            elif k == 'feats':
                уже += [u[0] for u in self.умения if not self.refs.build(u[0]).get('repeatable')]
            elif k == 'classes':
                уже += [u[0] for u in self.умения if not self.refs.build(u[0]).get('repeatable')]
            elif k in ('spell_list', 'spells'):
                уже += self._own_spells(rid)
            elif k in КОМПЕТЕНТНОСТЬ:
                уже += [x for о in self.компетентность for x in о['value'] or []]
                уже += sorted(self.удвоено)
        if b.get('repeatable') or any(k in self._значения_выбора() for k in виды):
            уже += self.взято.get((rid, i), [])
        return уже

    def _прибавить(self, a, n, rid, предел=None):
        """
        Прибавка к характеристике; с `предел` («при максимуме 20») лишнее пропадает — предел
        выше на тома, прочитанные к этому уровню (`asi_max_raise`).
        """
        if предел is not None and self.база is not None:
            предел += sum(n for aa, n, l in self._данное('ability_raise') if aa == a and l <= self.ур)
            n = max(0, min(n, предел - self.база[a] - self.asi[a]))
        self.asi[a] += n
        self.журнал.append((self.ур, rid, a, n))

    def _пометить(self, rid, подписи, текст=None):
        """
        «Стихийный адепт» → «Стихийный адепт (огонь)» — у последнего умения этой записи:
        подписи ложатся в его скобки при источнике, помеченное снова — туда же («Избранный
        враг (драконы, нежить)»). Строку собирает `_с_костью` при листе. `текст` — вместо
        текста записи у этого умения (копия изобретателя — ссылкой на предмет).
        """
        for u in reversed(self.умения):
            if u[0] == rid:
                u[3].extend(подписи)
                if текст:
                    u[2] = текст
                return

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
        на уровне `ур`: все ключи вместе, `any` — хотя бы одно требование из списка («Безумное
        проклятие»: «Сглаз» или умение-проклятие).
        """
        # требование записи класса (воззвания) — только герою этого класса: «Адепт таинств»
        # волшебнику даёт лишь воззвания без требований
        чей = (self.refs.records.get(fid) or {}).get('class')
        if req and чей and чей != self._класс_героя():
            return False
        хар = req.get('abilities') or {}
        if хар and self.база is not None and not any(
                self.база[a] + sum(n for l, src, aa, n in self.журнал if aa == a and l <= ур and src != fid) >= мин
                for a, мин in хар.items()):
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
        # класс героя («требуется настройка бардом»); мультикласса сборка не собирает — класс один
        if req.get('class') and self._класс_героя() not in req['class']:
            return False
        # мировоззрение героя; не указано — не знает, не «нет» (не из справочника — ошибка
        # сборки, `_сверка_идеала`); `text` — проверяет мастер, здесь не проверяется. Мировоззрение — только
        # требованию с ним: `_мировоззрение` просматривает справочник, а проверок требований в сборке тысячи
        if req.get('alignment') and (мир := self._мировоззрение()) and мир not in req['alignment']:
            return False
        # воззвания: уровень класса, умение (договор), известное заклинание — полученные не
        # позже уровня выбора: договор 3 уровня не открывает воззвание, взятое на 2-м
        if req.get('class_level') and ур < req['class_level']:
            return False
        if req.get('feature') and not any(u[0] == req['feature'] and u[4] <= ур for u in self.умения):
            return False
        # известное заклинание — по самому раннему из источников; заклинание вещи героем не известно (`item_spells`)
        if req.get('spell') and min((v['level'] for v in self.известные.get(req['spell']) or []
                                     if v['from'] not in self.item_spells), default=ур + 1) > ур:
            return False
        return not req.get('any') or any(self._выполнено(x, fid, ур) for x in req['any'])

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
        Варианты по условию (`options_if`) — по итогу сборки, на нынешнем уровне класса (выбор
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
                if self._выполнено(req, rid, self.ур_класса):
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

    def умение(self, rid, имя=None, откуда=None):
        """
        Умение в список; `откуда` — чьё оно, первым в скобках: «Тёмное зрение (дварф)». Уровень,
        на котором получено, — для требований выборов прежних уровней (договор колдуна).
        """
        rec = self.refs.get(rid)
        self.умения.append([rid, имя or rec.get('title') or rid, rec.get('text') or '',
                            [откуда] if откуда else [], self.ур])

    def снаряжение(self, rid):
        for i, c in enumerate(self.refs.build(rid).get('equipment') or []):
            self.состав(c, '%s%s%d' % (rid, STARTING_EQUIPMENT, i))

    def состав(self, c, путь):
        """
        Состав строки снаряжения (`build.contents`) — в вещи и монеты: вариант из `options`
        (с `optional` — по желанию), записи с количеством, вещи без записи, выборы. `same_as` —
        то, что выбрано в другом выборе записи; выбрано там не из этого списка (гильдейский
        купец взял язык, а не ремесленный инструмент) — этот выбор задаётся сам. Вещи — с путём выбора, который их
        дал (`путь` строки или варианта, `путь/choices/i` выбора): доли набора (`kit_shares`).
        """
        if c.get('options'):
            for k in self.выбор_варианта(путь, c):
                self.состав(c['options'][k], '%s/options/%d' % (путь, k))
        for ref in ('equipment', 'tools'):
            for rid, n in (c.get(ref) or {}).items():
                self._вещь(rid, ref, n, путь)
        # свободная вещь набора («Карта города»): текст записи — в набор разметкой листа, одной у листа и у долей набора
        for it in c.get('items') or []:
            self._to_kit({'id': None, 'ref': None, 'name': it['name'], 'count': it.get('count', 1),
                          'text': to_html(it.get('text'))}, путь)
        for a, n in (c.get('coins') or {}).items():
            self.монеты[a] = self.монеты.get(a, 0) + n
        ключи = self._ключи_выбора()
        for i, ch in enumerate(c.get('choices') or []):
            k = next((k for k in ch if k in ключи), None)
            if ch.get('same_as'):
                # Тот же выбор, что уже сделан в этой записи: второй раз не спрашивается.
                было = self.выборы.get('%s#%s' % (путь.split('#')[0], ch['same_as']))
                if было is None or set(было) & set(self.refs.expand(ключи[k], ch[k])):
                    for x in было or []:
                        self._вещь(x, ключи[k], 1, '%s/choices/%d' % (путь, i))
                    continue
            значение = self.выбор('%s/choices/%d' % (путь, i), ch)
            for x in значение or []:
                self._вещь(x, ключи[k], 1, '%s/choices/%d' % (путь, i))

    def _вещь(self, rid, ref, n, path):
        """
        Вещь записи `rid` (справочник `ref`: снаряжение, инструменты) — `n` штук в стартовый набор (`_to_kit`) от выбора
        `path`. Набор снаряжения (`slots.kit_contents`: «Набор путешественника») — не вещь: в набор ложатся его вещи,
        каждая своей записью, числом из состава на `n`.
        """
        parts = kit_contents(self.refs, rid, n)
        for x, k in parts:
            self._вещь(x, self.refs.file[x], k, path)
        if not parts:
            self._to_kit({'id': rid, 'ref': ref, 'name': rid, 'count': n, 'text': ''}, path)

    def kit_shares(self):
        """
        Доли стартового набора по выборам — строки листа с путём выбора, который их дал (`from`: строка снаряжения
        записи, вариант `…/options/k`, выбор `…/choices/i`; копия изобретателя — id умения): название с «×N», описание
        (своё или записи), ссылка, надето и настроено ли в наборе, `infusion` у копии. По ним сервер конструктора
        меняет список при смене набора (`inventory.follow_kit`): выбор, чьи доли не изменились, вещей не трогает.
        """
        return [dict({'from': path, 'name': _named(row['name'], row['count']),
                      'text': row['text'] or record_text(self.refs, row['id']), 'worn': bool(v.get('worn'))},
                     **({'attuned': bool(v.get('attuned'))}
                        if row['id'] and needs_attunement(self.refs.records.get(row['id']) or {}) else {}),
                     **({'ref': {'id': row['id']}} if row['id'] else {}),
                     **({'infusion': True} if row.get('копия') else {}))
                for path, row, v in self.shares]

    def _to_kit(self, row, path):
        """
        Вещь стартового набора (`{id, ref, name, count, text}`; `id` нет у вещи без записи) — тем же правилом стопки,
        что `dm char item --add` (`slots.add_to_stack`, шаг 7.2), одним на записи и свободные `items`: набор
        прогоняется строками листа (`_kit_row`), и из ответа правила берётся, куда легла вещь. Та же вещь (название и
        запись, своё — текст не из записи) ложится в строку числом; строка без записи, в которую легла запись, получает
        её («Набор для грима» предыстории и инструмент класса); иначе — своей строкой под свободным названием («Кинжал
        №2» со своим текстом рядом с «Кинжалом»). Копия изобретателя в стопку не идёт (`slots._stackable`). Свободная
        вещь, чьё название — запись снаряжения (`slots.record_of`, то же у `slots.renamed`), — эта запись со своим
        текстом: «Священный символ» Прислужника. Доля выбора `path` — в `shares` (`kit_shares`).
        """
        rid = row['id'] or record_of(self.refs, {'name': row['name']})
        if rid != row['id']:
            row = dict(row, id=rid, ref=self.refs.file[rid])
        probes = [_kit_row(v) for v in self.вещи]
        rows, _name, _moved = add_to_stack(self.refs, probes, _kit_row(row))
        if len(rows) == len(probes):
            # легла в стопку: строка, которую правило поменяло
            i = next(i for i, (a, b) in enumerate(zip(probes, rows)) if a != b)
            self.вещи[i]['count'] += row['count']
            got, v = rows[i], self.вещи[i]
        else:
            got, v = rows[-1], dict(row, name=название(rows[-1]))
            self.вещи.append(v)
        rid = (got.get('ref') or {}).get('id')
        if rid and not v['id']:
            v.update(id=rid, ref=self.refs.file.get(rid))
        self.shares.append((path, dict(row, id=row['id'] or rid), v))


def _kit_row(v):
    """
    Вещь стартового набора сборки — строкой листа для правила стопки: название с «×N», свой текст, ссылка на запись,
    у копии изобретателя — отметка `infusion`.
    """
    return dict({'name': _named(v['name'], v['count']), 'text': v['text']},
                **({'ref': {'id': v['id']}} if v['id'] else {}), **({'infusion': True} if v.get('копия') else {}))
