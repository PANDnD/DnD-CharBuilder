"""Список вещей героя на странице конструктора (шаг 7.9б): одна истина — строки `equipment` листа.

Страница держит список и рецепт, от которого он пошёл (`was`), и шлёт их со сборкой; что со списком, когда рецепт
сменил набор, решает ядро по долям набора обоих рецептов (`chargen.inventory.follow_kit`: правило долей на странице
конструктора — пересчёт листа движком и повышение по набору вещи не меняют). Правки списка — операциями таблицы
`ITEM_OPS`, каждая — функция ядра (`chargen.slots`, `chargen.itemref`, `chargen.equip`). Подсказки строк — из
записей (`info.item`).
Страница ничего не считает: число «×N» строки и подсказки — отсюда.
"""
from chargen import build_without_stale, equip, info
from chargen.inventory import follow_kit, record_ref
from chargen.itemref import ItemRefError, default_name, nearest_records, new_items, page_text
from chargen.sheet_html import from_html, name_fault
from chargen.slots import (StackError, _named, add_to_stack, item_base, название, own_part, stack_count,
                          take_away, вещь_листа)


class ItemsError(ValueError):
    """Отказ правки списка: не список, неизвестная операция, плохое число, отказ правила стопки — текстом для страницы."""


def rows(value, what="items"):
    """Список вещей из тела запроса: None — нет его; список словарей — он; иное — `ItemsError`."""
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise ItemsError("%s — список вещей (строк листа), а не %s" % (what, type(value).__name__))
    return value


def bare(rows):
    """Строки списка без таблиц записей: их сборка кладёт заново из справочника (`inventory.with_tables`)."""
    return [{k: v for k, v in x.items() if k != "tables"} for x in rows]


def kit_of(result):
    """Набор рецепта — доли стартового набора по выборам (`build` → `kit`, `sources_kit.kit_shares`): по долям прежнего и
    нового рецепта сервер ведёт список при смене набора (`follow`)."""
    return result["kit"]


def start_list(result):
    """Стартовый список вещей рецепта: `equipment` листа сборки без вещей листа (`build(recipe)`), без таблиц."""
    return bare(result["sheet"]["sheet"].get("equipment") or [])


def follow(r, items, was, recipe, result):
    """
    Список вещей героя при сборке `result` рецепта `recipe`. Списка нет (новый герой, первый заход) — стартовый
    список (`start_list`). Есть, а рецепт `was`, от которого он пошёл, другой — `follow_kit` по долям набора `was` и
    `recipe`: у выбора с новым ответом доля старого уходит, нового приходит, свои вещи остаются. Рецепта `was` нет или
    он тот же — список как есть (ничего не строится).
    """
    if items is None:
        return start_list(result)
    if not was or was == recipe:
        return items
    return bare(follow_kit(r, items, kit_of(build_without_stale(dict(was), r)[1]), kit_of(result)))


def tips(r, items):
    """
    Подсказки строк списка [{short, tip, count}] по порядку: запись (`record_ref`) — плашка и подсказка `info.item`;
    своё описание (не текст записи, `slots.own_part`) — первым абзацем, подсказка записи — после («Священный
    символ» Прислужника); без записи — своё описание. Вещь на основе (`ref.of`: «Доспех моряка» на кольчуге; без него —
    основа в записи — `slots.item_base`: «Щит, +1») — плашка
    основы (урон, КД), за ней плашка записи («КД 16 · КД +1»), и подсказка основы последним абзацем: «Основа —
    Кольчуга: …»; основа доспеха без недостатков (`armor_no_drawbacks`: «Мифрильный доспех») — без требования Силы и
    помехи Скрытности (`info.item`). Заклинание в свитке или татуировке (`ref.spell`) — абзацем перед подсказкой
    записи: «Заклинание — Огненный шар: 3 круг, воплощение: …» (`info.brief` целиком: подсказка страницы не режется,
    длинная прокручивается). `count` — «×N» строки. Своё описание —
    текстом (`sheet_html.from_html`): в листе оно разметкой.
    """
    out = []
    for x in items:
        ref = record_ref(r, x)
        about = info.item(r, ref["id"]) if ref and ref["id"] in r.records else {"short": "", "tip": ""}
        of = ref and item_base(r, ref["id"], ref.get("of"))
        base = (info.item(r, of, no_drawbacks=bool(r.build(ref["id"]).get("armor_no_drawbacks")))
                if of in r.records else {"short": "", "tip": ""})
        spell = (x.get("ref") or {}).get("spell")
        parts = (from_html(own_part(r, x)[0]), spell and "Заклинание — %s: %s" % (spell, info.brief(r, spell, None)),
                 about["tip"], base["tip"] and "Основа — %s: %s" % (of, base["tip"]))
        out.append({"short": " · ".join(s for s in (base["short"], about["short"]) if s),
                    "tip": "\n\n".join(t for t in parts if t), "count": вещь_листа(x)[1]})
    return out


def _remove(r, items, body):
    """
    Убрать из строки `name` одну вещь, `count` штук или все (`count: "все"`) — `slots.take_away`; сколько —
    `slots.stack_count`, то же правило, что у `dm char item --count`.
    """
    return {"items": take_away(r, items, body.get("name"), stack_count(body.get("count")))[0]}


def _add(r, items, body):
    """
    Положить вещь (окно «Добавить вещь»): `ref` — запись (основа `of`, как `dm char item --add --ref … --of …`),
    название — `name` (своё: «Топор дедушки») или, пусто, по записи, основе и заклинанию (`itemref.default_name`:
    «Секира +1», «Свиток заклинания (Огненный шар)»);
    `count` — сколько (`slots.stack_count`; «все» — отказ: добавляют числом; «×N» в названии — сколько, вместе с
    `count` — отказ, как у `dm char item --remove`); основа без записи — отказ; `stock` — запас, который мастер задал
    при находке (поле «запас», как `--stock`: `itemref.item_stock`, отказ — словами страницы); `spell` — заклинание
    в свитке или татуировке (как `--spell`: `itemref.item_spell` по книгам рецепта `recipe`, без рецепта — отказ). Строки —
    `itemref.new_items` (набор снаряжения — его вещами), в список — правилом стопки `slots.add_to_stack`: такая же
    складывается в «×N». Своя вещь без
    записи — ещё `hint`: близкие записи (`itemref.nearest_records`, «Стрелы ×20» — «Стрелы (20)»), пусто — нет таких.
    """
    count = stack_count(body.get("count"))
    if count is None:
        raise ItemsError("«все» — только у «убрать»: сколько положить — числом")
    name = str(body.get("name") or "").strip() or (
        default_name(r, body["ref"], body.get("of"), body.get("spell")) if body.get("ref") else "")
    if not name:
        raise ItemsError("назови вещь: запись справочника (ref) или своё название (name)")
    if name_fault(name):
        raise ItemsError(name_fault(name) + ", пояснение — в описании")
    if body.get("of") and not body.get("ref"):
        raise ItemsError("основа «%s» — без записи: назови запись (ref), у которой она основа" % body["of"])
    if название({"name": name}) != name:
        if body.get("count") is not None:
            raise ItemsError("«×%d» в названии и count — назови сколько одним" % вещь_листа({"name": name})[1])
    books = (_recipe(body, "заклинание вещи").get("books") or []) if body.get("spell") else None
    rows, _about, _kit = new_items(r, _named(name, count), body.get("ref"), body.get("of"), stock=body.get("stock"),
                                   spell=body.get("spell"), books=books)
    for row in rows:
        items = add_to_stack(r, items, row)[0]
    out = {"items": items}
    if not body.get("ref"):
        out["hint"] = nearest_records(r, name)
    return out


def _recipe(body, what="экипировка"):
    """Рецепт героя из тела правки: окно «Экипировка» — по нему сборка проверяет правку, `add` заклинания вещи — его
    книги (`what` — что требует рецепта, для отказа); не словарь — отказ."""
    if not isinstance(body.get("recipe"), dict):
        raise ItemsError("%s — по рецепту героя: рецепт полем recipe" % what)
    return body["recipe"]


def _wear(r, items, body):
    """
    Надеть (`on`) или снять вещь `name` (окно «Экипировка», шаг 7.9г) — `equip.apply`: та же правка, что
    `dm char item --wear/--unwear` (из стопки — одна, в руках — с пометкой руки, снятая — в стопку), надеть
    проверяет сборка по рецепту (места, руки).
    """
    return {"items": equip.apply(_recipe(body), r, items, "wear", body.get("name"), bool(body.get("on")))}


def _attune(r, items, body):
    """
    Настроить (`on`) вещь `name` или снять настройку — `equip.apply`: та же правка, что `dm char item
    --attune/--unattune`; настроить проверяет сборка по рецепту (предел настройки героя, условие предмета).
    """
    return {"items": equip.apply(_recipe(body), r, items, "attune", body.get("name"), bool(body.get("on")))}


ITEM_OPS = {"remove": _remove, "add": _add, "wear": _wear, "attune": _attune}


def edit(r, body):
    """
    Правка списка `{items, op, …}` операцией `ITEM_OPS[op]` → `{items}` (новый список). Не список, неизвестная операция,
    отказ правила стопки (`StackError`; отказ экипировки `equip.EquipError` — он же) и записи (`ItemRefError`: не та
    запись, нет основы) — `ItemsError` с причиной.
    """
    items = rows(body.get("items")) or []
    op = ITEM_OPS.get(body.get("op"))
    if op is None:
        raise ItemsError("нет такой правки списка: %r" % body.get("op"))
    try:
        return op(r, bare(items), body)
    except StackError as e:
        raise ItemsError(str(e))
    except ItemRefError as e:
        raise ItemsError(page_text(str(e)))
