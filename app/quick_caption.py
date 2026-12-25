"""Optional local live preview. Leaves the original session and app unchanged."""

import os
import queue
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np
from core import Models, Segmenter, Session, list_sources
from deepseek_translation import TranslationError
from runtime import resolve_model_root

ROOT = Path(__file__).resolve().parents[1]


class QuickModels(Models):
    gpu = False
    fallback = ""

    def prepare(self, try_gpu):
        if self.asr is not None:
            return
        if try_gpu:
            try:
                from faster_whisper import WhisperModel

                candidate = WhisperModel(
                    str(self.root / "whisper-small.en"),
                    device="cuda",
                    compute_type="float16",
                    local_files_only=True,
                )
                # Run an actual decode before capture. Driver enumeration alone is insufficient.
                list(
                    candidate.transcribe(
                        np.zeros(16000, dtype=np.float32),
                        language="en",
                        beam_size=1,
                        temperature=0,
                    )[0]
                )
                self.asr = candidate
                self.gpu = True
                return
            except Exception as exc:
                self.fallback = type(exc).__name__
        from faster_whisper import WhisperModel

        self.asr = WhisperModel(
            str(self.root / "whisper-small.en"),
            device="cpu",
            compute_type="int8",
            cpu_threads=8,
            local_files_only=True,
        )
        self.gpu = False

    def translate(self, text):
        # Load Marian separately on demand, without loading a second Whisper.
        if self.mt is None:
            # GPU ASR and CPU translation are independent.
            from runtime import translation_directory
            import ctranslate2
            import sentencepiece

            folder = translation_directory(self.root)
            sp = sentencepiece.SentencePieceProcessor
            if (folder / "source.spm").is_file():
                self.sp = sp(model_proto=(folder / "source.spm").read_bytes())
                self.target_sp = sp(model_proto=(folder / "target.spm").read_bytes())
                self.source_prefix, self.source_suffix = [">>cmn_Hans<<"], ["</s>"]
            else:
                self.sp = self.target_sp = sp(model_proto=(folder / "sentencepiece.model").read_bytes())
                self.source_prefix, self.source_suffix = [], []
                folder = folder / "model"
            self.mt = ctranslate2.Translator(
                str(folder), device="cpu", compute_type="int8", intra_threads=4
            )
        return super().translate(text)


class QuickSession(Session):
    def __init__(
        self, models, device, emit, bilingual=True, try_gpu=True, input_kind="system"
    ):
        super().__init__(models, device, emit, input_kind=input_kind)
        self.bilingual = bilingual
        self.try_gpu = try_gpu
        self.preview_at = 0
        self.backend = ""

    def reset(self):
        self.seg = Segmenter(max_seconds=6 if self.models.gpu else 3)
        self.preview_at = 1.5
        self.emit("draft", ("", ""))

    def decode(self, audio, final):
        if audio is None or self.stop_event.is_set():
            return
        try:
            en = self.models.recognize(audio)
        except RuntimeError:
            if not self.models.gpu:
                raise
            self.emit("warning", "GPU 识别中断，正在切换到本地 CPU。")
            self.models.asr = None
            self.models.fallback = "runtime"
            self.models.prepare(False)
            self.seg.max_seconds = 3
            self.backend = "CPU · 3 秒短句"
            self.emit("status", self.backend)
            en = self.models.recognize(audio)
        if self.stop_event.is_set():
            return
        if not en:
            if final:
                self.emit("draft", ("", ""))
            return
        if self.bilingual:
            self.emit("draft", (en, ""))
            try:
                zh = self.models.translate(en)
            except TranslationError:
                # A partial word can fail quality checks. Retry on the next update.
                zh = "本句请核对英文原文。" if final else ""
            except Exception:
                self.bilingual = False
                self.emit("warning", "本地翻译不可用，已切换为英文字幕。")
                zh = ""
        else:
            zh = ""
        if not self.stop_event.is_set():
            self.emit("line" if final else "draft", (en, zh))

    def feed(self, block, caught_up=True):
        if block is None:
            self.reset()
            return
        phrase = self.seg.push(block)
        if phrase is not None:
            self.decode(phrase, True)
            self.preview_at = 1.5
        elif not self.seg.frames:
            self.preview_at = 1.5
        elif (
            self.models.gpu
            and caught_up
            and not self.seg.quiet
            and self.seg.samples >= self.preview_at * self.seg.rate
        ):
            self.decode(np.concatenate(self.seg.frames), False)
            self.preview_at = self.seg.samples / self.seg.rate + 1.3

    def flush(self):
        if self.seg.frames:
            self.decode(self.seg.flush(), True)
            self.preview_at = 1.5

    def run(self):
        capture = None
        q, done = queue.Queue(maxsize=120), threading.Event()
        try:
            self.emit("ready", "正在预热本地模型，请稍候…")
            self.models.prepare(self.try_gpu)
            if self.stop_event.is_set():
                return
            self.backend = "GPU · 滚动预览" if self.models.gpu else "CPU · 3 秒短句"
            if self.models.fallback:
                self.emit("warning", "GPU 不可用，已切换 CPU。")
            self.reset()
            capture = threading.Thread(target=self.capture, args=(q, done), daemon=True)
            capture.start()
            last = time.monotonic()
            while not self.stop_event.is_set():
                try:
                    block, stamp = q.get(timeout=0.1)
                except queue.Empty:
                    if done.is_set() or time.monotonic() - last >= 0.5:
                        self.flush()
                    if done.is_set():
                        break
                    continue
                if stamp - last > 0.5:
                    self.flush()
                last = stamp
                self.feed(block, q.qsize() <= 2)
        except Exception as exc:
            self.emit("error", "启动或识别失败，请尝试 CPU 模式。" + type(exc).__name__)
        finally:
            self.stop_event.set()
            if capture is not None:
                capture.join(timeout=3)
            self.done.set()
            self.emit("stopped", None)


class Window:
    model_class = QuickModels

    def __init__(self, root):
        self.root, self.events, self.session = root, queue.Queue(), None
        self.closing = False
        self.models = None
        self.use_gpu = None
        self.build_ui(root)
        self.refresh()
        if root is root.winfo_toplevel():
            root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll_id = root.after(35, self.poll)

    def build_ui(self, root):
        root.title("MeetingTranslator    /    低延迟字幕")
        root.geometry("840x490")
        root.minsize(610, 350)
        bg = "#112139"
        root.configure(bg=bg)
        self.controls = tk.Frame(root, bg=bg)
        self.controls.pack(fill="x", padx=16, pady=(14, 4))
        self.source = ttk.Combobox(
            self.controls, state="readonly", width=15, values=["电脑会议声音", "麦克风"]
        )
        self.source.current(0)
        self.source.pack(side="left")
        self.source.bind("<<ComboboxSelected>>", self.refresh)
        self.device = ttk.Combobox(self.controls, state="readonly")
        self.device.pack(side="left", expand=True, fill="x", padx=6)
        self.refresh_btn = ttk.Button(
            self.controls, text="刷新设备", command=self.refresh
        )
        self.refresh_btn.pack(side="left")
        row = tk.Frame(root, bg=bg)
        row.pack(fill="x", padx=16, pady=5)
        self.language = ttk.Combobox(
            row, state="readonly", width=15, values=["英文优先 + 中文", "仅英文"]
        )
        self.language.current(0)
        self.language.pack(side="left")
        self.backend = ttk.Combobox(
            row, state="readonly", width=14, values=["自动 GPU / CPU", "仅 CPU"]
        )
        self.backend.current(0)
        self.backend.pack(side="left", padx=6)
        self.start_btn = ttk.Button(row, text="开始字幕", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(
            row, text="停止", command=self.stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=6)
        self.pin = tk.BooleanVar()
        ttk.Checkbutton(
            row,
            text="置顶",
            variable=self.pin,
            command=lambda: root.attributes("-topmost", self.pin.get()),
        ).pack(side="right")
        self.status = tk.StringVar(
            value="本地处理  ·  点击开始后才采集  ·  不保存音频或文字"
        )
        self.note = tk.StringVar()
        tk.Label(root, textvariable=self.status, bg=bg, fg="#77E6C2", anchor="w").pack(
            fill="x", padx=16, pady=3
        )
        tk.Label(root, textvariable=self.note, bg=bg, fg="#FFD193", anchor="w").pack(
            fill="x", padx=16
        )
        self.box = tk.Text(
            root,
            wrap="word",
            bg="#162D47",
            fg="#FFFFFF",
            font=("Segoe UI", 16),
            padx=16,
            pady=10,
            relief="flat",
            state="disabled",
            height=4,
        )
        self.box.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        self.box.tag_configure("draft", foreground="#91DCFF")
        self.box.tag_configure(
            "zh", foreground="#B9E8DA", font=("Microsoft YaHei UI", 13)
        )
        self.box.mark_set("tail", "1.0")
        self.box.mark_gravity("tail", "left")

    def refresh(self, event=None):
        try:
            devices, default = list_sources(
                "microphone" if self.source.current() else "system"
            )
            names = [d["name"] for d in devices]
            self.device["values"] = names
            old = self.device.get()
            self.device.set(
                old
                if old in names
                else default
                if default in names
                else names[0]
                if names
                else ""
            )
            self.note.set(
                "浅蓝色英文为临时预览，后续会自动修正。"
                if names
                else "未找到设备，请连接后刷新。"
            )
        except Exception:
            self.device.set("")
            self.note.set("设备读取失败，请检查设备后刷新。")

    def lock(self, on):
        for w in (self.device, self.source, self.backend, self.language):
            w.configure(state="disabled" if on else "readonly")
        for w in (self.start_btn, self.refresh_btn):
            w.configure(state="disabled" if on else "normal")
        self.stop_btn.configure(state="normal" if on else "disabled")

    def start(self):
        if self.session or not self.device.get():
            return
        gpu = self.backend.current() == 0
        if self.models is None or self.use_gpu != gpu:
            self.models = self.model_class(resolve_model_root())
            self.use_gpu = gpu
        self.lock(True)
        self.note.set("浅蓝色英文为临时预览，请核对人名、数字和否定词。")
        self.session = QuickSession(
            self.models,
            self.device.get(),
            lambda k, v: self.events.put((k, v)),
            self.language.current() == 0,
            gpu,
            "microphone" if self.source.current() else "system",
        )
        self.session.start()

    def stop(self):
        if self.session:
            self.session.stop()
            self.stop_btn.configure(state="disabled")
            self.status.set("正在停止…")

    def display(self, en, zh, final):
        box = self.box
        box.configure(state="normal")
        box.delete("tail", "end-1c")
        if en:
            box.insert("end", en + "\n", "en" if final else "draft")
            if zh:
                box.insert("end", zh + "\n", "zh")
            if final:
                box.insert("end", "\n")
                box.mark_set("tail", "end-1c")
                if int(box.index("tail").split(".")[0]) > 180:
                    box.delete("1.0", "31.0")
        box.see("end")
        box.configure(state="disabled")

    def poll(self):
        for _ in range(150):
            try:
                k, v = self.events.get_nowait()
            except queue.Empty:
                break
            if k == "stopped":
                self.display("", "", False)
                self.session = None
                self.lock(False)
                self.status.set("已停止  ·  仅在本窗口保留近期字幕")
            elif k in ("error", "hint", "warning"):
                self.note.set(v)
            elif self.session and not self.session.stop_event.is_set():
                if k == "level" and hasattr(self, "on_level"):
                    self.on_level(v)
                elif k in ("draft", "line"):
                    self.display(*v, k == "line")
                elif k == "ready":
                    self.status.set(v)
                elif k == "status":
                    self.status.set(
                        "正在监听  ·  "
                        + self.session.audio_source
                        + "  ·  "
                        + self.session.backend
                        + "  ·  本机处理"
                    )
        if self.closing and not self.session:
            self.root.destroy()
        else:
            self.poll_id = self.root.after(35, self.poll)

    def close(self):
        self.closing = True
        if self.session:
            self.stop()
        else:
            self.root.after_cancel(self.poll_id)
            self.root.destroy()


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    lib = ROOT / ".bench/model-env/Lib/site-packages/torch/lib"
    if (lib / "cublas64_12.dll").is_file() and (lib / "cudnn64_9.dll").is_file():
        os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    try:
        Window(tk.Tk())
        tk.mainloop()
    except Exception as exc:
        messagebox.showerror(
            "低延迟字幕", "无法启动，请使用原版。" + type(exc).__name__
        )
