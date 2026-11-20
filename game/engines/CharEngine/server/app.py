"""Конструктор персонажа: страница и API над ядром `chargen`.

Сервер правил не знает: каталог берёт из справочников (записи с полем `build`), лист собирает
ядро. Справочники перечитываются, когда их файлы поменялись, — правка разметки видна без
перезапуска.

Пишет сервер только по кнопке «Сохранить»: пять блоков листа и рецепт `build.json` в
новую папку героя «Имя (Класс)», без `sheet/`; готовый лист — туда, где он лежит (прямо в
папке или в её `sheet/`). Папку выбирают в системном окне на этой машине. Готовый лист
перезаписывается только с явным подтверждением.
"""
import copy
import sys
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .dialog import ask_dir  # noqa: E402
from .paths import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT))

from chargen import Refs, build, build_without_stale, save, update  # noqa: E402
from chargen import catalog as gear_catalog  # noqa: E402
from chargen import equip  # noqa: E402
from chargen.abilities import ХАРАКТЕРИСТИКИ, ability_titles, навыки as все_навыки, подписи_характеристик  # noqa: E402
from chargen.common import ключ  # noqa: E402
from chargen.kinds import (class_feature, class_head, is_background, is_race, is_subrace,  # noqa: E402
                          subclass_feature)
from chargen.refs import speed_kinds  # noqa: E402
from chargen.recipe import classes_line  # noqa: E402
from chargen.ownedline import line_marks, marks_by_name, owned_name  # noqa: E402
from chargen.personality import GENDERS, личность, тело  # noqa: E402
from chargen.update import prepared_from_sheet, unprepared_by_class, with_books  # noqa: E402
from chargen.levelup import review as levelup_review  # noqa: E402
from chargen.refs import BOOKS, DEFAULT_BOOKS, RefError, reference_dir, sheet_blank_dir  # noqa: E402
from chargen.shown import form_values, key_label  # noqa: E402
from chargen.spellprops import book_view  # noqa: E402
from chargen import info  # noqa: E402

from . import inventory  # noqa: E402

STATIC_DIR = ROOT / "static"

app = FastAPI(title="CharEngine")
_refs = {"stamp": None, "refs": None}


@app.exception_handler(RefError)
def _ref_error(request, e):
    """
    Отказ справочников (`RefError`: повтор id, нет записи, поля, меры) на любой ручке — 400 с причиной, как у
    `HTTPException`. Раньше он уходил 500 с трассой, а повтор id в справочнике ронял так все запросы.
    """
    return JSONResponse(status_code=400, content={"detail": str(e)})


def refs():
    """Справочники и бланк — заново, если какой-то файл поменялся."""
    stamp = tuple((p.name, p.stat().st_mtime_ns)
                  for d in (Path(reference_dir()), Path(sheet_blank_dir())) for p in sorted(d.glob("*.json")))
    if stamp != _refs["stamp"]:
        _refs.update(stamp=stamp, refs=Refs())
    return _refs["refs"]



def _прочитать(path):
    """Рецепт, пять блоков листа (или None) и список блоков, которые в папке уже есть."""
    return save.read_recipe(path), save.read_sheet(path), save.existing(path)


def _as_update(recipe, r, read, items=None):
    """
    Что запишет «Обновить»: `update` готового листа по рецепту `recipe` — значения игры
    (отметки «надето», хиты, монеты, памятка) из листа, числа из рецепта. `read` —
    `_прочитать(папка героя)`. `items` — список вещей со страницы: снаряжение листа — он, в изменениях — разница
    с листом (без него — правило движка: снаряжение листа как есть). None — в папке нет листа или рецепта, из
    которого он собран.
    """
    old_recipe, old_sheet, _existing = read
    return update(old_sheet, old_recipe, recipe, r, items=items) if old_sheet and old_recipe else None


def _hero(path, прочитано=None):
    """
    Что лежит в папке героя: путь, рецепт (от него пошёл список вещей), есть ли уже лист, список вещей листа
    (`items`; листа или рецепта нет — None). Подготовленные заклинания в
    рецепте — как в листе: в игре их меняет `dm char prepare`; в книгах рецепта (`books`) —
    книги его записей: герой, собранный до этого поля, открывается без правки. `прочитано` —
    уже прочитанное `_прочитать(path)`, чтобы не ходить на диск второй раз.
    """
    рецепт, лист, есть = прочитано or _прочитать(path)
    if рецепт is not None:
        рецепт = with_books(prepared_from_sheet(рецепт, лист, refs()), refs())
    # без рецепта лист не этого конструктора: новый герой в этой папке начинает со стартового набора
    items = inventory.bare(лист["sheet"].get("equipment") or []) if лист and рецепт is not None else None
    return {"path": str(path), "sheetDir": save.sheet_dir(path), "recipe": рецепт, "existing": есть,
            "items": items}


@app.get("/api/ping", response_class=PlainTextResponse)
def ping():
    return "ok"


@app.get("/api/root", response_class=PlainTextResponse)
def root():
    """Папка этой установки конструктора: по ней `start.py` отличает свой сервер на порту от чужого."""
    return str(ROOT.resolve())


def _абзац(текст):
    return str(текст or "").split("\n\n")[0].strip()


def _карточка(r, rid, подписи, books=DEFAULT_BOOKS):
    """
    Карточка записи для страницы выбора: заголовок, бейдж, короткое описание, метки, подробности. `full` — весь
    текст записи для подсказки (у подкласса, расы, предыстории: в карточке описание обрезано четырьмя строками).
    Всё — из полей записи и её `build`, тексты — книжные. Подклассы в карточке класса — книг `books`.
    """
    rec, b = r.records[rid], r.build(rid)
    метки, подробно = [], []

    def метка(подпись, значения):
        """Значения — строки или {text, tip}: подсказка всплывает при наведении."""
        if значения:
            метки.append({"label": подпись, "values": [v if isinstance(v, dict) else {"text": v, "tip": ""}
                                                       for v in значения]})

    def с_подсказкой(ids, имя=None):
        return [{"text": (имя or r.title)(x), "tip": info.tip(r, x)} for x in ids]

    def записи(ids):
        return [{"title": r.title(x), "text": r.records[x].get("text") or ""} for x in ids
                if x in r.records]

    метка("Прибавки", ["%s %+d" % (подписи[a], n) for a, n in (b.get("asi") or {}).items()])
    if r.file[rid] == "classes":
        метка("Основная характеристика", [rec["primary_ability"]] if rec.get("primary_ability") else [])
        метка("Спасброски", [подписи[a] for a in b.get("saves") or []])
        колдовство = next((r.build(x)["spellcasting"] for x, y in r.where("classes", {"class": rid})
                           if r.build(x).get("spellcasting") and not y.get("subclass")), None)
        if колдовство:
            метка("Заклинания", ["%s, %s" % (подписи[колдовство["ability"]],
                                             r.label("spellcasting", ["prepare"], колдовство["prepare"]))])
        подробно.append({"title": "Хиты, владения и снаряжение", "text": rec.get("proficiencies_text") or ""})
        подробно += _по_уровням(r, [x for x, y in r.where("classes", {"class": rid}) if class_feature(y)])
        # Подклассы — заглавные записи из `subclasses` умения класса («Воинский архетип»).
        выбор = next(((x, y) for x, y in r.where("classes", {"class": rid}) if r.build(x).get("subclasses")), None)
        подклассы = []
        for x in (r.build(выбор[0])["subclasses"] if выбор else []):
            if r.hidden(x, books):
                continue
            голова = r.records[x]
            # id — заглавная запись (она же `subclass` умений подкласса), заголовок — её название;
            # в карточке — первый абзац, при наведении — весь текст подкласса
            подклассы.append({"id": x, "title": r.title(x), "badge": "", "summary": _абзац(голова.get("text")),
                              "full": голова.get("text") or "",
                              "chips": [], "details": _по_уровням(r, [
                                  y for y, z in r.where("classes", {"class": rid})
                                  if z.get("subclass") == x and subclass_feature(z)])})
        return {"id": rid, "title": rid, "badge": b.get("hit_die") or "",
                "summary": rec.get("summary") or "", "chips": метки, "details": подробно,
                "subclasses": подклассы,
                "subclassTitle": r.title(выбор[0]) if выбор else "",
                "subclassLevel": int(выбор[1].get("level") or 1) if выбор else 0}
    if r.file[rid] == "races":
        скорости = b.get("speed") or {}
        скорость = скорости.get("walk")
        # ходьба числом, прочие — с подписью словаря `build.speed` (`measure`): «30 фт», «плавание 30 фт», «лазание равна ходьбе»
        подписи_скоростей = speed_kinds(r.dictionary()["speed"])
        метка("Скорость", (["%d фт" % скорость] if скорость else [])
              + ["%s %s" % (подписи_скоростей[k], r.measure(n, "speed", [k])) for k, n in скорости.items()
                 if k in подписи_скоростей and k != "walk"])
        метка("Размер", [r.label("size", [], b["size"])] if b.get("size") else [])
        особенности = [x for x in rec.get("traits") or [] if isinstance(x, str) and x in r.records]
        # язык на выбор — выбором расы (полуэльф, табакси) или её особенности (высший эльф):
        # «ещё один язык на выбор», как инструменты на выбор у предыстории
        # пометки к языку (`build.marks` с `field`: диалект) — в скобках, как в листе: «Первичный (Акван)»
        # пометка ко всей строке («говорит только «Имитированием»» кенку) — своей меткой после языков
        пометки = marks_by_name(line_marks(b.get("marks")), "languages")
        метка("Языки", с_подсказкой(b.get("languages") or [], lambda x: owned_name(x, пометки.get(x)))
              + [{"text": (c.get("title") or "язык").lower() + " на выбор", "tip": ""}
                 for x in [rid] + особенности for c in r.build(x).get("choices") or [] if "languages" in c]
              + [{"text": x, "tip": ""} for x in пометки.get(None) or []])

        def особенность(x):
            # Дальность чувства — у самой особенности: тёмное зрение бывает 60 и 120 фт.
            чувства = r.build(x).get("senses") or {}
            return r.title(x) + "".join(" %d фт" % n for n in чувства.values())
        метка("Особенности", с_подсказкой(особенности, особенность))
        подробно += записи(особенности)
        for поле, подпись in (("speed", "Скорость"), ("languages", "Языки"), ("size", "Размер"), ("age", "Возраст")):
            if isinstance(rec.get(поле), str):
                подробно.append({"title": подпись, "text": rec[поле]})
        # шаг «Личность»: таблица роста и веса — у разновидности своя, иначе расы (решает ядро,
        # `тело`; страница это правило не повторяет), возраст расы
        основная = rec.get("base") or ""
        return {"id": rid, "title": rid, "badge": "%d фт" % скорость if скорость else "",
                "summary": rec.get("text") or rec.get("asi") or "", "full": rec.get("text") or "",
                "chips": метки, "details": подробно,
                "height": тело(r, основная or rid, rid if основная else None),
                "age": rec.get("age") if isinstance(rec.get("age"), str) else ""}
    # предыстория
    # в метке карточки характеристика в скобках лишняя: «Атлетика», не «Атлетика (Сила)»
    метка("Навыки", с_подсказкой(b.get("skills") or [], r.short))
    метка("Инструменты", с_подсказкой(b.get("tools") or [])
          + [{"text": (c.get("title") or "на выбор").lower() + " на выбор", "tip": ""}
             for c in b.get("choices") or [] if "tools" in c])
    умение = rec.get("feature")
    if умение in r.records:
        подробно += [dict(x, title="Умение: " + x["title"]) for x in записи([умение])]
    # умение на выбор вместо него (благородный — «Слуги»); у рыцаря оно и есть его умение
    другие = [x for x in b.get("feature_options") or [] if x != умение and x in r.records]
    подробно += [dict(x, title="Можно вместо него: " + x["title"]) for x in записи(другие)]
    # Разновидность (гладиатор): навыки, инструменты, снаряжение словами — у основы.
    основа = r.records.get(rec.get("base")) or {}
    for поле, подпись in (("skills", "Навыки"), ("tools", "Инструменты"), ("languages", "Языки"),
                          ("equipment", "Снаряжение")):
        текст = rec.get(поле) or основа.get(поле)
        if isinstance(текст, str):
            подробно.append({"title": подпись, "text": текст})
    подробно.append({"title": "Описание", "text": rec.get("text") or ""})
    return {"id": rid, "title": rid, "badge": "разновидность: %s" % rec["base"].lower() if rec.get("base") else "",
            "summary": _абзац(rec.get("text")), "full": rec.get("text") or "", "chips": метки, "details": подробно,
            "personality": личность(r, rid)}


def _по_уровням(r, ids):
    """Умения по порядку уровней: {title: «3 уровень: …», text, level} — страница покажет до выбранного."""
    out = []
    for x in sorted(ids, key=lambda x: int(r.records[x].get("level") or 0)):
        ур = int(r.records[x].get("level") or 0)
        out.append({"title": "%d уровень: %s" % (ур, r.title(x)), "text": r.records[x].get("text") or "",
                    "level": ур})
    return out


def _заклинания(r):
    """
    Все заклинания для шага «Заклинания» — один раз, с каталогом: в выборах ядра только id.
    Уровень, школа, классы, текст — из записи; школа — подписью перечня `form.schools` (в записи — код); «На больших
    уровнях» — после текста, под подписью ключа (`shown.key_label`). Время, метки, концентрация и свойства — той же
    формы, что у карточки листа (`cast`, `tags`, `conc`, `props` с ключами), книжной частью без героя
    (`spellprops.book_view`).
    """
    out = {}
    школы = form_values("schools", r.records.get)
    подпись = key_label(r.fields["spells"], "higher_levels", r.records.get)
    подпись = подпись[:1].upper() + подпись[1:]
    for x, rec in r.records.items():
        if r.file[x] != "spells":
            continue
        текст = rec.get("text") or ""
        if rec.get("higher_levels"):
            текст += "\n\n%s: %s" % (подпись, rec["higher_levels"])
        out[x] = dict(book_view(r, rec), name=r.title(x), level=int(rec.get("spell_level") or 0),
                      school=школы.get(rec.get("school"), rec.get("school") or ""),
                      classes=rec.get("classes") or [], text=текст)
    return out


def _books(books):
    """Книги рецепта из строки запроса через запятую («PHB,VGM»); пусто — PHB."""
    return [x for x in books.split(",") if x] or list(DEFAULT_BOOKS)


@app.get("/api/catalog")
def catalog(books: str = ""):
    """
    Что можно выбрать — карточками: размеченные (с `build`) расы с разновидностями, классы,
    предыстории; правила значений характеристик; книги, которые можно выбрать (`BOOKS`), и книги рецепта без
    своих (`default_books`).
    `books` — книги рецепта через запятую («PHB,VGM»; без них — PHB): записи других книг в
    каталог не попадают. Словарь заклинаний — все книги: по нему страница подписывает варианты (их ядро уже отобрало
    по книгам) и берёт карточку заклинания (`catalog.spells`), а в книге волшебника (`spellbook_copied`, варианты из
    книги) бывают заклинания невключённых книг. Отбор по книгам не окупается (замер 20.11.2026, [МК-43]): каталог
    страница берёт раз на загрузку и при смене книг, выигрыш — ~0,29 МБ из ~1,07 МБ подписей и только у героя одной
    PHB (новый герой — со всеми книгами).
    """
    r = refs()
    books = _books(books)
    подписи = подписи_характеристик(r)
    размечено = [rid for rid, rec in r.records.items() if rec.get("build") and not r.hidden(rid, books)]
    def в(ref, вид):
        return [x for x in размечено if r.file[x] == ref and вид(r.records[x])]
    # Необязательная разновидность (вариант человека) снимается повторным щелчком.
    races = [dict(_карточка(r, x, подписи, books),
                  subraces=[dict(_карточка(r, s, подписи, books), optional=bool(r.build(s).get("optional")))
                            for s in в("races", is_subrace)
                            if r.records[s].get("base") == x])
             for x in в("races", is_race)]
    classes = [_карточка(r, x, подписи, books) for x in размечено
               if r.file[x] == "classes" and class_head(x, r.records[x])]
    # Все навыки — для списка на шаге «Характеристики»: книжное имя, характеристика, где применяется.
    навыки = sorted(({"id": x, "title": r.short(x), "ability": подписи[r.records[x]["ability"]],
                      "tip": info.tip(r, x)}
                     for x in все_навыки(r)),
                    key=lambda s: ключ(s["title"]))
    мировоззрения = [{"id": x, "short": rec.get("abbr", ""), "text": rec.get("text", "")}
                     for x, rec in r.alignments()]
    return {"races": races, "classes": classes, "alignments": мировоззрения, "legend": info.legend(r),
            "genders": list(GENDERS),
            "skills": навыки, "spells": _заклинания(r),
            "backgrounds": [_карточка(r, x, подписи, books) for x in в("backgrounds", is_background)],
            # `label` — подпись листа («СИЛ»), `title` — название («Сила»): заголовок блока печати
            "abilities": [{"id": a, "label": подписи[a], "title": ability_titles(r)[a]} for a in ХАРАКТЕРИСТИКИ],
            # тома и руководства (шаг «Характеристики», рецепт `tomes`): что даёт — из `build.asi`
            "tomes": [{"id": x, "text": ", ".join("%s +%d" % (подписи[a], n) for a, n in r.build(x)["asi"].items())}
                      for x, rec in r.records.items()
                      if r.file[x] == "magic-items" and r.build(x).get("asi_max_raise")],
            "books": [{"id": k, "title": v} for k, v in BOOKS.items()],
            "default_books": list(DEFAULT_BOOKS),
            # блок «Черты и биография» бланка: текст, оставшийся как в бланке, — подсказка, печать его не выводит
            "blank_traits": r.blank["traits"],
            "generation": r.build("abil.generation"),
            "modifiers": r.build("abil.modifiers")["modifiers"]}


def _rows(body, *keys):
    """Списки вещей тела запроса по ключам `keys` (`inventory.rows`: нет — None); не список — 400 с причиной."""
    try:
        return [inventory.rows(body.get(k), k) for k in keys]
    except inventory.ItemsError as e:
        raise HTTPException(400, str(e))


@app.post("/api/build")
def build_sheet(body: dict = Body(...), path: str | None = None, levelup: bool = False):
    """
    Лист по рецепту: тело `{recipe, items?, was?}`. Ответы на выборы, которых у героя больше нет, убираются из
    рецепта. `items` — список вещей героя на странице (шаг 7.9б: одна истина — строки `equipment` листа), `was` —
    рецепт, от которого он пошёл (ответ `recipe` прошлой сборки); что с ними при наборе этого рецепта —
    `inventory.follow` по долям набора обоих рецептов (их строит сервер, страница их не держит). Ответ: `items` —
    список (лист собран по нему; без отметок «надето» — размеченный сборкой, `equip.marked_build`), `itemTips` —
    подсказки его строк, `equip` — окно «Экипировка» по списку и листу ответа (`chargen.equip.board`: ячейки, вердикт
    настройки, КД), `unprepared` — неподготовленные заклинания листа {уровень: {класс: [имена]}}
    (`update.unprepared_by_class`: «Что подготовлено» шага «Заклинания»), `recipe` — рецепт ответа, `classes_line` — его классы строкой (`recipe.classes_line`: шапка, сводка
    и печать страницы), `class_requires` — требования мультикласса классов героя к характеристикам ({характеристика:
    [{class, min, any, ok, have}]}, у одного класса — {}: отметки шага «Характеристики»), `class_offers` — классы для
    «+ Класс» с причиной `why` и требованиями `requires` той же формы (`build(offers=True)`; при повышении его нет —
    классы повышения в `offers` разбора `levelup.review`), `level_dice` — кость хитов каждого уровня героя (`[i]` — уровень
    `i + 1`, как у поля рецепта `hp_rolls`: ячейки броска хитов). Открытый герой (`path`) без `items` — список и рецепт его папки
    (`_hero`: одна истина — лист, и тогда, когда обновлением его не записать); без листа в папке — стартовый список
    рецепта. Тело без `recipe`, `items` не списком или `was` не рецептом — 400.
    Шапка печати героя нескольких классов (`recipe.classes_line`, `part`): `first_class_line` — первый класс без
    подкласса («Колдун 4 ур.», клетка «класс»), `other_classes_line` — классы без первого (строка «Мультикласс: …»; у
    одного класса — пустая).
    `path` — папка открытого героя: лежит в ней готовый лист с рецептом — лист ответа тот, что
    запишет «Обновить» (снятый в игре доспех снят, хиты и памятка из игры); выборы, несделанное
    и ошибки — по рецепту и списку вещей, как без папки: надето больше положенного — ошибка сборки в `errors`.
    Обновлением не записать по другой причине листа — лист сборки и заметка почему.
    `levelup` — режим «только повышение» героя из папки `path`: в ответе `levelup` —
    `chargen.levelup.review` его рецепта `build.json` и этого (что заперто, что нарушено, какой класс повышен и какие
    классы можно взять впервые — `offers`) по сборке этого рецепта без вещей, что уже есть (`built`): старый рецепт и
    этот — по одной сборке без вещей.
    """
    if not isinstance(body.get("recipe"), dict):
        raise HTTPException(400, "тело сборки — {recipe, items?, was?}: рецепт полем recipe")
    if body.get("was") is not None and not isinstance(body["was"], dict):
        raise HTTPException(400, "was — рецепт, от которого пошёл список вещей, а не %s" % type(body["was"]).__name__)
    items, = _rows(body, "items")
    was = body.get("was")
    r = refs()
    # ответ, который уже дал источник раньше в сборке (выбрали «Историю» классом, потом предыстория дала её),
    # снимается с заметкой — выбор открывается заново; повышение уровня их не снимает (старый рецепт — отказ)
    recipe, итог = build_without_stale(dict(body["recipe"]), r, given=not levelup, offers=not levelup)
    без_вещей = итог  # сборка рецепта без списка вещей — её же берёт разбор повышения (`levelup.review`, `built`)
    # классы для «+ Класс» — от рецепта (вещи в требования к характеристикам не в счёт): и после сборки со списком;
    # при повышении — класс повышения из `offers` разбора (`levelup.review`: от прежнего уровня героя)
    offers = итог.pop("class_offers", None)
    dropped = итог.pop("dropped")  # заметки о снятом — в последнюю сборку: со списком вещей она новая
    read = _прочитать(save.hero_dir(path, recipe)) if path else None
    if path and items is None:
        folder = _hero(save.hero_dir(path, recipe), read)
        items, was = folder["items"], folder["recipe"]
    # повышение набор не трогает (слово игрока 11.11.2026): список как есть, рецепт `was` не берётся
    items = inventory.follow(r, items, None if levelup else was, recipe, итог)
    if items != inventory.start_list(итог):
        # список без отметок «надето» — размеченный сборкой: КД, атаки и окно «Экипировка» по одному списку
        items, итог = equip.marked_build(recipe, r, items)
    итог["notes"][:0] = dropped
    if offers is not None:
        итог["class_offers"] = offers
    if levelup:
        итог["levelup"] = levelup_review(_levelup_recipe(path), recipe, r, with_offers=True, built=без_вещей)
        # выборы `open` разбора — словари сборки `без_вещей`, а это и есть `итог` (без `marked_build`): подписи вариантов
        # ниже их бы правили — несделанное разбора идёт своей копией, как своей сборкой до неё
        итог["levelup"]["open"] = copy.deepcopy(итог["levelup"]["open"])
        итог["open"] = итог["levelup"]["open"]  # запертое при повышении (стартовое снаряжение) ответа не ждёт
        locked = set(итог["levelup"]["locked"])
        for c in итог["choices"]:
            if c["path"] in locked:
                c["locked"] = True  # страница рисует его, но не даёт менять
    upd = _as_update(recipe, r, read, items) if path else None
    sheet_errors = [e for e in upd["errors"] if e not in итог["errors"]] if upd else []
    if sheet_errors:
        итог["notes"].append("лист в папке обновлением не записать: %s" % "; ".join(sheet_errors))
    elif upd:
        итог["sheet"] = upd["sheet"]
    # Варианты — плашками с подсказкой: умение и черта — с правилом (черта — и с требованием),
    # навык — где применяется, инструмент — что даёт, магический предмет — вид, редкость и описание,
    # язык — кто на нём говорит (и группа:
    # обычный, экзотический), оружие и доспех — короткие характеристики; вариант снаряжения —
    # вещами. Что за вариант — по его ключу выбора (`ref`): в одном выборе бывают навыки и
    # инструменты, тогда группы — «Навыки», «Инструменты». Заклинания — только id: всё о них
    # страница берёт из каталога.
    for c in итог["choices"]:
        смешанный = "+" in c["kind"]
        for o in c["options"]:
            ref = o.get("ref") or c["kind"]
            if c["kind"] == "spell_class":
                # класс, чей список заклинаний (черта): только название — описание класса тут ни к чему
                continue
            if ref in ("classes", "feats"):
                rec = r.records.get(o["id"]) or {}
                o["text"] = rec.get("text") or ""
                if rec.get("prereq"):
                    o["prereq"] = rec["prereq"]
            elif ref in ("equipment", "weapons"):
                o.update(info.item(r, o["id"]))
            elif ref == "options":
                состав = o.pop("contents")
                o["items"] = info.contents(r, состав)
                o["coins"] = состав.get("coins") or {}
            elif ref in ("skills", "tools", "languages", "expertise", "expertise_tools", "magic_items"):
                o["tip"] = info.tip(r, o["id"])
                if ref == "languages":
                    o["group"] = (r.records.get(o["id"]) or {}).get("category", "")
                elif смешанный:
                    # компетентность плута — навыки и воровские инструменты одним выбором
                    o["group"] = {"skills": "Навыки", "tools": "Инструменты", "expertise": "Навыки",
                                  "expertise_tools": "Инструменты"}[ref]
    итог["items"] = inventory.bare(итог["sheet"]["sheet"].get("equipment") or [])
    итог["itemTips"] = inventory.tips(r, итог["items"])
    итог["equip"] = equip.board(r, итог["items"], итог)
    итог["unprepared"] = unprepared_by_class((итог["sheet"].get("spells") or {}).get("levels"))
    итог["proficiencies"] = {k: [{"id": x, "title": r.title(x), "tip": info.tip(r, x)} for x in ids]
                             for k, ids in итог["proficiencies"].items()}
    итог["first_class_line"] = classes_line(r, recipe, part="first")
    итог["other_classes_line"] = classes_line(r, recipe, part="rest")
    # доли набора (`kit` сборки) страница не держит: по рецепту ответа (`was` следующей сборки) их строит сервер
    return {**{k: v for k, v in итог.items() if k != "kit"}, "recipe": recipe, "classes_line": classes_line(r, recipe)}


@app.post("/api/items")
def edit_items(body: dict = Body(...)):
    """
    Правка списка вещей `{items, op, …}` → `{items}`: `op` — строка таблицы `inventory.ITEM_OPS`. `remove` —
    `{name, count?}`: без `count` одна вещь, `count: "все"` — вся строка. `add` — `{ref?, of?, name?, count?, stock?,
    spell?, recipe?}`: запись (с основой, запасом при находке, заклинанием в свитке или татуировке — из книг рецепта
    `recipe`) или своя вещь по названию, `count` штук, такая же складывается в «×N». Отказ (больше, чем есть; нет
    такой строки; не та запись или нет основы; «все» у `add`; нет такой операции) — 400 с причиной. `wear`, `attune`
    (окно «Экипировка», шаг 7.9г) — `{recipe, name, on}`: надеть/снять, настроить/снять настройку правкой ядра
    `chargen.equip.apply`, как `dm char item --wear/--attune`; новая ошибка сборки по рецепту (места, руки, предел и
    условие настройки) — 400 с ней, без рецепта — 400.
    """
    try:
        return inventory.edit(refs(), body)
    except inventory.ItemsError as e:
        raise HTTPException(400, str(e))


@app.post("/api/items/catalog")
def items_catalog(body: dict = Body(...)):
    """
    Окно «Добавить вещь»: тело `{recipe, items?}` → `{entries, filters}` (`chargen.catalog`): что можно положить по
    книгам рецепта, поля фильтров готовыми значениями и вердикт «Подходит герою» (`fit`) по сборке героя с этим
    списком вещей. Страница только сравнивает значения — правило в ядре. Без `recipe` или `items` не списком — 400.
    """
    recipe = body.get("recipe")
    if not isinstance(recipe, dict):
        raise HTTPException(400, "тело — {recipe, items?}: рецепт полем recipe")
    items, = _rows(body, "items")
    return gear_catalog.catalog(recipe, refs(), items)


@app.get("/api/items/texts")
def items_texts(books: str = ""):
    """
    Тексты окна «Добавить вещь» по книгам `books` (через запятую, без них — PHB; `chargen.catalog.texts`): `tips` —
    `{id: текст}` подсказок строк каталога и их разновидностей, `names` — `{запись: {основа: название}}` новой вещи на
    основе, `spells` — `{разновидность: [заклинания]}`: что можно записать в свиток или татуировку заклинания по этим
    книгам (`itemref.spell_options`). От героя не зависят — страница просит их один раз на набор книг, каталог (`/api/items/catalog`) их не возит.
    """
    return gear_catalog.texts(refs(), _books(books))


@app.get("/api/hero")
def hero_at(path: str):
    """Герой из папки `path` без окна выбора — как «Открыть»: страница режима «только повышение» и перезагрузка
    страницы с героем, открытым или сохранённым до неё."""
    return _hero(Path(path))


@app.post("/api/open")
def open_hero():
    """Окно выбора папки героя; есть рецепт — конструктор его загрузит."""
    path = ask_dir("Папка героя")
    if path is None:
        return {"cancelled": True}
    return _hero(path)


@app.post("/api/save")
def save_hero(body: dict = Body(...)):
    """
    {recipe, items?, path?, mode?}. `items` — список вещей героя со страницы: лист собирается по нему (нет —
    стартовый набор), обновление — тоже, в `changes` — разница с листом. Без path — окно выбора папки. Выбранная
    папка без листа — та, где
    герои лежат: пишется в её новую папку «Имя (Класс)». Готовый лист без `mode` не трогается:
    ответ {exists: [...], changes?: [...]} — страница спрашивает игрока и повторяет с `mode`:
    `update` — обновить лист (повышение уровня: структура из рецепта, значения игры из листа;
    можно, только если рядом лежит рецепт, из которого лист собран — `changes` есть),
    `overwrite` — заменить целиком. `levelup` — режим «только повышение»: только в папку героя
    `path`, только если рецепт повышает его рецепт `build.json` по правилам (нарушений нет —
    `violations` того же разбора `chargen.levelup.review`, что и несделанное), и только обновлением листа.
    """
    recipe = body.get("recipe") or {}
    items, = _rows(body, "items")
    r = refs()
    итог = build(recipe, r, items=items)
    режим = body.get("mode")
    # при повышении несделанное — без запертого (`levelup.review`: стартовое снаряжение ответа не ждёт); нарушения —
    # того же разбора
    разбор = levelup_review(_levelup_recipe(body.get("path")), recipe, r) if режим == "levelup" else None
    открыто = разбор["open"] if разбор else итог["open"]
    if открыто or итог["errors"]:
        raise HTTPException(400, "сначала все выборы и без ошибок")
    if разбор:
        return _save_levelup(body.get("path"), recipe, r, items, разбор["violations"])
    path = Path(body["path"]) if body.get("path") else ask_dir("Куда сохранить героя")
    if path is None:
        return {"cancelled": True}
    # Папка без листа — там, где герои лежат: герой — в новой папке «Имя (Класс)».
    path = Path(save.hero_dir(path, recipe))
    прочитано = _прочитать(path)
    есть = прочитано[2]
    обновление = _as_update(recipe, r, прочитано, items)
    if есть and not режим:
        return {**_hero(path, прочитано), "exists": есть,
                **({"changes": обновление["changes"]} if обновление else {})}
    if режим == "update":
        папка = _write_update(path, recipe, обновление)
    else:
        папка = save.write(path, итог["sheet"], recipe)
    return {**_hero(path), "saved": папка, "mode": режим or "new"}  # после записи — читать заново


def _write_update(path, recipe, updated):
    """Записать обновлённый лист (`_as_update`) и рецепт; нет рецепта рядом или лист с ошибками — 400."""
    if not updated:
        raise HTTPException(400, "обновить можно только лист, рядом с которым лежит его рецепт")
    if updated["errors"]:
        # ошибки листа из игры (надето больше положенного) — так не сохранить
        raise HTTPException(400, "лист не обновить: %s" % "; ".join(updated["errors"]))
    return save.write(path, updated["sheet"], recipe)


def _levelup_recipe(path):
    """
    Рецепт `build.json` героя, которого повышают, из его папки `path` (или её `sheet/`); без него —
    400. Только сама папка героя: по имени героя в папке, где герои лежат, не ищется — имя при
    повышении можно сменить.
    """
    old = save.read_recipe(path) if path else None
    if old is None:
        raise HTTPException(400, "повысить можно только героя из его папки, где рядом с листом "
                                 "лежит его рецепт build.json")
    return old


def _save_levelup(path, recipe, r, items, violations):
    """
    Сохранение в режиме «только повышение»: в папку героя `path` и никуда больше, рецепт —
    повышение его `build.json` по правилам (`violations` — нарушения разбора `levelup.review`: есть — 400), лист —
    обновлением (значения игры из листа).
    """
    if violations:
        raise HTTPException(400, "повышение: %s" % "; ".join(violations))
    path = Path(path)
    folder = _write_update(path, recipe, _as_update(recipe, r, _прочитать(path), items))
    return {**_hero(path), "saved": folder, "mode": "levelup"}


@app.middleware("http")
async def no_stale_page(request, call_next):
    """
    Страницу браузер не кэширует: после пересборки обновление должно брать новую — иначе он
    показывал старую `index.html` со ссылкой на старую сборку. Сборка (`assets/`) — с хешем в
    имени, её кэшировать можно.
    """
    response = await call_next(request)
    if not request.url.path.startswith(("/api/", "/assets/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
