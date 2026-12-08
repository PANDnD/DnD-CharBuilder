# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: что даёт герою запись справочника (поля `build`) — прибавки,
владения, умения, снаряжение, требования черт и компетентность.
"""
from .abilities import ability_captions, skills
from .items import weapon_fits
from .levelscale import hero_level_at
from .refs import NO_STACK_BEST, TOOLS_GENERAL, build_path
from .refbuild import die_of_faults, numbered_ids
from .ownedline import is_line_mark, line_marks
from .slots import record_text
from .spells import replace_levels

# Ключи выбора компетентности → какие владения героя она удваивает.
EXPERTISE_FIELDS = {'expertise': 'skills', 'expertise_tools': 'tools'}


def tools(refs):
    """
    Записи справочника инструментов, кроме справочных статей раздела `general`; категории
    («Игровой набор») выбор раскрывает в свои записи.
    """
    return [rid for rid in refs.records if refs.file[rid] == 'tools' and refs.section[rid] != TOOLS_GENERAL]


# Вид владения, повтор которого — выбор другого того же вида, → «любой» этого вида.
ANY_OF = {'skills': skills, 'tools': tools}

# Справочники, выбранное из которых — пометка в скобках у умения, а не источник: магический
# предмет «Копии магического предмета» — не умение, а вещь (в стартовом снаряжении).
MARKED_FILES = ('magic-items',)

# Поле `build`: запись можно взять снова; `new` — пути выборов, ответ которых при повторе — без прежнего.
RETAKE = 'retake'

# Ключ выбора размера (значения `form.sizes`, вид 2024: «Средний или Маленький»): ответ — размер героя, то же поле
# `granted`, что `build.size` записи (`Granted.size`), а не пометка у умения.
SIZE_CHOICE = 'sizes'


def retaken(b):
    """Запись со сборкой `b` можно взять снова (`build.retake`)."""
    return RETAKE in b


def new_on_retake(b, i):
    """
    Ответ выбора `i` записи, которую берут снова, — без выбранного в прошлые разы: `retake.new` называет путь
    `choices/i`. Путь не назван (`retake: {}` — без `new`) — ответ можно повторить.
    """
    return retaken(b) and 'choices/%d' % i in ((b[RETAKE] or {}).get('new') or [])

# Поля `build`, которые запись отдаёт в `granted` как есть (`Sources._grant_fields`): значением — если оно есть;
# списком — каждый элемент (`attack_ability_add`: характеристика атаки оружием под фильтр, «Проклятый воитель»;
# `magic_attacks`: пометка «Магическое» у атак оружием под фильтр, «Звериная душа»); парами — (ключ, значение) словаря.
GRANT_BY_VALUE = ('initiative', 'unarmed_damage', 'unarmed_damage_empty', 'offhand', 'natural_weapon', 'size')
GRANT_BY_LIST = ('attack_ability_add', 'magic_attacks', 'armor_no_stealth')
GRANT_BY_PAIRS = ('passive', 'armor_dex_max', 'senses', 'senses_add')
# числа записи значением — после владений (`_record_numbers`): кость хитов, хиты сверх (долей уровня и числом), порог
# крита, полмастерства
GRANT_BY_NUMBERS = ('hit_die', 'hp_plus', 'hp_max_add', 'crit', 'half_proficiency')


class Sources:
    def source(self, rid, origin=None, at='', except_=(), b=None, root=''):
        """
        Применить `build` записи: владения, прибавки, выборы, ресурсы, черта без выбора, вещи (`gear`). `at` —
        «@8» у умения, которое даётся снова (`levels`): у его выборов свой ключ; черта,
        взятая этим выбором, получает тот же. `except_` — поля `build`, которые заменила
        разновидность (`replaces`; id особенностей расы там же отсекает `_race`). `b` — сборка вместо `build` записи, `root`
        — её место в `build` для путей выборов: класс, взятый не первым (`multiclass._enter_class`), —
        `"Плут#multiclass/choices/0"`, повтор инструмента `"Плут#multiclass/tools/0"`.
        """
        b = self.refs.build(rid) if b is None else b
        broken = self._broken_die_of(rid, b)
        self._record_abilities(rid, b, except_)
        self._record_grants(rid, b, broken)
        self._record_proficiencies(rid, b, at, root)
        self._record_numbers(rid, b)
        self._record_marks(rid, b)
        self._record_spells(rid, b, at)
        self._record_choices(rid, b, at, root)
        self._record_feat(rid, b, at)
        if b.get('gear'):
            # вещи умения («Инструменты ассасина» 2024) — в снаряжение героя, доля набора — путём `<запись>#gear`
            self.contents(b['gear'], '%s%s#gear' % (rid, at))

    def _record_feat(self, rid, b, at):
        """
        Черта, которую запись даёт без выбора (`build.feat`: черта происхождения предыстории 2024), — умением листа и
        источником (`take_feature`), после выборов самой записи; ответы её выборов, названные книгой (`feat_set`:
        «Мудрец» — список Волшебника), задаёт запись, а не игрок.
        """
        if b.get('feat'):
            self.take_feature(b['feat'], rid, at, self.lvl, preset=b.get('feat_set'))

    def _record_choices(self, rid, b, at, root=''):
        """
        Выборы записи (`choices`) и замены выбранного прежде (`replace`) по уровням: каждый выбор открывается
        (`_open_choice`), ответ на действующий принимается (`_accept_choice`).
        Выбор «вместо» другого (черта вместо увеличения характеристик): действует тот, на который есть ответ; пока нет
        ни одного, ждут ответа на основной. Замена выбранного прежде (`replace`: приёмы на 7/10/15, воззвание — на
        каждом уровне с 3-го) — на своём уровне, перед новыми выборами этого уровня; у черты — только после уровня, на
        котором она взята. Уровни выборов и замен — в оси записи (`axis_level`: класса у записи класса, героя у прочих);
        замена идёт уровнем героя этого уровня оси (`hero_level_of`), ключ замены — уровнем оси. `root` — место сборки
        `b` в `build` записи (`источник`).
        """
        keys_ = self._choice_keys()
        choices = b.get('choices') or []
        replacements = {ch['instead_of']: i for i, ch in enumerate(choices) if ch.get('instead_of')}
        events = [(ch.get('level') or 0, 1, i) for i, ch in enumerate(choices)]
        asi_levels = self._asi_levels() if (b.get('replace') or {}).get('asi') else ()
        events += [(k, 0, None) for k in replace_levels(b.get('replace'), self.axis_level(rid),
                                                        self.axis_level(rid, self.lvl), asi_levels)]
        for k, _order, i in sorted(events, key=lambda e: (e[0], e[1], e[2] or 0)):
            if i is None:
                self._replace_chosen(rid, at, b, self.hero_level_of(rid, k), k)
                continue
            opened_one = self._open_choice(rid, b, at, i, choices[i], replacements, root)
            if opened_one:
                self._accept_choice(rid, b, at, i, keys_, *opened_one)

    def _open_choice(self, rid, b, at, i, ch, replacements, root=''):
        """
        Выбор `i` записи в сборку: ступени по уровню, списки от класса другого выбора (`spell_list_from`), «вместо»
        (`instead_of`, `replacements`), условные варианты, повтор уже взятого; открытый выбор — в сверки конца сборки
        (условия вариантов, требования черт и классов, компетентность, оружие). `root` — место сборки `b` в `build`
        записи (`источник`). → (путь, выбор, ответ), если ответ есть и выбор действует; иначе None.
        """
        ch = self._steps(ch, rid)
        if (ch.get('level') or 0) > self.axis_level(rid):
            return None
        path = '%s%s#%schoices/%d' % (rid, at, root, i)
        if ch.get('spell_list_from'):
            # Списки — класс, выбранный другим выбором этой записи; не выбран — выбора нет.
            class_ = self.choices.get('%s%s#%s%s' % (rid, at, root, ch['spell_list_from']))
            if not class_:
                return None
            ch = dict(ch, spell_list=class_)
        extra_, active = None, True
        if ch.get('instead_of'):
            main_path = '%s%s#%s%s' % (rid, at, root, ch['instead_of'])
            extra_, active = {'instead_of': main_path}, self.choices.get(path) is not None
        elif 'choices/%d' % i in replacements:
            other = '%s%s#%schoices/%d' % (rid, at, root, replacements['choices/%d' % i])
            if self.choices.get(other) is not None:
                active = False
                if self.choices.get(path) is not None:
                    self.fault('выбирается одно из двух', path, other)
        base_choice, ch = ch, self._with_conditional(ch)
        already = self._already(rid, i, ch, b)
        # раскрытый до любых навыков (инструментов) выбор — и варианты, и вид ответа ниже
        ch = self._other_on_repeat(ch, already)
        value = self.choice(path, ch, already, to_open=active, extra_=extra_)
        if ch.get('options_if') and self.all_choices and self.all_choices[-1]['path'] == path:
            self.conditional_choices.append((self.all_choices[-1], rid, ch['options_if'], base_choice))
        if ('feats' in ch or 'classes' in ch) and self.all_choices and self.all_choices[-1]['path'] == path:
            # один раз и с чертами, и с умениями («Следопыт: Боевой стиль» 2024): иначе ошибка требования — дважды
            self.requirements.append((self.all_choices[-1], self._choice_level(rid, ch)))
        if self._is_expertise(ch) and self.all_choices and self.all_choices[-1]['path'] == path:
            # Владения могут прийти позже на том же уровне (навыки коллегии знаний):
            # варианты и ответ сверяются с ними в конце сборки.
            self.expertise.append(self.all_choices[-1])
        if 'weapons' in ch and (self._gives_proficiency(ch) or ch.get('known_weapons') == 'only') \
                and ch.get('known_weapons') != 'show' and self.all_choices and self.all_choices[-1]['path'] == path:
            # Класс приходит после расы: оружие, которое он даст, сверяется в конце сборки;
            # выбор из известного — тоже: владение может прийти позже; выбор и с известным
            # (`known_weapons: show`: оружие кенсэя) — нет: то, чем герой владеет, в нём остаётся
            self.weapon_choices.append(self.all_choices[-1])
        if ch.get('known_spells') == 'only' and self.all_choices and self.all_choices[-1]['path'] == path:
            # из известных заклинаний — сверка в конце сборки, когда известны и заговоры класса (`_check_known_spells`)
            self.known_spell_choices.append(self.all_choices[-1])
        if not value or not active:
            return None
        return path, ch, value

    def _accept_choice(self, rid, b, at, i, keys_, path, ch, value):
        """
        Ответ `value` на действующий выбор `i` записи: взятое повторяемой записью, класс черты, заклинания,
        характеристики (и характеристика заклинаний записи, чей `spells.ability_from` — путь этого выбора), размер героя
        (`SIZE_CHOICE`), пометка у умения (`MARKED_FILES`, значения выбора), компетентность, оружие и владения; выбранное
        умение, черта, заклинание, вариант особенности вида (`races`) — новый источник (`take_feature`).
        """
        if new_on_retake(b, i):
            self.taken_.setdefault((rid, i), []).extend(value)
        if 'spell_class' in ch:
            self.spell_classes[rid] = value[0]
            self._mark(rid, [value[0].lower()])
            return
        if ch.get('known_spells') == 'only':
            # выбранное из известных — не новое заклинание, а пометка у умения: «Разряд агонии (Мистический заряд)»
            self._mark(rid, [self.refs.title(x) for x in value])
            return
        if 'spell_list' in ch or 'spells' in ch or 'spellbook' in ch:
            for n, x in enumerate(value):
                if ch.get('spellbook_add'):
                    # в книгу волшебника бесплатно («Знаток школы» 2024): заклинание книги его заклинательства
                    self.spellbook[x] = next((r for r, sc, _s in self.spellcasting if sc.get('spellbook')), rid)
                elif 'spellbook' not in ch:
                    self._learn(x, rid, bool(ch.get('known')))
                if ch.get('prepared'):
                    self._always_add(x, rid, main=True)
                # только ритуалом из ритуальной книги; раз в отдых без ячейки — ресурсом с
                # названием заклинания и источником, у двух — свой каждому
                res = ch.get('resource')
                if res:
                    res = self._own_resource(rid, dict(res, id=numbered_ids(res['id'], len(value))[n]))
                    self.resources.append((rid, dict(res, name=self._resource_title(x, rid), total=1)))
                self._cast_how(x, rid, ritual_only=ch.get('ritual_only'), book=ch.get('ritual_only'),
                                      resource=res, at_will=ch.get('at_will'), or_slot=ch.get('or_slot'),
                                      needs_prepared=ch.get('needs_prepared'))
            return
        if self._is_expertise(ch):
            return
        if 'abilities' in ch:
            for a in value:
                self._add_bonus(a, ch.get('bonus') or 0, rid)
                if ch.get('save'):
                    self._grant('saves', rid, a)
                # выбранная характеристика — для чисел записи с `ability_from` на этот выбор (`save_dc`, `mark_value`:
                # «Отравитель», «Вдохновляющий лидер»; лист — `_ability_from`)
                self._grant('ability_choice', rid, ('choices/%d' % i, a))
                # характеристика заклинаний черты — та, которую она увеличила (Телепат); на месте: в
                # `innate` — своя копия выдачи (`_innate`), её же держит событие позднего заклинания
                if (b.get('spells') or {}).get('ability_from') == 'choices/%d' % i:
                    self.innate[rid]['ability'] = a
                # и выдача записи-варианта, которая называет этот выбор полным путём («Эльф: Эльфийская
                # родословная#choices/1» у «— Дроу»): вариант взят выбором раньше в той же записи
                for sp in self.innate.values():
                    if sp.get('ability_from') == path:
                        sp['ability'] = a
            if ch.get('max') and ch.get('bonus'):
                self._over_max(path, value, ch['max'])
            return
        if self.kinds(ch)[0] == SIZE_CHOICE:
            self._grant('size', rid, value[0])
            return
        values = self._choice_values()
        kind = self.kinds(ch)[0]
        if keys_.get(kind) in MARKED_FILES:
            # выбранное — не источник, а пометка у умения: «Копия магического предмета
            # (Сумка хранения)»; сам предмет с описанием — в стартовые вещи (надеть и
            # настроить — лист), у умения вместо правила выбора из таблиц — ссылка на него
            magic_items = [x for x in value if self.refs.file.get(x) == 'magic-items']
            self._mark(rid, [self.refs.title(x) for x in value],
                           ' '.join('Копия «%s» — описание в «Снаряжении».' % x for x in magic_items) or None)
            for x in magic_items:
                v = {'id': x, 'ref': 'magic-items', 'name': x, 'count': 1, 'text': record_text(self.refs, x),
                     'copy': True}
                self.gear_items.append(v)
                self.shares.append((rid, dict(v), v))
            return
        if ch.get('expert'):
            # навыки с компетентностью сразу (Благословение знаний)
            for x in value:
                self._grant('expertise', rid, x)
        if ch.get('or_expertise'):
            # нет владения — владение, есть к этому месту сборки — компетентность («Наблюдательный» 2024)
            for x in value:
                kind = next(k for k in self.kinds(ch) if x in self.refs.expand(keys_[k], ch[k]))
                if x in self.proficiencies[kind]:
                    self._grant('expertise', rid, x)
                else:
                    self._add_proficiency(kind, x, rid)
            return
        if kind in values:
            # Вид урона и прочие значения — в скобках у названия умения в листе. Умение,
            # которое даётся снова (`levels`: избранный враг на 6 и 14), выбранного прежде
            # второй раз не предлагает.
            self._mark(rid, [values[kind].get(x, x) for x in value])
            # выбранный вид урона — и Устойчивость к нему (`resist`: Эпический дар)
            if ch.get('resist'):
                for x in value:
                    self._grant('resist', rid, x)
            if not retaken(b):
                self.taken_.setdefault((rid, i), []).extend(value)
            return
        for x in value:
            kind = next(k for k in self.kinds(ch) if x in self.refs.expand(keys_[k], ch[k]))
            if kind == 'weapons' and ch.get('mastery'):
                # Оружейное мастерство 2024: мастерство вида оружия, не владение и не признак `chosen`
                self._grant('mastery', rid, x)
                continue
            if kind == 'weapons':
                # вид оружия, выбранный записью, — признак фильтра `chosen` («Проклятый воитель»);
                # с `monk_weapon` выбранное этим выбором — монашеское оружие (оружие кенсэя)
                self._grant('chosen_weapons', rid, x)
                if ch.get('monk_weapon'):
                    self._grant('monk_weapon', rid, x)
            if kind in self.proficiencies and not self._gives_proficiency(ch):
                # не владение, а строка атаки от умения («Оружие договора (длинный меч)») или
                # выбор из известного (`known_weapons: only`) — только признак выше
                if ch.get('attack_row'):
                    self._grant('attack_row', rid, (x, ch['attack_row']))
                continue
            if kind in self.proficiencies:
                self._add_proficiency(kind, x, rid)
                continue
            # Выбрано умение, черта, заклинание — это новый источник. Умение, всё
            # дело которого — выбор («Боевой стиль», «Черта» варианта человека), в листе
            # заменяет выбранное; умение с чем-то ещё («Боевое превосходство» — кости)
            # остаётся.
            if set(b) == {'choices'}:
                # заменённое помнится с уровнем: требование `feature` («Боевой стиль» у черт стиля) его видит
                self.folded.update({u[0]: u[4] for u in self.features_ if u[0] == rid})
                self.features_ = [u for u in self.features_ if u[0] != rid]
            self.via.append(path)
            self.take_feature(x, rid, at, self._choice_level(rid, ch))
            self.via.pop()

    def _over_max(self, path, value, limit):
        """
        Прибавка выбора `path` к характеристикам `value` с пределом «не выше» `limit` (`choices.max`: 20 у увеличения
        характеристик, 30 у Эпического дара) — на месте, на уровне этого выбора: значение после неё выше предела (с томами,
        прочитанными к этому уровню, — `_ability_room`) — ошибка у выбора. Прибавку не срезает: очко, потерянное молча,
        игрок не выбирал. Вещи в значение не входят («Пояс силы великана» даёт 29).
        """
        captions = ability_captions(self.refs)
        for a in dict.fromkeys(value):
            have, top = self._ability_room(a, limit)
            if have > top:
                self.fault('%s %d — выше %d' % (captions[a], have, top), path)

    def _choice_level(self, rid, ch):
        """
        Уровень героя выбора `ch` записи `rid`: свой `level` выбора (уровень оси записи — класса у записи класса) — на
        шкале героя (`hero_level_of`), без него — уровень, на котором дана запись (`self.lvl`). От него — требования
        вариантов и уровень взятого умения.
        """
        return self.hero_level_of(rid, ch['level']) if ch.get('level') else self.lvl

    def _broken_die_of(self, rid, b):
        """
        Битый `die_of` записи (записи нет или у неё нет броска умения `die.dice`) — ошибка сборки; запись, взятая
        снова (`levels`), не повторяет ошибку; строку атаки и пометку числом с ним лист не строит
        (`broken_die_of`). → [(путь, текст)].
        """
        broken = die_of_faults(rid, b, self.refs.records)
        for _path, text in broken:
            self.fault(text, once=True)
        self.broken_die_of |= {(rid, path) for path, _text in broken}
        return broken

    def _record_abilities(self, rid, b, except_):
        """
        Прибавки записи к характеристикам (`asi`, если разновидность их не заменила — `except_`) с пределом `asi_max` —
        лишнее срезается на месте (Дикий чемпион — до 24, том 2024 — до 30); том или руководство (`asi_max_raise`)
        поднимает и предел — с этого уровня.
        """
        if 'asi' not in except_:
            for a, n in (b.get('asi') or {}).items():
                self._add_bonus(a, n, rid, b.get('asi_max'))
        # том или руководство: и предел характеристики выше на столько же — с этого уровня
        if b.get('asi_max_raise'):
            for a in b.get('asi') or {}:
                self._grant('ability_raise', rid, (a, b['asi_max_raise'], self.lvl))

    def _record_grants(self, rid, b, broken):
        """
        Что запись даёт герою до владений: поля `build` в `granted` таблицами (`GRANT_BY_VALUE`, `GRANT_BY_LIST`,
        `GRANT_BY_PAIRS`), скорости, боевые искусства, бонусные действия, своя строка атаки умения (с битым `die_of` —
        нет), подъёмная сила на размер больше, штраф скорости тяжёлого доспеха, укрытие, которое атаки игнорируют
        (`cover_ignore`). Поля `granted` друг от друга не зависят
        (`_grant` дописывает в список своего поля), порядок между разными полями не важен.
        """
        self._grant_fields(rid, b, GRANT_BY_VALUE, GRANT_BY_LIST, GRANT_BY_PAIRS)
        # Прибавка к скорости с условием записи (`build.if`: Быстрое передвижение — не в тяжёлом
        # доспехе) — после КД, когда видно, что надето; по уровню (`speed_levels`) — так же.
        if b.get('speed_bonus') and b.get('if'):
            self._grant('speed_if', rid, (b['if'], [{'level': 1, 'bonus': b['speed_bonus']}]))
        elif b.get('speed_bonus'):
            self._grant('speed_bonus', rid, b['speed_bonus'])
        if b.get('speed_levels'):
            self._grant('speed_if', rid, (b.get('if'), b['speed_levels']))
        # та же прибавка — и к своим скоростям этих видов, если они есть («Превосходная мобильность»: лазание, плавание)
        if b.get('speed_bonus') and b.get('speed_bonus_kinds'):
            self._grant('speed_bonus_kinds', rid, (b.get('if'), b['speed_bonus_kinds'], b['speed_bonus']))
        self._give_speed(rid, b.get('speed'))
        if b.get('martial_arts'):
            self.martial_arts = (rid, b['martial_arts'])
        self.bonus_actions += [(rid, x) for x in b.get('bonus_actions') or []]
        # своя строка атаки умения («Луч сияющего солнца») — отдельно от строк выбора оружия
        # (`attack_row` выбора: строка от выбранного оружия); с битым `die_of` строки нет — ошибка выше
        if b.get('attack_row') and not any(path.startswith(build_path('attack_row') + '.') for path, _text in broken):
            self._feature_row_given(rid, b['attack_row'])
        if b.get('carry_size_up'):
            self._grant('carry_size_up', rid)
        # 0 — тоже дар (дварф: штрафа нет), поэтому `in`, а не значение
        if 'heavy_armor_speed' in b:
            self._grant('heavy_armor_speed', rid, b['heavy_armor_speed'])
        # укрытие, которое атаки героя игнорируют («Меткий стрелок»), — с названием записи: им подписан признак листа
        # (`coverIgnore`, `NumberWindows._cover_ignore_rows`); у вещи — имя вещи в листе (`items._magic_items_in_play`)
        if b.get('cover_ignore'):
            self._grant('cover_ignore', rid, (self.refs.title(rid), b['cover_ignore']))

    def _grant_fields(self, rid, b, as_value=(), as_list=(), as_pairs=()):
        """
        Поля `build` записи — в `granted` как есть: `as_value` — значение поля, если оно есть; `as_list` — каждый
        элемент списка; `as_pairs` — каждая пара словаря (ключ, значение).
        """
        for k in as_value:
            if b.get(k):
                self._grant(k, rid, b[k])
        for k in as_list:
            for x in b.get(k) or []:
                self._grant(k, rid, x)
        for k in as_pairs:
            for x, n in (b.get(k) or {}).items():
                self._grant(k, rid, (x, n))

    def _record_proficiencies(self, rid, b, at, root=''):
        """
        Владения записи (навыки, инструменты и прочие виды `proficiencies`, оружие по фильтру `weapon_filters`),
        спасброски, компетентность `expert`.
        Навык или инструмент, который у героя уже есть, — выбор другого того же вида (PHB, гл. 4; из названного
        `on_repeat`, если есть); после всей выдачи записи, чтобы выбор не предложил её же следующее владение.
        Навык с компетентностью (`expert`: «Выживальщик» — «если ещё не владеете») — не повтор: владение остаётся,
        компетентность — в нём же. Спасбросок, который уже есть, — повтор, только если запись называет, из чего
        выбрать (`on_repeat.saves`: «Железный разум»); иначе второй раз ничего не даёт.
        """
        repeats = []
        # владение оружием по фильтру (`weapon_filters`, «или»: монах 2024 — воинское со свойством «Лёгкое») — каждым
        # подходящим оружием списком id, как владение плута 2014 «Длинные мечи, Рапиры…»
        for f in b.get('weapon_filters') or []:
            for x in self.refs.expand('equipment', f.get('ids') or []):
                if weapon_fits(self.refs, x, f):
                    self._add_proficiency('weapons', x, rid)
        for kind in self.proficiencies:
            for i, x in enumerate(b.get(kind) or []):
                if kind in ANY_OF and x in self.proficiencies[kind] and not (kind == 'skills' and b.get('expert')):
                    repeats.append((kind, i, x))
                else:
                    self._add_proficiency(kind, x, rid)
        for i, a in enumerate(b.get('saves') or []):
            if a in self.saves and 'saves' in (b.get('on_repeat') or {}):
                repeats.append(('saves', i, a))
            else:
                self._grant('saves', rid, a)
        for kind, i, x in repeats:
            self._instead_of_repeat(kind, i, x, rid, at, b, root)
        if b.get('expert'):
            for x in b.get('skills') or []:
                self._grant('expertise', rid, x)

    def _record_numbers(self, rid, b):
        """
        Числа и запасы записи: кость хитов, хиты сверх, порог крита, полмастерства (`GRANT_BY_NUMBERS`), ресурс, КД,
        прибавка к оружию, атаки за действие, компетентность во всех инструментах, СЛ в табло, заклинательство и
        врождённые заклинания.
        """
        self._grant_fields(rid, b, GRANT_BY_NUMBERS)
        if b.get('resource'):
            self.resources.append((rid, self._own_resource(rid, b['resource'])))
        if b.get('ac'):
            self.ac.append((rid, b['ac']))
        if b.get('weapon_bonus'):
            self.bonuses.append((rid, b['weapon_bonus']))
        if b.get('attacks'):
            self.attacks.append((rid, b['attacks']))
        if b.get('expertise_tools_all'):
            self._grant('expertise_tools_all', rid)
        if b.get('save_dc') and not b['save_dc'].get('in_feature') and b['save_dc'].get('level', 1) <= self.sheet_axis_level(rid):
            # СЛ в табло; `in_feature` — в скобках у умения («Пугающее присутствие (СЛ 14)»)
            self.save_dc.append((rid, b['save_dc']))
        if b.get('spellcasting'):
            self.spellcasting.append((rid, b['spellcasting'], self.lvl))
        if b.get('spells'):
            self._innate(rid, b['spells'])

    def _record_marks(self, rid, b):
        """
        Пометки записи (`marks`): к строке владения («Первичный (Ауран)») и к чувству («если может слышать») —
        `ownedline.line_marks`; прочие — к умению, по уровню (`levels`; `replace` — вместо прежних).
        """
        for x in line_marks(b.get('marks')):
            self._grant('line_marks', rid, x)
        for m in b.get('marks') or []:
            if is_line_mark(m):
                continue
            if m.get('marks'):
                self._grant('marks', rid, (m['of'], m['marks']))
            if m.get('levels'):
                # `replace` — эти пометки вместо прежних (круг луны — свои пределы Дикого облика)
                self._grant('marks_levels', rid, (m['of'], m['levels'], bool(m.get('replace'))))

    def _record_spells(self, rid, b, at):
        """
        Заклинания записи без выбора: прибавка к урону заклинаний с уровня класса записи, заклинания класса (заговор
        «Свет» домена света; известное — другим, `learn_other`), в книгу волшебника, всегда подготовленные (домен) — с
        уровня класса записи (`axis_level`, итоговый); модификатор к урону заговоров и заклинаний, дополнительные
        списки, дистанция.
        """
        if b.get('spell_damage') and b['spell_damage'].get('level', 0) <= self.axis_level(rid):
            self.spell_damage.append((rid, b['spell_damage']))
        for i, x in enumerate(b.get('learn') or []):
            if x not in self.known_ones:
                self._learn(x, rid, False)
            elif b.get('learn_other'):
                self._instead_of_known(rid, '%s%s#learn/%d' % (rid, at or '', i), x)
        for x in b.get('spellbook_add') or []:
            self.spellbook.setdefault(x, rid)
        for prepared_row in b.get('always_prepared') or []:
            if prepared_row['level'] <= self.axis_level(rid):
                for x in prepared_row['spells']:
                    self._always_add(x, rid)
        self._grant_fields(rid, b, ('cantrip_mod',))
        for x in b.get('spell_mod') or []:
            self.spell_mods[x] = rid
        for x in b.get('spell_list_add') or []:
            self.spell_list_add.setdefault(x, rid)
        if b.get('spell_list_add_classes'):
            self.spell_list_add_classes.append((rid, b['spell_list_add_classes']))
        if b.get('spell_range') and rid not in [r for r, _p in self.spell_ranges]:
            self.spell_ranges.append((rid, b['spell_range']))

    def _own_resource(self, rid, res):
        """
        Ресурс `res` записи `rid` — со своим id, если у той же записи ресурс с таким id уже есть: запись, взятая
        снова (`retake`: «Посвящённый в магию» предыстории и черты), — вторая копия `<id>_2`, третья `<id>_3` (обратно —
        `numbered_base`), иначе запас одной затёр бы другую в листе. Ресурсы разных записей с одним id (Божественный
        канал классов, `no_stack`, `adds_to`) не трогаются.
        """
        taken_ids = {x['id'] for r, x in self.resources if r == rid}
        if res['id'] not in taken_ids:
            return res
        k = 2
        while '%s_%d' % (res['id'], k) in taken_ids:
            k += 1
        return dict(res, id='%s_%d' % (res['id'], k))

    def _join_pools(self):
        """
        Ресурс, который прибавляется к чужому запасу (`build.resource.adds_to` — id по порядку: кость «Воинского
        адепта» при костях превосходства мастера — ещё одна кость его запаса, PHB): есть у героя своя строка одного из
        них — его единицы идут к первой такой (`pool_adds`), своей строки нет; ни одной — своя строка как есть.
        Своя строка — у ресурса без `adds_to`; прибавляемый, которому прибавиться не к чему, тоже своя, и к ней идут те, что
        называют его (адепт без мастера — своя строка, к ней — «Превосходная техника»): сначала свои — те, чьи `adds_to`
        не называют другого прибавляемого. Отдельным проходом после сбора всех источников.
        """
        own = {res['id'] for _rid, res in self.resources if not res.get('adds_to')}
        pending = [x for x in self.resources if x[1].get('adds_to')]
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
        self.resources = [x for x in self.resources if id(x[1]) not in joined]

    def _join_no_stack(self):
        """
        Ресурс, который не складывается между классами (`build.no_stack: best` записи — Божественный канал жреца и
        паладина, PHB, гл. 6): записей одного `build.resource.id` — одна, с наибольшим своим запасом (`_own_total`: рост
        по уровню своего класса); ничья — первая по порядку сборки. Эффекты всех классов тратят этот `id` и остаются.
        Отдельным проходом после сбора всех источников: запас — по итоговым характеристикам и уровням.
        """
        modifier, pb = self._mod(), self._pb()
        best = {}
        for x in self.resources:
            if self.refs.build(x[0]).get('no_stack') == NO_STACK_BEST:
                old = best.get(x[1]['id'])
                if old is None or self._own_total(*x, modifier, pb) > self._own_total(*old, modifier, pb):
                    best[x[1]['id']] = x
        self.resources = [x for x in self.resources
                        if self.refs.build(x[0]).get('no_stack') != NO_STACK_BEST or best[x[1]['id']] is x]

    def _feature_row_given(self, rid, row):
        """
        Своя строка атаки записи (`build.attack_row`) — в `granted` (`feature_row`), если в ней есть
        всё, чем её считать: урон `damage` с костью (`dice` или `die_of` — запись с броском умения
        `die.dice`; запись без броска — ошибка сборки при приёме записи, `источник`, строка сюда не
        доходит) и характеристика `abilities`.
        Строке-оружию (`category` — категория оружия) характеристика не нужна — она от категории;
        безоружному удару (`unarmed`) не нужен и урон — он от безоружного удара. Словарь требовать
        их не может — форма общая с выбором оружия; чего нет — ошибка сборки, строки нет.
        """
        need = ('damage',) if row.get('category') else () if row.get('unarmed') else ('damage', 'abilities')
        missing = [k for k in need if not row.get(k)]
        # категория — категория оружия (характеристика атаки `attack_ability`), не вид оружия
        if row.get('category') and not self.refs.build(row['category']).get('attack_ability'):
            missing.append('категории оружия (`category` «%s» — не категория)' % row['category'])
        damage = row.get('damage') or {}
        # кость: своя (`dice`), кость умения (`die_of`); у безоружного удара может не быть никакой
        if damage and not damage.get('dice') and not damage.get('die_of') and not row.get('unarmed'):
            missing.append('кости (`damage.dice` или `damage.die_of`)')
        if missing:
            self.fault('%s: строка атаки умения (`attack_row`) без %s' % (rid, ', '.join(missing)))
            return
        self._grant('feature_row', rid, row)

    def take_feature(self, x, rid, at, lvl, preset=None):
        """
        Умение (черта), выбранное записью `rid`, — в список и источником. Взятое снова
        (`retake`) — со своими выборами: «…#2#choices/0» у второй копии, если пути первой
        заняты (черта на 4 и на 6 уровне и так различается: «@4», «@6»). Уровень источника
        `lvl` — уровень выбора («Ещё две инфузии» на 6, замена — на своём): от него ступени
        вариантов (`_steps`) и требования. `preset` — ответы выборов этой копии, заданные записью `rid`
        ({`choices/N`: значения}, `build.feat_set`): `_preset`.
        """
        copy_, n = '', 1
        while any(p.startswith('%s%s%s#' % (x, at, copy_)) for p in self.used_paths):
            n += 1
            copy_ = '#%d' % n
        self._preset(x, at + copy_, rid, preset or {})
        self.feature(x, x)
        former, self.lvl = self.lvl, lvl
        self.source(x, rid, at + copy_)
        self.lvl = former

    def _preset(self, x, at, rid, preset):
        """
        Ответы выборов умения `x` (место копии `at`), заданные записью `rid` (`preset`: {`choices/N`: значения}), — в
        ответы сборки до сборки умения; выбор помечен `set_by` (`choice`: страница его не меняет). Свой ответ рецепта на
        такой выбор, не равный заданному, — ошибка: выбор делает не игрок.
        """
        for k, v in preset.items():
            path = '%s%s#%s' % (x, at, k)
            own_ = self.choices.get(path)
            if own_ is not None and own_ != v:
                self.fault('задано предысторией «%s»: %s' % (self.refs.title(rid), ', '.join(v)), path)
            self.choices[path] = v
            self.set_by[path] = rid

    def _alignment_ok(self):
        """Мировоззрение героя — id записи мировоззрения (`Refs.alignments`) — или None: в рецепте его
        нет или оно не из справочника («Хаотично-добрая»)."""
        alignment = self.r.get('alignment')
        return alignment if alignment in dict(self.refs.alignments()) else None

    def _asi_levels(self):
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

    def _steps(self, ch, rid):
        """
        Список вариантов строками «с уровня N» (`[{level, items}]`: копируемые предметы — с
        2-го, 6-го, 10-го, 14-го уровня класса) — плоским списком строк, достигнутых записью `rid`
        на уровне героя `self.lvl`, на котором дан этот выбор (`axis_level`: уровень её класса).
        """
        reached = self.axis_level(rid, self.lvl)
        for k in self.kinds(ch):
            if ch[k] and isinstance(ch[k][0], dict):
                ch = dict(ch, **{k: [x for prepared_row in ch[k] if prepared_row['level'] <= reached for x in prepared_row['items']]})
        return ch

