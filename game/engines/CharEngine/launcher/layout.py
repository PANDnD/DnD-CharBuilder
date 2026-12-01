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
# Края: слева 22 (медальон, шестерёнка), справа 470 («Стоп», версия). Медальон по высоте — от верха полосы
# состояния до низа второй кнопки; сообщение и большая кнопка — по центру окна.
LOGO = Place(22, 22, 130, 130)
BAND = Place(178, 22, 306, 34)      # тёмная полоса под строкой состояния и «Стоп»
STATUS_DOT = Place(204, 34, 10, 10)
STATUS_TEXT = 220                   # левый край «Конструктор: …»; по высоте — середина полосы
STATUS_LABEL = "Конструктор:"
STATUS_WORDS = {"running": "запущен", "stopped": "не запущен", "foreign": "чужой", "taken": "порт занят"}
STATUS_COLORS = {"running": (130, 210, 115), "idle": (185, 169, 141), "other": (236, 160, 70)}
STATUS_HOLLOW = ("idle",)           # точка-кольцо: не запущен — обычное состояние, не сигнал
STOP = Place(398, 27, 72, 24)       # «Стоп» — в той же полосе справа
BUTTONS = {                         # кнопка: место; столбиком, по центру строки состояния (204…470)
    "levelup": Place(257, 62, 160, 40),
    "update": Place(257, 112, 160, 40),
}
LABELS = {
    "levelup": "Повышение уровня",
    "update": "Обновить",
    "stop": "Стоп",
    "main": "Запустить конструктор",
    "main_running": "Открыть конструктор",
}
NEW_VERSION_MARK = "● "             # перед «Обновить», когда на GitHub версия новее
MESSAGE_BAND = Place(30, 156, 430, 34)  # тёмная полоса под сообщением: видна, пока сообщение есть; две строки
MESSAGE = Place(45, 156, 400, 34)   # последнее сообщение по центру окна: ход обновления, ошибки, «Отменено»
MAIN = Place(120, 194, 250, 58)     # «Запустить конструктор»
SETTINGS = Place(22, 213, 20, 20)   # шестерёнка: по середине высоты большой кнопки
VERSION = (470, 223)                # версия в две строки: правый край и середина по высоте

CAPTION = (36, 25, 18)              # тёмно-коричневый: заголовок окна (Windows 11) и углы рамки фона
IVORY = (236, 223, 196)             # подписи, текст заголовка, белое логотипа
MUTED = (150, 135, 115)             # подпись неактивной кнопки
MESSAGE_COLOR = (224, 207, 174)
VERSION_COLOR = (190, 160, 120)

# Шрифт — первый из списка, что есть в системе (`pick_family`): первый — Windows и вид окна в `build_art.py`; дальше —
# macOS и Linux, где Georgia или Segoe UI нет.
FONT = ("Georgia", "DejaVu Serif", "Liberation Serif", "Noto Serif")    # подписи кнопок
PLAIN_FONT = ("Segoe UI", "Helvetica Neue", "DejaVu Sans", "Liberation Sans", "Noto Sans")  # мелкий текст без засечек
TEXT_PX = 12                        # подписи кнопок, строка состояния, сообщение: обычный размер текста Windows
MAIN_PX = 16                        # «Запустить конструктор»
SMALL_PX = 10                       # версия

BUTTON_ICON = 16                    # иконка в кнопке столбика: отступ слева, затем текст
BUTTON_ICON_X = 10
BUTTON_TEXT_X = 31
CARET = 10                          # стрелка «откроется список» у правого края кнопки «Обновить»
CARET_RIGHT = 13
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


def pick_family(names, available):
    """Первый шрифт из `names`, который есть среди `available`; нет ни одного — первый (Tk подставит похожий)."""
    return next((n for n in names if n in available), names[0])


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
             "band": ("band", BAND.w, BAND.h), "band_message": ("band_message", MESSAGE_BAND.w, MESSAGE_BAND.h)}
    for name in STATUS_COLORS:
        items[f"dot_{name}"] = (f"dot_{name}", STATUS_DOT.w, STATUS_DOT.h)
    for state in BUTTON_STATES:
        items[f"button{state}"] = (f"button{state}", BUTTONS["levelup"].w, BUTTONS["levelup"].h)
        items[f"button_small{state}"] = (f"button{state}", STOP.w, STOP.h)
        items[f"button_main{state}"] = (f"button_main{state}", MAIN.w, MAIN.h)
    for name in BUTTONS:
        items[f"icon_{name}"] = (f"icon_{name}", BUTTON_ICON, BUTTON_ICON)
    items["icon_caret"] = ("icon_caret", CARET, CARET)
    items["icon_stop"] = ("icon_stop", STOP_ICON, STOP_ICON)
    items["icon_play"] = ("icon_play", MAIN_ICON, MAIN_ICON)
    items["icon_settings"] = ("icon_settings", SETTINGS.w, SETTINGS.h)
    return items
