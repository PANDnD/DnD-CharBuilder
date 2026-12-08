# -*- coding: utf-8 -*-
"""
Число штук строки снаряжения листа: сколько вещей в строке (поле `count`, у одной штуки его нет), название строки,
вещь строки (запись и число), строка словами для модели («Кинжал [3 шт.]»), число правки стопки. Одно место знания о том, как число
хранится в строке, — правило стопки (`slots`), сервер и движок берут его отсюда. Лист старой формы — число хвостом
названия «Кинжал ×3» — переводит `slots.convert`; строки, которые перевод не взял, называет `old_rows`. Форма списка
вещей во вводе (`rows`, отказ `ItemsError`) — тоже здесь: её сверяют сервер конструктора и движок.
"""
import json
import re

TAIL = re.compile(r' ×(\d+)$')      # хвост числа во вводе и в названии строки старой формы: «Кинжал ×3»
WORDS_TAIL = re.compile(r' \[(\d+) шт\.\]$')    # хвост числа вида модели (`count_words`) во вводе: «Кинжал [3 шт.]»


def typed_count(text):
    """
    (название, сколько) из названия, которое ввели с хвостом числа: «Кинжал ×3» и «Кинжал [3 шт.]» (вид модели,
    `item_words`) → («Кинжал», 3); без хвоста — (текст, 1). Ввод команды и поля страницы и название строки старой
    формы, а не строка листа: у строки — `title_` и `count_of`.
    """
    text = str(text or '').strip()
    m = TAIL.search(text) or WORDS_TAIL.search(text)
    return (text[:m.start()], int(m.group(1))) if m else (text, 1)


def tail_words(text):
    """
    Начало отказа вводу с хвостом числа (`typed_count`) — одно у движка и конструктора: «Кинжал ×2»: число — не часть
    названия. Что делать — дописывает вызывающий.
    """
    return '«%s»: число — не часть названия' % str(text or '').strip()


def _good_count(value):
    """Число штук строки годное: целое (не `bool`) больше одного — у одной штуки поля нет."""
    return type(value) is int and value > 1


def count_of(x):
    """
    Сколько штук в строке снаряжения листа `x`: поле `count`; нет его — одна. Негодное (не целое, меньше двух) — тоже
    одна: читают сборка и бой, им не отказывать; правку вещей такой лист не пускает (`old_rows`).
    """
    n = x.get('count')
    return n if _good_count(n) else 1


def with_count(x, name, n):
    """
    Копия строки снаряжения `x` под названием `name` (ключ строки, без числа) с `n` штуками — единственный писатель
    числа в строку: «Кинжал» и 3 → `name` «Кинжал», `count` 3; одна — без поля. Название и число — первыми ключами,
    как у строк листа. Название с хвостом числа («Кинжал ×3», «Кинжал [3 шт.]» — `typed_count`) — отказ `StackError`:
    число идёт полем, а не в названии.
    """
    if typed_count(name)[0] != name.strip():
        raise StackError('название с числом «%s»: число вещей — отдельно, не в названии' % name)
    rest = {k: v for k, v in x.items() if k not in ('name', 'count')}
    return dict({'name': name}, **({'count': n} if n != 1 else {}), **rest)


def count_words(n):
    """Хвост числа `n` штук вида модели: « [3 шт.]»; одна — пусто (`item_words`)."""
    return ' [%d шт.]' % n if n != 1 else ''


def item_words(x):
    """
    Строка снаряжения `x` словами для модели — ответы движка и сообщения конструктора, которые строит Python: название
    и число из поля, «Кинжал [3 шт.]», одна — названием. Лист игрока показывает строку своим видом (`itemTitle`
    стола: «Кинжал ×3») — это другое решение игрока, не копия этого правила.
    """
    return title_(x) + count_words(count_of(x))


def title_(x):
    """
    Название вещи листа — ключ строки, без числа: им сборка называет надетое (`build()['worn']`), по нему
    обновление ставит отметки «надето»; строку атаки — вещью (`slots.attack_groups`).
    """
    return str(x.get('name') or '').strip()


def sheet_item(x):
    """
    Вещь снаряжения листа → (id записи, сколько): по ссылке `ref.id`, без неё — по названию. Записи может и не быть —
    тогда id это название.
    """
    return (x.get('ref') or {}).get('id') or title_(x), count_of(x)


def old_rows(items):
    """
    Строки снаряжения `items`, которые правка вещей не пускает: число хвостом названия («Кинжал ×3» — лист старой
    формы, перевод его не взял) и негодное поле `count` (не целое больше одного).
    """
    return [x for x in items or [] if TAIL.search(str(x.get('name') or '')) or ('count' in x and not _good_count(
        x['count']))]


def old_rows_words(bad):
    """
    Причина отказа правки вещей и сохранения листа со строками `bad` (`old_rows`) — одна у движка и конструктора:
    «в листе строка снаряжения с неверным числом: «Кинжал» (`count`: "3")».
    """
    return 'в листе %s снаряжения с неверным числом: %s' % ('строка' if len(bad) == 1 else 'строки', ', '.join(
        '«%s»%s' % (x.get('name'), ' (`count`: %s)' % json.dumps(x['count'], ensure_ascii=False) if 'count' in x
                    else '') for x in bad))


class ItemsError(ValueError):
    """
    Отказ списку вещей: не список, неизвестная операция, плохое число, отказ правила стопки — текстом для страницы и
    движка. Здесь, а не на сервере конструктора: форму списка (`rows`) сверяет и движок (`dm char new -`).
    """


def rows(value, what="items"):
    """
    Список вещей из тела запроса: None — нет его; список словарей с непустым названием `name` — он; иное — `ItemsError`
    (строка без названия роняла сборку ошибкой ключа, [П24-1]).
    """
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise ItemsError("%s — список вещей (строк листа), а не %s" % (what, type(value).__name__))
    nameless = [i + 1 for i, x in enumerate(value) if not isinstance(x.get('name'), str) or not x['name'].strip()]
    if nameless:
        raise ItemsError("%s — у строки вещи нет названия name: %s" % (what, ", ".join(map(str, nameless))))
    return value


class StackError(ValueError):
    """
    Отказ правила стопки: убрать больше, чем есть, вещи с таким названием нет, число правки — не целое больше нуля,
    название с числом. Здесь, а не в `slots`: его дают и `stack_count`, и `with_count`.
    """


def stack_count(value):
    """
    Сколько штук берёт правка стопки — одно правило для движка (`--count`) и страницы конструктора: нет значения —
    одну; целое больше нуля, числом или строкой. Иное — отказ. Вся строка — её числом.
    """
    if value is None:
        return 1
    text = str(value).strip()
    if isinstance(value, bool) or not text.isdigit() or int(text) < 1:
        raise StackError('«%s» — нужно число больше нуля' % value)
    return int(text)
