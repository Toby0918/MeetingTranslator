"""Optional top-centred practice window. No separate capture or inference."""

import re
import tkinter as tk
from tkinter import font

from interview_motion import Tween


def sections(body):
    """Prefer one sentence at a time and break long lines at a clause."""
    pages = []
    text = body.split("【", 1)[0].strip()
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n+", text):
        words = sentence.split()
        while len(words) > 15:
            n = next(
                (
                    i
                    for i in range(14, 6, -1)
                    if words[i - 1].endswith((",", ";"))
                    or words[i].lower()
                    in {"and", "but", "so", "because", "when", "then", "which", "that"}
                ),
                12,
            )
            pages.append(" ".join(words[:n]))
            words = words[n:]
        if words:
            pages.append(" ".join(words))
    return pages or ["Ready."]


class TopCue:
    def __init__(self, root, scale):
        self.root = root
        self.scale = scale
        self.win = None
        self.timer = None
        self.auto = tk.BooleanVar(value=False)
        self.pages = ["Ready."]
        self.index = 0
        self.topic = "等待提问"
        self.current = ""
        self.size = 20
        self.play = False
        self.zh = ""
        self.include_zh = True
        self.fade = Tween(root)
        self.zh_fade = Tween(root)
        self._drawn = None

    def show(self):
        if self.win:
            self.win.deiconify()
            self.win.lift()
            return
        w = self.win = tk.Toplevel(self.root)
        w.withdraw()
        w.title("MeetingTranslator   /   顶部提词    ·    面试助手")
        w.configure(bg="#101824")
        w.resizable(False, False)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.hide)
        self.width = round(580 * self.scale)
        self.body = tk.Label(
            w,
            fg="#f4f9ff",
            bg="#101824",
            justify="center",
            anchor="center",
            bd=0,
            wraplength=self.width - round(32 * self.scale),
        )
        self.body.pack(fill="x", pady=(round(4 * self.scale), round(4 * self.scale)))
        self.chinese = tk.Label(
            w,
            text=self.zh,
            fg="#c0cfe1",
            bg="#101824",
            bd=0,
            justify="center",
            font=("Microsoft YaHei UI", 11),
            wraplength=self.width - round(36 * self.scale),
        )
        self.chinese.configure(height=3 if self.include_zh else 1)
        self.chinese.pack(fill="x", pady=(0, round(7 * self.scale)))
        bar = tk.Frame(w, bg="#1c2939")
        bar.pack(fill="x", side="bottom")
        self.heading = tk.Label(
            bar,
            fg="#96f5da",
            bg="#1c2939",
            anchor="w",
            font=("Microsoft YaHei UI", 10, "bold"),
            padx=10,
        )
        self.heading.pack(side="left", fill="x", expand=True)
        for name, action in (
            ("下一句", lambda: self.advance(1)),
            ("上一句", lambda: self.advance(-1)),
        ):
            tk.Button(
                bar,
                text=name,
                command=action,
                fg="white",
                bg="#2a3f55",
                relief="flat",
                font=("Microsoft YaHei UI", 10),
                bd=0,
                cursor="hand2",
                padx=8,
                pady=4,
            ).pack(side="right", padx=2)
        tk.Checkbutton(
            bar,
            text="自动翻句",
            variable=self.auto,
            command=self.schedule,
            fg="#deebff",
            bg="#1c2939",
            selectcolor="#101824",
            activebackground="#1c2939",
            activeforeground="white",
            font=("Microsoft YaHei UI", 10),
            bd=0,
        ).pack(side="right", padx=5)
        w.bind("<Left>", lambda _: self.advance(-1))
        w.bind("<Right>", lambda _: self.advance(1))
        w.bind("<space>", lambda _: self.advance(1))
        w.bind("<MouseWheel>", lambda e: self.advance(-1 if e.delta > 0 else 1))
        w.bind("<Escape>", lambda _: self.hide())
        self.draw()
        w.update_idletasks()
        w.geometry(
            f"{self.width}x{w.winfo_reqheight()}+{(w.winfo_screenwidth() - self.width) // 2}+0"
        )
        w.deiconify()

    def hide(self):
        self.fade.stop()
        self.zh_fade.stop()
        self._drawn = None
        self.cancel()
        if self.win:
            self.win.destroy()
            self.win = None

    def cancel(self):
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None

    def advance(self, by):
        self.index = max(0, min(self.index + by, len(self.pages) - 1))
        self.draw()

    def set_chinese(self, text, enabled=True):
        changed = self.include_zh != enabled
        self.include_zh = enabled
        self.zh = text
        if not self.win:
            return
        self.chinese.configure(text=text, height=3 if enabled else 1)
        if changed and self.win.winfo_ismapped():
            self.win.update_idletasks()
            self.win.geometry(f"{self.width}x{self.win.winfo_reqheight()}")
        self.zh_fade.stop()
        if text:
            self.zh_fade.fade(
                "#708497", "#c0cfe1", lambda color: self.chinese.configure(fg=color)
            )

    def update(self, topic, body, play=True):
        self.topic = topic
        self.play = play
        if body != self.current:
            self.current = body
            self.pages = sections(body)
            self.index = 0
        self.draw()

    def draw(self):
        if not self.win:
            return
        msg = self.pages[self.index]
        size = max(16, min(26, self.size))
        while size > 14:
            face = font.Font(self.win, family="Segoe UI Semibold", size=size)
            lines = 1
            line = ""
            for word in msg.split():
                if face.measure((line + " " + word).strip()) > self.width - round(
                    self.scale * 36
                ):
                    lines += 1
                    line = ""
                line = (line + " " + word).strip()
            if lines <= 3:
                break
            size -= 1
        self.body.configure(text=msg, font=("Segoe UI Semibold", size), height=3)
        if self._drawn != msg:
            self._drawn = msg
            self.fade.fade(
                "#a3b8cc", "#f4f9ff", lambda color: self.body.configure(fg=color), 135
            )
        self.heading.configure(
            text=f"{self.topic}    {self.index + 1} / {len(self.pages)}"
        )
        if self.win.winfo_ismapped():
            self.win.update_idletasks()
            self.win.geometry(f"{self.width}x{self.win.winfo_reqheight()}")
        self.schedule()

    def schedule(self):
        self.cancel()
        if (
            self.win
            and self.auto.get()
            and self.play
            and self.index + 1 < len(self.pages)
        ):
            delay = max(2600, len(self.pages[self.index].split()) * 485 + 500)
            self.timer = self.root.after(delay, lambda: self.advance(1))
