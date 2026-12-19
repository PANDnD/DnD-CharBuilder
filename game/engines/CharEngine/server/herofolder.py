"""
Снимок папки героя у ручек конструктора (`core.py`): проверка снимка из тела (`_folder`), папка героя в выбранной
(`_hero_folder`), что в ней лежит — рецепт, лист, перевод листа старой формы (`_read`, `_converted`), что запишет
«Обновить» (`_as_update`) и ответ «Открыть» (`_hero`). Снимок читает и пишет хранилище страницы (`chargen.save`).
"""
import unicodedata

from fastapi import HTTPException

from chargen import save, slots, update
from chargen.homebrewgear import SNAPSHOT_PATH, kept_items
from chargen.recipe import edition_of
from chargen.update import prepared_from_sheet, with_books

from . import editions, inventory


def _folder(value, deep=True):
    """
    Снимок папки героя из тела (`chargen.save`): {name: строка, files: {путь: текст}, dirs: {подпапка: её снимок или
    None}}; `dirs` обязателен — без него уже лежащую «Имя (Класс)» не отличить от новой. Снимки в `dirs` — той же формы,
    на один уровень (`deep`): их `dirs` не читаются. Не так — 400.
    """
    ok = (isinstance(value, dict) and isinstance(value.get("name"), str) and isinstance(value.get("files"), dict)
          and all(isinstance(k, str) and isinstance(v, str) for k, v in value["files"].items())
          and isinstance(value.get("dirs", None if deep else {}), dict))
    if not ok:
        raise HTTPException(400, "folder — снимок папки {name, files: {путь: текст}, dirs: {подпапка: снимок или null}}")
    for sub in value["dirs"].values() if deep else ():
        if sub is not None:
            _folder(sub, deep=False)
    return value


def _name_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def _hero_folder(folder, recipe):
    """
    Папка героя для выбранной `folder` (`save.hero_dir`): (её снимок, `dir` — подпапка '' или «Имя (Класс)», `need`).
    `need` — имя подпапки, которой страница ещё не прочитала (в `dirs` — None): ответ ручки — {need}, страница читает её
    и повторяет запрос. Подпапки нет в `dirs` — её нет: герой новый, снимок пустой. Имя сверяется без регистра и формы
    Юникода, как у файловых систем Windows и macOS: уже лежащая «бруенор (воин)» — та же папка, и `dir`/`need` — её имя.
    """
    sub = save.hero_dir(folder, recipe)
    if not sub:
        return folder, "", None
    sub = next((d for d in folder["dirs"] if _name_key(d) == _name_key(sub)), sub)
    if sub in folder["dirs"] and folder["dirs"][sub] is None:
        return None, sub, sub
    return folder["dirs"].get(sub) or {"name": sub, "files": {}, "dirs": {}}, sub, None


def _recipe_of(folder):
    """Рецепт снимка папки героя `folder` или None — его нет; `build.json` не записью — 400."""
    recipe = save.read_recipe(folder)
    if recipe is not None and not isinstance(recipe, dict):
        raise HTTPException(400, f"{save.RECIPE_FILE} в папке {folder['name']} — не рецепт героя: нужна запись с полями")
    return recipe


def _read(folder):
    """
    Рецепт, пять блоков листа (или None), список блоков, которые в папке уже есть, строка о переводе листа (None —
    переводить нечего) и справочники редакции героя папки (`editions.of_recipe` её рецепта; рецепта нет — 2014) снимка
    папки героя `folder`. Папка читается справочниками своей редакции, а не страницы: в неё сохраняют и героя других
    правил (перезаписью). Лист старой формы — число вещей хвостом названия «Кинжал ×3» — переводится в памяти
    (`_converted`): страница, «Обновить» и сохранение видят одну форму, файл пишет следующее сохранение.
    """
    recipe = _recipe_of(folder)
    r = editions.of_recipe(recipe or {})
    sheet_doc = save.read_sheet(folder)
    items, said = _converted(r, sheet_doc["sheet"].get("equipment") or []) if sheet_doc else (None, None)
    if said:
        sheet_doc["sheet"]["equipment"] = items
    return recipe, sheet_doc, save.existing(folder), said, r


def _same_rules(recipe, read):
    """Герой папки (`read` — `_read`) тех же правил, что рецепт `recipe`, или рецепта в папке нет."""
    return read[0] is None or edition_of(read[0]) == edition_of(recipe)


def _converted(r, items):
    """
    Вещи `items` в нынешней форме (`slots.convert` по справочникам `r`: решение игрока 01.12 — лист переводится сам при
    первом открытии) и строка о переводе (`slots.convert_words`); переводить нечего — строка None.
    """
    out, done, apart = slots.convert(r, items)
    return out, slots.convert_words(done, apart) if done else None


def _as_update(recipe, r, read, items=None):
    """
    Что запишет «Обновить»: `update` готового листа по рецепту `recipe` — значения игры
    (отметки «надето», хиты, монеты, памятка) из листа, числа из рецепта. `read` —
    `_read(папка героя)`. `items` — список вещей со страницы: снаряжение листа — он, в изменениях — разница
    с листом (без него — правило движка: снаряжение листа как есть). None — в папке нет листа или рецепта, из
    которого он собран, или герой в ней других правил (`_same_rules`: такой лист только перезаписать). Рецепт папки
    собирается справочниками своих книг (`read` — `_read`): книгу наследия на странице сняли — `r` её уже не знает.
    """
    old_recipe, old_sheet = read[:2]
    if not (old_sheet and old_recipe and _same_rules(recipe, read)):
        return None
    return update(old_sheet, old_recipe, recipe, r, items=items, old_refs=read[4])


def _hero(folder, read_data=None):
    """
    Что лежит в снимке папки героя `folder` (справочники — редакции её героя, `_read`): где в ней лист (`sheetDir`: '' или 'sheet'), рецепт (от
    него пошёл список вещей), есть ли уже лист, список вещей листа (`items`; листа или рецепта нет — None), `converted` —
    строка о переводе листа старой формы (`_read`; нет — нет ключа), `homebrew` — записи «Вещи» хоумбрю кампании снимка
    (`homebrewgear.kept_items`: вещи кампании окна «Добавить вещь»; нет — нет ключа). Подготовленные заклинания в
    рецепте — как в листе: в игре их меняет `dm char prepare`; в книгах рецепта (`books`) —
    книги его записей: герой, собранный до этого поля, открывается без правки. `read_data` —
    уже прочитанное `_read(folder)`, чтобы не разбирать снимок второй раз.
    """
    recipe, sheet_doc, present, said, r = read_data or _read(folder)
    if recipe is not None:
        recipe = with_books(prepared_from_sheet(recipe, sheet_doc, r), r)
    # без рецепта лист не этого конструктора: вещи из него не берутся (у страницы остаются свои)
    items = inventory.bare(sheet_doc["sheet"].get("equipment") or []) if sheet_doc and recipe is not None else None
    kept = kept_items(folder["files"][SNAPSHOT_PATH]) if SNAPSHOT_PATH in folder["files"] else {}
    return {"sheetDir": save.sheet_dir(folder), "recipe": recipe, "existing": present,
            "items": items, **({"converted": said} if said else {}), **({"homebrew": kept} if kept else {})}
