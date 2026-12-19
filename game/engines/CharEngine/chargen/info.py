"""Подписи и подсказки для страниц конструктора (и вариантов выбора в движке) — из записей справочников.

Коротко (`short`) — то, что видно на плашке: «1к8 руб. (1к10) · у», «КД 16 · Сил 13 · помеха».
Подсказка (`tip`) — то, что всплывает при наведении: где применяется навык, что даёт инструмент,
кто говорит на языке, урон, дистанция и свойства оружия с их правилами.
Правил здесь нет — только как показать то, что записано в справочниках.
"""
from .damage import kind_short, part
from .gearrow import FORM, gear_row, magic_item_text, magic_words, row_parts, shots_words, table_cell
from .refs import COINS, sheet_coins
from .slots import kit_contents
from .sheet_attacks import weapon_range
from .shown import form_values

# Строка варианта в чате (`brief`). Подсказка страницы предела не имеет: длинное окно подсказки прокручивается
# (слово игрока 20.11, МВ5).
BRIEF_LIMIT = 160


def _clip(text, n=None):
    """Текст не длиннее `n`, обрезан по слову с «…»; `n` None — целиком."""
    text = str(text or "").strip()
    return text if n is None or len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def _first_sentence(text):
    """Первое предложение правила — для строки свойства в подсказке оружия."""
    text = str(text or "").strip()
    i = text.find(". ")
    return text if i < 0 else text[:i + 1]


def property_abbrs(r):
    """Свойства оружия на плашке — буквами {свойство: буква}: записи справочника снаряжения с `abbr`
    (раздел «Свойства оружия»), по порядку раздела; расшифровка — в подсказке и в легенде страницы."""
    return {rid: rec["abbr"] for rid, rec in r.records.items() if r.file[rid] == "equipment" and rec.get("abbr")}


def legend(r):
    return [{"abbr": a, "title": t} for t, a in property_abbrs(r).items()]


def tip(r, rid):
    """Подсказка к записи: навык, инструмент, язык, свойство, вещь — текст целиком; нет записи — пусто."""
    rec = r.records.get(rid)
    if rec is None:
        return ""
    ref = r.file[rid]
    if ref == "skills":
        return _clip(rec.get("text"))
    if ref == "languages":
        if rec.get("speakers"):
            # письменность — только у записи с ней (2014); в книге 2024 письменностей нет
            script = " Письменность: %s." % rec["script"] if rec.get("script") else ""
            return "%s. На нём говорят: %s.%s" % (rec.get("category", "Язык"), rec["speakers"], script)
        return _clip(rec.get("text"))
    if ref == "tools":
        return _tool_tip(r, rec, rid)
    if ref == "equipment":
        return item(r, rid)["tip"]
    if ref == "magic-items":
        # как строка снаряжения листа, но без ссылок на `dm`: разновидность — с текстом основы
        return _clip(magic_item_text(rec, r.records.get, with_base=True))
    return _clip(rec.get("text") or "")


def brief(r, rid, limit=BRIEF_LIMIT):
    """
    Одна строка о записи: заклинание — круг (или «заговор»), школа подписью перечня `form.schools` и текст; прочее —
    подсказка (`tip`); в одну строку, не длиннее `limit` — вариант выбора в чате (`dm char levelup --options`,
    BRIEF_LIMIT); None — целиком (заклинание свитка или татуировки в подсказке вещи страницы). Нет записи — пусто.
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
    return _clip(" ".join(line.split()), limit)


def price(rec):
    """Цена и вес записи вещи для подсказки: «10 зм, 6 фнт» — точка у веса снята (её ставит подсказка), вес «—» книги
    не пишется; нет ни того, ни другого — пусто."""
    return ", ".join(x for x in (table_cell(rec, "price"), table_cell(rec, "weight")) if x).rstrip(".")


def line(r, rid, of=None, rec=None):
    """
    Строка вещи `rid` словами — столбец окна «Добавить вещь» и строка под названием окна «Экипировка»: снаряжение —
    строка таблицы книги (`_row_line`: «1к8 рубящий · универсальное (1к10)»), магический предмет —
    его КД, если даёт (плашка `item`), вид, редкость и настройка (`gearrow.magic_words`), на основе `of` — строка основы
    впереди («КД 18 · Сил 15 · Скрытность: помеха · КД +1 · Доспех (латный), очень редкий, требуется настройка»),
    инструмент — группа; прочее — пусто. `rec` — своя запись вещи листа (`itemrecord.own_record`, годная): строка
    таблицы по ней, как у снаряжения.
    """
    if rec is not None:
        return _row_line(r, rec)
    rec = r.records.get(rid) or {}
    if r.file.get(rid) == "magic-items":
        bare = bool(r.build(rid).get("armor_no_drawbacks"))
        base = _row_line(r, r.records[of], bare) if of in r.records else ""
        return " · ".join(x for x in (base, item(r, rid)["short"], magic_words(rec)) if x)
    return rec.get("category") or "" if r.file.get(rid) == "tools" else _row_line(r, rec)


def focus_words(rec):
    """
    Фокусировка «как …» своей записи вещи листа или добавки к записи готовой (`build.focus.as`) словами плашки окна:
    «фокусировка как Священный символ»; нет — пусто. Своё кольцо без чисел иначе было бы без плашки.
    """
    like = (((rec or {}).get("build") or {}).get("focus") or {}).get("as")
    return "фокусировка как %s" % like if like else ""


def _row_line(r, rec, no_drawbacks=False):
    """Строка таблицы книги по записи `rec` через « · », свойства — со строчной: они не первые (`gearrow.row_parts`)."""
    return " · ".join(v[:1].lower() + v[1:] if k == "properties" else v
                      for k, v in row_parts(rec, r.records.get, no_drawbacks).items())


def item(r, rid, no_drawbacks=False, rec=None):
    """{short, tip} вещи: оружие, доспех, набор, прочее снаряжение, инструмент или магический предмет.
    `no_drawbacks` — доспех как основа вещи без его недостатков (`armor_no_drawbacks`: «Мифрильный доспех»): без
    требования Силы и помехи Скрытности. Числа — из сборки с основой (`Refs.build`: «Мантия архимага (белая)» — КД
    и бонус к заклинаниям «Мантии архимага»). `rec` — своя запись вещи листа (`itemrecord.own_record`, годная): числа —
    её сборка. Текст подсказки — целиком: и в списках страницы, и в окне «Добавить вещь» (`catalog.texts`)."""
    b = (rec.get("build") or {}) if rec is not None else r.build(rid)
    rec = rec if rec is not None else r.records.get(rid) or {}
    cost = price(rec)
    # плашка `short` и подсказка — свой вид из чисел `build`; требование Силы и Скрытность
    # доспеха — строкой таблицы книги (`gearrow`)
    line = gear_row(rec, r.records.get)
    if b.get("weapon"):
        w = b["weapon"]
        d = w.get("damage")
        short = ("%s %s" % (d["dice"], kind_short(r.records.get, d["type"]))) if d else "без урона"
        if w.get("versatile"):
            short += " (%s)" % w["versatile"]
        if w.get("range"):
            short += " · " + weapon_range(r, w["range"])
        properties = property_abbrs(r)
        own = [properties[p] for p in w.get("properties") or [] if p in properties]
        if own:
            short += " · " + " ".join(own)
        lines = [rec.get("category", "Оружие") + "."]
        if d:
            lines.append("Урон: %s%s." % (part(r.records.get, d),
                                           "; двумя руками %s" % w["versatile"] if w.get("versatile") else ""))
        if w.get("range"):
            lines.append("Дистанция: %s." % weapon_range(r, w["range"]))
        if w.get("shots"):
            form = r.records.get(FORM)
            lines.append("%s: %s." % (form["notes"]["shots"][0], shots_words(w["shots"], form)))
        for p in w.get("properties") or []:
            lines.append("%s (%s) — %s" % (p, properties.get(p, ""), _first_sentence((r.records.get(p) or {}).get("text"))))
        if rec.get("text"):
            lines.append(rec["text"])
        if cost:
            lines.append(cost + ".")
        return {"short": short, "tip": "\n".join(lines)}
    # У категории доспеха («Лёгкий доспех») в ac только правило Ловкости — это не вещь.
    if b.get("ac") and ("base" in b["ac"] or "bonus" in b["ac"]):
        ac = b["ac"]
        if "bonus" in ac:
            short = "КД +%d" % ac["bonus"]
        else:
            cat = r.build(rec.get("category")).get("ac") or {}
            short = "КД %d" % ac["base"]
            if cat.get("abilities"):
                short += "+Лов" + (" (макс. %d)" % cat["max"] if "max" in cat else "")
        if b.get("strength") and not no_drawbacks:
            short += " · Сил %d" % b["strength"]
        if b.get("stealth") and not no_drawbacks:
            short += " · помеха Скр."
        if r.file.get(rid) == "magic-items":
            # «Кольцо защиты», «Доспех, +1»: плашка — КД, подсказка — как у прочих магических
            return {"short": short, "tip": _magic_tip(r, rid, cost)}
        lines = [rec.get("category", "Доспех") + ".", "КД: %s." % short.split(" · ")[0][3:]]
        if "strength" in line and not no_drawbacks:
            lines.append("Требование: %s — иначе скорость −10 фт." % line["strength"])
        if "stealth" in line and not no_drawbacks:
            lines.append("Скрытность: %s." % line["stealth"].lower())
        if cost:
            lines.append(cost + ".")
        return {"short": short, "tip": "\n".join(lines)}
    if kit_contents(r, rid):
        return {"short": "набор", "tip": "\n".join(x for x in (rec.get("text"), cost and cost + ".") if x)}
    if r.file.get(rid) == "magic-items":
        return {"short": "", "tip": _magic_tip(r, rid, cost)}
    if r.file.get(rid) == "tools":
        return {"short": "", "tip": "\n".join(x for x in (tip(r, rid), cost and cost + ".") if x)}
    # прочее снаряжение: текст записи, если есть (вещи приключений, «Снегоступы (IDRF)»), и цена с весом
    return {"short": "", "tip": "\n".join(x for x in (_clip(rec.get("text")), cost and cost + ".") if x)}


def _magic_tip(r, rid, cost):
    """Подсказка магического предмета: текст предмета (вид, редкость, настройка) и цена с весом — у того, что книга
    продаёт товаром («Зелье лечения (обычное)»)."""
    return "\n".join(x for x in (tip(r, rid), cost and cost + ".") if x)


def _tool_tip(r, rec, rid):
    """Подсказка инструмента: свой текст; без своего — текст его группы («Лютня» — «Музыкальные инструменты»,
    «Карты» — «Игровой набор»), с названием группы, если текст начинается не с него."""
    own = rec.get("text") or rec.get("special") or ""
    group = rec.get("category")
    if own or group not in r.records or group == rid:
        return _clip(own)
    text = _clip(r.records[group].get("text"))
    return text if text.startswith(group) else "\n".join(x for x in (group + ".", text) if x)


def contents(r, c):
    """
    Вариант стартового снаряжения: `items` — плашками [{id, name, count, short, tip}], `coins` — монеты строками листа
    (`refs.sheet_coins`). Набор снаряжения (`slots.kit_contents` — та же раскладка, что кладёт его в лист) — плашкой
    «набор» с подсказкой-ценой и его вещами плашками (`items`: каждая со своей подсказкой, число — состав × число
    наборов). Подсказка набора в окне «Добавить вещь» (`item`) — текст записи и цена: там набор покупают целиком, а вещи
    — после покупки в списке.
    """
    out = []
    for ref in ("equipment", "tools"):
        for rid, n in (c.get(ref) or {}).items():
            parts = kit_contents(r, rid, n)
            if parts:
                cost = price(r.records.get(rid) or {})
                out.append({"id": rid, "name": rid, "count": n, "short": "набор", "tip": cost and cost + ".",
                            "items": [dict(item(r, x), id=x, name=x, count=k) for x, k in parts]})
                continue
            out.append(dict(item(r, rid), id=rid, name=rid, count=n))
    for it in c.get("items") or []:
        out.append({"id": None, "name": it["name"], "count": it.get("count", 1), "short": "",
                    "tip": it.get("text", "")})
    for ch in c.get("choices") or []:
        # Сколько выбрать — уже в заголовке выбора («Два воинских оружия»). `same_as` — взятое тем выбором записи
        # (купец: ремесленные инструменты владения), второй раз не спрашивается; взято там другое (язык) — на выбор.
        out.append({"id": None, "name": ch.get("title") or "на выбор", "count": 1,
                    "short": "взятые во владение, иначе на выбор" if ch.get("same_as") else "на выбор", "tip": ""})
    return {"items": out, "coins": sheet_coins(c.get("coins") or {}, r.field(r.by_code(COINS), "coins"))}
