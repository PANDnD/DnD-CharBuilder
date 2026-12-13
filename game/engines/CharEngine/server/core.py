"""Конструктор персонажа: страница и API над ядром `chargen` — без диска машины сервера. Это сервер сайта
(`server.core:app`); локальная установка подключает к нему ручки диска (`server.app:app`, `disk.py`).

Сервер правил не знает: каталог берёт из справочников (записи с полем `build`), лист собирает
ядро. Справочники перечитываются, когда их файлы поменялись, — правка разметки видна без
перезапуска.

Папку героя основные ручки не видят: страница шлёт её снимок `folder` ({name, files, dirs}, `chargen.save`), а
«Сохранить» отвечает, что записать ({dir, files}): пять блоков листа и рецепт `build.json` — в новую папку героя
«Имя (Класс)», без `sheet/`; готовый лист — туда, где он лежит (прямо в папке или в её `sheet/`). Читает и пишет
папку хранилище страницы; у локальной установки это диск машины сервера (`server/disk.py`: окно выбора, чтение,
запись). Готовый лист перезаписывается только с явным подтверждением.
"""
import copy
import os
import signal
import sys
import threading
import unicodedata
import weakref

from fastapi import BackgroundTasks, Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from .paths import ROOT, STOPPABLE, STORES  # noqa: E402

sys.path.insert(0, str(ROOT))

from chargen import build, build_without_stale, save, slots, update  # noqa: E402
from chargen import catalog as gear_catalog  # noqa: E402
from chargen import equip  # noqa: E402
from chargen.abilities import ABILITIES, ability_titles, skills as all_skills, ability_captions  # noqa: E402
from chargen.common import key  # noqa: E402
from chargen import fields, sheetthemes  # noqa: E402
from chargen.kinds import class_feature, class_head, is_tome, subclass_feature  # noqa: E402
from chargen.legacy import selectable as legacy_selectable  # noqa: E402
from chargen.refs import speed_kinds  # noqa: E402
from chargen.spellfacets import facets, spell_filters  # noqa: E402
from chargen.recipe import classes_line, edition_of, hero_order, subclass_from, without_changed_rolls  # noqa: E402
from chargen.multiclass import multiclass_text  # noqa: E402
from chargen.ownedline import line_marks, marks_by_name, owned_name  # noqa: E402
from chargen.personality import GENDERS, alignment_table, personality, body  # noqa: E402
from chargen.update import prepared_from_sheet, unprepared_by_class, with_books  # noqa: E402
from chargen.levelup import gains as levelup_gains, own_class, raised, review as levelup_review, upto  # noqa: E402
from chargen.refs import RefError, install_root  # noqa: E402
from chargen.shown import form_values, key_label  # noqa: E402
from chargen.spellprops import book_view  # noqa: E402
from chargen.stackcount import old_rows, old_rows_words  # noqa: E402
from chargen import info  # noqa: E402
from update import versions  # noqa: E402

from . import editions, inventory  # noqa: E402
from .pages import Pages, headers_for  # noqa: E402
from .ratelimit import RateLimit  # noqa: E402
from .stats import Stats, said  # noqa: E402

STATIC_DIR = ROOT / "static"
# предел тела запроса: снимок папки героя — рецепт, пять блоков листа и столько же у подпапки «Имя (Класс)», с запасом
BODY_LIMIT = 2 << 20
# кэш каталога (`catalog`): (редакция, книги) → (слабая ссылка на справочники, тело JSON), последним — свежий; тело
# ~1,4–1,8 МБ, сочетаний книг 2014 — до 64
_catalogs = {}
_CATALOGS_LOCK = threading.Lock()
CATALOGS_KEPT = 8

# схемы API (`/docs`, `/redoc`, `/openapi.json`) сайт не отдаёт: странице они не нужны
app = FastAPI(title="CharEngine", docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RefError)
def _ref_error(request, e):
    """
    Отказ справочников (`RefError`: повтор id, нет записи, поля, меры) на любой ручке — 400 с причиной, как у
    `HTTPException`. Раньше он уходил 500 с трассой, а повтор id в справочнике ронял так все запросы.
    """
    return JSONResponse(status_code=400, content={"detail": str(e)})


@app.exception_handler(save.FolderError)
def _folder_error(request, e):
    """
    Испорченный файл папки героя (`save.FolderError`: `build.json` или блок листа — не JSON) на любой ручке, что читает
    папку (`/api/hero`, `/api/build`, `/api/save`), — 400 с именем файла, а не 500 без причины ([СК-1]).
    """
    return JSONResponse(status_code=400, content={"detail": str(e)})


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
    строка о переводе листа старой формы (`_read`; нет — нет ключа). Подготовленные заклинания в
    рецепте — как в листе: в игре их меняет `dm char prepare`; в книгах рецепта (`books`) —
    книги его записей: герой, собранный до этого поля, открывается без правки. `read_data` —
    уже прочитанное `_read(folder)`, чтобы не разбирать снимок второй раз.
    """
    recipe, sheet_doc, present, said, r = read_data or _read(folder)
    if recipe is not None:
        recipe = with_books(prepared_from_sheet(recipe, sheet_doc, r), r)
    # без рецепта лист не этого конструктора: вещи из него не берутся (у страницы остаются свои)
    items = inventory.bare(sheet_doc["sheet"].get("equipment") or []) if sheet_doc and recipe is not None else None
    return {"sheetDir": save.sheet_dir(folder), "recipe": recipe, "existing": present,
            "items": items, **({"converted": said} if said else {})}


@app.get("/api/ping", response_class=PlainTextResponse)
def ping():
    return "ok"


@app.get("/api/stores")
def stores():
    """
    Чем страница читает и пишет папку героя: у сервера сайта — папка браузера; на сервере движка (`STORES` —
    «campaign») — кампания аккаунта (ручки `/mine/api/…` сервера движка). Локальная установка отвечает своим
    (`disk.stores`, подключён раньше ядра). `folder` — что хранилище читает из папки в снимок (`save.layout`).
    """
    campaign = os.environ.get(STORES) == "campaign"
    return {"stores": ["campaign" if campaign else "browser"], "folder": save.layout()}


@app.get("/api/editions")
def edition_list():
    """
    Редакции правил, которые этот сервер собирает (`editions.enabled`: переменная `CHARGEN_EDITIONS`), и редакция
    нового героя (`default`). Одна — у страницы нет переключателя правил, рецепт без поля `edition`.
    """
    return {"editions": editions.enabled(), "default": editions.default()}


def _stoppable():
    """Окна-лаунчера, которое гасит сервер, нет (`STOPPABLE` от `start.start`): страница выключает его сама."""
    return os.environ.get(STOPPABLE) == "1"


@app.get("/api/stop")
def can_stop():
    """Показывать ли кнопку «Выключить конструктор»: {"allowed": да/нет}."""
    return {"allowed": _stoppable()}


@app.post("/api/stop")
def stop_server(tasks: BackgroundTasks):
    """
    Кнопка «Выключить конструктор»: сервер гасит себя после ответа. У сервера с окном-лаунчером — 409: его гасит окно.
    `.server.pid` не убирается: `start.py` узнаёт умерший процесс и снимает файл сам.
    """
    if not _stoppable():
        raise HTTPException(409, "Конструктор запущен из окна: выключите его там.")
    tasks.add_task(os.kill, os.getpid(), signal.SIGTERM)
    return {"ok": True}


def _paragraph(text):
    return str(text or "").split("\n\n")[0].strip()


class _Card:
    """
    Метки и подробности карточки записи `rid` для страницы выбора (`_info_card`): `marks` — метки {label, values},
    `details` — строки подробностей; `rec` и `b` — запись и её `build`.
    """

    def __init__(self, r, rid):
        self.r, self.rid = r, rid
        self.rec, self.b = r.records[rid], r.build(rid)
        self.marks, self.details = [], []

    def label(self, caption, values):
        """Значения — строки или {text, tip}: подсказка всплывает при наведении."""
        if values:
            self.marks.append({"label": caption, "values": [v if isinstance(v, dict) else {"text": v, "tip": ""}
                                                            for v in values]})

    def with_hint(self, ids, name=None):
        return [{"text": (name or self.r.title)(x), "tip": info.tip(self.r, x)} for x in ids]

    def records(self, ids):
        return [{"title": self.r.title(x), "text": self.r.records[x].get("text") or ""} for x in ids
                if x in self.r.records]


def _info_card(r, rid, captions, books):
    """
    Карточка записи для страницы выбора: заголовок, бейдж, короткое описание, метки, подробности. `full` — весь
    текст записи для подсказки (у подкласса, расы, предыстории: в карточке описание обрезано двумя строками).
    Всё — из полей записи и её `build`, тексты — книжные. Подклассы в карточке класса — книг `books`. Своя у класса
    (`_class_card`), расы (`_race_card`) и предыстории (`_background_card`).
    """
    card = _Card(r, rid)
    card.label("Прибавки", ["%s %+d" % (captions[a], n) for a, n in (card.b.get("asi") or {}).items()])
    if r.file[rid] == "classes":
        return _class_card(card, captions, books)
    if r.file[rid] == "races":
        return _race_card(card)
    return _background_card(card, captions)


def _class_card(card, captions, books):
    """Карточка класса: основная характеристика, спасброски, заклинания, умения по уровням, подклассы книг `books`."""
    r, rid, rec, b = card.r, card.rid, card.rec, card.b
    label, details = card.label, card.details
    # текст записи («Сила или Ловкость») — теми же сокращениями, что спасброски рядом: «СИЛ или ЛОВ»
    primary = rec.get("primary_ability") or ""
    primary_ids = [a for a, title in ability_titles(r).items() if title in primary]
    for a in primary_ids:
        primary = primary.replace(ability_titles(r)[a], captions[a])
    label("Основная характеристика", [primary] if primary else [])
    label("Спасброски", [captions[a] for a in b.get("saves") or []])
    spellcasting = next((r.build(x)["spellcasting"] for x, y in r.where("classes", {"class": rid})
                       if r.build(x).get("spellcasting") and not y.get("subclass")), None)
    if spellcasting:
        label("Заклинания", ["%s, %s" % (captions[spellcasting["ability"]],
                                         r.label("spellcasting", ["prepare"], spellcasting["prepare"]))])
    # строка самого класса (`level` 0) — той же формы, что умения
    details.append({"id": rid, "title": "Хиты, владения и снаряжение", "text": rec.get("proficiencies_text") or "",
                    "level": 0})
    details += _by_levels(r, [x for x, y in r.where("classes", {"class": rid}) if class_feature(y)])
    # Подклассы — заглавные записи из `subclasses` умения класса («Воинский архетип»).
    choice = subclass_from(r, rid)
    subclasses = []
    for x in (r.build(choice[0])["subclasses"] if choice else []):
        if r.hidden(x, books):
            continue
        head = r.records[x]
        # id — заглавная запись (она же `subclass` умений подкласса), заголовок — её название;
        # в карточке — первый абзац, при наведении — весь текст подкласса
        subclasses.append({"id": x, "title": r.title(x), "badge": "", "summary": _paragraph(head.get("text")),
                          "full": head.get("text") or "",
                          "chips": [], "details": _by_levels(r, [
                              y for y, z in r.where("classes", {"class": rid})
                              if z.get("subclass") == x and subclass_feature(z)])})
    # бейдж — кость хитов; `badgeTip` — подсказка у значка: что это за кость
    hit_die = b.get("hit_die") or ""
    return {"id": rid, "title": rid, "badge": hit_die, "badgeTip": "Кость хитов: " + hit_die if hit_die else "",
            "summary": rec.get("summary") or "", "chips": card.marks, "details": details,
            "icon": r.section[rid],  # имя значка класса — ключ раздела справочника («bard»); картинки — у страницы
            # основные характеристики класса — id; `text` — как у метки («СИЛ или ЛОВ»)
            "primary": {"ids": primary_ids, "text": primary},
            # вместо «Хиты, владения и снаряжение» — у класса, взятого не первым; той же формы, что умения
            "multiclass": {"id": rid, "title": "Владения при мультиклассе", "text": multiclass_text(r, rid),
                           "level": 0},
            "subclasses": subclasses,
            # умение, что даёт подкласс: id (его строка `details`) и название
            "subclassFeature": choice[0] if choice else "",
            "subclassTitle": r.title(choice[0]) if choice else "",
            "subclassLevel": int(choice[1].get("level") or 1) if choice else 0}


# Выборы расы из старой книги, которых у вида 2024 нет (`chargen.legacy.species_dropped`), — словами карточки; слова
# PHB 2024 («Предыстории и виды в старых книгах», next.dnd.su).
SPECIES_DROPPED_WORDS = {
    'abilities': 'увеличения характеристик из старой книги игнорируйте — используйте только указанные в предыстории',
    'languages': 'язык из старой книги не берёте — языки выбираются шагом «Языки персонажа»'}


def _race_card(card):
    """Карточка расы (вида): скорость, размер, род или наследие на выбор, языки, особенности, рост и возраст."""
    r, rid, rec, b = card.r, card.rid, card.rec, card.b
    label, with_hint, records, details = card.label, card.with_hint, card.records, card.details
    speeds = b.get("speed") or {}
    speed = speeds.get("walk")
    # ходьба числом, прочие — с подписью словаря `build.speed` (`measure`): «30 фт», «плавание 30 фт», «лазание равна ходьбе»
    speed_captions = speed_kinds(r.dictionary()["speed"])
    label("Скорость", (["%d фт" % speed] if speed else [])
          + ["%s %s" % (speed_captions[k], r.measure(n, "speed", [k])) for k, n in speeds.items()
             if k in speed_captions and k != "walk"])
    # размер — записью или выбором вида (2024: `choices[].sizes`, «Средний или Маленький»; подписи — словами 2014,
    # слово игрока 07.12)
    sizes = [b["size"]] if b.get("size") else next((c["sizes"] for c in b.get("choices") or [] if "sizes" in c), [])
    label("Размер", [" или ".join(r.label("size", [], s) for s in sizes)] if sizes else [])
    features = [x for x in rec.get("traits") or [] if isinstance(x, str) and x in r.records]
    # род или наследие на выбор у особенности (2024: `choices[].races`) — меткой с названием выбора, варианты с
    # подсказкой
    for c in (c for x in features for c in r.build(x).get("choices") or [] if "races" in c):
        label(c.get("title") or "На выбор", with_hint([x for x in c["races"] if x in r.records]))
    # язык на выбор — выбором расы (полуэльф, табакси) или её особенности (высший эльф):
    # «ещё один язык на выбор», как инструменты на выбор у предыстории
    # пометки к языку (`build.marks` с `field`: диалект) — в скобках, как в листе: «Первичный (Акван)»
    # пометка ко всей строке («говорит только «Имитированием»» кенку) — своей меткой после языков
    marks_list = marks_by_name(line_marks(b.get("marks")), "languages")
    label("Языки", with_hint(b.get("languages") or [], lambda x: owned_name(x, marks_list.get(x)))
          + [{"text": (c.get("title") or "язык").lower() + " на выбор", "tip": ""}
             for x in [rid] + features for c in r.build(x).get("choices") or [] if "languages" in c]
          + [{"text": x, "tip": ""} for x in marks_list.get(None) or []])

    def trait_of(x):
        # Дальность чувства — у самой особенности: тёмное зрение бывает 60 и 120 фт.
        senses = r.build(x).get("senses") or {}
        return r.title(x) + "".join(" %d фт" % n for n in senses.values())
    label("Особенности", with_hint(features, trait_of))
    # раса старой книги у героя 2024: выборы, снятые сборкой вида (`Refs.species_dropped`), — строкой с причиной
    label("Правила 2024", ["«%s»: %s" % (r.title(x), SPECIES_DROPPED_WORDS[k]) for x in [rid] + features
                           for k in r.species_dropped.get(x, ())])
    details += records(features)
    for field, caption in (("speed", "Скорость"), ("languages", "Языки"), ("size", "Размер"), ("age", "Возраст")):
        if isinstance(rec.get(field), str):
            details.append({"title": caption, "text": rec[field]})
    # шаг «Личность»: таблица роста и веса — у разновидности своя, иначе расы (решает ядро,
    # `body`; страница это правило не повторяет), возраст расы
    base_id = rec.get("base") or ""
    # скорость — только меткой «Скорость»: бейджем в углу она повторялась бы (слово игрока 01.12)
    return {"id": rid, "title": rid, "badge": "",
            "summary": rec.get("text") or rec.get("asi") or "", "full": rec.get("text") or "",
            "chips": card.marks, "details": details,
            "height": body(r, base_id or rid, rid if base_id else None),
            "age": rec.get("age") if isinstance(rec.get("age"), str) else ""}


def _background_card(card, captions):
    """Карточка предыстории: навыки, инструменты, характеристики и черта 2024, умение, подробности, таблицы личности."""
    r, rid, rec, b = card.r, card.rid, card.rec, card.b
    label, with_hint, records, details = card.label, card.with_hint, card.records, card.details
    # предыстория
    # в метке карточки характеристика в скобках лишняя: «Атлетика», не «Атлетика (Сила)»
    label("Навыки", with_hint(b.get("skills") or [], r.short))
    label("Инструменты", with_hint(b.get("tools") or [])
          + [{"text": (c.get("title") or "на выбор").lower() + " на выбор", "tip": ""}
             for c in b.get("choices") or [] if "tools" in c])
    # предыстория 2024: три характеристики на выбор (`choices[].abilities`) и черта Происхождения (`build.feat`)
    label("Характеристики", [", ".join(captions[a] for a in c["abilities"]) for c in b.get("choices") or []
                             if "abilities" in c])
    label("Черта", with_hint([b["feat"]] if b.get("feat") in r.records else []))
    details += [dict(x, title="Черта: " + x["title"]) for x in records([b["feat"]] if b.get("feat") else [])]
    feature = rec.get("feature")
    if feature in r.records:
        details += [dict(x, title="Умение: " + x["title"]) for x in records([feature])]
    # умение на выбор вместо него (благородный — «Слуги»); у рыцаря оно и есть его умение
    other_features = [x for x in b.get("feature_options") or [] if x != feature and x in r.records]
    details += [dict(x, title="Можно вместо него: " + x["title"]) for x in records(other_features)]
    # Разновидность (гладиатор): навыки, инструменты, снаряжение словами — у основы.
    base_rec = r.records.get(rec.get("base")) or {}
    for field, caption in (("skills", "Навыки"), ("tools", "Инструменты"), ("languages", "Языки"),
                          ("equipment", "Снаряжение")):
        text = rec.get(field) or base_rec.get(field)
        if isinstance(text, str):
            details.append({"title": caption, "text": text})
    details.append({"title": "Описание", "text": rec.get("text") or ""})
    return {"id": rid, "title": rid, "badge": "разновидность: %s" % rec["base"].lower() if rec.get("base") else "",
            "summary": _paragraph(rec.get("text")), "full": rec.get("text") or "", "chips": card.marks, "details": details,
            "personality": personality(r, rid)}


def _by_levels(r, ids):
    """Умения по порядку уровней: {id, title, text, level} — страница раскладывает их по уровням до выбранного."""
    rows = [{"id": x, "title": r.title(x), "text": r.records[x].get("text") or "",
             "level": int(r.records[x].get("level") or 0)} for x in ids]
    return sorted(rows, key=lambda d: d["level"])


def _spells(r):
    """
    Все заклинания для шага «Заклинания» — один раз, с каталогом: в выборах ядра только id.
    Уровень, школа, классы, текст — из записи; школа — подписью перечня `form.schools` (в записи — код); «На больших
    уровнях» — после текста, под подписью ключа (`shown.key_label`). Время, метки, концентрация и свойства — той же
    формы, что у карточки листа (`cast`, `tags`, `conc`, `props` с ключами), книжной частью без героя
    (`spellprops.book_view`); коды фильтров окна «Фильтры» — `facets` (`spellfacets.facets`).
    """
    out = {}
    schools = form_values("schools", r.records.get)
    caption = key_label(r.fields["spells"], "higher_levels", r.records.get)
    caption = caption[:1].upper() + caption[1:]
    for x, rec in r.records.items():
        if r.file[x] != "spells":
            continue
        text = rec.get("text") or ""
        if rec.get("higher_levels"):
            text += "\n\n%s: %s" % (caption, rec["higher_levels"])
        out[x] = dict(book_view(r, rec), name=r.title(x), level=int(rec.get("spell_level") or 0),
                      school=schools.get(rec.get("school"), rec.get("school") or ""),
                      classes=rec.get("classes") or [], text=text, facets=facets(rec))
    return out


def _refs_books(books, edition):
    """
    (справочники, книги) запроса: книги рецепта из строки через запятую («PHB24,VGM»; пусто — книги редакции по
    умолчанию), справочники — редакции `edition` с наследием этих книг (`editions.refs`).
    """
    asked = [x for x in books.split(",") if x]
    r = editions.refs(edition, asked)
    return r, asked or r.default_books


@app.get("/api/catalog")
def catalog(books: str = "", edition: str = ""):
    """
    Каталог (`_catalog`) — готовым телом JSON из кэша по редакции и книгам: на DS220j сборка с переводом в JSON ~1 с, а
    страница просит его при каждом открытии. Тело держится, пока справочники те же: `editions.refs` перечитывает их,
    когда файлы поменялись, и тогда объект другой — тело собирается заново. Справочники — слабой ссылкой (вытесненные
    `editions` не держатся); сочетаний — `CATALOGS_KEPT` последних. Две ручки сразу могут собрать одно и то же дважды —
    это дешевле замка на всю сборку.
    """
    r, books = _refs_books(books, edition)
    key = (r.edition, tuple(books))
    with _CATALOGS_LOCK:
        held = _catalogs.pop(key, None)
        if held and held[0]() is r:
            _catalogs[key] = held
            return Response(held[1], media_type="application/json")
    body = JSONResponse(_catalog(r, books)).body
    with _CATALOGS_LOCK:
        _catalogs.pop(key, None)
        _catalogs[key] = (weakref.ref(r), body)
        for k in list(_catalogs)[:-CATALOGS_KEPT]:
            del _catalogs[k]
    return Response(body, media_type="application/json")


def _catalog(r, books):
    """
    Что можно выбрать — карточками: размеченные (с `build`) расы с разновидностями, классы,
    предыстории; правила значений характеристик; книги, которые можно выбрать (`Refs.selectable`), ранее выпущенные книги
    наследия (`legacy_books`: книги 2014 у правил 2024, `chargen.legacy.selectable`) и книги рецепта без своих
    (`Refs.default_books`) — редакции `edition` (нет — `editions.default`; не включена — 400); таблицы описывающих фраз
    шага «Личность» (`describe`, `_describe`: у 2014 пусто); темы листа (`sheetthemes.themes`).
    `books` — книги рецепта через запятую («PHB,VGM»; без них — книги редакции по умолчанию): записи других книг в
    каталог не попадают, книги наследия добавляют свои записи (`editions.refs`). Словарь заклинаний — все книги: по
    нему страница подписывает варианты (их ядро уже отобрало по книгам) и берёт карточку заклинания (`catalog.spells`), а в книге волшебника (`spellbook_copied`, варианты из
    книги) бывают заклинания невключённых книг. Отбор по книгам не окупается (замер 20.11.2026, [МК-43]): каталог
    страница берёт раз на загрузку и при смене книг, выигрыш — ~0,29 МБ из ~1,07 МБ подписей и только у героя одной
    PHB (новый герой — со всеми книгами).
    """
    captions = ability_captions(r)
    # Необязательная разновидность (вариант человека) снимается повторным щелчком.
    races = [dict(_info_card(r, x, captions, books),
                  subraces=[dict(_info_card(r, s, captions, books), optional=bool(r.build(s).get("optional")))
                            for s in fields.ids(r, "subrace", books, x)])
             for x in fields.ids(r, "race", books)]
    classes = [_info_card(r, x, captions, books) for x in fields.ids(r, "classes", books)]
    # Все навыки — для списка на шаге «Навыки»: книжное имя, код характеристики, где применяется.
    skills = sorted(({"id": x, "title": r.short(x), "ability": r.records[x]["ability"],
                      "tip": info.tip(r, x)}
                     for x in all_skills(r)),
                    key=lambda s: key(s["title"]))
    alignments, alignment_axes = alignment_table(r)
    spells = _spells(r)
    return {"races": races, "classes": classes, "alignments": alignments, "alignment_axes": alignment_axes,
            "legend": info.legend(r),
            # пол: `id` — код рецепта, `label` — слово строки «Пол» листа
            "genders": [{"id": code, "label": row} for code, (row, _head) in GENDERS.items()],
            # фильтры выбора заклинаний (`spellfacets.spell_filters`): подписи значений, коды — `facets` заклинаний
            "skills": skills, "spells": spells, "spell_filters": spell_filters(r, spells),
            # группа инструмента книги (`category` записи: ремесленника, музыкальный, игровой набор; нет — пусто) —
            # блок «Инструменты» шага «Навыки» раскладывает по ней
            "tool_groups": {x: rec.get("category") or "" for x, rec in r.records.items() if r.file[x] == "tools"},
            "backgrounds": [_info_card(r, x, captions, books) for x in fields.ids(r, "background", books)],
            # `label` — подпись листа («СИЛ»), `title` — название («Сила»): заголовок блока печати
            "abilities": [{"id": a, "label": captions[a], "title": ability_titles(r)[a]} for a in ABILITIES],
            # тома и руководства (шаг «Характеристики», рецепт `tomes`; `kinds.is_tome`: 2014 и 2024): что даёт — из `build.asi`
            "tomes": [{"id": x, "text": ", ".join("%s +%d" % (captions[a], n) for a, n in r.build(x)["asi"].items())}
                      for x, rec in r.records.items()
                      if r.file[x] == "magic-items" and is_tome(r.build(x))],
            "books": [{"id": k, "title": v} for k, v in r.selectable.items()],
            "legacy_books": [{"id": k, "title": v} for k, v in legacy_selectable(r.edition).items()],
            "default_books": r.default_books,
            # блок «Черты и биография» бланка: текст, оставшийся как в бланке, — подсказка, печать его не выводит
            "blank_traits": r.blank["traits"],
            "sheet_themes": sheetthemes.themes(r),
            "generation": r.build("abil.generation"),
            "modifiers": r.build("abil.modifiers")["modifiers"],
            "describe": _describe(r)}


def _describe(r):
    """
    Таблицы описывающих фраз (PHB 2024: «Опишите внешность и личность», «Мировоззрение и личность») — у таблицы
    предыстории ключ `ability` или `alignment_group`: {'abilities': {код: {'high': [фразы], 'low': [фразы], 'titles':
    [заголовки столбцов]}}, 'alignments': {группа: {'title', 'rows': [фразы]}}}. У 2014 таких таблиц нет — пусто.
    """
    out = {"abilities": {}, "alignments": {}}
    for x, rec in r.records.items():
        if r.file[x] != "backgrounds":
            continue
        for t in rec.get("tables") or []:
            if t.get("ability"):
                out["abilities"][t["ability"]] = {"titles": t["columns"][1:], "high": [row[1] for row in t["rows"]],
                                                  "low": [row[2] for row in t["rows"]]}
            elif t.get("alignment_group"):
                out["alignments"][t["alignment_group"]] = {"title": t["columns"][1],
                                                           "rows": [row[1] for row in t["rows"]]}
    return out


def _rows(body, *keys):
    """Списки вещей тела запроса по ключам `keys` (`inventory.rows`: нет — None); не список — 400 с причиной."""
    try:
        return [inventory.rows(body.get(k), k) for k in keys]
    except inventory.ItemsError as e:
        raise HTTPException(400, str(e))


@app.post("/api/build")
def build_sheet(body: dict = Body(...), levelup: bool = False):
    """
    Лист по рецепту: тело `{recipe, items?, was?, folder?}`. Ответы на выборы, которых у героя больше нет, убираются из
    рецепта. `items` — список вещей героя на странице (шаг 7.9б: одна истина — строки `equipment` листа), `was` —
    рецепт этого же героя, от которого пошло и то, что на странице держится за прежний рецепт (`recipe` прошлого ответа;
    у только что открытого — рецепт его папки; нет — сравнивать не с чем), — по нему ведутся: список вещей
    (`inventory.follow` по долям набора обоих рецептов, их строит сервер, страница их не держит) и броски хитов
    (`recipe.without_changed_rolls`: у уровня сменился класс — бросок снят, `dropped_rolls` — уровни героя, у которых
    так). При повышении `was` не берётся: набор стоит, а рецепт уровнем выше — с сервера (`/api/hero`). Ответ: `items` —
    список (лист собран по нему; без отметок «надето» — размеченный сборкой, `equip.marked_build`), `itemRows` — он же
    для показа, строка целиком (`inventory.page_rows`: название, место, отметки, вердикт настройки, подсказки; обратно
    страница его не шлёт), `equip` — окно «Экипировка» по списку и листу ответа (`chargen.equip.board`: ячейки, чем
    заняты руки, предел настройки, КД), `unprepared` — неподготовленные заклинания листа {уровень: {класс: [имена]}}
    (`update.unprepared_by_class`: «Выбрано всего» шага «Заклинания», как и `spell_sources` сборки), `recipe` — рецепт ответа, `classes_line` — его классы строкой (`recipe.classes_line`: шапка, сводка
    и печать страницы), `class_requires` — требования мультикласса классов героя к характеристикам ({характеристика:
    [{class, min, any, ok, have, met}]}, у одного класса — {}: отметки шага «Характеристики», таблица классов), `class_offers` —
    классы для «+ Класс» с причиной `why` и требованиями `requires` той же формы, `offer_scores` — характеристики, по
    которым они сверены (`build(offers=True)`; при повышении их нет — они в `offers` и `offer_scores` разбора
    `levelup.review`), поля сборки об уровнях героя (`build`): `level`, `can_raise`, `level_limits`, `order_mixed`,
    `levels`, `level_hp`. Открытый герой (`folder`) без `items` — список и рецепт его папки
    (`_hero`: одна истина — лист, и тогда, когда обновлением его не записать); без листа в папке — стартовый список
    рецепта. `items` старой формы («Кинжал ×3») — переводятся (`_converted`), строка о переводе — первой в `notes`.
    Тело без `recipe`, `items` не списком или `was` не рецептом — 400.
    Шапка печати героя нескольких классов (`recipe.classes_line`, `part`): `first_class_line` — первый класс без
    подкласса («Колдун 4 ур.», клетка «класс»), `other_classes_line` — классы без первого (строка «Мультикласс: …»; у
    одного класса — пустая). `folder_name` — имя папки героя «Имя (Класс)» (`save.folder_name`): им же сайт называет
    файл листа.
    `folder` — снимок папки открытого героя (`_folder`), папка героя в ней — как у сохранения (`_hero_folder`: её
    «Имя (Класс)» не прочитана — ответ только `{need}`): лежит в ней готовый лист с рецептом — лист ответа тот, что
    запишет «Обновить» (снятый в игре доспех снят, хиты и памятка из игры); выборы, несделанное
    и ошибки — по рецепту и списку вещей, как без папки: надето больше положенного — ошибка сборки в `errors`
    ([{paths, text}]: `chargen.faults.Fault.record`).
    Обновлением не записать по другой причине листа — лист сборки и заметка почему.
    `levelup` — режим «только повышение» героя из папки `folder` (сама она, без «Имя (Класс)»): в ответе `levelup` —
    `chargen.levelup.review` его рецепта `build.json` и этого (что заперто, что нарушено, какой класс повышен и какие
    классы можно взять впервые — `offers`) по сборке этого рецепта без вещей, что уже есть (`built`): старый рецепт и
    этот — по одной сборке без вещей. В нём же `gains` — числа листа «было → стало» (`chargen.levelup.gains`: лист папки и
    лист ответа) и `changes` — все изменения листа строками обновления (`chargen.update`); листа в папке нет — обоих нет.
    """
    if not isinstance(body.get("recipe"), dict):
        raise HTTPException(400, "тело сборки — {recipe, items?, was?}: рецепт полем recipe")
    if body.get("was") is not None and not isinstance(body["was"], dict):
        raise HTTPException(400, "was — рецепт прошлой сборки героя, а не %s" % type(body["was"]).__name__)
    items, = _rows(body, "items")
    chosen = _folder(body["folder"]) if body.get("folder") is not None else None
    # папка героя — по имени и первому классу рецепта: снятие устаревших ответов ниже их не трогает
    hero_folder, _dir, need = _hero_folder(chosen, body["recipe"]) if chosen else (None, "", None)
    if need:
        return {"need": need}
    r = editions.of_recipe(body["recipe"])
    # черновик страницы со старыми строками («Кинжал ×3») — переводится тем же правилом, что лист (`_converted`)
    items, converted = _converted(r, items) if items is not None else (None, None)
    was = body.get("was")
    recipe, dropped_rolls = without_changed_rolls({} if levelup else was or {}, body["recipe"])
    # ответ, который уже дал источник раньше в сборке (выбрали «Историю» классом, потом предыстория дала её),
    # снимается с заметкой — выбор открывается заново; повышение уровня их не снимает (старый рецепт — отказ)
    recipe, result = build_without_stale(recipe, r, given=not levelup, offers=not levelup, prepare_all=True)
    without_items = result  # сборка рецепта без списка вещей — её же берёт разбор повышения (`levelup.review`, `built`)
    # классы для «+ Класс» — от рецепта (вещи в требования к характеристикам не в счёт): и после сборки со списком;
    # при повышении — класс повышения из `offers` разбора (`levelup.review`: от прежнего уровня героя)
    offers = {k: result.pop(k) for k in ("class_offers", "offer_scores") if k in result}
    dropped = result.pop("dropped")  # заметки о снятом — в последнюю сборку: со списком вещей она новая
    read = _read(hero_folder) if chosen else None
    # вещи и прежний рецепт — из папки, только если герой в ней тех же правил: список вещей других правил не ведётся
    if chosen and items is None and _same_rules(recipe, read):
        hero = _hero(hero_folder, read)
        items, was = hero["items"], hero["recipe"]
    # повышение набор не трогает (слово игрока 11.11.2026): список как есть, рецепт `was` не берётся
    items = inventory.follow(r, items, None if levelup else was, recipe, result)
    if items != inventory.start_list(result):
        # список без отметок «надето» — размеченный сборкой: КД, атаки и окно «Экипировка» по одному списку
        items, result = equip.marked_build(recipe, r, items, prepare_all=True)
    result["notes"][:0] = dropped + ([converted] if converted else [])
    result.update(offers, dropped_rolls=dropped_rolls)
    if levelup:
        result["levelup"] = _levelup_review(chosen, recipe, r, with_offers=True, built=without_items)
        # выборы `open` разбора — словари сборки `without_items`, а это и есть `result` (без `marked_build`): подписи вариантов
        # ниже их бы правили — несделанное разбора идёт своей копией, как своей сборкой до неё
        result["levelup"]["open"] = copy.deepcopy(result["levelup"]["open"])
        result["open"] = result["levelup"]["open"]  # запертое при повышении (стартовое снаряжение) ответа не ждёт
        locked = set(result["levelup"]["locked"])
        for c in result["choices"]:
            if c["path"] in locked:
                c["locked"] = True  # страница рисует его, но не даёт менять
    upd = _as_update(recipe, r, read, items) if chosen else None
    sheet_errors = [e for e in upd["errors"] if e not in result["errors"]] if upd else []
    if sheet_errors:
        result["notes"].append("лист в папке обновлением не записать: %s" % "; ".join(map(str, sheet_errors)))
    elif upd:
        result["sheet"] = upd["sheet"]
    if levelup and upd:
        result["levelup"]["gains"] = levelup_gains(read[1], result["sheet"])
        result["levelup"]["changes"] = upd["changes"] + upd["form_changes"]
    # Варианты — плашками с подсказкой: умение и черта — с правилом (черта — и с требованием),
    # навык — где применяется, инструмент — что даёт, магический предмет — вид, редкость и описание,
    # язык — кто на нём говорит (и группа:
    # обычный, экзотический), оружие и доспех — короткие характеристики; вариант снаряжения —
    # вещами. Что за вариант — по его ключу выбора (`ref`): в одном выборе бывают навыки и
    # инструменты, тогда группы — «Навыки», «Инструменты». Заклинания — только id: всё о них
    # страница берёт из каталога.
    for c in result["choices"]:
        mixed = "+" in c["kind"]
        for o in c["options"]:
            ref = o.get("ref") or c["kind"]
            if c["kind"] == "spell_class":
                # класс, чей список заклинаний (черта): только название — описание класса тут ни к чему
                continue
            if ref in ("classes", "feats", "races"):
                # род или наследие вида (2024, `kind: races`) — карточкой с текстом, как черта
                rec = r.records.get(o["id"]) or {}
                o["text"] = rec.get("text") or ""
                if rec.get("prereq"):
                    o["prereq"] = rec["prereq"]
            elif ref in ("equipment", "weapons"):
                o.update(info.item(r, o["id"]))
            elif ref == "options":
                o.update(info.contents(r, o.pop("contents")))
            elif ref in ("skills", "tools", "languages", "expertise", "expertise_tools", "magic_items"):
                o["tip"] = info.tip(r, o["id"])
                if ref == "languages":
                    o["group"] = (r.records.get(o["id"]) or {}).get("category", "")
                elif mixed:
                    # компетентность плута — навыки и воровские инструменты одним выбором
                    o["group"] = {"skills": "Навыки", "tools": "Инструменты", "expertise": "Навыки",
                                  "expertise_tools": "Инструменты"}[ref]
    _item_fields(r, result)
    result["unprepared"] = unprepared_by_class((result["sheet"].get("spells") or {}).get("levels"))
    result["proficiencies"] = {k: [{"id": x, "title": r.title(x), "tip": info.tip(r, x)} for x in ids]
                             for k, ids in result["proficiencies"].items()}
    result["first_class_line"] = classes_line(r, recipe, part="first")
    result["other_classes_line"] = classes_line(r, recipe, part="rest")
    result["folder_name"] = save.folder_name(recipe)
    # доли набора (`kit` сборки) страница не держит: по рецепту ответа (`was` следующей сборки) их строит сервер; условие
    # настройки (`attunement` сборки) у неё — в `equip`; ошибки — её вид записи (`Fault.record`)
    return {**{k: v for k, v in result.items() if k not in ("kit", "attunement")},
            "errors": [e.record() for e in result["errors"]],
            "recipe": recipe, "classes_line": classes_line(r, recipe)}


def _item_fields(r, result):
    """
    Вещи ответа сборки `result`: `items` — список героя (строки листа без полей показа, `inventory.bare`), `equip` —
    окно «Экипировка» (`equip.board`), `itemRows` — строки показа (`inventory.page_rows`: с меткой фокусировки
    строк листа).
    """
    sheet_rows = result["sheet"]["sheet"].get("equipment") or []
    result["items"] = inventory.bare(sheet_rows)
    rows = equip.item_rows(r, result["items"], result)
    result["equip"] = equip.board(r, result["items"], result, rows)
    result["itemRows"] = inventory.page_rows(r, result["items"], rows, sheet_rows)


@app.post("/api/level")
def level_gains(body: dict = Body(...)):
    """
    «Было → стало» уровня героя: тело `{recipe, items?, level}` → `{level, class — класс этого уровня, gains, changes}`:
    лист рецепта до уровня `level - 1` и до `level` (`levelup.upto`) — числа (`levelup.gains`) и строки обновления
    (`chargen.update`), как у разбора повышения (`/api/build?levelup`). `items` — список вещей страницы в обоих листах.
    Тело без рецепта, уровень не целый, 1 или выше уровня героя — 400.
    """
    recipe, level = body.get("recipe"), body.get("level")
    if not isinstance(recipe, dict):
        raise HTTPException(400, "тело — {recipe, items?, level}: рецепт полем recipe")
    order = hero_order(recipe)
    if type(level) is not int or not 2 <= level <= len(order):
        raise HTTPException(400, "level — уровень героя от 2 до %d: у 1 уровня нет «было»" % len(order))
    items, = _rows(body, "items")
    r = editions.of_recipe(recipe)
    was, now = upto(recipe, level - 1, r), upto(recipe, level, r)
    old = build(was, r, items=items)["sheet"]
    upd = update(old, was, now, r, items=items)
    return {"level": level, "class": order[level - 1], "gains": levelup_gains(old, upd["sheet"]),
            "changes": upd["changes"] + upd["form_changes"]}


@app.post("/api/items")
def edit_items(body: dict = Body(...)):
    """
    Правка списка вещей `{items, op, …}` → `{items}`: `op` — строка таблицы `inventory.ITEM_OPS`. `remove` —
    `{name, count?, all?}`: без `count` одна вещь, `all` — вся строка. `add` — `{ref?, of?, name?, count?, stock?,
    spell?, recipe?}`: запись (с основой, запасом при находке, заклинанием в свитке или татуировке — из книг рецепта
    `recipe`) или своя вещь по названию, `count` штук, такая же складывается в «×N». Отказ (больше, чем есть; нет
    такой строки; не та запись или нет основы; `count` не число; нет такой операции) — 400 с причиной. `wear`, `attune`
    (окно «Экипировка», шаг 7.9г) — `{recipe, name, on}`: надеть/снять, настроить/снять настройку правкой ядра
    `chargen.equip.apply`, как `dm char item --wear/--attune`; новая ошибка сборки по рецепту (места, руки, предел и
    условие настройки) — 400 с ней, без рецепта — 400. Справочники — редакции рецепта (без него — 2014).
    """
    recipe = body.get("recipe")
    r = editions.of_recipe(recipe if isinstance(recipe, dict) else {})
    try:
        return inventory.edit(r, body)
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
    return gear_catalog.catalog(recipe, editions.of_recipe(recipe), items)


@app.get("/api/items/texts")
def items_texts(books: str = "", edition: str = ""):
    """
    Тексты окна «Добавить вещь» редакции `edition` (нет — `editions.default`) по книгам `books` (через запятую, без
    них — книги редакции по умолчанию; `chargen.catalog.texts`): `tips` —
    `{id: текст}` подсказок строк каталога и их разновидностей, `lines` — `{id: {what, price, weight}}` столбцов таблицы, `names` — `{запись: {основа: название}}` новой вещи на
    основе, `spells` — `{разновидность: [заклинания]}`: что можно записать в свиток или татуировку заклинания по этим
    книгам (`itemref.spell_options`), `coins` — `[{id, label, name, copper, in_change}]` монет курса (цена своей вещи, окно «Монеты»), `purse` — `{per_pound, start_gold}` окна «Монеты» (`chargen.catalog._purse`). От героя не зависят — страница просит их один раз на набор книг, каталог (`/api/items/catalog`) их не возит.
    """
    return gear_catalog.texts(*_refs_books(books, edition))


@app.post("/api/hero")
def hero_at(body: dict = Body(...)):
    """
    Герой папки — «Открыть», страница режима «только повышение» и перезагрузка страницы с героем, открытым или
    сохранённым до неё: тело `{folder, levelup?, cls?}`, `folder` — снимок самой папки героя (`_folder`), ответ — `_hero`.
    `levelup` — страница режима: у героя с рецептом ещё `raised` —
    {class, recipe}: рецепт уровнем выше (`chargen.levelup.raised`, им же повышает `dm char levelup`) в классе `cls`,
    без него — в классе, в котором герой повышается без вопроса (`levelup.own_class`); такого нет — class None и рецепт
    как есть. Справочники — редакции рецепта папки (без него — 2014).
    """
    folder = _folder(body.get("folder"))
    hero = _hero(folder)
    if not body.get("cls"):   # выбор класса повышения — тот же герой
        said("open")
    if body.get("levelup") and hero["recipe"] is not None:
        raised_class = body.get("cls") or own_class(hero["recipe"])
        hero["raised"] = {"class": raised_class,
                          "recipe": raised(hero["recipe"], raised_class) if raised_class else hero["recipe"]}
    return hero


def _class_ids(r, ids):
    """Классы среди записей `ids` — их заглавные записи, по порядку."""
    return [x for x in ids if r.file[x] == "classes" and class_head(x, r.records[x])]


@app.post("/api/save")
def save_hero(body: dict = Body(...)):
    """
    {recipe, items?, folder, mode?} → что записать; сервер ничего не пишет, пишет хранилище страницы. `items` — список
    вещей героя со страницы: лист собирается по нему (нет —
    стартовый набор), обновление — тоже, в `changes` — разница с листом; строки с числом в названии или испорченным
    числом (`stackcount.old_rows`) — 400. `folder` — снимок выбранной папки (`_folder`; нет — 400: папку выбирает
    страница). Выбранная папка без листа — та, где
    герои лежат: пишется в её новую папку «Имя (Класс)» (`_hero_folder`; она есть, но не прочитана — ответ только
    `{need}`). Готовый лист без `mode` не трогается:
    ответ {exists: [...], changes?: [...], dir, ...сведения `_hero`} — страница спрашивает игрока и повторяет с `mode`:
    `update` — обновить лист (повышение уровня: структура из рецепта, значения игры из листа;
    можно, только если рядом лежит рецепт, из которого лист собран — `changes` есть),
    `overwrite` — заменить целиком. У папки другой первый класс (`save.class_change`: у героя в ней или в её названии) —
    в ответе ещё `class_change` [было, стало, откуда]: страница сперва спросит (и без готового листа: `exists` пуст). `levelup` — режим «только повышение»: только в саму
    выбранную папку героя, только если рецепт повышает его рецепт `build.json` по правилам (нарушений нет —
    `violations` того же разбора `chargen.levelup.review`, что и несделанное), и только обновлением листа.
    Запись — `_written`: `{dir, files, mode, ...сведения `_hero`}`.
    """
    recipe = body.get("recipe")
    if not isinstance(recipe, dict):
        raise HTTPException(400, "тело сохранения — {recipe, items?, folder, mode?}: рецепт полем recipe")
    if body.get("folder") is None:
        raise HTTPException(400, "сохранить можно только в папку: folder — снимок выбранной папки")
    chosen = _folder(body["folder"])
    items, = _rows(body, "items")
    bad = old_rows(items)
    if bad:
        # страница шлёт список после сборки, а сборка переводит старую форму (`_converted`): сюда доходит испорченное
        raise HTTPException(400, "%s — лист не сохранён: убери эти строки целиком и положи вещи заново."
                                 % old_rows_words(bad))
    r = editions.of_recipe(recipe)
    result = build(recipe, r, items=items, prepare_all=True)
    mode_ = body.get("mode")
    # при повышении несделанное — без запертого (`levelup.review`: стартовое снаряжение ответа не ждёт); нарушения —
    # того же разбора
    breakdown = _levelup_review(chosen, recipe, r) if mode_ == "levelup" else None
    opened_choices = breakdown["open"] if breakdown else result["open"]
    if opened_choices or result["errors"]:
        raise HTTPException(400, "сначала все выборы и без ошибок")
    if breakdown:
        return _save_levelup(chosen, recipe, r, items, breakdown["violations"])
    # Папка без листа — там, где герои лежат: герой — в новой папке «Имя (Класс)».
    folder, dir_, need = _hero_folder(chosen, recipe)
    if need:
        return {"need": need}
    read_data = _read(folder)
    present = read_data[2]
    if mode_ == "update" and not _same_rules(recipe, read_data):
        raise HTTPException(400, "в папке герой правил %s, а на странице — %s: лист можно только перезаписать"
                                 % (edition_of(read_data[0]), edition_of(recipe)))
    update_doc = _as_update(recipe, r, read_data, items)
    changed = save.class_change(folder, recipe, _class_ids(r, r.records))
    if (present or changed) and not mode_:
        return {**_hero(folder, read_data), "dir": dir_, "exists": present,
                **({"class_change": list(changed)} if changed else {}),
                # страница показывает игроку одним списком и разницу с рецептом, и переход формы листа
                **({"changes": update_doc["changes"] + update_doc["form_changes"]} if update_doc else {})}
    if mode_ == "update":
        return _written(folder, dir_, _update_files(folder, recipe, update_doc), "update")
    return _written(folder, dir_, _sheet_files(folder, result["sheet"], recipe), mode_ or "new")


def _sheet_files(folder, sheet, recipe):
    """
    Что записать (`save.write`) с ключом `builder` в блоке `meta`: сборка этой установки (`versions.builder_stamp`); у
    папки разработки `version.json` нет — ключа нет.
    """
    return save.write(folder, sheet, recipe, versions.builder_stamp(install_root()))


def _written(folder, dir_, files, mode_):
    """
    Ответ записи: что записать — `files` ({путь внутри папки героя: текст}, `save.write`) в подпапку `dir_` выбранной
    ('' — в неё саму), `mode`, сведения `_hero` по снимку папки героя после записи (`sheetDir` — где лист внутри папки
    героя). Самого снимка в ответе нет: перед следующим запросом страница перечитывает папку хранилищем. Запись — событие
    счёта активности `mode`.
    """
    said(mode_)
    return {**_hero(dict(folder, files={**folder["files"], **files})), "dir": dir_, "files": files, "mode": mode_}


def _update_files(folder, recipe, updated):
    """Что записать обновлением листа (`_as_update`) и рецепта; нет рецепта рядом или лист с ошибками — 400."""
    if not updated:
        raise HTTPException(400, "обновить можно только лист, рядом с которым лежит его рецепт")
    if updated["errors"]:
        # ошибки листа из игры (надето больше положенного) — так не сохранить
        raise HTTPException(400, "лист не обновить: %s" % "; ".join(map(str, updated["errors"])))
    return _sheet_files(folder, updated["sheet"], recipe)


def _levelup_review(folder, recipe, r, **how):
    """
    Разбор повышения (`chargen.levelup.review`) героя папки `folder` до рецепта страницы `recipe` (справочники `r`):
    прежний рецепт собирается справочниками своих книг (`editions.of_recipe`) — книгу наследия на странице сняли, а `r`
    её уже не знает; снятая книга — нарушение разбора, а не отказ сборки. Подготовка у конструктора обязательна.
    """
    old = _levelup_recipe(folder)
    return levelup_review(old, recipe, r, old_refs=editions.of_recipe(old), prepare_all=True, **how)


def _levelup_recipe(folder):
    """
    Рецепт `build.json` героя, которого повышают, из снимка его папки `folder` (или её `sheet/`); без него —
    400. Только сама папка героя: по имени героя в папке, где герои лежат, не ищется — имя при
    повышении можно сменить.
    """
    old = _recipe_of(folder) if folder else None
    if old is None:
        raise HTTPException(400, "повысить можно только героя из его папки, где рядом с листом "
                                 "лежит его рецепт build.json")
    return old


def _save_levelup(folder, recipe, r, items, violations):
    """
    Сохранение в режиме «только повышение»: в саму папку героя `folder` и никуда больше, рецепт —
    повышение его `build.json` по правилам (`violations` — нарушения разбора `levelup.review`: есть — 400), лист —
    обновлением (значения игры из листа).
    """
    if violations:
        raise HTTPException(400, "повышение: %s" % "; ".join(violations))
    return _written(folder, "", _update_files(folder, recipe, _as_update(recipe, r, _read(folder), items)), "levelup")


@app.middleware("http")
async def body_limit(request, call_next):
    """
    Тело запроса к `/api/` — с известной длиной и не больше `BODY_LIMIT`, до чтения тела: без `Content-Length` — 411,
    больше — 413. Сервер сайта открыт всем; страница шлёт тело целиком, длина у него есть всегда.
    """
    if request.method in ("POST", "PUT", "PATCH") and request.url.path.startswith("/api/"):
        size = request.headers.get("content-length")
        if size is None or not (size.isascii() and size.isdigit()):
            return JSONResponse(status_code=411, content={"detail": "нужна длина тела запроса (Content-Length)"})
        if int(size) > BODY_LIMIT:
            return JSONResponse(status_code=413, content={"detail": "тело запроса больше %d МБ" % (BODY_LIMIT >> 20)})
    return await call_next(request)


# счёт активности — только допущенные пределом запросы
app.middleware("http")(Stats())
# предел запросов с одного адреса — раньше предела тела, но внутри заголовков: отказ 429 уходит с ними
app.middleware("http")(RateLimit())


@app.middleware("http")
async def page_headers(request, call_next):
    """
    Заголовки ответа: безопасности — по виду пути (`pages.headers_for`: страница или данные `/api/`); кеш — страницу
    браузер не кэширует: после пересборки обновление должно брать новую — иначе он показывал старую `index.html` со
    ссылкой на старую сборку. Сборка (`assets/`) — с хешем в имени, её кэшировать можно.
    """
    response = await call_next(request)
    path = request.url.path
    response.headers.update(headers_for(path, response.headers.get("content-type", "")))
    if not path.startswith(("/api/", "/assets/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


if STATIC_DIR.is_dir():
    app.mount("/", Pages(directory=STATIC_DIR, html=True), name="static")
