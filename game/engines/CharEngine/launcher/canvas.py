"""
Холст окна-лаунчера: картинки набора под масштаб экрана, надписи с тенью и кнопки из картинок.

Места и размеры — в логических точках `layout.py`; холст умножает их на масштаб набора.
"""
import tkinter as tk
from tkinter import font as tkfont

from . import layout

def hex_color(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


IVORY = hex_color(layout.IVORY)
MUTED = hex_color(layout.MUTED)
SHADOW = "#000000"


class Scene:
    """Холст размером окна: картинки из `art_dir/<scale>/`, точки раскладки × `scale` / 100."""

    def __init__(self, root, art_dir, scale):
        self.k = scale / 100
        self.folder = art_dir / str(scale)
        self.images = {}            # PhotoImage живёт, пока на него есть ссылка
        self.fonts = {}
        self.families = None        # шрифты системы: читаются при первом шрифте
        w, h = layout.WINDOW
        self.canvas = tk.Canvas(root, width=self.p(w), height=self.p(h), highlightthickness=0, borderwidth=0)
        self.canvas.pack()

    def p(self, v):
        return round(v * self.k)

    def image(self, name):
        if name not in self.images:
            self.images[name] = tk.PhotoImage(master=self.canvas, file=str(self.folder / f"{name}.png"))
        return self.images[name]

    def font(self, px, family=layout.FONT):
        """
        Шрифт высотой `px` логических точек (в пикселях экрана — × масштаб): первый из списка `family`, что есть
        в системе (`layout.pick_family`).
        """
        if (family, px) not in self.fonts:
            if self.families is None:
                self.families = set(tkfont.families(self.canvas))
            name = layout.pick_family(family, self.families)
            self.fonts[family, px] = tkfont.Font(root=self.canvas, family=name, size=-self.p(px))
        return self.fonts[family, px]

    def measure(self, text, family=layout.FONT):
        """Функция px → ширина `text` в логических точках (её ждёт `layout.main_label`)."""
        return lambda px: self.font(px, family).measure(text) / self.k

    def picture(self, name, x, y, tags=()):
        return self.canvas.create_image(self.p(x), self.p(y), image=self.image(name), anchor="nw", tags=tags)

    def text(self, x, y, text, px, fill=IVORY, anchor="w", tags=(), width=0, family=layout.FONT, justify="left"):
        """Надпись с тенью; `width` — перенос по ширине, `justify` — выключка строк. Возвращает (тень, надпись)."""
        off = max(round(1.5 * self.k), 1)
        opts = dict(text=text, font=self.font(px, family), anchor=anchor, justify=justify, tags=tags)
        if width:
            opts["width"] = self.p(width)
        shadow = self.canvas.create_text(self.p(x) + off, self.p(y) + off, fill=SHADOW, **opts)
        return shadow, self.canvas.create_text(self.p(x), self.p(y), fill=fill, **opts)

    def set_text(self, items, text=None, fill=None):
        if text is not None:
            for item in items:
                self.canvas.itemconfigure(item, text=text)
        if fill is not None:
            self.canvas.itemconfigure(items[1], fill=fill)

    def fit_text(self, items, text, height):
        """Надпись `text` высотой не больше `height` точек: не входит — хвост отрезается, в конце «…»."""
        shown = text
        while True:
            self.set_text(items, text=shown)
            box = self.canvas.bbox(items[1])
            if not box or box[3] - box[1] <= self.p(height) or len(shown) < 2:
                return
            shown = shown[:len(shown) * 9 // 10 - 1].rstrip() + "…"


class ArtButton:
    """
    Кнопка из картинок: рамка `frame` в видах `layout.BUTTON_STATES` (обычный, под мышью, неактивный), иконка,
    подпись с тенью, вторая иконка `mark` (стрелка списка). Без рамки — одна иконка. Срабатывает, когда кнопку
    мыши отпустили над ней.
    """

    def __init__(self, scene, place, command, frame=None, icon=None, icon_at=None, label=None, label_at=None,
                 px=layout.TEXT_PX, mark=None, mark_at=None):
        self.scene = scene
        self.command = command
        self.frame = frame
        self.tag = f"button{id(self)}"
        self.enabled = True
        self.hover = False
        self.pressed = False
        self.frame_item = scene.picture(frame, place.x, place.y, self.tag) if frame else None
        self.icon_item = scene.picture(icon, *(icon_at or place[:2]), self.tag) if icon else None
        if mark:
            scene.picture(mark, *mark_at, self.tag)
        self.label = scene.text(*label_at, label, px, tags=self.tag) if label else None
        c = scene.canvas
        c.tag_bind(self.tag, "<Enter>", lambda e: self.set_hover(True))
        c.tag_bind(self.tag, "<Leave>", lambda e: self.set_hover(False))
        c.tag_bind(self.tag, "<ButtonPress-1>", self.press)
        c.tag_bind(self.tag, "<ButtonRelease-1>", self.release)

    def set_hover(self, on):
        self.hover = on
        self.look()

    def press(self, event):
        if self.enabled and not self.pressed:
            self.pressed = True
            self.shift(1)

    def release(self, event):
        if not self.pressed:
            return
        self.unpress()
        x1, y1, x2, y2 = self.scene.canvas.bbox(self.tag)
        if self.enabled and x1 <= event.x <= x2 and y1 <= event.y <= y2:
            self.command()

    def unpress(self):
        if self.pressed:
            self.pressed = False
            self.shift(-1)

    def shift(self, sign):
        d = sign * max(self.scene.p(1), 1)
        self.scene.canvas.move(self.tag, d, d)

    def look(self):
        c = self.scene.canvas
        if self.frame_item:
            state = "_off" if not self.enabled else "_hover" if self.hover else ""
            c.itemconfigure(self.frame_item, image=self.scene.image(self.frame + state))
        if self.label:
            self.scene.set_text(self.label, fill=IVORY if self.enabled else MUTED)
        c.configure(cursor="hand2" if self.hover and self.enabled else "")

    def set_enabled(self, on):
        if on != self.enabled:
            self.enabled = on
            if not on:
                self.unpress()
            self.look()

    def set_label(self, text):
        self.scene.set_text(self.label, text=text)

    def relabel(self, text, px, icon_x, text_x):
        """Другая подпись своим размером: иконка и подпись встают на новые места по горизонтали."""
        c, s = self.scene.canvas, self.scene
        shift = max(s.p(1), 1) if self.pressed else 0     # нажатая кнопка сдвинута: места считаем от несдвинутой
        shadow, label = self.label
        dx = s.p(text_x) + shift - c.coords(label)[0]
        for item in (shadow, label):
            c.itemconfigure(item, text=text, font=s.font(px))
            c.move(item, dx, 0)
        c.move(self.icon_item, s.p(icon_x) + shift - c.coords(self.icon_item)[0], 0)
