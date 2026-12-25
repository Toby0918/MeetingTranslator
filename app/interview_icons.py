"""Small, resolution-aware line icons and controls for the dark interview view."""

import tkinter as tk
from tkinter import font

from interview_motion import Tween, blend
from PIL import Image, ImageDraw, ImageTk

MINT = "#99f4dd"
PALE = "#c0cfe1"


def artwork(kind, size, color=MINT, level=0):
    im = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(im)

    def line(*points, thick=1.8):
        pts = [(round(x * 4), round(y * 4)) for x, y in zip(points[::2], points[1::2])]
        width = round(thick * 4)
        d.line(pts, fill=color, width=width, joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = (width - 1) / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    if kind == "logo":
        for i, h in enumerate([5, 15, 21, 10, 17, 5]):
            line(2 + 4 * i, 12 - h / 2, 2 + 4 * i, 12 + h / 2, thick=2.3)
    elif kind == "wave":
        for i, h in enumerate((5, 13, 20, 10, 7, 16, 10, 5)):
            v = 1 + (h - 1) * (0.23 + level * 0.77)
            line(1.5 + 3 * i, 12 - v / 2, 1.5 + 3 * i, 12 + v / 2, thick=1.9)
    elif kind == "dot":
        d.ellipse((9, 9, 87, 87), fill="#21443f" if color == MINT else "#344252")
        d.ellipse((29, 29, 67, 67), fill=color)
    elif kind == "head":
        d.arc((10, 10, 86, 86), 180, 360, fill=color, width=8)
        for x in (10, 63):
            d.rounded_rectangle((x, 46, x + 23, 83), radius=6, outline=color, width=7)
    elif kind == "spark":
        line(
            10,
            3,
            12.6,
            10,
            20,
            13,
            12.6,
            15.8,
            10,
            22,
            7.4,
            15.8,
            1,
            13,
            7.4,
            10,
            10,
            3,
        )
        line(19, 1, 19, 7)
        line(16, 4, 22, 4)
    elif kind == "book":
        line(
            12,
            6,
            7,
            4.5,
            2,
            5,
            2,
            19,
            7,
            18.5,
            12,
            20,
            17,
            18.5,
            22,
            19,
            22,
            5,
            17,
            4.5,
            12,
            6,
            12,
            20,
        )
    elif kind == "lock":
        d.arc((26, 6, 70, 55), 180, 360, fill=color, width=7)
        line(7.3, 7, 7.3, 10)
        line(16.6, 7, 16.6, 10)
        d.rounded_rectangle((17, 37, 79, 87), radius=8, outline=color, width=7)
        line(12, 13.5, 12, 17)
    elif kind == "pause":
        line(8, 5, 8, 19, thick=2.5)
        line(16, 5, 16, 19, thick=2.5)
    elif kind == "play":
        line(6, 4, 20, 12, 6, 20, 6, 4)
    elif kind == "cue":
        d.rounded_rectangle((6, 13, 90, 82), radius=9, outline=color, width=7)
        line(7, 9, 17, 9)
        line(9, 14, 15, 14)
    elif kind == "settings":
        for x, y in [(7, 6), (16, 12), (10, 18)]:
            line(2, y, x - 2, y)
            line(x + 2, y, 22, y)
            d.ellipse(
                (x * 4 - 9, y * 4 - 9, x * 4 + 9, y * 4 + 9), outline=color, width=6
            )
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS))


def symbol(parent, kind, size, color=MINT):
    obj = tk.Label(parent, bg=parent["bg"], bd=0, padx=0, pady=0)
    obj.art = artwork(kind, size, color)
    obj.configure(image=obj.art)
    return obj


class Action(tk.Canvas):
    def __init__(self, parent, title, command, scale, primary=False, icon=None):
        self.scale = scale
        self.primary = primary
        self.title = title
        self.command = command
        self.hover = False
        self.icon = icon
        self.disabled = False
        super().__init__(
            parent,
            highlightthickness=0,
            bg=parent["bg"],
            bd=0,
            takefocus=True,
            cursor="hand2",
        )
        self.face = font.Font(
            self,
            family="Microsoft YaHei UI",
            size=10,
            weight="bold" if primary else "normal",
        )
        self.transition = Tween(self)
        self.fill_level = 0.0
        self.bind("<Enter>", lambda _: self.highlight(True))
        self.bind("<Leave>", lambda _: self.highlight(False))
        for ev in ("<Return>", "<space>", "<ButtonRelease-1>"):
            self.bind(ev, lambda _: self.invoke())
        self.bind("<FocusIn>", lambda _: self.highlight(True))
        self.bind("<FocusOut>", lambda _: self.highlight(False))
        self.draw()

    def invoke(self):
        if not self.disabled and self.command:
            self.command()

    def configure(self, **kw):
        self.command = kw.pop("command", self.command)
        self.title = kw.pop("text", self.title)
        if "state" in kw:
            self.disabled = kw.pop("state") == "disabled"
        if kw:
            super().configure(**kw)
        self.draw()

    def highlight(self, on):
        if self.hover == on:
            return
        self.hover = on
        first = self.fill_level

        def paint(t):
            self.fill_level = first + (float(on) - first) * t
            self.itemconfigure(self.fill, fill=self.background())

        self.transition.run(130 if on else 170, paint)

    def background(self):
        a, b = ("#203c40", "#28524d") if self.primary else ("#243246", "#354760")
        return blend(a, b, self.fill_level)

    def draw(self):
        s = self.scale
        pad = round(11 * s)
        gap = round(24 * s) if self.icon else 0
        w = self.face.measure(self.title) + pad * 2 + gap
        h = max(self.face.metrics("linespace") + round(9 * s), round(35 * s))
        super().configure(width=w, height=h)
        self.delete("all")
        fg = "#6c8198" if self.disabled else MINT if self.primary else "#eff5ff"
        r = min(round(10 * s), h // 2, w // 2)
        self.fill = self.create_polygon(
            r,
            0,
            w - r,
            0,
            w,
            0,
            w,
            r,
            w,
            h - r,
            w,
            h,
            w - r,
            h,
            r,
            h,
            0,
            h,
            0,
            h - r,
            0,
            r,
            0,
            0,
            smooth=True,
            splinesteps=24,
            fill=self.background(),
            outline="",
        )
        if self.icon:
            self.art = artwork(self.icon, round(18 * s), fg)
            self.create_image(pad + round(9 * s), h // 2, image=self.art)
        self.create_text(
            pad + gap, h // 2, text=self.title, font=self.face, fill=fg, anchor="w"
        )
