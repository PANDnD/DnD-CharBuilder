# -*- coding: utf-8 -*-
"""
Сборка, раздел «источники»: повтор уже данного — замена на другое того же вида, условные варианты,
прибавка к накопителю и пометка записи.
"""
from .abilities import save_words
from .sources import EXPERTISE_FIELDS, ANY_OF, new_on_retake, retaken


class SourceRepeats:
    def _instead_of_repeat(self, kind, i, x, rid, at, b, root=''):
        """
        Повтор навыка, инструмента или спасброска `x` (`build.<вид>[i]` записи `rid`) — выбор другого того же вида,
        кроме имеющихся: `"Народный герой#skills/0"`; из названного записью на повтор (`build.on_repeat.<вид>`,
        категория — её записи: инструменты изобретателя — только ремесленника), без него — из любых (`ANY_OF`).
        Спасбросок — выбором характеристики (ключ выбора `abilities`, без прибавки), ответ — владение спасброском
        (`"…Железный разум#saves/0"`). Выбирать не из чего — заметка, открытого выбора нет. Выбранное — владение от
        этой записи; сам повтор второй раз в `origin` не пишется. `root` — место сборки `b` в `build` записи
        (`"Плут#multiclass/tools/0"`, `source`).
        """
        named_on_repeat = (b.get('on_repeat') or {}).get(kind)
        if kind == 'saves':
            what = 'спасбросок ' + save_words(self.refs, [x])
            key, options, already = 'abilities', named_on_repeat, self.saves
        else:
            what = self.refs.short(x)
            key, options = kind, self.refs.expand(kind, named_on_repeat) if named_on_repeat else ANY_OF[kind](self.refs)
            already = self._already(rid, None, {kind: options}, b)
        if not [y for y in options if y not in already]:
            self.remarks.append('%s: «%s» уже есть, вместо повтора выбирать не из чего' % (self.refs.short(rid), what))
            return
        value = self.choice('%s%s#%s%s/%d' % (rid, at, root, kind, i), {key: options, 'title': 'Вместо повтора: ' + what},
                              already, extra_={'instead': x})
        for y in value or []:
            if kind == 'saves':
                self._grant('saves', rid, y)
            else:
                self._add_proficiency(kind, y, rid)

    @staticmethod
    def _gives_proficiency(ch):
        """
        Выбор оружия даёт владение — кроме выбора строки атаки (`attack_row`: оружие договора —
        не владение, а строка), выбора из известного (`known_weapons: only`: оружие «Проклятого
        воителя» — из того, которым герой владеет) и выбора мастерства (`mastery`: Оружейное мастерство 2024 —
        свойство мастерства вида оружия, а не владение): тогда оружие, которым герой уже владеет, тоже
        среди вариантов.
        """
        return not (ch.get('attack_row') or ch.get('known_weapons') == 'only' or ch.get('mastery'))

    def _with_conditional(self, ch):
        """
        Варианты по условию (`options_if`: луки и арбалеты договора — с «Улучшенным оружием
        договора») — в списки выбора; условие проверяет `_check_conditions` в конце сборки.
        """
        for group in ch.get('options_if') or []:
            for k, v in group.items():
                if k != 'requires':
                    before = list(ch.get(k) or [])
                    ch = dict(ch, **{k: before + [x for x in v if x not in before]})
        return ch

    def _other_on_repeat(self, ch, already):
        """
        PHB, гл. 4 «Предыстории»: владение одним и тем же из двух разных источников — можно
        выбрать другое того же вида. Выбор навыков или инструментов, где без имеющихся у героя
        вариантов меньше, чем `pick` («Низкорослое проворство» у того, кто владеет и Акробатикой,
        и Атлетикой), — из любых навыков (инструментов), как у повтора в `_instead_of_repeat`.
        Свободные варианты считаются по всем видам выбора вместе: «навык или язык» самурая, где
        все навыки уже есть, — из языков, без раскрытия навыков (XGE: «или вместо этого язык»).
        Выбор с компетентностью (`expert`) не раскрывается: повтора владения у него нет, имеющиеся
        навыки остаются в вариантах (`_already`); так же выбор «владение, а есть — компетентность» (`or_expertise`).
        """
        if ch.get('expert') or ch.get('or_expertise') or not any(kind in ch for kind in ANY_OF):
            return ch
        keys_ = self._choice_keys()
        free = [x for k in self.kinds(ch) if k in keys_
                    for x in self.refs.expand(keys_[k], ch[k]) if x not in already]
        if len(free) >= ch.get('pick', 1):
            return ch
        return dict(ch, **{kind: any_of(self.refs) for kind, any_of in ANY_OF.items() if kind in ch})

    def _already(self, rid, i, ch, b):
        """
        Что второй раз не предлагается: Полуэльфу — язык кроме Общего и Эльфийского, второй
        боевой стиль — кроме первого, приёмы — кроме изученных, черта — кроме взятых (если её
        нельзя брать снова), оружие — кроме того, которым герой уже владеет (и категорией; что
        дадут источники позже — класс после расы, — убирает `_check_weapon_choices`); с
        `known_weapons: show` (оружие кенсэя) — кроме выбранного этой записью прежде, известное
        остаётся; заклинание — кроме тех, что уже даёт этот источник (`_own_spells`; другого — с пометкой
        `known_from`), компетентность — кроме выбранной прежде и уже
        выданной к этому месту сборки (`expert`: «Благословение знаний», «Выживальщик» — для
        черт «Эксперт в навыке», «Вундеркинд»). Выборы компетентности плута и барда, и те, что
        с `level` 6 и 10, собираются вместе с записью 1-го уровня и выданное подклассом позже
        («Выживальщик» скаута) не видят. Сам выбор с `expert` («Благословение знаний»)
        предлагает и навыки во владении: компетентность — в имеющемся, без второго владения.
        Черта, которую берут снова (`retake`), во второй раз — без выбранного в первый в выборах из `retake.new`.
        Навык «владение, а есть — компетентность» (`or_expertise`) — кроме тех, где компетентность уже есть. Мастерство
        оружия (`mastery`) — кроме вида, мастерство которого уже есть.
        """
        kinds = self.kinds(ch)
        already = []
        for k in kinds:
            if k == 'weapons' and ch.get('mastery'):
                # мастерство — без вида оружия, мастерство которого у героя уже есть (любым выбором)
                already += sorted(self.mastered)
                continue
            if k == 'weapons' and not self._gives_proficiency(ch):
                continue
            if k == 'weapons' and ch.get('known_weapons') == 'show':
                already += sorted(self._chosen_weapons(rid))
            elif k == 'weapons':
                already += [x for x in self.refs.expand('equipment', ch[k]) if self._is_proficient(k, x)]
            elif k == 'skills' and ch.get('expert'):
                continue
            elif k == 'skills' and ch.get('or_expertise'):
                # имеющийся навык — законный ответ (компетентность); нет только уже с компетентностью
                already += sorted(self.with_expertise)
            elif k in self.proficiencies:
                already += self.proficiencies[k]
            elif k == 'feats':
                already += [u[0] for u in self.features_ if not retaken(self.refs.build(u[0]))]
            elif k == 'classes':
                already += [u[0] for u in self.features_ if not retaken(self.refs.build(u[0]))]
            elif k in ('spell_list', 'spells') and ch.get('known_spells') != 'only':
                # из известных (`known_spells: only`) — как раз уже данное: не убирается
                already += self._own_spells(rid)
            elif k in EXPERTISE_FIELDS:
                already += [x for oo in self.expertise for x in oo['value'] or []]
                already += sorted(self.with_expertise)
        if new_on_retake(b, i) or any(k in self._choice_values() for k in kinds):
            already += self.taken_.get((rid, i), [])
        return already

    def _add_bonus(self, a, n, rid, limit=None):
        """
        Прибавка к характеристике; с `limit` («при максимуме 20») лишнее пропадает — предел
        выше на тома, прочитанные к этому уровню (`asi_max_raise`).
        """
        if limit is not None:
            have, top = self._ability_room(a, limit)
            n = max(0, min(n, top - have))
        self.asi[a] += n
        self.journal_.append((self.lvl, rid, a, n))

    def _ability_room(self, a, limit):
        """
        (значение характеристики `a` сейчас, её предел на уровне `self.lvl`): значение — рецепт с прибавками журнала, без
        вещей; предел — `limit` и тома, прочитанные к этому уровню (`ability_raise`). Одно правило на срез прибавки
        записи (`_add_bonus`) и сверку прибавки выбора (`Sources._over_max`).
        """
        top = limit + sum(n for aa, n, l in self._granted('ability_raise') if aa == a and l <= self.lvl)
        return self._base()[a] + self.asi[a], top

    def _mark(self, rid, captions, text=None):
        """
        «Стихийный адепт» → «Стихийный адепт (огонь)» — у последнего умения этой записи:
        подписи ложатся в его скобки при источнике, помеченное снова — туда же («Избранный
        враг (драконы, нежить)»). Строку собирает `_with_die` при листе. `text` — вместо
        текста записи у этого умения (копия изобретателя — ссылкой на предмет).
        """
        for u in reversed(self.features_):
            if u[0] == rid:
                u[3].extend(captions)
                if text:
                    u[2] = text
                return
