# -*- coding: utf-8 -*-
"""
Сборка листа персонажа из рецепта.

Рецепт — что выбрал игрок: раса, разновидность, предыстория, классы по
уровням, значения характеристик, ответы на выборы. Всё остальное — из полей
`build` записей справочников. Ответ — пять блоков листа (как в бланке
`system/templates/sheet/`), список выборов, которые ещё не сделаны, и ошибок.

Книги рецепта — `books` (`["PHB", "XGE"]`), без поля — только PHB. Записи рас, классов,
черт и заклинаний других книг (по `source`) не предлагаются ни подклассом, ни разновидностью,
ни вариантом выбора; такая запись в рецепте — ошибка. Запись нескольких книг («TTP, XGE»)
видна по любой из них.

Выбор адресуется записью и путём внутри её `build`:
`"Дварф: Владение инструментами#choices/0"`, `"Воин#equipment/1"` (номер
варианта), `"Воин#equipment/1/options/0/choices/0"` (выбор внутри варианта).
Навык или инструмент, который у героя уже есть, запись не даёт второй раз: на его месте —
выбор другого того же вида (PHB), `"Народный герой#skills/0"`, `"Плут#tools/0"` (номер —
позиция в `build.skills` / `build.tools`); у выбора `instead` — повторившееся владение; варианты — названные
записью на повтор (`build.on_repeat`: изобретателю — инструменты ремесленника), без него — любые; спасбросок —
повтор только с `on_repeat.saves` (`"…Железный разум#saves/0"`: Интеллект или Харизма). Навык
записи с компетентностью (`build.expert`: «Выживальщик») — не повтор: выбора нет, компетентность
в имеющемся; у выбора с `expert` («Благословение знаний») имеющийся навык тоже среди вариантов.
Выбор навыков (инструментов), где без имеющихся вариантов меньше, чем `pick` (по всем видам
выбора вместе: у «навыка или языка» хватает языков), — из любых других того же вида
(`_other_on_repeat`); выбор с `expert` не раскрывается.
Выбор оружия, все варианты которого герой получил от других источников (воин-хобгоблин:
класс даёт воинское оружие целиком), не открывается — заметкой.
Заклинания — по уровню класса у умения с `spellcasting`:
`"Бард: Использование заклинаний@3#spells"`, `…@4#cantrips`, `…@5#replace`
(что забыть) и `…@5#replace/new` (что вместо); у кого известные — только своих школ
(мистический рыцарь), заклинание любой школы — `…@8#any_school`. Так же замена приёма
при изучении новых: `"Воин: Мастер боевых искусств — Боевое превосходство@7#replace"` и
`…#replace/new`; у черты — уровень замены, а не взятия: `"Адепт метамагии@8#replace"`.
Заклинания расы («Дьявольское наследие») — полем `spells` особенности, без выбора; на выбор
(заговор высшего эльфа) — выбором особенности: `"Высший эльф: Заговор#choices/0"`.
Кто готовит (жрец, волшебник): книга волшебника — `"Волшебник: Использование заклинаний@3#spellbook"`,
подготовленные заранее, по желанию, — `"Жрец: Использование заклинаний#prepared"` (не больше
модификатора + уровня класса; у героя нескольких готовящих классов — у каждого свои); заклинания
домена — `always_prepared` заглавной записи подкласса. Черта с заклинаниями: класс — `"Посвящённый в магию#choices/0"`, заклинания его
списка — следующими выборами черты.
Умение, которое можно взять несколько раз (`retake`: «Копия магического предмета»), — у
второй копии и дальше свои выборы: `"Инфузия: Копия магического предмета#2#choices/0"`.
Значение — всегда список: id записей, номера вариантов или характеристики.
"""
import itertools

from .legacy import legacy_refs
from .abilities import ABILITIES, AbilityScores
from .faults import Faults
from .given import Granted
from .choices import Choices
from .sources import Sources
from .sources_repeat import SourceRepeats
from .sources_requires import SourceRequires
from .sources_kit import SourceKit
from .spells import Spells
from .spellsources import SpellSources
from .recipe import Recipe, books_of, can_raise, character_level, check_edition, edition_of, level_limits, order_mixed
from .recipeform import sift
from .levelscale import LevelScale
from .multiclass import Multiclass
from .sheet import Sheet
from .personality import Biography
from .sheet_spells import SheetSpells
from .sheet_spell_numbers import SpellNumbers
from .sheet_spell_ways import SpellWays
from .sheet_spell_cards import SpellCards
from .sheet_gear import Gear
from .sheet_attacks import Attacks
from .sheet_weapon_filter import WeaponFilter
from .sheet_weapon_marks import WeaponMarks
from .sheet_unarmed import Unarmed
from .sheet_cantrips import Cantrips
from .sheet_on_hit import OnHit
from .sheet_spent import SheetSpent
from .sheet_resources import SheetResources
from .sheet_rolls import SheetRolls
from .sheet_dice import SheetDice
from .items import MagicItems
from .sheet_hints import NumberWindows
from .ownedline import OwnedLines


# Разделы сборки — примесями, по модулю на раздел; данные у всех одни: накопители `__init__`.
class Builder(Faults, Granted, Choices, Sources, SourceRepeats, SourceRequires, SourceKit, Spells, AbilityScores, Recipe,
             LevelScale, Multiclass, Sheet, Biography, SheetSpells, SpellNumbers, SpellWays, SpellCards, Gear, Attacks,
             WeaponMarks, WeaponFilter, Unarmed, Cantrips, OnHit, SheetSpent,
             MagicItems, NumberWindows, OwnedLines, SheetResources, SheetRolls, SheetDice, SpellSources):
    def __init__(self, recipe, refs, items=None, prepare_all=False):
        self.r, self.form_faults = sift(recipe)    # рецепт без мест не того вида и ошибки этих мест
        self.prepare_all = prepare_all     # подготовка обязательна (`build`)
        check_edition(self.r, refs)        # справочники не той редакции или книги другой — отказ `RefError`
        self.refs = refs
        self.on_hand = items       # вещи листа ({name, worn, ref, …}): по ним КД и атаки, они же — снаряжение листа;
        #                            None — стартовый набор
        self.books = books_of(self.r)      # книги рецепта: записи других не видны
        # ответы рецепта — копией: сборка дописывает заданные записью (`Sources._preset`), рецепт вызывающего тот же
        self.choices = dict(self.r.get('choices') or {})
        self.set_by = {}         # {путь выбора: запись, что задала ответ} — `Sources._preset`
        self.all_choices = []              # каждый выбор героя с ответом рецепта (value) или без
        self.stale = []         # ответы рецепта на выборы, которых у героя больше нет
        self.opened_choices = []
        self.errors_ = []       # записи `Fault` (`Faults.put_faults`)
        self.copied_refused = {}   # номер записи `spellbook_copied` → почему не переписана (`Spells._refuse_copied`)
        self.broken_die_of = set()   # (id, путь) битых `die_of` (`refbuild.die_of_faults`): лист их не строит
        self.remarks = []
        self.used_paths = set()
        self.base_scores = None           # значения характеристик до прибавок (из рецепта)
        self.lvl = 1                # уровень героя, на котором дано то, что сейчас применяется (время сборки)
        self.events = []           # очередь событий сборки (куча): `_push_event`, `_run_events`
        self.event_seq = itertools.count()  # номер постановки события: при равенстве — порядок постановки
        self.via = []            # пути выборов, которыми пришёл текущий источник (черта) или вариант набора
        self.requirements = []       # (выбор черты, уровень): варианты проверяются в конце
        self.conditional_choices = []          # (выбор, запись, `options_if`, выбор без них): варианты по условию — в конце
        self.taken_ = {}            # (запись, номер выбора) → выбранное прежде (повторяемая черта)
        self.folded = {}            # умение, которое лист заменил выбранным (вся сборка — выбор) → уровень: `_has_feature`
        # что набрано из источников
        self.asi = {a: 0 for a in ABILITIES}
        self.journal_ = []           # (уровень, источник, характеристика, прибавка) — для требований
        self.origin_levels = {}        # (вид, id) → [(источник, уровень)] — для требований
        # Всё простое, что запись даёт герою (прибавка к инициативе, скорость, чувства, кость
        # хитов, пометки, …), лежит здесь списком (источник, значение) под именем поля — чтобы
        # замена записи (`_forget`) уносила всё её по одной метке. Прежние имена накопителей
        # (`initiative`, `senses`, `saves`, …) — свойства-виды на этот словарь, ниже.
        self.granted = {}
        self.martial_arts = None      # (запись, build.martial_arts): боевые искусства монаха
        self.bonus_actions = []         # (запись, build.bonus_actions[i]): стандартные действия бонусным
        # что герой носит (лучший КД) — для условия `if` сборки; `stealth` — доспех с помехой Скрытности,
        # `unproficient` — надетые доспех и щит без владения (`_ac`)
        self.worn_state = {'armor': None, 'shield': False, 'stealth': None, 'unproficient': []}
        self.proficiencies = {'skills': [], 'tools': [], 'languages': [], 'armor': [], 'weapons': []}
        self.origin = {}           # (вид, id) → [источники] — замена записи (`_forget`) уносит её владения
        self.given_before = {}     # путь выбора → заметка: ответ уже дал источник раньше в сборке (`build_without_stale`)
        self.resources = []          # (источник, build.resource)
        self.pool_adds = {}        # id запаса → [(источник, build.resource)], прибавленные к нему (`adds_to`, `_join_pools`)
        self.level_order = []      # порядок уровней собранных классов: [i] — класс уровня героя i + 1 (`levelscale`)
        self.recipe_levels = []    # порядок уровней рецепта, с классами, которые не собраны (`_build_order`)
        self.level_places = []     # место каждого уровня `level_order` в `recipe_levels`
        self.attacks = []            # (источник, build.attacks)
        self.save_dc = []               # (источник, build.save_dc)
        self.ac = []               # (источник, build.ac) умений и стилей
        self.bonuses = []         # (источник, build.weapon_bonus)
        self.spell_bonuses = []    # (название вещи, build.spell_bonus) действующих предметов
        self.item_languages = []      # языки действующих предметов (build.languages), не из владений героя
        self.spellcasting = []       # (источник, build.spellcasting, с уровня героя)
        self.innate = {}       # источник → build.spells: заклинания особенности (расы) и вещи, не класса
        # вещь-источник заклинаний (id записи) → {title, resource, spell_resources, inactive}: `_item_spell_sources`
        self.item_spells = {}
        self.known_ones = {}        # заклинание → источники в порядке получения: [{'from': источник, 'known': входит
        #                            в известные класса, 'any': взято «любой школы» — заменяется на любое,
        #                            'level': уровень, на котором выучено}]; главный — `_main_source`
        self.spellbook = {}            # книга волшебника: заклинание → источник (класс или `spellbook_add`)
        # переписанное в книгу в игре (принятое): заклинание → уровень героя по рецепту (`_copy_into_book`)
        self.copied_at = {}
        self.picked_at = {}        # (источник, заклинание) → уровень оси записи, на котором выбрано (принятый ответ, `choice`)
        self.always_prepared = {}           # всегда подготовленные: заклинание → [источники] (домен, фирменное; у двух классов —
        #                            оба), первый — главный (`_always_add`)
        self.prepared_by = {}      # подготовленные заранее: запись заклинательства → [заклинания] (`<умение>#prepared`)
        self.ways = []          # как заклинание накладывается не по-обычному: [(источник, заклинание, {at_will,
        #                            cast_level, slot, resource {id, restore}, ritual_only, book, spend,
        #                            no_components, no_concentration, self_only})] — из `build.spells.spells[]` особенности и из
        #                            выбора (`choices[]`)
        self.spell_ranges = []        # build.spell_range: [(источник, правило)] — «Меткие заклинания»
        self.spell_mods = {}        # build.spell_mod: заклинание → источник (Мучительный взрыв)
        self.spell_list_add = {}       # build.spell_list_add: заклинание → источник (список покровителя)
        self.spell_list_add_classes = []       # build.spell_list_add_classes: [(источник, [классы])] — список жреца
        #                            у божественной души чародея
        self.spell_damage = []          # build.spell_damage: [(источник, правило)] — Родство со стихией
        self.spell_classes = {}      # запись → класс, выбранный `spell_class` (Посвящённый в магию)
        self.magical_secrets = {}          # (класс, уровень класса) → сколько заклинаний выбора `known` (Тайны магии)
        self.expertise = []   # выборы `expertise`: варианты сверяются с владениями в конце
        self.weapon_choices = []  # выборы `weapons`: варианты сверяются с владениями в конце
        self.known_spell_choices = []   # выборы из известных заклинаний: сверка в конце (`_check_known_spells`)
        self.features_ = []           # [id, имя, текст, скобки, уровень]: скобки при источнике — откуда («дварф»)
        #                            и выбранное (`_mark`: «огонь»); в лист — `_with_die`
        self.gear_items = []             # {'id', 'ref', 'name', 'count', 'text'}
        self.shares = []           # [(путь выбора, вещь `_to_kit`, строка `gear_items`, куда легла)] — `kit_shares`
        self.magic_items = []         # магические предметы, которые действуют (надеты, настроены): их mech
        self.worn_ids = []          # из них — id с отметкой «надето» вещи листа: правила `if.item: worn`; не путать с
        #                            `worn_state` — доспех и щит, выбранные для КД (`sheet_gear`)
        self.attune_conditions = []  # условие настройки вещей с `build.requires`: `_attune_conditions`
        self.levels = []        # уровни героя по рецепту: класс, кость, число без броска — `_sheet_hp`
        self.level_hp = None    # из чего максимум хитов: `_sheet_hp`
        self.skill_checks = {}  # {навык: {mods, expert_from}}: `_sheet_skills`
        self.tool_checks = {}   # {инструмент: {mods, expert_from}}: `tool_rows`
        self.coins = {}


def assembled(recipe, refs=None, items=None, prepare_all=False):
    """
    (сборка, лист) по рецепту и вещам `items` (как у `build`, и `prepare_all`): сама сборка — тем, кому нужны её
    правила, а не ответ (`catalog.fits`: владения, условие настройки, Сила).
    """
    builder = Builder(recipe, refs or legacy_refs(edition_of(recipe), books_of(recipe)), items, prepare_all)
    return builder, builder.assemble()


def in_extended_list(recipe, refs, rid):
    """
    Свиток заклинания `rid` понятен герою рецепта `recipe` (расширенный список, `Spells.readable`) — сборкой без
    вещей. → (понятен ли, [списки героя] — для слов отказа). Читает бой (`dmlib.commands.castnumbers.unintelligible`).
    """
    builder, _sheet = assembled(recipe, refs)
    return builder.readable(rid), builder.spell_lists()


def build(recipe, refs=None, items=None, offers=False, prepare_all=False):
    """
    `prepare_all` — подготовка заранее обязательна (страница конструктора, его сервер): выбор `#prepared` с недобором —
    меньше, чем можно (`Spells._preparation`), — в `open`; без флага (`dm char new`, `dm char levelup`) — по желанию.
    `items` — список вещей героя (строки `equipment` листа: `{name, worn, ref, …}`, шаг 7.9б — одна истина):
    снаряжение листа — он сам (копиями, таблицы — из записей), а не стартовый набор; КД и строки атаки — по нему
    (повышение уровня готового героя, страница конструктора); КД — по надетым, а если отметок `worn` нет ни у
    одной (лист до них), — по лучшему, как у нового героя. Пустой список — снаряжения нет. `offers` — в итоге и
    `class_offers`: проход по головам классов справочника нужен только странице конструктора (сервер, `/api/build`) и
    повышению уровня; True — классы книг рецепта, список книг — классы этих книг (повышение: книги рецепта уровнем выше,
    `levelup.offers`).

    {'sheet': пять блоков листа, 'choices': все выборы героя с ответами (value),
    'open': несделанные — выборы и поля рецепта (`Recipe.open_field`), строкой —
    `recipeform.open_label`, 'errors': ошибки — записи `faults.Fault` (строка людям — `str(запись)`); есть места рецепта
    не того вида (`recipeform`) — только они, а `stale` и `given` пусты, 'notes': заметки,
    'stale': ответы на выборы, которых у героя уже нет — сменили расу или вариант,
    'given': {путь: заметка} — ответы, которых нет среди вариантов, потому что их уже дал источник раньше в
    сборке (они и в `errors`; снимает `build_without_stale(given=True)`),
    'worn': названия надетых вещей (как в листе: ключ строки, без числа) — у нового героя и у листа без
    отметок их выбирает сборка,
    'proficiencies': владения героя {skills, tools, languages, armor, weapons: [id]},
    'proficiency_sources': кто дал каждое владение {вид: {id: [{id, title, source_owner, class}]}}
    (`OwnedLines.proficiency_sources`): «уже есть» и «откуда» выборов навыков и инструментов страницы,
    'attunement': условие настройки магических вещей с `build.requires` [{name, id, attuned, refused —
    фраза книги или None, error — та же запись `errors` у настроенной с отказом, unchecked — что не
    проверено, lifted — что сняли умения}],
    'kit': доли стартового набора по выборам (`kit_shares`) — по ним сервер конструктора ведёт список при смене
    набора,
    'class_requires': требования мультикласса классов героя к характеристикам {характеристика: [{class, min, any, ok,
    have, met}]}, у одного класса — {} (`Multiclass.class_requires`),
    'level': уровень героя (`recipe.character_level`), 'can_raise': есть ли куда расти (`recipe.can_raise`),
    'level_limits': до какого уровня можно поднять каждый класс {класс: уровень} (`recipe.level_limits`), 'order_mixed':
    классы взяты вперемешку, не подряд (`recipe.order_mixed`),
    'levels': уровни героя по рецепту, `[i]` — уровень `i + 1`, как у полей `order` и `hp_rolls`: [{class, built — класс
    собран, die — кость хитов «к10», base — число без броска (на 1 уровне максимум, дальше среднее), refused —
    отвергнутый бросок или None}] (`Sheet._level_rows`): плитки хитов страницы и чей уровень у ошибки `order/<i>`; у
    несобранного класса (книга выключена) кости и числа нет,
    'level_hp': из чего максимум хитов {dice, con, floor, plus} (`Sheet._sheet_hp`; без класса — None): «Хиты героя»
    страницы,
    'spell_sources': чем герою дано каждое заклинание листа {название карточки: [{title, class, at, kind}]}
    (`SpellSources.spell_sources`): пометки колонки «Выбрано всего» шага «Заклинания»,
    'ability_parts': из чего значения характеристик {характеристика: {parts: [{id, title, source_owner, class, ref,
    value, levels, set}], score, bonus}} (`AbilityScores.ability_parts`), 'skill_checks': числа навыков {навык: {mods: {none,
    proficient, expert}, expert_from: [{id, title, source_owner, class}]}} — без владения, с владением, с
    компетентностью, строка листа берёт одно из них (`Sheet._sheet_skills`), 'tool_checks': то же у инструментов героя,
    без `none` (`OwnedLines.tool_rows`) — блоки шага «Характеристики»: выбор навыков, отмеченный не до конца, ядро не
    видит, и число к отметке страница берёт готовым,
    'height_cm': рост рецепта в сантиметрах или None (`Biography.height_cm`) — подпись над ростом шага «Личность»,
    'weight_kg': вес рецепта в килограммах или None (`Biography.weight_kg`) — подпись над весом того же шага,
    'kit_coins': монеты стартового набора строками листа, и когда рецепт задал свои `coins` (`Sheet.kit_coins`) — окно
    «Монеты» шага «Инвентарь»,
    'class_offers' (с `offers`): классы, которые можно взять следующим уровнем впервые, почему нельзя и требования той
    же формы (`Multiclass.class_offers`), и 'offer_scores': характеристики, по которым они сверены
    (`Multiclass.offer_scores`)}.
    У выбора записи — `class` (класс героя записи-источника), `source_owner` (чья запись, коротко), `equipment`,
    `multiclass` (`choices._origin`), у «Вместо …» замены — `replaces` (id забытого), у навыков сразу с компетентностью
    («Благословение знаний») — `expert`: имеющийся навык среди вариантов, и его можно выбрать.
    """
    builder, sheet_doc = assembled(recipe, refs, items, prepare_all)
    errors, stale, given = builder.errors_, builder.stale, builder.given_before
    if builder.form_faults:
        # прочие ошибки и лишние ответы — следствия пустых мест: снять их значило бы потерять верные ответы рецепта
        errors, stale, given = builder.form_faults, [], {}
    return {'sheet': sheet_doc, 'choices': builder.all_choices, 'open': builder.opened_choices, 'errors': errors,
            'notes': builder.remarks, 'stale': stale, 'given': given,
            'worn': [v['name'] for v in builder.combat_items if v.get('worn')],
            'proficiencies': {k: list(v) for k, v in builder.proficiencies.items()},
            'proficiency_sources': builder.proficiency_sources(),
            'attunement': builder.attune_conditions, 'kit': builder.kit_shares(), 'class_requires': builder.class_requires(),
            'level': character_level(builder.r), 'can_raise': can_raise(builder.r),
            'level_limits': level_limits(builder.r), 'order_mixed': order_mixed(builder.r), 'levels': builder.levels,
            'level_hp': builder.level_hp, 'spell_sources': builder.spell_sources(),
            'ability_parts': builder.ability_parts(), 'skill_checks': builder.skill_checks, 'tool_checks': builder.tool_checks,
            'height_cm': builder.height_cm, 'weight_kg': builder.weight_kg, 'kit_coins': builder.kit_coins(),
            **({'class_offers': builder.class_offers(None if offers is True else offers),
                'offer_scores': builder.offer_scores()} if offers else {})}


def build_without_stale(recipe, refs, given=False, offers=False, prepare_all=False):
    """
    (рецепт без ответов на выборы, которых у героя нет, его сборка): сменили расу или вариант
    снаряжения — ответы прежних убираются; убранный ответ может унести выборы под ним, поэтому
    по кругу, пока устаревших нет. `given` — убираются и ответы, которые уже дал источник раньше в
    сборке (`build` → `given`: предыстория дала навык, выбранный классом, черта, заклинание, компетентность),
    их заметки — в `dropped` сборки (ставит в `notes` тот, кто отдаёт последнюю сборку: сервер собирает ещё раз
    со списком вещей); выбор открывается заново. Так — у страницы конструктора; повышение уровня их не
    снимает: старый рецепт с таким ответом там — отказ. `offers` и `prepare_all` — как у `build`.
    """
    result, dropped = build(recipe, refs, offers=offers, prepare_all=prepare_all), []
    while result['stale'] or (given and result['given']):
        drop = set(result['stale']) | (set(result['given']) if given else set())
        dropped += list(result['given'].values()) if given else []
        recipe = dict(recipe, choices={k: v for k, v in (recipe.get('choices') or {}).items() if k not in drop})
        result = build(recipe, refs, offers=offers, prepare_all=prepare_all)
    result['dropped'] = dropped
    return recipe, result
