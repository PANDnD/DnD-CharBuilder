"""
Раскладка окна-лаунчера в логических точках (масштаб экрана 100 %): места, размеры картинок, шрифты.

Картинки под каждый масштаб из `SCALES` лежат готовыми в `art/<масштаб>/` — их собирает скрипт
разработки `build_art.py` по этой же таблице. Окно берёт ближайший масштаб и умножает на него всё
отсюда: tkinter картинки сам не масштабирует.
"""
from typing import NamedTuple

SCALES = (100, 125, 150, 200)


class Place(NamedTuple):
    x: int
    y: int
    w: int
    h: int


WINDOW = (490, 266)
LOGO = Place(26, 23, 170, 170)
BAND = Place(226, 22, 258, 34)      # тёмная полоса под строкой сервера и «Стоп»
STATUS_DOT = Place(252, 34, 10, 10)
STATUS_TEXT = 268                   # левый край «Сервер: …»; по высоте — середина полосы
STATUS_COLORS = {"running": (130, 210, 115), "stopped": (238, 84, 62), "other": (236, 160, 70)}
STOP = Place(398, 27, 72, 24)       # «Стоп» — в той же полосе справа
GRID = {                            # кнопка: место; две колонки, два ряда
    "levelup": Place(244, 64, 112, 40),
    "folder": Place(360, 64, 112, 40),
    "github": Place(244, 110, 112, 40),
    "zip": Place(360, 110, 112, 40),
}
LABELS = {
    "levelup": "Повышение\nуровня",
    "folder": "Папка\nс героями",
    "github": "Обновить\nиз GitHub",
    "zip": "Обновить\nиз ZIP…",
    "stop": "Стоп",
    "main": "Запустить конструктор",
}
NEW_VERSION_MARK = "● "             # перед «Обновить из GitHub», когда на GitHub версия новее
MESSAGE = Place(244, 158, 228, 28)  # строка последнего сообщения: ход обновления, ошибки, «Отменено»
MAIN = Place(120, 194, 250, 58)     # «Запустить конструктор»
SETTINGS = Place(22, 208, 20, 20)   # шестерёнка
VERSION = (436, 247)                # правый край строки версии

CAPTION = (36, 25, 18)              # тёмно-коричневый: заголовок окна (Windows 11) и углы рамки фона
IVORY = (236, 223, 196)             # подписи, текст заголовка, белое логотипа

FONT = "Georgia"
TEXT_PX = 12                        # подписи кнопок, строка сервера: обычный размер текста Windows
MAIN_PX = 16                        # «Запустить конструктор»
SMALL_PX = 10                       # версия, строка сообщения

GRID_ICON = 16                      # иконка в кнопке сетки: отступ слева, затем текст
GRID_ICON_X = 9
GRID_TEXT_X = 30
STOP_ICON = 10
STOP_ICON_X = 12
STOP_TEXT_X = 27
MAIN_ICON = 20                      # иконка и текст большой кнопки — одной группой по центру
MAIN_GAP = 8
MAIN_PAD = 22                       # поля большой кнопки, в которые текст не заходит
MAIN_MIN_PX = 11

BUTTON_STATES = ("", "_hover", "_off")
SCREEN_MARGIN = (40, 120)           # окно с заголовком и панелью задач должно влезть в экран


def pick_scale(dpi, screen):
    """Масштаб набора картинок: ближайший к `dpi` (96 = 100 %), но такой, чтобы окно влезло в экран `screen`."""
    want = dpi / 96 * 100
    fits = [s for s in SCALES if all(WINDOW[i] * s / 100 <= screen[i] - SCREEN_MARGIN[i] for i in (0, 1))]
    return min(fits or SCALES[:1], key=lambda s: abs(s - want))


def main_label(measure):
    """
    Надпись большой кнопки: (размер шрифта в точках, x иконки, x текста). `measure(px)` — ширина надписи
    шрифтом `px` в логических точках. Иконка и текст стоят одной группой по центру; не влезает — шрифт меньше.
    """
    room = MAIN.w - 2 * MAIN_PAD - MAIN_ICON - MAIN_GAP
    px = MAIN_PX
    while px > MAIN_MIN_PX and measure(px) > room:
        px -= 1
    group = MAIN_ICON + MAIN_GAP + measure(px)
    icon_x = MAIN.x + (MAIN.w - group) / 2
    return px, icon_x, icon_x + MAIN_ICON + MAIN_GAP


def art():
    """Картинки окна: {имя файла без .png: (исходник, ширина, высота)} в логических точках."""
    items = {"background": ("background", *WINDOW), "logo": ("logo", LOGO.w, LOGO.h),
             "band": ("band", BAND.w, BAND.h)}
    for name in STATUS_COLORS:
        items[f"dot_{name}"] = (f"dot_{name}", STATUS_DOT.w, STATUS_DOT.h)
    for state in BUTTON_STATES:
        items[f"button{state}"] = (f"button{state}", GRID["levelup"].w, GRID["levelup"].h)
        items[f"button_small{state}"] = (f"button{state}", STOP.w, STOP.h)
        items[f"button_main{state}"] = (f"button_main{state}", MAIN.w, MAIN.h)
    for name in GRID:
        items[f"icon_{name}"] = (f"icon_{name}", GRID_ICON, GRID_ICON)
    items["icon_stop"] = ("icon_stop", STOP_ICON, STOP_ICON)
    items["icon_play"] = ("icon_play", MAIN_ICON, MAIN_ICON)
    items["icon_settings"] = ("icon_settings", SETTINGS.w, SETTINGS.h)
    return items
