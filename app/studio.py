"""One local window for the three MeetingTranslator workspaces."""
import math
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from app import App, MODES, dedicated_key
from quick_caption import Window
from interview_caption import (
    BG, PANEL, LINE, MINT, INK, MUTED, InterviewWindow, load_practice,
    native_dpi, label, check,
)
from interview_icons import Action, artwork, symbol
from interview_motion import Tween, blend

ROOT = Path(__file__).resolve().parents[1]
TABS = ("会议翻译", "低延迟字幕", "面试助手")
BAR = "#0c131e"
QUIET = "#9dadc4"


def initial_page(args):
    if "--quick" in args:
        return 1
    if any(flag in args for flag in ("--library", "--theinterviews", "--interview")):
        return 2
    return 0


def theme(root, px):
    style = ttk.Style(root)
    style.theme_use("clam")
    field = "#233145"
    style.configure("TCombobox", background=field, fieldbackground=field,
                    foreground=INK, arrowcolor=MINT, padding=px(5),
                    arrowsize=px(14), bordercolor=LINE, lightcolor=field, darkcolor=field)
    style.map("TCombobox", fieldbackground=[("readonly", field)],
              foreground=[("disabled", QUIET), ("readonly", INK)],
              selectbackground=[("readonly", field)], selectforeground=[("readonly", INK)])
    style.configure("Horizontal.TProgressbar", troughcolor=LINE, background=MINT,
                    bordercolor=LINE, borderwidth=0, lightcolor=MINT, darkcolor=MINT, thickness=px(3))
    style.configure("Vertical.TScrollbar", troughcolor=PANEL, background=LINE,
                    bordercolor=PANEL, arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE)
    style.map("Vertical.TScrollbar", background=[("active", QUIET), ("!active", LINE)])
    for key, val in (("background", field), ("foreground", INK), ("selectBackground", "#205d58")):
        root.option_add("*TCombobox*Listbox." + key, val)


def workspace(view, root, quick):
    scale = root.winfo_fpixels("1i") / 96
    def px(n):
        return round(n * scale)

    def action(parent, text, fn, icon=None, primary=False):
        return Action(parent, text, fn, scale, primary, icon)

    def select(parent, title, values):
        label(parent, title, 10, MUTED).pack(fill="x", pady=(px(13), px(5)))
        widget = ttk.Combobox(parent, values=values, state="readonly", width=12,
                              font=("Microsoft YaHei UI", 10))
        if values:
            widget.current(0)
        widget.pack(fill="x")
        return widget

    root.configure(bg=BG)
    left = tk.Frame(root, bg=BG, width=px(316))
    left.pack(side="left", fill="y")
    left.pack_propagate(False)
    settings = tk.Frame(left, bg=BG)
    settings.pack(fill="both", expand=True, padx=px(22), pady=px(18))
    title = tk.Frame(settings, bg=BG)
    title.pack(fill="x")
    label(title, "输入与显示" if quick else "输入与翻译", 14, INK, True).pack(side="left")
    refresh = action(title, "刷新", view.refresh)
    refresh.pack(side="right")
    source = select(settings, "声音来源", ["电脑会议声音", "麦克风"])
    source.bind("<<ComboboxSelected>>", view.refresh if quick else view.change_input_source)
    view.device = select(settings, "音频设备", [])
    if quick:
        view.source = source
        view.refresh_btn = refresh
        view.status = tk.StringVar(value="准备就绪")
        view.note = tk.StringVar()
        view.language = select(settings, "字幕语言", ["英文优先 + 中文", "仅英文"])
        view.backend = select(settings, "识别方式", ["自动 GPU / CPU", "仅 CPU"])
    else:
        view.input_source = source
        view.refresh_button = refresh
        view.input_hint = tk.StringVar()
        view.mode = select(settings, "翻译方式", MODES)
        view.mode.current(0 if dedicated_key() else 1)
        view.mode.bind("<<ComboboxSelected>>", lambda _: view.update_mode_hint())
        view.privacy = tk.StringVar()
        label(settings, textvariable=view.privacy, size=9, fg=QUIET, wraplength=px(252),
              justify="left").pack(fill="x", pady=px(8))
        view.key_button = action(settings, "设置 API 密钥", view.configure_key, "settings")
        view.key_button.pack(anchor="w")
        view.update_mode_hint()
    actions = tk.Frame(settings, bg=BG)
    actions.pack(fill="x", pady=(px(21), px(10)))
    start = action(actions, "开始字幕" if quick else "开始翻译", view.start, "play", True)
    stop = action(actions, "停止", view.stop, "pause")
    start.pack(side="left")
    stop.pack(side="left", padx=px(9))
    stop.configure(state="disabled")
    if quick:
        view.start_btn, view.stop_btn = start, stop
    else:
        view.start_button, view.stop_button = start, stop
    view.level = ttk.Progressbar(settings, maximum=1)
    view.level.pack(fill="x", pady=(px(4), px(10)))
    label(settings, textvariable=view.status, fg=MINT, size=10, wraplength=px(248),
          justify="left").pack(fill="x")
    panel = tk.Frame(root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
    panel.pack(side="right", expand=True, fill="both", padx=(0, px(18)), pady=px(17))
    toolbar = tk.Frame(panel, bg=PANEL)
    toolbar.pack(fill="x", padx=px(18), pady=px(12))
    symbol(toolbar, "head", px(21)).pack(side="left")
    label(toolbar, "滚动字幕" if quick else "会议记录", 12, INK, True).pack(side="left", padx=px(9))
    action(toolbar, "清空", view.clear).pack(side="right")
    if not quick:
        action(toolbar, "导出", view.export).pack(side="right", padx=px(6))
        action(toolbar, "悬浮字幕", view.toggle_overlay, "cue").pack(side="right")
    tk.Frame(panel, height=1, bg=LINE).pack(fill="x")
    label(panel, textvariable=view.note if quick else view.warning, fg=QUIET, size=9,
          wraplength=px(470), justify="left").pack(side="bottom", fill="x", padx=px(18), pady=px(11))
    tk.Frame(panel, height=1, bg=LINE).pack(side="bottom", fill="x")
    box = tk.Text(panel, bg=PANEL, fg=INK, insertbackground=MINT, relief="flat", bd=0,
                  wrap="word", padx=px(20), pady=px(15), spacing2=px(3), height=3,
                  font=("Segoe UI", 16 if quick else 14), state="disabled")
    scroll = ttk.Scrollbar(panel, command=box.yview)
    def position(first, last):
        scroll.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            scroll.pack_forget()
        elif not scroll.winfo_manager():
            scroll.pack(side="right", fill="y", before=box)
    box.configure(yscrollcommand=position)
    box.pack(fill="both", expand=True)
    box.tag_configure("time", foreground=MINT, font=("Segoe UI", 10), spacing3=px(5))
    box.tag_configure("draft", foreground="#96d5ff")
    box.tag_configure("en", foreground=INK if quick else MUTED, spacing3=px(5))
    box.tag_configure("zh", foreground=MINT if quick else INK,
                      font=("Microsoft YaHei UI", 13 if quick else 17), spacing3=px(10))
    view.empty = empty = tk.Frame(box, bg=PANEL)
    wave = tk.Canvas(empty, bg=PANEL, bd=0, highlightthickness=0, width=px(280), height=px(82))
    wave.pack()
    for j in range(-32, 33):
        x = px(140 + 4.2*j)
        h = px(1.2 + 32*math.exp(-j*j/270)*(.22 + abs(math.cos(j*.46))**3*.78))
        wave.create_line(x, px(41)-h, x, px(41)+h, width=px(2), capstyle="round",
                         fill=blend(MINT, "#2d4758", abs(j)/32))
    label(empty, "实时字幕" if quick else "英语  →  中文", 16, INK, True).pack(pady=px(8))
    label(empty, "点击「开始字幕」后，英文会边说边显示" if quick else
          "选择声音来源，点击「开始翻译」", 10, MUTED).pack()
    label(empty, "本地滚动预览  ·  不保存录音" if quick else
          "停顿后显示译文  ·  可导出双语记录", 9, QUIET).pack(pady=px(5))
    if quick:
        view.box = box
        box.mark_set("tail", "1.0")
        box.mark_gravity("tail", "left")
        view.clear()
    else:
        view.text = box
        view.placeholder()


class Meeting(App):
    def build_ui(self, root):
        workspace(self, root, False)

    def placeholder(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.empty.place(relx=.5, rely=.47, anchor="center")

    def add_caption(self, caption):
        self.empty.place_forget()
        follow = self.text.yview()[1] > .995
        offset = self.text.index("@0,0")
        super().add_caption(caption)
        if not follow:
            self.text.yview(offset)


class Live(Window):
    def build_ui(self, root):
        workspace(self, root, True)

    def clear(self):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.mark_set("tail", "1.0")
        self.box.configure(state="disabled")
        self.empty.place(relx=.5, rely=.47, anchor="center")

    def display(self, en, zh, final):
        if en:
            self.empty.place_forget()
        super().display(en, zh, final)

    def on_level(self, value):
        self.level["value"] = value

    def lock(self, on):
        if not on:
            self.level["value"] = 0
        super().lock(on)


class Studio:
    def __init__(self, root, args=()):
        self.root, self.args = root, args
        self.pages = {}
        self.active = None
        self.closing = False
        self.tabs = []
        self.motion = Tween(root)
        self.scale = root.winfo_fpixels("1i") / 96
        px = self.px
        theme(root, px)
        root.configure(bg=BG)
        root.title("MeetingTranslator")
        width = min(px(1080), root.winfo_screenwidth()-px(30))
        height = min(px(792), root.winfo_screenheight()-px(90))
        root.geometry(f"{width}x{height}+{(root.winfo_screenwidth()-width)//2}+{(root.winfo_screenheight()-height)//3}")
        root.minsize(min(px(840), root.winfo_screenwidth()-px(30)),
                     min(px(608), root.winfo_screenheight()-px(90)))
        self.icon = artwork("logo", px(32))
        root.iconphoto(True, self.icon)
        top = tk.Frame(root, bg=BAR)
        top.pack(fill="x")
        symbol(top, "logo", px(29)).pack(side="left", padx=(px(20), px(9)))
        label(top, "MeetingTranslator", 13, INK, True).pack(side="left", padx=(0, px(24)))
        self.pin = tk.BooleanVar()
        check(top, "置顶", self.pin, lambda: root.attributes("-topmost", self.pin.get())).pack(side="right", padx=px(17))
        for i, name in enumerate(TABS):
            tab = tk.Button(top, text=name, font=("Microsoft YaHei UI", 11, "bold"),
                            fg=MUTED, bg=BAR, bd=0, relief="flat", cursor="hand2",
                            activeforeground=MINT, activebackground=BG,
                            highlightthickness=0, padx=px(14), pady=px(15),
                            command=lambda n=i: self.select(n))
            tab.pack(side="left")
            tab.bind("<Enter>", lambda _, b=tab: b.configure(bg=BG))
            tab.bind("<Leave>", lambda _, b=tab: b.configure(bg=BAR))
            tab.bind("<Return>", lambda _, n=i: self.select(n))
            self.tabs.append(tab)
            root.bind(f"<Control-Key-{i+1}>", lambda _, n=i: self.select(n))
        self.line = tk.Frame(top, bg=MINT, height=px(3))
        for tab in self.tabs:
            tab.bind("<Map>", lambda _: root.after_idle(self.align))
        self.notice = tk.StringVar()
        self.banner = label(root, textvariable=self.notice, fg="#ffd193", size=10)
        self.container = tk.Frame(root, bg=BG)
        self.container.pack(fill="both", expand=True)
        self.container.rowconfigure(0, weight=1)
        self.container.columnconfigure(0, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<F8>", self.toggle_cue)
        root.update_idletasks()
        self.select(initial_page(args))

    def align(self, _=None):
        if self.active is not None:
            self.motion.stop()
            tab = self.tabs[self.active]
            self.line.place(x=tab.winfo_x()+self.px(11), rely=1, anchor="sw",
                            width=max(1, tab.winfo_width()-self.px(22)))

    def px(self, value):
        return round(value * self.scale)

    def toggle_cue(self, _=None):
        view = self.pages.get(self.active)
        if isinstance(view, InterviewWindow):
            view.cue.hide() if view.cue.win else view.cue.show()

    def build(self, n):
        frame = tk.Frame(self.container, bg=BG)
        try:
            if n == 0:
                view = Meeting(frame)
            elif n == 1:
                view = Live(frame)
            else:
                deck = load_practice(["--theinterviews" if "--theinterviews" in self.args else "--library"])
                if not deck:
                    raise FileNotFoundError("面试题库配置不可用")
                cards = deck.cards
                if not cards:
                    raise FileNotFoundError("未选择本地面试题库")
                view = InterviewWindow(frame, cards, deck)
            frame.grid(row=0, column=0, sticky="nsew")
            return view
        except Exception:
            frame.destroy()
            raise

    def select(self, n):
        if n == self.active or self.closing:
            return
        old = self.pages.get(self.active)
        if old and old.session:
            self.notice.set("    请先停止当前收音，再切换功能。")
            self.banner.pack(before=self.container, fill="x", pady=5)
            self.root.after(3000, self.banner.pack_forget)
            return
        self.banner.pack_forget()
        if n not in self.pages:
            try:
                self.pages[n] = self.build(n)
            except Exception as exc:
                if "--self-test" in self.args:
                    raise
                messagebox.showerror("功能未打开", f"{TABS[n]} 加载失败，请检查本机文件。\n{type(exc).__name__}", parent=self.root)
                if old is None and n != 0:
                    self.select(0)
                return
        if isinstance(old, InterviewWindow):
            old.cue.hide()
        if isinstance(old, Meeting) and old.overlay and old.overlay.winfo_exists():
            old.toggle_overlay()
        self.active = n
        view = self.pages[n]
        if isinstance(view, Window):
            # Live captions and both practice views use identical audio models.
            # Reuse warm native handles without changing each view's decoder.
            for other in self.pages.values():
                if (isinstance(other, Window) and other is not view and other.models
                        and other.models.asr is not None and other.use_gpu == (view.backend.current() == 0)
                        and not view.models):
                    view.models = view.model_class(other.models.root)
                    view.use_gpu = other.use_gpu
                    for field in ("asr", "gpu", "fallback", "mt", "sp", "target_sp",
                                  "source_prefix", "source_suffix"):
                        setattr(view.models, field, getattr(other.models, field))
                    break
        view.root.tkraise()
        self.root.focus_set()
        self.root.title(f"MeetingTranslator   /   {TABS[n]}")
        for i, tab in enumerate(self.tabs):
            tab.configure(fg=MINT if i == n else QUIET)
        target = self.tabs[n]
        x = target.winfo_x()+self.px(11)
        width = max(1, target.winfo_width()-self.px(22))
        start = self.line.winfo_x() if old else x
        first = self.line.winfo_width() if old else width
        def draw(t):
            self.line.place(x=round(start+(x-start)*t), rely=1, anchor="sw",
                            width=round(first+(width-first)*t))
        self.motion.run(165, draw)

    def close(self):
        if self.closing:
            return
        meeting = self.pages.get(0)
        if meeting and meeting.captions and not messagebox.askyesno(
                "关闭 MeetingTranslator", "会议记录尚在窗口中，关闭前请按需导出。确定关闭？", parent=self.root):
            return
        self.closing = True
        self.motion.stop()
        for view in self.pages.values():
            if view.session:
                view.stop()
        self.finish_close()

    def finish_close(self):
        if any(view.session for view in self.pages.values()):
            self.root.after(50, self.finish_close)
            return
        for view in self.pages.values():
            if isinstance(view, InterviewWindow):
                view.close()
        self.root.destroy()


def main():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    gpu = ROOT / ".bench/gpu/nvidia"
    paths = [gpu / "cublas/bin", gpu / "cuda_runtime/bin", ROOT / ".bench/model-env/Lib/site-packages/torch/lib"]
    os.environ["PATH"] = os.pathsep.join([str(p) for p in paths if p.is_dir()] + [os.environ["PATH"]])
    if "--self-test" in sys.argv:
        from diagnostics import run_self_test
        args = sys.argv
        audio = args[args.index("--audio")+1] if "--audio" in args else None
        sys.exit(run_self_test(args[args.index("--self-test")+1], audio_path=audio))
    native_dpi()
    root = tk.Tk()
    root.withdraw()
    Studio(root, sys.argv[1:])
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
