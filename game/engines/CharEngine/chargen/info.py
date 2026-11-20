"""Подписи и подсказки для страниц конструктора (и вариантов выбора в движке) — из записей справочников.

Коротко (`short`) — то, что видно на плашке: «1к8 руб. (1к10) · у», «КД 16 · Сил 13 · помеха».
Подсказка (`tip`) — то, что всплывает при наведении: где применяется навык, что даёт инструмент,
кто говорит на языке, урон, дистанция и свойства оружия с их правилами.
Правил здесь нет — только как показать то, что записано в справочниках.
"""
from .damage import вид_кратко, часть
from .gearrow import EMPTY_CELL, FORM, gear_row, magic_item_text, shots_words
from .slots import kit_contents
from .sheet_attacks import дальность
from .shown import form_values

ПРЕДЕЛ = 420
# Строка варианта в чате (`brief`): короче подсказки страницы.
BRIEF_LIMIT = 160


def _обрез(текст, n=ПРЕДЕЛ):
    """Текст не длиннее `n`, обрезан по слову с «…»; `n` None — целиком."""
    текст = str(текст or "").strip()
    return текст if n is None or len(текст) <= n else текст[:n].rsplit(" ", 1)[0] + "…"


def _предел(full):
    """Предел подсказки: `full` — без предела (описание вещи в окне «Добавить вещь»), иначе `ПРЕДЕЛ`."""
    return None if full else ПРЕДЕЛ


def _первое(текст):
    """Первое предложение правила — для строки свойства в подсказке оружия."""
    текст = str(текст or "").strip()
    i = текст.find(". ")
    return текст if i < 0 else текст[:i + 1]


def буквы(r):
    """Свойства оружия на плашке — буквами {свойство: буква}: записи справочника снаряжения с `abbr`
    (раздел «Свойства оружия»), по порядку раздела; расшифровка — в подсказке и в легенде страницы."""
    return {rid: rec["abbr"] for rid, rec in r.records.items() if r.file[rid] == "equipment" and rec.get("abbr")}


def legend(r):
    return [{"abbr": a, "title": t} for t, a in буквы(r).items()]


def tip(r, rid, full=False):
    """Подсказка к записи: навык, инструмент, язык, свойство, вещь; нет записи — пусто. Текст — не длиннее
    `ПРЕДЕЛ`, `full` — целиком (`_предел`)."""
    rec = r.records.get(rid)
    if rec is None:
        return ""
    ref, n = r.file[rid], _предел(full)
    if ref == "skills":
        return _обрез(rec.get("text"), n)
    if ref == "languages":
        if rec.get("speakers"):
            return "%s. На нём говорят: %s. Письменность: %s." % (
                rec.get("category", "Язык"), rec["speakers"], rec.get("script", "—"))
        return _обрез(rec.get("text"), n)
    if ref == "tools":
        return _tool_tip(r, rec, rid, n)
    if ref == "equipment":
        return item(r, rid, full=full)["tip"]
    if ref == "magic-items":
        # как строка снаряжения листа, но без ссылок на `dm`: разновидность — с текстом основы
        return _обрез(magic_item_text(rec, r.records.get, with_base=True), n)
    return _обрез(rec.get("text") or "", n)


def brief(r, rid):
    """
    Одна строка о записи — вариант выбора в чате (`dm char levelup --options`): заклинание — круг (или «заговор»),
    школа подписью перечня `form.schools` и начало текста; прочее — начало подсказки (`tip`); в одну строку, не
    длиннее BRIEF_LIMIT. Нет записи — пусто.
    """
    rec = r.records.get(rid)
    if rec is None:
        return ""
    if r.file[rid] == "spells":
        n = int(rec.get("spell_level") or 0)
        school = form_values("schools", r.records.get).get(rec.get("school"), rec.get("school") or "")
        line = "%s, %s: %s" % ("%d круг" % n if n else "заговор", school, rec.get("text") or "")
    else:
        line = tip(r, rid)
    return _обрез(" ".join(line.split()), BRIEF_LIMIT)


def price(rec):
    """Цена и вес записи вещи для подсказки: «10 зм, 6 фнт» — точка у веса снята (её ставит подсказка), вес «—» книги
    не пишется; нет ни того, ни другого — пусто."""
    return ", ".join(x for x in (rec.get("price"), rec.get("weight")) if x and x != EMPTY_CELL).rstrip(".")


def item(r, rid, no_drawbacks=False, full=False):
    """{short, tip} вещи: оружие, доспех, набор, прочее снаряжение, инструмент или магический предмет.
    `no_drawbacks` — доспех как основа вещи без его недостатков (`armor_no_drawbacks`: «Мифрильный доспех»): без
    требования Силы и помехи Скрытности. Числа — из сборки с основой (`Refs.build`: «Мантия архимага (белая)» — КД
    и бонус к заклинаниям «Мантии архимага»). Текст подсказки — не длиннее `ПРЕДЕЛ`, `full` — целиком (окно
    «Добавить вещь», `catalog.texts`)."""
    rec = r.records.get(rid) or {}
    b = r.build(rid)
    цена = price(rec)
    # плашка `short` и подсказка — свой вид из чисел `build`; требование Силы и Скрытность
    # доспеха — строкой таблицы книги (`gearrow`)
    строка = gear_row(rec, r.records.get)
    if b.get("weapon"):
        w = b["weapon"]
        d = w.get("damage")
        short = ("%s %s" % (d["dice"], вид_кратко(r.records.get, d["type"]))) if d else "без урона"
        if w.get("versatile"):
            short += " (%s)" % w["versatile"]
        if w.get("range"):
            short += " · " + дальность(r, w["range"])
        свойства = буквы(r)
        свои = [свойства[p] for p in w.get("properties") or [] if p in свойства]
        if свои:
            short += " · " + " ".join(свои)
        строки = [rec.get("category", "Оружие") + "."]
        if d:
            строки.append("Урон: %s%s." % (часть(r.records.get, d),
                                           "; двумя руками %s" % w["versatile"] if w.get("versatile") else ""))
        if w.get("range"):
            строки.append("Дистанция: %s." % дальность(r, w["range"]))
        if w.get("shots"):
            форма = r.records.get(FORM)
            строки.append("%s: %s." % (форма["notes"]["shots"][0], shots_words(w["shots"], форма)))
        for p in w.get("properties") or []:
            строки.append("%s (%s) — %s" % (p, свойства.get(p, ""), _первое((r.records.get(p) or {}).get("text"))))
        if rec.get("text"):
            строки.append(rec["text"])
        if цена:
            строки.append(цена + ".")
        return {"short": short, "tip": "\n".join(строки)}
    # У категории доспеха («Лёгкий доспех») в ac только правило Ловкости — это не вещь.
    if b.get("ac") and ("base" in b["ac"] or "bonus" in b["ac"]):
        ac = b["ac"]
        if "bonus" in ac:
            short = "КД +%d" % ac["bonus"]
        else:
            кат = r.build(rec.get("category")).get("ac") or {}
            short = "КД %d" % ac["base"]
            if кат.get("abilities"):
                short += "+Лов" + (" (макс. %d)" % кат["max"] if "max" in кат else "")
        if b.get("strength") and not no_drawbacks:
            short += " · Сил %d" % b["strength"]
        if b.get("stealth") and not no_drawbacks:
            short += " · помеха Скр."
        if r.file.get(rid) == "magic-items":
            # «Кольцо защиты», «Доспех, +1»: плашка — КД, подсказка — как у прочих магических
            return {"short": short, "tip": _magic_tip(r, rid, цена, full)}
        строки = [rec.get("category", "Доспех") + ".", "КД: %s." % short.split(" · ")[0][3:]]
        if "strength" in строка and not no_drawbacks:
            строки.append("Требование: %s — иначе скорость −10 фт." % строка["strength"])
        if "stealth" in строка and not no_drawbacks:
            строки.append("Скрытность: %s." % строка["stealth"].lower())
        if цена:
            строки.append(цена + ".")
        return {"short": short, "tip": "\n".join(строки)}
    if kit_contents(r, rid):
        return {"short": "набор", "tip": "\n".join(x for x in (rec.get("text"), цена and цена + ".") if x)}
    if r.file.get(rid) == "magic-items":
        return {"short": "", "tip": _magic_tip(r, rid, цена, full)}
    if r.file.get(rid) == "tools":
        return {"short": "", "tip": "\n".join(x for x in (tip(r, rid, full), цена and цена + ".") if x)}
    # прочее снаряжение: текст записи, если есть (вещи приключений, «Снегоступы (IDRF)»), и цена с весом
    return {"short": "", "tip": "\n".join(x for x in (_обрез(rec.get("text"), _предел(full)), цена and цена + ".")
                                          if x)}


def _magic_tip(r, rid, цена, full=False):
    """Подсказка магического предмета: текст предмета (вид, редкость, настройка; `full` — целиком) и цена с весом —
    у того, что книга продаёт товаром («Зелье лечения (обычное)»)."""
    return "\n".join(x for x in (tip(r, rid, full), цена and цена + ".") if x)


def _tool_tip(r, rec, rid, n=ПРЕДЕЛ):
    """Подсказка инструмента: свой текст; без своего — текст его группы («Лютня» — «Музыкальные инструменты»,
    «Карты» — «Игровой набор»), с названием группы, если текст начинается не с него. Текст группы — целыми
    абзацами в пределе `n` (None — целиком): обрезанный посреди второго абзаца оставлял от него одно первое слово."""
    own = rec.get("text") or rec.get("special") or ""
    group = rec.get("category")
    if own or group not in r.records or group == rid:
        return _обрез(own, n)
    text = _абзацы(r.records[group].get("text") or "", n)
    return text if text.startswith(group) else "\n".join(x for x in (group + ".", text) if x)


def _абзацы(текст, n=ПРЕДЕЛ):
    """Начало текста целыми абзацами, не длиннее `n` (None — целиком); первый абзац длиннее — обрезан по слову
    (`_обрез`)."""
    абзацы = str(текст or "").strip().split("\n")
    out = абзацы[:1]
    for абзац in абзацы[1:]:
        if n is not None and len("\n".join(out + [абзац])) > n:
            break
        out.append(абзац)
    return _обрез("\n".join(out), n) if len(out) == 1 else "\n".join(out)


def contents(r, c):
    """
    Вариант стартового снаряжения плашками: [{id, name, count, short, tip}] и монеты. Набор снаряжения
    (`slots.kit_contents` — та же раскладка, что кладёт его в лист) — плашкой «набор» с подсказкой-ценой и его вещами
    плашками (`items`: каждая со своей подсказкой, число — состав × число наборов). Подсказка набора в окне «Добавить
    вещь» (`item`) — текст записи и цена: там набор покупают целиком, а вещи — после покупки в списке.
    """
    out = []
    for ref in ("equipment", "tools"):
        for rid, n in (c.get(ref) or {}).items():
            parts = kit_contents(r, rid, n)
            if parts:
                цена = price(r.records.get(rid) or {})
                out.append({"id": rid, "name": rid, "count": n, "short": "набор", "tip": цена and цена + ".",
                            "items": [dict(item(r, x), id=x, name=x, count=k) for x, k in parts]})
                continue
            out.append(dict(item(r, rid), id=rid, name=rid, count=n))
    for it in c.get("items") or []:
        out.append({"id": None, "name": it["name"], "count": it.get("count", 1), "short": "",
                    "tip": it.get("text", "")})
    for ch in c.get("choices") or []:
        if not ch.get("same_as"):
            # Сколько выбрать — уже в заголовке выбора («Два воинских оружия»).
            out.append({"id": None, "name": ch.get("title") or "на выбор", "count": 1,
                        "short": "на выбор", "tip": ""})
    return out
