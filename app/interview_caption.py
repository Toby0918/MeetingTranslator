"""Dark, large-type caption and interview practice window."""

import ctypes
import os
import queue
import re
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from interview_answers import (
    MODEL,
    PRIVATE,
    RESTRICT,
    Engine,
    PracticeReply,
    practice_profile,
    PracticeMemory,
    safe_practice_question,
    short_followup,
    dedicated_key,
    material,
    profile_from_disk,
    route,
)
from interview_chinese import (
    CaptionContext,
    Translation,
    checked_chinese,
    fixed_translation,
    known_answer,
)
from interview_cue import TopCue
from interview_icons import Action, artwork, symbol
from interview_match import Matcher, Result, clean, read_cards
from interview_motion import Tween, blend
from interview_questions import InterviewFlow, QuestionStream, intent
from interview_translation import translate_interview
from runtime import data_dir, public_build
from quick_caption import ROOT, QuickModels, Window
from practice_deck import PracticeDeck, normalize as normalize_question
from practice_library import Library, PracticeQuestions, latest_take, requires_generation

CONFIG = data_dir() / "interview-bank-path.txt"
QA_CONFIG = data_dir() / "theinterviews-path.txt"
LIBRARY_CONFIG = data_dir() / "practice-library.json"
BG, PANEL, LINE = "#161e29", "#101824", "#303d4e"
INK, MUTED, MINT = "#f7f9fc", "#c0cfe1", "#99f4dd"


def native_dpi():
    """Use physical pixels before Tk creates its first window. No system setting changes."""
    if os.name == "nt":
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            ctypes.windll.user32.SetProcessDPIAware()


def px(n):
    return round(n * SCALE)


SCALE = 1.0
TEXT = "Segoe UI"


def label(parent, text="", size=10, fg=MUTED, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        fg=fg,
        bg=parent["bg"],
        anchor="w",
        font=("Microsoft YaHei UI", size, "bold" if bold else "normal"),
        **kw,
    )


def button(parent, title, fn, primary=False):
    icons = {
        "开始听取": "play",
        "停止": "pause",
        "设置": "settings",
        "顶部提词": "cue",
        "AI 追问": "spark",
        "锁定答案": "lock",
        "已锁定": "lock",
    }
    return Action(parent, title, fn, SCALE, primary, icons.get(title))


def check(parent, text, var, fn):
    return tk.Checkbutton(
        parent,
        text=text,
        variable=var,
        command=fn,
        bg=parent["bg"],
        activebackground=parent["bg"],
        fg=MUTED,
        activeforeground=MINT,
        selectcolor=PANEL,
        font=("Microsoft YaHei UI", 10),
        cursor="hand2",
        bd=0,
    )


def short_card(card):
    first = card.answer.split("【", 1)[0].strip()
    if card.number in (16, 17, 18, 19) or len(first.split()) <= 38:
        return first
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", first)
    while len(sentences) > 1 and len(" ".join(sentences).split()) > 38:
        sentences.pop()
    return " ".join(sentences)


class InterviewModels(QuickModels):
    def recognize(self, audio):
        return latest_take(super().recognize(audio))

    def translate(self, text):
        return fixed_translation(text) or translate_interview(text, super().translate)


class InterviewWindow(Window):
    model_class = InterviewModels

    def __init__(self, root, cards, deck=None):
        self.deck = deck
        self.answer_deck = deck
        self.library = getattr(deck, "library", None)
        self.variant = 0
        self.practice_index = 0
        self.cards = cards
        self.match = deck or Matcher(cards)
        self.questions = PracticeQuestions() if deck else QuestionStream()
        self.memory = PracticeMemory()
        self.profile = practice_profile() if deck else profile_from_disk()
        self.ai_points = ""
        self.engine = Engine()
        self.words = CaptionContext()
        self.answer_rev = self.caption_rev = 0
        self.answer_gloss = ""
        self.answer_body = ""
        self.last_caption = None
        self.caption_timeout = None
        self.wave_motion = Tween(root)
        self.wave_value = 0.0
        self.text_motion = Tween(root)
        self.gloss_motion = Tween(root)
        self.caption_motion = Tween(root)
        self.scroll_motion = Tween(root)
        self.zh_motion = Tween(root)
        self.current = None
        self.latest = Result()
        self.last_text = self.previous = self.source_note = ""
        self.last_time = 0
        self.pending = None
        self.ai_active = False
        super().__init__(root)
        self.clear()
        self.tick()
        if not deck and MODEL.exists():
            self.engine.warm()

    def build_ui(self, root):
        global SCALE, TEXT
        from tkinter import font

        SCALE = root.winfo_fpixels("1i") / 96
        if "Segoe UI Variable Text" in font.families(root):
            TEXT = "Segoe UI Variable Text"
        host = root.winfo_toplevel()
        if root is host:
            root.title("MeetingTranslator   /   " + (self.practice_title() if self.deck else "英文面试"))
            root.geometry(
                f"{min(px(1000), root.winfo_screenwidth() - px(38))}x{min(px(706), root.winfo_screenheight() - px(95))}"
            )
            root.minsize(px(745), px(510))
        root.configure(bg=BG)
        self.pin = tk.BooleanVar()
        self.frozen = tk.BooleanVar()
        self.auto = tk.BooleanVar(value=not public_build())
        self.deep = tk.BooleanVar(value=False)
        self.show_zh = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="准备就绪")
        self.note = tk.StringVar()
        self.match_status = tk.StringVar()
        self.sources = tk.StringVar()
        self.detail = tk.StringVar()
        self.mode = tk.StringVar(value="OpenAI" if self.deck or dedicated_key() else "本机 AI")
        style = ttk.Style(root)
        if style.theme_use() != "clam":
            style.theme_use("clam")
        style.configure(
            "TCombobox",
            fieldbackground="#233145",
            background="#233145",
            foreground=INK,
            arrowcolor=MINT,
            bordercolor=LINE,
            padding=px(5),
            arrowsize=px(14),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#233145")],
            foreground=[("disabled", "#91a3bd"), ("readonly", INK)],
            selectbackground=[("readonly", "#233145")],
            selectforeground=[("readonly", INK)],
        )
        root.option_add("*TCombobox*Listbox.background", "#223046")
        root.option_add("*TCombobox*Listbox.foreground", INK)
        root.option_add("*TCombobox*Listbox.selectBackground", "#205d58")
        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=px(18), pady=px(11))
        self.cue = TopCue(root, SCALE)
        if root is host:
            logo = symbol(bar, "logo", px(32))
            logo.pack(side="left", padx=(0, px(7)))
            self.app_icon = artwork("logo", px(32))
            root.iconphoto(True, self.app_icon)
            label(bar, "MeetingTranslator", 13, INK, True).pack(side="left")
        else:
            label(bar, "面试助手" if self.deck else "专项", 14, INK, True).pack(side="left")
        self.start_btn = button(bar, "开始听取", self.start, True)
        self.stop_btn = button(bar, "停止", self.stop, True)
        self.start_btn.pack(side="right")
        self.stop_btn.configure(state="disabled")
        self.start_anchor = button(bar, "设置", self.toggle_settings)
        self.start_anchor.pack(side="right", padx=7)
        if root is host:
            check(bar, "置顶", self.pin, lambda: root.attributes("-topmost", self.pin.get())).pack(side="right")
        button(bar, "顶部提词", self.cue.show).pack(side="right", padx=px(6))
        root.bind(
            "<F8>", lambda _: self.cue.hide() if self.cue.win else self.cue.show()
        )
        self.indicator = symbol(bar, "dot", px(20), MUTED)
        self.indicator.pack(side="left", padx=(px(17), px(4)))
        self.short_status = tk.StringVar(value="准备就绪")
        label(bar, fg=MINT, textvariable=self.short_status).pack(
            side="left", fill="x", expand=True
        )
        self.controls = tk.Frame(root, bg=BG)

        def combo(parent, width, values):
            c = ttk.Combobox(
                parent,
                width=width,
                state="readonly",
                values=values,
                font=("Microsoft YaHei UI", 10),
            )
            if values:
                c.current(0)
            c.pack(side="left", padx=(0, 7))
            return c

        row = tk.Frame(self.controls, bg=BG)
        row.pack(fill="x", pady=(0, 8))
        self.source = combo(row, 12, ["电脑会议声音", "麦克风"])
        self.source.bind("<<ComboboxSelected>>", self.refresh)
        self.device = combo(row, 22, [])
        self.device.pack_configure(fill="x", expand=True)
        self.refresh_btn = button(row, "刷新设备", self.refresh)
        self.refresh_btn.pack(side="right")
        row = tk.Frame(self.controls, bg=BG)
        row.pack(fill="x", pady=(0, 7))
        self.language = combo(row, 14, ["英文优先 + 中文", "仅英文"])
        self.backend = combo(row, 14, ["自动 GPU / CPU", "仅 CPU"])
        if not self.deck:
            self.provider = combo(row, 11, ["本机 AI", "OpenAI"])
            self.provider.configure(textvariable=self.mode)
            self.provider.bind("<<ComboboxSelected>>", self.switch_provider)
            check(row, "AI 短答", self.auto, self.cancel).pack(side="left")
        else:
            check(row, "智能补答 · OpenAI", self.auto, self.toggle_practice_ai).pack(side="left")
            check(row, "高推理档", self.deep, self.update_device).pack(side="left", padx=6)
        label(
            self.controls,
            "OpenAI 按用量计费。发送问题和相关经历摘要，追问附同话题最多四轮问答。清空可重置记忆。"
            if self.deck else "OpenAI 模式仅发送问题和相关经历摘要。请经同意后使用。",
            9,
        ).pack(fill="x", pady=(0, 6))
        self.divider = tk.Frame(root, bg=LINE, height=1)
        self.divider.pack(fill="x")
        foot = tk.Frame(root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=19, pady=(6, 10))
        if self.library:
            self.scope = combo(foot, 21, [self.library.labels[k] for k in self.library.roles])
            self.scope.current(self.library.roles.index(self.deck.role))
            self.scope.bind("<<ComboboxSelected>>", self.change_scope)
        symbol(foot, "head", px(20), MUTED).pack(side="left", padx=(px(7), px(6)))
        label(foot, textvariable=self.detail, size=10).pack(
            side="left", fill="x", expand=True
        )
        self.lock_button = button(foot, "锁定答案", self.flip_lock)
        self.lock_button.pack(side="right")
        self.frozen.trace_add(
            "write",
            lambda *_: self.lock_button.configure(
                text="已锁定" if self.frozen.get() else "锁定答案"
            ),
        )
        self.jump = combo(foot, 16, [self.cards[i].title for i in sorted(self.cards)])
        self.jump.pack_configure(side="right", padx=8)
        self.jump.bind(
            "<<ComboboxSelected>>", lambda _: self.choose(self.jump.current() + 1)
        )
        manual = tk.Frame(root, bg=BG)
        manual.pack(side="bottom", fill="x", padx=19, pady=(8, 4))
        label(manual, "手动提问", 10, MUTED).pack(side="left", padx=(0, px(10)))
        self.query = tk.Entry(
            manual,
            font=(TEXT, 13),
            width=20,
            bg=PANEL,
            fg=INK,
            insertbackground=MINT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=MINT,
        )
        self.query.pack(side="left", fill="x", expand=True, ipady=5)
        self.query.bind("<Return>", lambda _: self.search())
        for name, action in [
            ("查找回答", self.search),
            *([] if self.deck else [("AI 追问", lambda: self.search(True))]),
            ("清除", self.clear),
        ]:
            button(manual, name, action).pack(side="left", padx=(7, 0))
        tk.Frame(root, bg=LINE, height=1).pack(side="bottom", fill="x")
        section = tk.PanedWindow(
            root,
            orient="vertical",
            sashwidth=5,
            bg=LINE,
            bd=0,
            relief="flat",
            opaqueresize=True,
        )
        section.pack(fill="both", expand=True)
        top = tk.Frame(section, bg=PANEL)
        self.split = section
        self.top_panel = top
        section.add(top, minsize=px(94), height=px(184))
        meta = tk.Frame(top, bg=PANEL)
        meta.pack(fill="x", padx=px(25), pady=(px(10), px(3)))
        self.waves = [artwork("wave", px(26), MINT, k / 32) for k in range(33)]
        self.wave = tk.Label(meta, image=self.waves[0], bd=0, bg=PANEL)
        self.wave.pack(side="left", padx=(0, px(8)))
        self.level_index = 0
        self.last_signal = 0
        self.started = None
        self.elapsed = tk.StringVar(value="00:00")
        label(meta, textvariable=self.elapsed, size=10).pack(
            side="right", padx=(px(15), 0)
        )
        label(meta, "实时字幕", 11, MINT, True).pack(side="left")
        self.timing_rows = []
        self.timing_list = None
        self.timing_button = button(meta, "API 耗时记录", self.show_timings)
        self.timing_button.pack(side="right", padx=(px(8), 0))
        label(meta, textvariable=self.note, size=10).pack(side="right")
        self.box = tk.Text(
            top,
            wrap="word",
            bg=PANEL,
            fg=INK,
            font=("Segoe UI Semibold", 17),
            bd=0,
            relief="flat",
            height=3,
            padx=px(26),
            pady=3,
            state="disabled",
            spacing3=3,
        )
        self.box.pack(fill="both", expand=True)
        self.box.tag_configure("draft", foreground="#9dcffa")
        self.box.tag_configure("zh", foreground=MUTED, font=("Microsoft YaHei UI", 13))
        self.box.tag_configure("now", foreground=INK)
        self.box.tag_configure("fresh_zh", foreground=MUTED)
        self.box.mark_set("tail", "1.0")
        self.box.mark_gravity("tail", "left")
        lower = tk.Frame(section, bg=BG)
        section.add(lower, minsize=px(212))
        self.strip = tk.Frame(lower, bg=BG)
        self.strip.pack(fill="x", padx=px(25), pady=(px(12), px(5)))
        self.answer_icon = symbol(self.strip, "spark", px(20))
        self.answer_icon.pack(side="left", padx=(0, px(7)))
        label(
            self.strip, textvariable=self.match_status, fg=MINT, bold=True, size=11
        ).pack(side="left", padx=(0, 12))
        self.options = [button(self.strip, "", None) for _ in range(3)]
        self.step = 20
        for s, d in [("A＋", 1), ("A−", -1)]:
            button(self.strip, s, lambda n=d: self.resize(n)).pack(
                side="right", padx=(3, 0)
            )
        check(self.strip, "中文小字", self.show_zh, self.toggle_zh).pack(
            side="right", padx=px(8)
        )
        ref = tk.Frame(lower, bg=BG)
        ref.pack(side="bottom", padx=px(25), pady=(2, px(10)), fill="x")
        symbol(ref, "book", px(18), MUTED).pack(side="left", padx=(0, px(7)))
        label(ref, textvariable=self.sources, size=10).pack(side="left")
        if self.library:
            from personal_profile import editor
            button(ref, "我的资料", lambda: editor(self)).pack(side="right", padx=(6, 0))
            button(ref, "添加题目", self.add_practice).pack(side="right", padx=(6, 0))
            self.alt_btn = button(ref, "换个回答", self.next_variant)
        self.answer = tk.Text(
            lower,
            wrap="word",
            bg=BG,
            fg=INK,
            padx=px(26),
            pady=3,
            bd=0,
            font=(TEXT, self.step),
            height=3,
            state="disabled",
            spacing2=px(3),
            spacing3=px(7),
            relief="flat",
        )
        self.answer.pack(fill="both", expand=True)
        answer_scroll = ttk.Scrollbar(lower, command=self.answer.yview)
        def on_scroll(first, last):
            answer_scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                answer_scroll.pack_forget()
            elif not answer_scroll.winfo_manager():
                answer_scroll.pack(side="right", fill="y", before=self.answer)
        self.answer.configure(yscrollcommand=on_scroll)
        self.answer.tag_configure(
            "gloss",
            foreground="#c3d2e4",
            font=("Microsoft YaHei UI", 12),
            wrap="char",
            spacing1=px(5),
            spacing2=px(4),
            spacing3=px(9),
        )
        self.answer.tag_configure("normal_en", foreground=INK)
        self.answer.tag_configure(
            "lead", foreground=MINT, font=("Segoe UI Semibold", self.step)
        )
        self.answer.tag_configure(
            "question", foreground=MUTED, font=(TEXT, 14), spacing3=px(9)
        )
        self.answer.tag_configure(
            "extra", foreground="#f5ce87", font=("Microsoft YaHei UI", 11)
        )
        self.device.bind("<<ComboboxSelected>>", lambda _: self.update_device())
        self.welcome = tk.Frame(self.answer, bg=BG)
        self.welcome_title = tk.StringVar()
        label(self.welcome, textvariable=self.welcome_title, size=16, fg=INK, bold=True).pack()
        label(self.welcome, "开始听取会议提问，或在下方输入英文问题。", 11).pack(pady=px(10))
        self.caption_hint = label(self.box, "点击「开始听取」后显示英文和中文译文", 11, "#91a3bd")
        self.mode.trace_add("write", lambda *_: self.update_device())
        self.status.trace_add("write", lambda *_: self.indicate())
        self.update_device()

    def flip_lock(self):
        self.frozen.set(not self.frozen.get())
        self.toggle_lock()

    def indicate(self):
        status = self.status.get()
        active = status.startswith("正在监听")
        if active:
            if self.started is None:
                self.started = time.monotonic()
            backend = "GPU" if "GPU" in status else "CPU"
            short = f"监听中 · {backend} · " + (
                "英 + 中" if self.language.current() == 0 else "英文"
            )
        else:
            self.started = None
            short = "模型预热中" if "预热" in status else status.split("  ·")[0]
        self.short_status.set(short)
        self.indicator.art = artwork("dot", px(20), MINT if active else MUTED)
        self.indicator.configure(image=self.indicator.art)
        if not active:
            self.on_level(0)

    def on_level(self, level):
        target = min(1.0, max(0.0, level * 2.5))
        self.last_signal = time.monotonic()
        start = self.wave_value

        def paint(f):
            self.wave_value = start + (target - start) * f
            idx = round(self.wave_value * 32)
            if idx != self.level_index:
                self.wave.configure(image=self.waves[idx])
                self.level_index = idx

        self.wave_motion.run(85 if target > start else 205, paint)

    def refresh(self, event=None):
        super().refresh(event)
        self.update_device()

    def practice_title(self):
        return f"{getattr(self.deck, 'label', '全部岗位')} · 面试助手"

    def change_scope(self, event=None):
        role = self.library.roles[self.scope.current()]
        if role == self.deck.role:
            return
        self.select_deck(role)

    def select_deck(self, role):
        self.deck = self.match = self.library.deck(role)
        self.scope.configure(values=[self.library.labels[k] for k in self.library.roles])
        self.scope.current(self.library.roles.index(role))
        self.cards = self.deck.cards
        self.practice_index = 0
        self.jump.configure(values=[c.title for c in self.cards.values()])
        if self.root is self.root.winfo_toplevel():
            self.root.title("MeetingTranslator   /   " + self.practice_title())
        self.clear()
        self.update_device()

    def add_practice(self):
        dialog = tk.Toplevel(self.root, bg=BG)
        dialog.title("添加本地题目")
        dialog.transient(self.root)
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(7, weight=1)
        roles = [role for role in self.library.roles if role != "all"]
        label(dialog, "适用范围 · 通用题会出现在每个岗位中").grid(
            row=0, sticky="w", padx=18, pady=(14, 4))
        scope = ttk.Combobox(dialog, state="readonly", values=[self.library.labels[r] for r in roles])
        scope.current(roles.index(self.deck.role) if self.deck.role in roles else 0)
        scope.grid(row=1, sticky="ew", padx=18)
        fields = {}
        for i, (key, caption, height) in enumerate([
            ("topic", "主题", 1), ("question", "英文问题", 2),
            ("answer", "英文参考回答", 4), ("note", "中文要点", 2),
            ("cues", "可选英文关键词组 · 用 | 分隔不同问法", 1),
        ], 1):
            label(dialog, caption).grid(row=2*i, sticky="w", padx=18, pady=(9, 3))
            box = tk.Text(dialog, width=52, height=height, wrap="word", font=(TEXT, 11),
                          bg=PANEL, fg=INK, insertbackground=MINT, padx=6, pady=4,
                          relief="flat", undo=True, takefocus=True)
            box.grid(row=2*i+1, sticky="nsew", padx=18)
            box.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
            fields[key] = box
        fields["question"].insert("1.0", self.query.get().strip())

        def save():
            role = roles[scope.current()]
            row = {k: box.get("1.0", "end-1c").strip() for k, box in fields.items()}
            try:
                library = Library.append(LIBRARY_CONFIG, role, row)
            except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
                messagebox.showerror("未保存", str(exc), parent=dialog)
                return
            dialog.destroy()
            self.library = library
            self.select_deck(role)
            self.choose(self.deck.exact[normalize_question(row["question"])])

        button(dialog, "保存到本机", save, True).grid(row=12, sticky="e", padx=18, pady=14)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()
        fields["topic"].focus_set()

    def update_device(self):
        name = self.device.get().replace(" [Loopback]", "")
        scope = (
            "OpenAI · 问题和相关摘要联网"
            if self.mode.get() == "OpenAI"
            else "本机 AI · 离线"
        )
        if self.deck:
            mode = "OpenAI 高推理" if self.deep.get() else "OpenAI 快速"
            scope = (mode if self.auto.get() else "本地题库") + f" · {len(self.cards)} 题"
            name = name[:15]
        self.detail.set(f"{scope}   /   {name[:28] or '请检查声音设备'}")

    def toggle_practice_ai(self):
        self.memory.clear()
        if self.ai_active:
            self.cancel()
            self.show("已取消生成", self.last_text, "", "可重新输入问题。")
        self.update_device()

    def switch_provider(self, event=None):
        self.cancel()
        if self.mode.get() == "OpenAI" and not dedicated_key():
            self.mode.set("本机 AI")
            self.note.set("未找到专用密钥，继续本机生成。")
        elif self.mode.get() == "本机 AI":
            self.engine.warm()

    def resize(self, amount):
        self.step = max(14, min(29, self.step + amount))
        self.answer.tag_configure(
            "gloss", font=("Microsoft YaHei UI", max(11, min(15, self.step - 8)))
        )
        self.cue.size = self.step
        self.cue.draw()
        self.answer.configure(font=(TEXT, self.step))
        self.answer.tag_configure("lead", font=("Segoe UI Semibold", self.step))
        self.box.configure(font=("Segoe UI Semibold", max(15, self.step - 3)))
        self.box.tag_configure(
            "zh", font=("Microsoft YaHei UI", max(12, self.step - 7))
        )

    def toggle_settings(self):
        if self.controls.winfo_manager():
            self.controls.pack_forget()
        else:
            self.controls.pack(before=self.divider, fill="x", padx=19, pady=(0, 5))

    def lock(self, on):
        super().lock(on)
        if on:
            self.start_btn.pack_forget()
            self.stop_btn.pack(side="right", before=self.start_anchor)
        else:
            self.stop_btn.pack_forget()
            self.start_btn.pack(side="right", before=self.start_anchor)

    def toggle_zh(self):
        self.answer_rev += 1
        self.answer_gloss = ""
        self.set_gloss("")
        self.queue_gloss()

    def set_gloss(self, text):
        self.gloss_motion.stop()
        self.answer_gloss = text
        # Keep both languages together on resize, zoom and scroll.
        a = self.answer
        old = a.tag_ranges("gloss")
        if old or text:
            a.configure(state="normal")
            if old:
                a.delete(*old)
            if text:
                extra = a.tag_ranges("extra")
                a.insert(extra[0] if extra else "end-1c", text + "\n", "gloss")
            a.configure(state="disabled")
        self.cue.set_chinese(text, self.show_zh.get())
        if text:
            self.gloss_motion.fade(
                "#788da5", "#c3d2e4", lambda fg: a.tag_configure("gloss", foreground=fg)
            )

    def queue_gloss(self):
        en = self.answer_body if self.show_zh.get() else ""
        if self.deck:
            if en and self.ai_points and not self.current:
                self.set_gloss(self.ai_points)
                return
            if en and self.current:
                note = (self.answer_deck.variants[self.current][self.variant][1]["note"]
                        if self.library else self.deck.notes[self.current])
                self.set_gloss(note)
            return
        ready = known_answer(self.profile, en)
        self.engine.translate(
            Translation("answer", self.answer_rev, "" if ready else en)
        )
        if ready:
            self.set_gloss(ready)

    def show(self, title, question, body, source="", n=None, options=(), points=""):
        if (question or body) and self.controls.winfo_manager() and self.root.winfo_height() < px(665):
            self.controls.pack_forget()
        if not self.session and not self.last_caption:
            self.split.paneconfigure(self.top_panel, height=px(94 if question or body else 184))
        self.welcome.place_forget()
        if title == "等待提问" and not self.session:
            self.welcome_title.set("点击「我的资料」导入简历" if self.deck and not self.profile
                                   else self.practice_title() if self.deck else "面试字幕与短答")
            self.welcome.place(relx=.5, rely=.46, anchor="center")
        self.ai_points = points
        self.current = n
        if self.library:
            self.alt_btn.pack_forget()
            if n and body and len(self.answer_deck.variants[n]) > 1:
                self.alt_btn.pack(side="right")
        self.answer_rev += 1
        self.answer_body = body.split("【", 1)[0].strip() if title != "等待提问" else ""
        self.set_gloss("")
        self.answer_icon.art = artwork("book" if n else "spark", px(20))
        self.answer_icon.configure(image=self.answer_icon.art)
        self.cue.update(title, body, not self.ai_active)
        self.match_status.set(title)
        self.sources.set(source)
        for btn in self.options:
            btn.pack_forget()
        for btn, k in zip(self.options, options):
            source_deck = self.answer_deck
            cards = source_deck.cards if source_deck else self.cards
            btn.configure(
                text=cards[k].title, command=lambda number=k, d=source_deck: self.choose(number, d)
            )
            btn.pack(side="left", padx=2)
        if n and self.answer_deck is not self.deck:
            self.jump.set("全库匹配 · 手动选题")
        elif n:
            self.jump.current(n - 1)
        else:
            self.jump.set(f"手动选题  ·  {len(self.cards)} 题")
        a = self.answer
        a.configure(state="normal")
        a.delete("1.0", "end")
        if question:
            a.insert("end", question + "\n", "question")
        for i, line in enumerate(body.splitlines()):
            if line.startswith("【"):
                a.insert("end", line + "\n", "extra")
            elif i == 0:
                first, sep, tail = line.partition(". ")
                if sep and len(first) < 124:
                    a.insert("end", first + ". ", "lead")
                    a.insert("end", tail + "\n", "normal_en")
                else:
                    a.insert("end", line + "\n", "normal_en")
            else:
                a.insert("end", line + "\n", "normal_en")

        def tint(t):
            a.tag_configure("lead", foreground=blend("#75b6b2", MINT, t))
            a.tag_configure("normal_en", foreground=blend("#99aec6", INK, t))

        self.text_motion.run(165, tint)
        a.yview_moveto(0)
        a.configure(state="disabled")
        self.queue_gloss()

    def next_practice(self):
        self.memory.clear()
        self.answer_deck = self.deck
        self.cancel()
        self.questions.reset()
        self.last_text = ""
        self.frozen.set(True)
        self.practice_index = self.practice_index % len(self.cards) + 1
        card = self.cards[self.practice_index]
        self.show(card.title, card.question, "", "先试着讲 30–60 秒，再点「看参考」", card.number)

    def reveal_practice(self):
        if self.current:
            self.choose(self.current, self.answer_deck, self.variant)
        else:
            self.next_practice()

    def next_variant(self):
        if self.current and self.answer_body:
            self.card(self.current, variant=self.variant + 1)

    def card(self, n, full=False, alternate=False, variant=0):
        c = self.answer_deck.cards[n] if self.answer_deck else self.cards[n]
        if self.deck:
            if self.answer_deck is self.deck:
                self.practice_index = n
            if self.library:
                versions = self.answer_deck.variants[n]
                self.variant = variant % len(versions)
                role, row = versions[self.variant]
                info = self.library.labels[role] + " · 英文参考 / 中文要点"
                if self.answer_deck is not self.deck:
                    info = "全库匹配 · " + info
                if len(versions) > 1:
                    info += f"   {self.variant + 1}/{len(versions)}"
                self.show(c.title, row["question"], row["answer"], info, n)
                return
            self.show(c.title, c.question, c.answer, "TheInterviews · 英文参考 / 中文要点", n)
            return
        # Manual selection keeps the original wording and all alternatives.
        body = c.answer if full else short_card(c)
        if alternate and not full and "【或】" in c.answer:
            body = c.answer.split("【或】")[1].split("【")[0].strip() or body
        self.show(
            c.title,
            c.question if full else "",
            body,
            ("题库原稿" if full else "题库短答") + "   /   " + c.topic,
            n,
        )

    def cancel(self):
        if self.pending:
            self.root.after_cancel(self.pending)
            self.pending = None
        self.engine.cancel()
        if self.ai_active:
            self.match_status.set("已取消生成")
        self.ai_active = False

    def clear(self):
        self.memory.clear()
        self.answer_deck = self.deck
        self.cancel()
        self.cancel_caption_timeout()
        self.words = CaptionContext()
        self.flow = InterviewFlow()
        self.scroll_motion.stop()
        self.caption_rev += 1
        self.last_caption = None
        self.engine.translate(Translation("caption", self.caption_rev, ""))
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.mark_set("tail", "1.0")
        self.box.configure(state="disabled")
        self.frozen.set(False)
        self.match.reset()
        self.questions.reset()
        self.latest = Result()
        self.last_text = self.previous = ""
        self.query.delete(0, "end")
        if not self.session:
            self.caption_hint.place(relx=.5, rely=.44, anchor="center")
        self.show(
            "等待提问",
            "",
            "",
            "开始听取会议，或输入英文问题按 Enter。"
            if self.deck else "等待对方提问，或在下方输入英文后按 Enter 。",
        )

    def choose(self, n, source_deck=None, variant=0):
        self.memory.clear()
        self.answer_deck = source_deck or self.deck
        self.cancel()
        self.questions.reset()
        if self.deck:
            self.last_text = ""
        self.frozen.set(True)
        self.card(n, full=True, variant=variant)
        self.match_status.set(self.match_status.get() + " · 锁定")

    def toggle_lock(self):
        if self.frozen.get():
            self.cancel()
            self.questions.reset()
            self.match_status.set("已锁定 · 仍显示新字幕")
        elif self.last_text:
            self.decide(self.last_text, self.latest)
        else:
            self.clear()

    def search(self, force=False):
        text = self.query.get().strip() or (self.last_text if force else "")
        if not text:
            self.note.set("请先输入或听取一道英文问题。")
            return
        self.frozen.set(False)
        self.match.reset()
        self.questions.reset()
        self.decide(text, self.match.rank(text), manual=True, force=force)

    def choose_interview(self, role, text):
        self.select_deck(role)
        self.query.insert(0, text)
        self.search()

    def decide(self, text, result, manual=False, force=False):
        if self.deck:
            if self.frozen.get():
                return
            self.cancel()
            now = time.monotonic()
            if self.last_text != text:
                self.previous = self.last_text if now - self.last_time < 35 else ""
            self.last_text, self.latest, self.last_time = text, result, now
            self.answer_deck = self.deck
            follow = self.memory.begin(text, now, self.deck)
            if short_followup(text) and not follow:
                self.show("请补充上文", text, "", "先说完整问题，再继续追问。")
                return
            if PRIVATE.search(text):
                self.show("请核对问题", "", "", "请勿输入敏感资料。")
                return
            unnamed = (self.library and len(self.library.roles) > 2 and self.deck.role == "all"
                       and not (self.profile or {}).get("personal") and self.deck.company_prompt(text))
            generic_motivation = (unnamed and self.auto.get() and self.profile
                                  and re.search(r"\bthis (?:internship|role|position)\b", normalize_question(text))
                                  and normalize_question(text).startswith("why "))
            if unnamed and not generic_motivation:
                self.show("请选择面试", text, "", "问题没有指明公司，选定后将重新匹配。")
                for btn, role in zip(self.options, (r for r in self.library.roles if r not in ("common", "all"))):
                    btn.configure(text=self.library.labels[role],
                                  command=lambda r=role: self.choose_interview(r, text))
                    btn.pack(side="left", padx=2)
                return
            if generic_motivation:
                result = Result()
            elif self.library:
                self.answer_deck, result = self.deck.lookup(text, result)
            if (result.choices and self.auto.get() and self.profile and safe_practice_question(text)
                    and (follow or requires_generation(self.answer_deck, result, text, self.previous))):
                result = Result()
            if not result.choices:
                if not self.auto.get():
                    self.show("未匹配", text, "", "需要 AI 回答时，请在设置开启「智能补答 · OpenAI」。")
                elif not safe_practice_question(text):
                    self.show("未发送", text, "", "请使用完整英文问题，敏感细节和个人承诺请自行核实。")
                elif not dedicated_key():
                    self.show("未配置 OpenAI", text, "", "请在会议翻译中选择 OpenAI 并设置密钥。")
                elif not self.profile:
                    self.show("缺少经历资料", text, "", "点击「我的资料」导入简历，补充经历并保存。")
                else:
                    self.ai_active = True
                    self.show("整理回答中", text, "", "OpenAI · 同话题追问" if follow else "OpenAI · 问题和相关经历摘要")
                    # Final questions can start immediately. Keep a grace period
                    # for utterances split mid-sentence by the speech recognizer.
                    delay = 1 if manual or text.rstrip().endswith("?") else 480
                    self.pending = self.root.after(delay, self.generate)
            elif result.uncertain:
                self.show("请选择题意", text, "", "选最贴近的题", options=result.choices)
            else:
                n = result.choices[0]
                self.card(n, variant=self.answer_deck.answer_index(n, text) if self.library else 0)
                self.memory.finish(text, self.answer_body)
            return
        path = route(text, result, self.match.exact, force)
        if path == "quiet" and not manual:
            return
        now = time.monotonic()
        if self.last_text != text:
            self.previous = self.last_text if now - self.last_time < 35 else ""
        if path == "ai" and intent(text):
            result = (
                Result()
            )  # Weak technical matches should not appear as alternatives.
        self.last_text, self.latest, self.last_time = text, result, now
        if self.frozen.get():
            return
        self.cancel()
        if path == "card":
            if result.uncertain:
                self.show(
                    "请选择题意",
                    text,
                    "Could you clarify which time period you mean?"
                    if 18 in result.choices
                    else "Could you clarify that last part?",
                    "请按实际问法选择题目",
                    options=result.choices,
                )
            else:
                n = result.choices[0]
                self.card(n, alternate=not manual and self.flow.alternate(n))
        elif path == "hold":
            self.show(
                "需要本人核实",
                "",
                "Let me confirm the details before I give you a definite answer.",
                "涉及敏感信息或个人承诺，未发给模型。",
            )
        elif path == "ai" and (force or self.auto.get()) and self.profile:
            self.ai_active = True
            self.show(
                "正在整理短答",
                text,
                "",
                "只选与这道题相关的经历",
                options=result.choices[:2],
            )
            self.pending = self.root.after(1 if manual else 480, self.generate)
        elif result.choices and path != "ai":
            self.card(result.choices[0])
        else:
            self.show(
                "未匹配",
                text,
                "",
                "可手动选题，或点击「AI 追问」。"
                if self.profile
                else "缺少面试事实文件，已停用 AI。",
            )

    def generate(self):
        self.pending = None
        if self.deck:
            labels, data = self.memory.prepare(self.profile, self.deck, self.last_text)
            data["_deep"] = self.deep.get()
        else:
            labels, data = material(self.profile, self.last_text, self.previous)
        self.source_note = "   ·   ".join(labels) or "无匹配经历 · 不猜测个人事实"
        self.match_status.set(self.mode.get() + " · 生成中")
        self.sources.set("参考   /   " + self.source_note)
        self.engine.ask(data, self.mode.get() == "OpenAI")

    def show_timings(self):
        if self.timing_list is not None and self.timing_list.winfo_exists():
            self.timing_list.winfo_toplevel().lift()
            return
        dialog = tk.Toplevel(self.root, bg=BG)
        dialog.title("本次面试 · API 耗时记录")
        label(dialog, "从发出请求到收到完整响应，不含语音识别。最近一次在最上方。").pack(
            anchor="w", padx=16, pady=10)
        scroll = ttk.Scrollbar(dialog)
        scroll.pack(side="right", fill="y")
        self.timing_list = tk.Listbox(dialog, width=62, height=12, font=("Microsoft YaHei UI", 11),
                                     bg=PANEL, fg=INK, bd=0, yscrollcommand=scroll.set)
        self.timing_list.pack(fill="both", expand=True)
        scroll.configure(command=self.timing_list.yview)
        for row in reversed(self.timing_rows):
            self.timing_list.insert("end", row)
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def update_timings(self):
        while True:
            try:
                item = self.engine.timings.get_nowait()
            except queue.Empty:
                return
            duration = f"{item['seconds']:.2f} 秒"
            result = f"{duration}   {item['status']}"
            row = f"  #{len(self.timing_rows)+1}     {item['at'][11:19]}     {item['model']}     {result}"
            self.timing_rows.append(row)
            self.timing_button.configure(text="最近 API · " + result)
            if self.timing_list is not None and self.timing_list.winfo_exists():
                self.timing_list.insert(0, row)

    def tick(self):
        self.update_timings()
        now = time.monotonic()
        while True:
            try:
                job, zh = self.engine.translated.get_nowait()
            except queue.Empty:
                break
            if self.closing or not zh:
                continue
            if (
                job.kind == "answer"
                and job.revision == self.answer_rev
                and self.show_zh.get()
            ):
                self.set_gloss(zh)
            elif job.kind == "caption" and job.revision == self.caption_rev:
                self.set_caption_zh(zh)

        if self.started is not None:
            delta = int(now - self.started)
            stamp = f"{delta // 60:02d}:{delta % 60:02d}"
            if self.elapsed.get() != stamp:
                self.elapsed.set(stamp)
            if self.level_index and now - self.last_signal > 0.35:
                self.on_level(0)
        while True:
            try:
                v, provider, text = self.engine.events.get_nowait()
            except queue.Empty:
                break
            if v != self.engine.version or self.frozen.get() or not self.ai_active:
                continue
            self.ai_active = False
            if isinstance(text, PracticeReply):
                self.memory.finish(self.last_text, text.answer)
                self.show("OpenAI · " + provider, self.last_text, text.answer,
                          "请核对事实 · " + self.source_note, points=text.points)
            elif self.deck and provider == "提问不清":
                self.show("提问不清 · 本地澄清示例", self.last_text,
                          "Could you say that again a little more slowly?",
                          "请核对字幕", points="请对方放慢语速，重复问题")
            elif self.deck and provider == "经历资料不足":
                self.memory.finish(self.last_text, "")
                self.show(provider, self.last_text, "", "请补充真实经历或换个问法。")
            elif self.deck:
                self.show(provider or "需要补充信息", self.last_text, "", "请核对经历或换个问法。")
            elif text:
                self.show(
                    provider if "备用" in provider else provider + " · 英文短答",
                    "",
                    text,
                    "请核对事实    /    " + self.source_note,
                )
            else:
                self.show(
                    "未得到可靠回答",
                    self.last_text,
                    "",
                    "缺少事实、回答偏离或模型不可用。请补充信息或手动选题。",
                    options=self.latest.choices[:2],
                )
        if not self.closing:
            self.root.after(65, self.tick)

    def start(self):
        if not self.session and self.device.get():
            self.clear()
            self.welcome.place_forget()
            self.caption_hint.place_forget()
            self.status.set("正在预热…")
            if self.controls.winfo_manager():
                self.controls.pack_forget()
        super().start()

    def stop(self):
        self.memory.clear()
        self.cancel()
        super().stop()

    def close(self):
        self.cancel()
        self.cue.hide()
        self.engine.close()
        for tween in (
            self.text_motion,
            self.gloss_motion,
            self.caption_motion,
            self.scroll_motion,
            self.zh_motion,
            self.wave_motion,
        ):
            tween.stop()
        self.cancel_caption_timeout()
        super().close()

    def cancel_caption_timeout(self):
        if self.caption_timeout is not None:
            self.root.after_cancel(self.caption_timeout)
            self.caption_timeout = None

    def scroll_caption(self):
        box = self.box
        if not box.winfo_ismapped():
            box.see("end-1c")
            return
        start, end = box.yview()
        target = 1.0 - (end - start)
        if target - start > 0.001:
            self.scroll_motion.run(
                145, lambda t: box.yview_moveto(start + (target - start) * t)
            )
        else:
            self.scroll_motion.stop()
            box.see("end-1c")

    def set_caption_zh(self, zh):
        self.cancel_caption_timeout()
        if not self.last_caption or not zh or self.closing:
            return
        box = self.box
        if box.get("meaning", "end-1c").strip() == zh:
            return
        box.configure(state="normal")
        box.delete("meaning", "end-1c")
        box.insert("end", zh, ("zh", "fresh_zh"))
        box.configure(state="disabled")
        self.scroll_caption()
        self.zh_motion.fade(
            "#859bb2", MUTED, lambda c: box.tag_configure("fresh_zh", foreground=c)
        )

    def caption(self, en, zh, final):
        if not en:
            return
        self.caption_hint.place_forget()
        # Keep the current text in place during the provisional -> final handoff.
        old = self.last_caption
        unchanged = old and old[0] == en
        if unchanged and old[1] and not final:
            return
        if unchanged and old[1] == final and not zh:
            return
        self.cancel_caption_timeout()
        box = self.box
        if not unchanged:
            self.caption_rev += 1
            self.engine.translate(Translation("caption", self.caption_rev, ""))
            self.zh_motion.stop()
            box.configure(state="normal")
            if old and old[1]:
                box.tag_remove("now", "1.0", "end")
                box.tag_remove("fresh_zh", "1.0", "end")
                box.insert("end", "\n\n")
                box.mark_set("tail", "end-1c")
            box.delete("tail", "end-1c")
            box.insert("end", en + "\n", "now")
            box.mark_set("meaning", "end-1c")
            box.mark_gravity("meaning", "left")
            if int(box.index("tail").split(".")[0]) > 150:
                box.delete("1.0", "31.0")
            box.configure(state="disabled")
            self.scroll_caption()
        if not unchanged or old[1] != final:
            start = box.tag_cget("now", "foreground") if unchanged else "#8daac3"
            self.caption_motion.fade(
                start,
                INK if final else "#abd7ff",
                lambda c: box.tag_configure("now", foreground=c),
                125,
            )
        self.last_caption = (en, final)
        if not zh and (not final or self.language.current() != 0):
            return
        clean_text = self.words.prepare(en, time.monotonic()) if final else en
        fixed = fixed_translation(clean_text) or fixed_translation(en)
        if "Automation Anywhere" in en and "Automation Anywhere" in zh:
            fixed = zh
        # Invalidate any pending draft, even if the English didn't change.
        self.caption_rev += 1
        if fixed:
            self.engine.translate(Translation("caption", self.caption_rev, ""))
            self.set_caption_zh(fixed)
        elif final or len(en.split()) >= 4:
            zh = checked_chinese(clean_text, zh) if zh else ""
            self.engine.translate(
                Translation("caption", self.caption_rev, clean_text, zh)
            )
            if zh or final:
                self.caption_timeout = self.root.after(
                    750, lambda: self.set_caption_zh(zh or "（请核对英文原文）")
                )

    def display(self, en, zh, final):
        if en and re.search(r"\bautomation anywhere\b", en, re.IGNORECASE):
            en = re.sub(
                r"\bautomation anywhere\b",
                "Automation Anywhere",
                en,
                flags=re.IGNORECASE,
            )
            if zh and re.fullmatch(
                r"have you (?:ever )?used automation anywhere(?: before)?[?.]?",
                en,
                re.IGNORECASE,
            ):
                zh = "你以前用过 Automation Anywhere 吗？"
        if (
            en
            and 20 in self.cards
            and "rockland trust" in self.cards[20].answer.lower()
        ):
            # Correct the company homophone only for that employer's practice profile.
            corrected = re.sub(r"(?i)\brockland and trussell\b", "Rockland Trust", en)
            if corrected != en:
                en = corrected
                zh = re.sub(
                    r"(?i)Rockland\s*(?:和|与|and)\s*Trussell",
                    "Rockland Trust",
                    zh or "",
                )
        if self.deck and final and en:
            corrected = latest_take(en)
            if corrected != en:
                en, zh = corrected, ""
        self.caption(en, zh, final)
        # Drafts are unstable. Keep them in the captions, never flash a guessed card.
        if not en or not final or self.frozen.get():
            return
        now = time.monotonic()
        if self.deck:
            spoken = normalize_question(en)
            if re.match(r"^(?:switching gears|moving on|next question|new topic|let s talk about|thanks for joining|that s everything)\b", spoken):
                self.memory.clear()
            if re.fullmatch(r"(?:good (?:morning|afternoon|evening) )?can you hear me(?: okay| ok| now| clearly)?", spoken):
                self.memory.clear()
                self.cancel()
                self.questions.reset()
                self.last_text, self.last_time = en, now
                self.show("音频确认 · 示例", en, "Yes, I can hear you. Can you hear me too?",
                          "按实际听感回答", points="听清后确认，反问对方能否听见")
                return
            if re.fullmatch(r"(?:(?:thanks|thank you) for your time )?have a (?:great|nice|good) day|(?:thanks|thank you) for your time", spoken):
                self.memory.clear()
                self.cancel()
                self.questions.reset()
                self.last_text, self.last_time = en, now
                self.show("结束致谢", en, "Thank you for your time. Have a great day!",
                          "本地示例", points="感谢对方，礼貌道别")
                return
            if (now - self.last_time < 6 and (self.ai_active or self.answer_body)
                    and normalize_question(en) == normalize_question(self.last_text)):
                return
            if self.library and not self.questions.scene and self.deck.has_question(en):
                self.questions.reset()
                self.questions.feed(en, now)
                self.decide(en, self.match.rank(en))
                return
            prompt = self.questions.feed(en, now)
            if prompt:
                self.decide(prompt, self.match.rank(prompt))
            return
        response_started = (
            self.current in (20, 21)
            and now - self.last_time > 8
            and len(en.split()) > 2
            and "?" not in en
        )
        transition = self.flow.observe(en, now)
        if (
            (transition == "listen" or response_started)
            and self.current != 22
            and (self.answer_body or self.ai_active)
        ):
            self.cancel()
            self.questions.reset()
            self.last_text = self.previous = ""
            self.latest = Result()
            self.show("听取下一题", "", "", "等待对方提问")
        if transition == "repeat_close":
            return
        # Never strip a restricted detail from the lead-in and reinterpret its tail.
        if (
            PRIVATE.search(en)
            or RESTRICT.search(clean(en))
            or re.search(r"\b(?:snc|s n c)\b", clean(en))
        ):
            self.questions.reset()
            self.decide(en, self.match.rank(en))
            return
        text = self.questions.feed(en, time.monotonic())
        if text:
            self.decide(text, self.match.rank(text))


def load_local():
    try:
        return read_cards(CONFIG.read_text(encoding="utf-8-sig").strip())
    except (OSError, ValueError):
        path = filedialog.askopenfilename(
            title="选择本地 28 题 HTML 卡片", filetypes=[("HTML", "*.html")]
        )
        if not path:
            return None
        cards = read_cards(path)
        CONFIG.parent.mkdir(exist_ok=True)
        CONFIG.write_text(path, encoding="utf-8")
        return cards


def load_practice(args):
    if "--library" in args or "--theinterviews" in args:
        try:
            if not LIBRARY_CONFIG.exists():
                LIBRARY_CONFIG.parent.mkdir(parents=True, exist_ok=True)
                with LIBRARY_CONFIG.open("x", encoding="utf8") as f:
                    f.write('{"sources":[{"role":"common","starter":true}]}')
            library = Library.load(LIBRARY_CONFIG)
            return library.deck("qa" if "--theinterviews" in args else "all")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if "--theinterviews" not in args:
                raise
            messagebox.showwarning("题库", "统一题库无法读取，已回到原 TheInterviews 题库。")
            return PracticeDeck.load(QA_CONFIG)
    return None


if __name__ == "__main__":
    native_dpi()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    lib = ROOT / ".bench/model-env/Lib/site-packages/torch/lib"
    if (lib / "cublas64_12.dll").is_file() and (lib / "cudnn64_9.dll").is_file():
        os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    root = tk.Tk()
    root.withdraw()
    try:
        deck = load_practice(sys.argv)
        cards = deck.cards if deck else load_local()
        if cards:
            window = InterviewWindow(root, cards, deck)
            root.deiconify()
            root.mainloop()
        else:
            root.destroy()
    except Exception as exc:  # noqa: BLE001 - final GUI error boundary
        messagebox.showerror(
            "面试助手", "无法打开题库或字幕，请检查本地题库文件。" + type(exc).__name__
        )
        root.destroy()
