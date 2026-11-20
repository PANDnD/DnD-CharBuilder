# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: что даёт герою запись справочника (поля `build`) — прибавки,
владения, умения, снаряжение, требования черт и компетентность.
"""
from .abilities import навыки
from .levelscale import hero_level_at
from .refs import NO_STACK_BEST, TOOLS_GENERAL, build_path, die_of_faults, numbered_ids
from .ownedline import is_line_mark, line_marks
from .slots import record_text
from .spells import уровни_замены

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
    def источник(self, rid, откуда=None, при='', кроме=(), b=None, root=''):
        """
        Применить `build` записи: владения, прибавки, выборы, ресурсы. `при` —
        «@8» у умения, которое даётся снова (`levels`): у его выборов свой ключ; черта,
        взятая этим выбором, получает тот же. `кроме` — поля `build`, которые заменила
        разновидность (`replaces`; id особенностей расы там же отсекает `_раса`). `b` — сборка вместо `build` записи, `root`
        — её место в `build` для путей выборов: класс, взятый не первым (`multiclass._enter_class`), —
        `"Плут#multiclass/choices/0"`, повтор инструмента `"Плут#multiclass/tools/0"`.
        """
        b = self.refs.build(rid) if b is None else b
        broken = self._битый_die_of(rid, b)
        self._характеристики_записи(rid, b, кроме)
        self._дары_записи(rid, b, broken)
        self._владения_записи(rid, b, при, root)
        self._числа_записи(rid, b)
        self._пометки_записи(rid, b)
        self._заклинания_записи(rid, b, при)
        self._выборы_записи(rid, b, при, root)

    def _выборы_записи(self, rid, b, при, root=''):
        """
        Выборы записи (`choices`) и замены выбранного прежде (`replace`) по уровням: каждый выбор открывается
        (`_открыть_выбор`), ответ на действующий принимается (`_принять_выбор`).
        Выбор «вместо» другого (черта вместо увеличения характеристик): действует тот, на который есть ответ; пока нет
        ни одного, ждут ответа на основной. Замена выбранного прежде (`replace`: приёмы на 7/10/15, воззвание — на
        каждом уровне с 3-го) — на своём уровне, перед новыми выборами этого уровня; у черты — только после уровня, на
        котором она взята. Уровни выборов и замен — в оси записи (`axis_level`: класса у записи класса, героя у прочих);
        замена идёт уровнем героя этого уровня оси (`hero_level_of`), ключ замены — уровнем оси. `root` — место сборки
        `b` в `build` записи (`источник`).
        """
        ключи = self._ключи_выбора()
        выборы = b.get('choices') or []
        замены = {ch['instead_of']: i for i, ch in enumerate(выборы) if ch.get('instead_of')}
        события = [(ch.get('level') or 0, 1, i) for i, ch in enumerate(выборы)]
        увеличения = self._уровни_увеличения() if (b.get('replace') or {}).get('asi') else ()
        события += [(k, 0, None) for k in уровни_замены(b.get('replace'), self.axis_level(rid),
                                                        self.axis_level(rid, self.ур), увеличения)]
        for k, _order, i in sorted(события, key=lambda e: (e[0], e[1], e[2] or 0)):
            if i is None:
                self._заменить_выбранное(rid, при, b, self.hero_level_of(rid, k), k)
                continue
            открыт = self._открыть_выбор(rid, b, при, i, выборы[i], замены, root)
            if открыт:
                self._принять_выбор(rid, b, при, i, ключи, *открыт)

    def _открыть_выбор(self, rid, b, при, i, ch, замены, root=''):
        """
        Выбор `i` записи в сборку: ступени по уровню, списки от класса другого выбора (`spell_list_from`), «вместо»
        (`instead_of`, `замены`), условные варианты, повтор уже взятого; открытый выбор — в сверки конца сборки
        (условия вариантов, требования черт и классов, компетентность, оружие). `root` — место сборки `b` в `build`
        записи (`источник`). → (путь, выбор, ответ), если ответ есть и выбор действует; иначе None.
        """
        ch = self._ступени(ch, rid)
        if (ch.get('level') or 0) > self.axis_level(rid):
            return None
        путь = '%s%s#%schoices/%d' % (rid, при, root, i)
        if ch.get('spell_list_from'):
            # Списки — класс, выбранный другим выбором этой записи; не выбран — выбора нет.
            класс = self.выборы.get('%s%s#%s%s' % (rid, при, root, ch['spell_list_from']))
            if not класс:
                return None
            ch = dict(ch, spell_list=класс)
        доп, действует = None, True
        if ch.get('instead_of'):
            основной = '%s%s#%s%s' % (rid, при, root, ch['instead_of'])
            доп, действует = {'instead_of': основной}, self.выборы.get(путь) is not None
        elif 'choices/%d' % i in замены:
            другой = '%s%s#%schoices/%d' % (rid, при, root, замены['choices/%d' % i])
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
            self.требования.append((self.все[-1], self._choice_level(rid, ch)))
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
                    self._always_add(x, rid, main=True)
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
            self.взять_умение(x, rid, при, self._choice_level(rid, ch))
            self.через.pop()

    def _choice_level(self, rid, ch):
        """
        Уровень героя выбора `ch` записи `rid`: свой `level` выбора (уровень оси записи — класса у записи класса) — на
        шкале героя (`hero_level_of`), без него — уровень, на котором дана запись (`self.ур`). От него — требования
        вариантов и уровень взятого умения.
        """
        return self.hero_level_of(rid, ch['level']) if ch.get('level') else self.ур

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

    def _владения_записи(self, rid, b, при, root=''):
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
            self._вместо_повтора(вид, i, x, rid, при, b, root)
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
        if b.get('save_dc') and not b['save_dc'].get('in_feature') and b['save_dc'].get('level', 1) <= self.sheet_axis_level(rid):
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
        Заклинания записи без выбора: прибавка к урону заклинаний с уровня класса записи, заклинания класса (заговор
        «Свет» домена света; известное — другим, `learn_other`), в книгу волшебника, всегда подготовленные (домен) — с
        уровня класса записи (`axis_level`, итоговый); модификатор к урону заговоров и заклинаний, дополнительные
        списки, дистанция.
        """
        if b.get('spell_damage') and b['spell_damage'].get('level', 0) <= self.axis_level(rid):
            self.к_урону.append((rid, b['spell_damage']))
        for i, x in enumerate(b.get('learn') or []):
            if x not in self.известные:
                self._выучить(x, rid, False)
            elif b.get('learn_other'):
                self._вместо_известного(rid, '%s%s#learn/%d' % (rid, при or '', i), x)
        for x in b.get('spellbook_add') or []:
            self.книга.setdefault(x, rid)
        for стр in b.get('always_prepared') or []:
            if стр['level'] <= self.axis_level(rid):
                for x in стр['spells']:
                    self._always_add(x, rid)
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

    def _join_no_stack(self):
        """
        Ресурс, который не складывается между классами (`build.no_stack: best` записи — Божественный канал жреца и
        паладина, PHB, гл. 6): записей одного `build.resource.id` — одна, с наибольшим своим запасом (`_own_total`: рост
        по уровню своего класса); ничья — первая по порядку сборки. Эффекты всех классов тратят этот `id` и остаются.
        Отдельным проходом после сбора всех источников: запас — по итоговым характеристикам и уровням.
        """
        мод, мб = self._мод(), self._мб()
        best = {}
        for x in self.ресурсы:
            if self.refs.build(x[0]).get('no_stack') == NO_STACK_BEST:
                old = best.get(x[1]['id'])
                if old is None or self._own_total(*x, мод, мб) > self._own_total(*old, мод, мб):
                    best[x[1]['id']] = x
        self.ресурсы = [x for x in self.ресурсы
                        if self.refs.build(x[0]).get('no_stack') != NO_STACK_BEST or best[x[1]['id']] is x]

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

    def _мировоззрение(self):
        """Мировоззрение героя — id записи мировоззрения (`Refs.alignments`) — или None: в рецепте его
        нет или оно не из справочника («Хаотично-добрая»)."""
        мир = self.r.get('alignment')
        return мир if мир in dict(self.refs.alignments()) else None

    def _уровни_увеличения(self):
        """
        Уровни героя с «Увеличением характеристик» любого класса героя — умение, которое даётся снова и даёт черту: на
        них черта с `replace.asi` заменяет выбранное (`replace.asi` — только у черт, их ось — уровень героя).
        """
        out = []
        for cls in self.hero_classes():
            for rid, _rec in self.refs.where('classes', {'class': cls}):
                b = self.refs.build(rid)
                if b.get('levels') and any('feats' in ch for ch in b.get('choices') or []):
                    out += [n for n in (hero_level_at(self.level_order, cls, k) for k in b['levels']) if n]
                    break
        return sorted(out)

    def _ступени(self, ch, rid):
        """
        Список вариантов строками «с уровня N» (`[{level, items}]`: копируемые предметы — с
        2-го, 6-го, 10-го, 14-го уровня класса) — плоским списком строк, достигнутых записью `rid`
        на уровне героя `self.ур`, на котором дан этот выбор (`axis_level`: уровень её класса).
        """
        reached = self.axis_level(rid, self.ур)
        for k in self.виды(ch):
            if ch[k] and isinstance(ch[k][0], dict):
                ch = dict(ch, **{k: [x for стр in ch[k] if стр['level'] <= reached for x in стр['items']]})
        return ch

