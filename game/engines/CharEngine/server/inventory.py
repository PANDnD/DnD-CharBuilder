"""Список вещей героя на странице конструктора (шаг 7.9б): одна истина — строки `equipment` листа.

Страница держит список и рецепт, от которого он пошёл (`was`), и шлёт их со сборкой; что со списком, когда рецепт
сменил набор, решает ядро по долям набора обоих рецептов (`chargen.inventory.follow_kit`: правило долей на странице
конструктора — пересчёт листа движком и повышение по набору вещи не меняют). Правки списка — операциями таблицы
`ITEM_OPS`, каждая — функция ядра (`chargen.slots`, `chargen.itemref`, `chargen.equip`, `chargen.itemedit`). Подсказки строк — из
записей (`info.item`).
Страница ничего не считает: число «×N» строки и подсказки — отсюда.
"""
import re

from chargen import build_without_stale, equip, info
from chargen.inventory import follow_kit, record_ref
from chargen.itemref import ItemRefError, default_name, nearest_records, new_items, page_text
from chargen.recipe import edition_of
from chargen.recipeform import recipe_field
from chargen.refs import COINS
from chargen.sheet_html import from_html, name_fault, to_html
from chargen.attach import add_item
from chargen.homebrewgear import row_parts
from chargen.itemedit import edit_row, set_count
from chargen.itemrecord import ADDED, added_record, item_base, own_record
from chargen.ownfields import FLAGS, OWN_FIELDS, own_record_from
from chargen.ownform import addable_fields, good_added, good_own
from chargen.slots import own_name, own_text, take_away, with_own_text
from chargen.stackcount import (ItemsError, StackError, item_words, rows, stack_count, tail_words, typed_count,
                                 with_count)

from . import editions


SHOWN_ONLY = ("tables", "focusMark")   # поля строк листа только для показа: их сборка кладёт заново


def bare(rows):
    """Строки списка без полей показа (`SHOWN_ONLY`): таблиц записей (`inventory.with_tables`) и метки фокусировки
    (`sheet_spell_numbers._mark_foci`) — их сборка кладёт заново."""
    return [{k: v for k, v in x.items() if k not in SHOWN_ONLY} for x in rows]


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
    `recipe`: у выбора с новым ответом доля старого уходит, нового приходит, свои вещи остаются. Рецепта `was` нет, он
    тот же или другой редакции (`edition_of`: доли наборов разных правил не сравнить) — список как есть (ничего не
    строится). `was` собирается справочниками своих книг (`editions.of_recipe`): книгу наследия на странице сняли — у `r`
    рецепта `recipe` её уже нет, и сборка `was` ими — отказ.
    """
    if items is None:
        return start_list(result)
    if not was or was == recipe or edition_of(was) != edition_of(recipe):
        return items
    return bare(follow_kit(r, items, kit_of(build_without_stale(dict(was), editions.of_recipe(was))[1]),
                           kit_of(result)))


def tips(r, items):
    """
    Подсказки строк списка [{short, line, tip}] по порядку: своя вещь с годной своей записью (`ownform.good_own`) —
    плашка, строка и подсказка по ней (`info.item`, `info.line` с `rec`), своё описание первым абзацем; у плашки своей
    вещи и готовой с годной добавкой (`ownform.good_added`) — фокусировка «как …» (`info.focus_words`); запись
    (`record_ref`) — плашка и подсказка `info.item`;
    своё описание (не текст записи, `slots.own_text`) — первым абзацем, подсказка записи — после (своя вещь со
    ссылкой на запись); без записи — своё описание. Вещь на основе (`ref.of`: «Доспех моряка» на кольчуге; без него —
    основа в записи — `itemrecord.item_base`: «Щит, +1») — плашка
    основы (урон, КД), за ней плашка записи («КД 16 · КД +1»), и подсказка основы последним абзацем: «Основа —
    Кольчуга: …»; основа доспеха без недостатков (`armor_no_drawbacks`: «Мифрильный доспех») — без требования Силы и
    помехи Скрытности (`info.item`). Заклинание в свитке или татуировке (`ref.spell`) — абзацем перед подсказкой
    записи: «Заклинание — Огненный шар: 3 круг, воплощение: …» (`info.brief` целиком: подсказка страницы не режется,
    длинная прокручивается). `line` — вещь словами (`info.line` с основой: «1к8 рубящий · универсальное (1к10)» — строка
    окна «Экипировка»; без записи — пусто). Своё описание — текстом (`sheet_html.from_html`): в листе оно разметкой.
    """
    out = []
    for x in items:
        own = good_own(r, x)
        if own is not None:
            # своя вещь (годная своя запись строки) — плашка и строка по своей записи; описание — своё
            about = info.item(r, x["name"], rec=own)
            out.append({"short": " · ".join(s for s in (about["short"], info.focus_words(own)) if s),
                        "line": info.line(r, x["name"], rec=own),
                        "tip": "\n\n".join(t for t in (from_html(own_text(r, x)), about["tip"]) if t)})
            continue
        ref = record_ref(r, x)
        about = info.item(r, ref["id"]) if ref and ref["id"] in r.records else {"short": "", "tip": ""}
        of = ref and item_base(r, ref["id"], ref.get("of"))
        base = (info.item(r, of, no_drawbacks=bool(r.build(ref["id"]).get("armor_no_drawbacks")))
                if of in r.records else {"short": "", "tip": ""})
        spell = (x.get("ref") or {}).get("spell")
        parts = (from_html(own_text(r, x)), spell and "Заклинание — %s: %s" % (spell, info.brief(r, spell, None)),
                 about["tip"], base["tip"] and "Основа — %s: %s" % (of, base["tip"]))
        out.append({"short": " · ".join(s for s in (base["short"], about["short"], info.focus_words(good_added(r, x)))
                                        if s),
                    "line": info.line(r, ref["id"], of) if ref else "",
                    "tip": "\n\n".join(t for t in parts if t)})
    return out


def page_rows(r, items, board_rows, sheet_rows):
    """
    Строки списка `items` для показа страницей (`itemRows`), по порядку: `board_rows` (`equip.item_rows`: название,
    место, «надето», счёт, настройка), сюжетная ли (`quest`, ★ листа), метка фокусировки (`focusMark` строки листа
    `sheet_rows` — того же списка в том же порядке; нет — None), подсказки (`tips`) и поля окна «Изменить»
    (`edit_form`). Только показ: в список и в лист они не идут.
    """
    return [dict(row, quest=bool(x.get("quest")), focusMark=y.get("focusMark"), edit=edit_form(r, x), **about)
            for x, y, row, about in zip(items, sheet_rows, board_rows, tips(r, items))]


def kept_forms(r, kept):
    """
    Вещи кампании окна «Добавить вещь» (`kept` — записи «Вещи» хоумбрю {id: запись}, `homebrewgear.kept_items`) полями
    окна «Своя вещь»: [{name — id записи, text — описание текстом, record — своя запись без описания}] по порядку
    записей; запись, негодная своей вещью справочникам `r` (`ownform.good_own`: группа другой редакции, поля), — мимо.
    Поля механики окно ставит по `record` (`ownbody.mechOf`), как у окна «Изменить» (`edit_form`).
    """
    out = []
    for rid, rec in kept.items():
        own, text = row_parts(rec) if isinstance(rec, dict) else (None, None)
        if own is not None and good_own(r, {"name": rid, "record": own}) is not None:
            out.append({"name": rid, "text": from_html(text or ""), "record": own})
    return out


def edit_form(r, x):
    """
    Поля окна «Изменить» строки `x`: `title` — своё название (`slots.own_name`: без пометки места, номер оставлен),
    `text` — своё описание текстом (`slots.own_text`, без текста записи), `ready` — вещь по записи (`record_ref`),
    `addable` — что готовой вещи можно добавить (`ownform.addable_fields`: место, фокусировка, которых у записи нет),
    `record` — своя запись читаемой формы (`itemrecord.own_record`) или добавка готовой (`itemrecord.added_record`),
    нет — {}. Поля механики окно ставит по `record` (`ownbody.mechOf`).
    """
    ready = bool(record_ref(r, x))
    return {"title": own_name(r, x), "text": from_html(own_text(r, x)), "ready": ready,
            "addable": addable_fields(r, x) if ready else [],
            "record": (added_record(x) if ready else own_record(x)) or {}}


def _remove(r, items, body):
    """Убрать из строки `name` `count` штук (`stackcount.stack_count`; вся строка — её числом) — `slots.take_away`."""
    return {"items": take_away(r, items, body.get("name"), stack_count(body.get("count")))[0]}


def _number(value, what, whole=False):
    """Число поля своей вещи строкой листа («1,5»): пусто и ноль — пусто; не число — `ItemsError` с `what`."""
    said = str(value if value is not None else "").strip().replace(",", ".")
    if not said:
        return ""
    if not re.fullmatch(r"\d+" if whole else r"\d+(\.\d+)?|\.\d+", said, re.ASCII):
        raise ItemsError("%s — %s, а не «%s»" % (what, "целое число" if whole else "число", value))
    whole_part, _dot, part = said.partition(".")
    out = (whole_part.lstrip("0") or "0") + ("," + part.rstrip("0")).rstrip(",")
    return "" if out == "0" else out


def _own_words(r, body):
    """
    Описание новой вещи разметкой листа: своё (`text`); у вещи без записи (`ref`) последней строкой — цена (`price`
    монетами `coin`, id записи «Монеты») и вес (`weight`, фунты), как у записей: «5 зм, 2 фнт.». Нет ничего — None.
    """
    lines = [str(body.get("text") or "").strip()]
    if not body.get("ref"):
        price, weight = _number(body.get("price"), "стоимость", True), _number(body.get("weight"), "вес")
        coin = next((c["label"].lower() for c in r.field(r.by_code(COINS), "coins") if c["id"] == body.get("coin")), None)
        if price and not coin:
            raise ItemsError("нет такой монеты: %s" % body.get("coin"))
        lines.append(", ".join(x for x in (price and "%s %s" % (price, coin), weight and "%s фнт." % weight) if x))
    return to_html("\n".join(x for x in lines if x)) or None


def _add(r, items, body):
    """
    Положить вещь (окно «Добавить вещь»): `ref` — запись (основа `of`, как `dm char item --add --ref … --of …`),
    название — `name` (своё: «Топор дедушки») или, пусто, по записи, основе и заклинанию (`itemref.default_name`:
    «Секира +1», «Свиток заклинания (Огненный шар)»);
    `count` — сколько (`stackcount.stack_count`, поле «Количество»; число в названии — «×N», «[N шт.]» — отказ с
    подсказкой про поле, как у `dm char item --add`); основа без записи — отказ; `stock` — запас, который мастер задал при находке (поле «запас»: число, по
    видам — {id ресурса: число}; `itemref.item_stock`, отказ — словами страницы); `spell` — заклинание в свитке или
    татуировке (как `--spell`: `itemref.item_spell` по книгам рецепта `recipe`, без рецепта — отказ). Строки —
    `itemref.new_items` (набор снаряжения — его вещами), в список — правилом стопки и прикреплений `attach.add_item`:
    такая же складывается в число строки (`count`), эмблема ложится на щит. Описание — `text` (`_own_words`: у своей вещи — с ценой `price`/`coin` и весом `weight`), без него
    — записи; `about` (галка «добавить основное», без поля — да) — за своим ещё и описание записи; `quest` — сюжетная (★).
    Поля своей вещи (`ownfields.OWN_FIELDS`: группа, урон, КД, место, фокусировка, «магическая»…) — своя запись строки
    (`ownfields.own_record_from`, тот же разбор, что у `dm char item --add`); у вещи по записи — только место и
    фокусировка (добавка).
    `added` — что положено, названием со счётом видом модели (`stackcount.item_words`: «Свиток заклинания (Полёт) [2 шт.]»). Своя вещь без
    записи — ещё `hint`: близкие записи (`itemref.nearest_records`, «Стрелы» — «Стрелы (20)»), пусто — нет таких.
    """
    count = stack_count(body.get("count"))
    name = str(body.get("name") or "").strip() or (
        default_name(r, body["ref"], body.get("of"), body.get("spell")) if body.get("ref") else "")
    if not name:
        raise ItemsError("назови вещь: запись справочника (ref) или своё название (name)")
    if name_fault(name):
        raise ItemsError(name_fault(name) + ", пояснение — в описании")
    if body.get("of") and not body.get("ref"):
        raise ItemsError("основа «%s» — без записи: назови запись (ref), у которой она основа" % body["of"])
    if typed_count(name)[0] != name:
        raise ItemsError("%s, сколько штук — полем «Количество»" % tail_words(name))
    books = (recipe_field(_recipe(body, "заклинание вещи"), "books") or []) if body.get("spell") else None
    rows, _about, _kit = new_items(r, name, body.get("ref"), body.get("of"), text=_own_words(r, body),
                                   quest=bool(body.get("quest")), stock=body.get("stock"), spell=body.get("spell"),
                                   books=books, about_too=body.get("about") is not False, count=count,
                                   record=own_record_from(r, body, body.get("ref")))
    for row in rows:
        items = add_item(r, items, row)[0]
    out = {"items": items, "added": item_words(with_count({}, name, count))}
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


def _edit(r, items, body):
    """
    Изменить вещь `name` (окно «Изменить» у строки) — вся строка, число не меняется (изменение вещи и числа раздельно,
    слово игрока 18.12.2026): `title` — название (то же, что `edit_form`, — не трогать), `text` — своё описание
    текстом (то же — не трогать; текст записи за ним остаётся — `slots.with_own_text`), `quest` — ★, поля своей вещи формой целиком (`_form_fields`). Правка — та же, что
    `dm char item "<вещь>" --rename/--text/--quest/--<поле>` (`itemedit.edit_row`). → {items, name — строка вещи после
    правки, note — снята ли надетая: место или руки сменились}.
    """
    name = body.get("name")
    x = next((y for y in items if y.get("name") == name), None)
    if x is None:
        raise ItemsError("в снаряжении нет: %s" % name)
    title, text, was = (str(body.get("title") or "").strip(), str(body.get("text") or "").strip(),
                        edit_form(r, x))
    if not title:
        raise ItemsError("назови вещь")
    if name_fault(title):
        raise ItemsError(name_fault(title) + ", пояснение — в описании")
    # своё описание — за ним остаётся текст записи (`slots.with_own_text`): окно его не показывает и не правит
    new_text = None if text == was["text"].strip() else with_own_text(r, x, to_html(text))
    items, got, before, _moved = edit_row(r, items, name, None if title == was["title"] else title, None,
                                          text=new_text, quest=bool(body.get("quest")), fields=_form_fields(r, x, body))
    out = {"items": items, "name": got}
    if before.get("worn"):
        out["note"] = "«%s» снята: место на теле или руки сменились — надеть заново в «Экипировке»" % title
    return out


def _form_fields(r, x, body):
    """
    Поля своей вещи из формы окна «Изменить» строки `x` для `ownfields.edited_record`: окно шлёт названное
    (`ownbody.mechBody`), не присланное — снято (пусто, отметка «нет»); у вещи по записи — только добавка
    (`itemrecord.ADDED`).
    """
    keys = ADDED if record_ref(r, x) else OWN_FIELDS
    return {k: body.get(k, False if k in FLAGS else "") for k in keys}


def _count(r, items, body):
    """Число штук строки `name` — `count` (поле числа списка, «−» и «+»; разбор — `stackcount.stack_count`):
    `itemedit.set_count`; без числа — отказ: «нет значения — одна» правила `stack_count` здесь сделало бы строку из
    одной штуки. → {items, name — строка, где вещь}."""
    if body.get("count") is None:
        raise ItemsError("число строки — полем count")
    items, name = set_count(r, items, body.get("name"), stack_count(body.get("count")))
    return {"items": items, "name": name}


ITEM_OPS = {"remove": _remove, "add": _add, "count": _count, "wear": _wear, "attune": _attune, "edit": _edit}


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
