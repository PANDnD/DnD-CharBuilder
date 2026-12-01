# -*- coding: utf-8 -*-
"""
Может ли Tk этого Python показать окно по-русски. Зовут окно-лаунчер и окна установки и удаления: не может — окна не
открываются (лаунчер — сервер и браузер, установка — терминал).

На Linux Tk у Python от uv собран без Xft: он берёт только базовые шрифты X-сервера, а у многих (WSLg, система без
xfonts-base) базовый `fixed` — одна латиница, и русские подписи выходят пустыми. Отсутствующая буква меряется нулём.
"""
import tkinter.font as tkfont

LETTERS = 'ЖЯжя'
REASON = ('Tk этого Python не рисует кириллицу (на Linux — Tk от uv без Xft, а у X-сервера нет юникодных базовых '
          'шрифтов, например пакета xfonts-base): подписи окна вышли бы пустыми.')


def cyrillic_measured(measure):
    """Каждая буква `LETTERS` имеет ширину: `measure(текст)` — ширина текста шрифтом окна."""
    return all(measure(letter) > 0 for letter in LETTERS)


def draws_cyrillic(root):
    """Шрифт окон Tk (`TkDefaultFont`) у корня `root` рисует кириллицу."""
    return cyrillic_measured(tkfont.nametofont('TkDefaultFont', root=root).measure)
