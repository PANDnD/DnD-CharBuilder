# -*- coding: utf-8 -*-
"""
Свои вещи листа в хоумбрю кампании (`reference/homebrew.json`, раздел «Вещи» — `SECTION`): чтобы своя вещь не
забылась, когда её уберут из листа (слово игрока 15.12.2026). Копируется только своя вещь — строка без ссылки на
справочник со своей записью (`itemrecord.own_record`); готовую вещь даёт справочник. Запись хоумбрю — своя запись строки
и её описание (`text`), в форме записи снаряжения, id — название вещи. Хоумбрю только дописывается: запись не правится
и не удаляется, изменённая или переименованная своя вещь ложится новой записью; то же название с другим содержимым или
название, занятое другой записью канона, — запись с номером («Топор дедушки №2»), строка листа своё название сохраняет
(слово игрока 18.12.2026). Без чтения и записи файлов: файл читает и пишет движок (`dmlib/homebrewitems`).
"""
import json
import re

from .itemrecord import RECORD, own_record
from .slots import own_name

FILE = 'homebrew.json'          # файл хоумбрю в справочнике кампании (`reference/`)
# хоумбрю кампании в снимке папки героя конструктора (`save.read_folder`, снимок сервера движка): путь от корня кампании
SNAPSHOT_PATH = 'reference/' + FILE
FILE_ID = 'homebrew'            # его `$id`
SECTION = 'items'               # раздел своих вещей
SECTION_TITLE = 'Вещи'
NUMBER = ' №%d'                 # номер записи с занятым названием: «Топор дедушки №2»


def own_items(refs, items):
    """
    Свои вещи строк снаряжения листа `items` по порядку строк: [(название, запись хоумбрю)] — своё название строки без
    пометки места (`slots.own_name` по справочникам `refs`: надетая — та же вещь), своя запись строки (`own_record`) и
    описание строки (`text`), если есть. Строки без своей записи и со ссылкой — мимо.
    """
    out = []
    for x in items or []:
        rec = own_record(x)
        if rec is not None:
            out.append((own_name(refs, x), {**rec, **({'text': x['text']} if x.get('text') else {})}))
    return out


def items_of(doc):
    """
    Записи раздела «Вещи» документа хоумбрю `doc` (разобранный JSON): {id: запись} как есть; раздела нет или путь
    `sections` → `SECTION` → `records` не объектами — {}. Одно место знания, где лежат вещи хоумбрю.
    """
    node = doc
    for key in ('sections', SECTION, 'records'):
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, dict) else {}


def kept_items(text):
    """
    Записи раздела «Вещи» хоумбрю из текста файла `text` (`SNAPSHOT_PATH` снимка): {id: запись}, только записи-объекты.
    Файл не JSON или не той формы — {}: вещи кампании окна конструктора — подсказка, героя они не держат.
    """
    try:
        doc = json.loads(text)
    except ValueError:
        return {}
    return {rid: rec for rid, rec in items_of(doc).items() if isinstance(rec, dict)}


def row_parts(rec):
    """
    Запись хоумбрю `rec` → строке листа своей вещи: (своя запись строки — запись без описания в форме, которую
    читатели строки прочтут (`itemrecord.own_record`), иначе None; описание `text` или None). Обратное `own_items`:
    вернуть вещь из хоумбрю (`dm char item --add "<вещь>" --ref "<запись хоумбрю>"`), вещи кампании окна конструктора.
    """
    own = {k: v for k, v in rec.items() if k != 'text'} if isinstance(rec, dict) else None
    text = rec.get('text') if isinstance(rec, dict) else None
    return (own if own is not None and own_record({RECORD: own}) is not None else None), (
        text if isinstance(text, str) else None)


def _numbered(name, rid):
    """`rid` — название `name` или оно с номером (`NUMBER`)."""
    return rid == name or re.fullmatch(re.escape(name) + r' №\d+', rid) is not None


def _free_id(name, used):
    """Первое id своей вещи `name`, которого нет в `used`: само название, затем с номером от 2."""
    if name not in used:
        return name
    n = 2
    while name + NUMBER % n in used:
        n += 1
    return name + NUMBER % n


def merge(doc, items, taken):
    """
    Хоумбрю `doc` (документ `homebrew.json` формы канона — проверяет читающий; None — файла нет) со своими вещами листа
    `items` (`own_items`) → (документ,
    [(название, id записи)] легших впервые). Вещь, чья запись уже есть под её названием или им с номером, — на месте;
    иначе новая запись под первым свободным id (`_free_id`): свободное — не id записи любого раздела хоумбрю и не
    `taken()` (id прочего канона кампании и справочников; зовётся, только когда нужна новая запись). Ничего нового —
    документ тот же объект.
    """
    out, placed, used = doc, [], None
    for name, rec in items:
        if any(_numbered(name, rid) and r == rec for rid, r in items_of(out).items()):
            continue
        if used is None:
            used = set(taken())
        if out is doc:
            out = _copy(doc)
        used |= {rid for s in out['sections'].values() for rid in (s.get('records') or {})}
        rid = _free_id(name, used)
        out['sections'].setdefault(SECTION, {'title': SECTION_TITLE, 'records': {}}).setdefault('records', {})[rid] = rec
        placed.append((name, rid))
    return out, placed


def _copy(doc):
    """Копия хоумбрю `doc` для дописывания: верх и разделы — свои объекты; нет файла — пустой документ `FILE_ID`."""
    out = dict(doc or {'$id': FILE_ID})
    out['sections'] = {sid: dict(s, records=dict(s.get('records') or {}))
                       for sid, s in (out.get('sections') or {}).items()}
    return out


def placed_words(placed):
    """
    Строка ответа о легших впервые своих вещах (`merge`): «своя вещь в хоумбрю кампании: «Топор», «Плащ» как «Плащ №2»»;
    ничего — None.
    """
    if not placed:
        return None
    return '%s в хоумбрю кампании: %s' % ('своя вещь' if len(placed) == 1 else 'свои вещи', ', '.join(
        '«%s»' % name + ('' if rid == name else ' как «%s»' % rid) for name, rid in placed))
