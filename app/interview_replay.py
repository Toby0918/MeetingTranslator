"""Play a local recording once, feeding the real caption session at playback speed."""

import os
import queue
import sys
import threading
import time
import tkinter as tk
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa
from faster_whisper.audio import decode_audio
from interview_caption import InterviewWindow, button, load_local, native_dpi
from quick_caption import QuickSession, resolve_model_root
from scipy.signal import resample_poly


class Playback(QuickSession):
    position = 0.0

    def capture(self, q, done):
        try:
            x = decode_audio(self.device_name, sampling_rate=16000)
            with pa.PyAudio() as audio:
                dev = audio.get_default_output_device_info()
                rate = int(dev["defaultSampleRate"])
                channels = min(int(dev["maxOutputChannels"]), 2)
                stream = audio.open(
                    format=pa.paFloat32,
                    channels=channels,
                    rate=rate,
                    output=True,
                    output_device_index=dev["index"],
                    frames_per_buffer=rate // 20,
                )
                try:
                    self.emit("status", "正在监听 · 录音回放 · " + self.backend)
                    self.emit(
                        "hint",
                        "原速回放 · 只识别此文件 · 回答间有较长静音 · 第一题 00:42",
                    )
                    for i in range(0, len(x), 1600):
                        while self.paused.is_set() and not self.stop_event.wait(0.05):
                            pass
                        if self.stop_event.is_set():
                            break
                        block = x[i : i + 1600]
                        out = resample_poly(block, rate, 16000)
                        stream.write(
                            np.repeat(out, channels).astype(np.float32).tobytes(),
                            exception_on_underflow=False,
                        )
                        self.position = (i + len(block)) / 16000
                        self.emit(
                            "level",
                            min(1.0, float(np.sqrt(np.mean(block * block))) * 10),
                        )
                        q.put((block, time.monotonic()), timeout=2)
                finally:
                    stream.stop_stream()
                    stream.close()
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            IndexError,
            OverflowError,
            queue.Full,
        ) as exc:
            self.emit("error", "回放中断 · " + type(exc).__name__)
            print("error", type(exc).__name__, flush=True)
        finally:
            done.set()


class ReplayWindow(InterviewWindow):
    def __init__(self, root, cards, path, *, autoplay=True):
        self.recording = path
        self.lines = 0
        super().__init__(root, cards)
        root.title("MeetingTranslator   /   面试录音回放")
        self.start_btn.configure(text="重新播放")
        self.pause_btn = button(self.stop_btn.master, "暂停", self.pause)
        self.pause_btn.pack(side="right", before=self.start_anchor, padx=4)
        self.pin.set(True)
        root.attributes("-topmost", True)
        if autoplay:
            self.root.after(200, self.start)
        else:
            self.note.set("原速回放 · 仅识别录音 · 麦克风关闭")
            self.show(
                "准备回放", "", "", "点击右上角「重新播放」从头开始 · 第一题约在 00:42"
            )
            self.pause_btn.configure(state="disabled")
        self.root.after(1000, self.progress)

    def update_device(self):
        self.detail.set(self.mode.get() + "  /  仅回放录音  ·  麦克风关闭")

    def start(self):
        if self.session:
            return
        self.clear()
        self.lines = 0
        self.status.set("正在预热…")
        self.controls.pack_forget()
        self.lock(True)
        self.pause_btn.configure(text="暂停", state="normal")
        gpu = self.backend.current() == 0
        if self.models is None or self.use_gpu != gpu:
            self.models = self.model_class(resolve_model_root())
            self.use_gpu = gpu
        self.session = Playback(
            self.models,
            str(self.recording),
            lambda k, v: self.events.put((k, v)),
            self.language.current() == 0,
            gpu,
        )
        self.session.paused = threading.Event()
        self.session.audio_source = "录音"
        self.session.start()

    def pause(self):
        if not self.session:
            return
        flag = self.session.paused
        if flag.is_set():
            flag.clear()
            self.pause_btn.configure(text="暂停")
        else:
            flag.set()
            self.pause_btn.configure(text="继续")

    def progress(self):
        if self.session:
            sec = int(self.session.position)
            prefix = "暂停" if self.session.paused.is_set() else "回放"
            if sec:
                self.short_status.set(f"{prefix}  {sec // 60:02d}:{sec % 60:02d}")
                self.started = time.monotonic() - self.session.position
            if sec < 10 or sec % 5 == 0:
                print(
                    "seconds",
                    sec,
                    "captions",
                    self.lines,
                    "AI",
                    self.mode.get(),
                    "auto",
                    self.auto.get(),
                    flush=True,
                )
        else:
            self.pause_btn.configure(state="disabled")
        if not self.closing:
            self.root.after(1000, self.progress)

    def display(self, en, zh, final):
        super().display(en, zh, final)
        if en and final:
            self.lines += 1

    def show(self, title, question, body, source="", n=None, options=()):
        super().show(title, question, body, source, n, options)
        if "短答" in title or "备用" in title or n or "未得到" in title:
            print("shown", title, "words", len(body.split()), flush=True)


def main():
    os.environ["HF_HUB_OFFLINE"] = "1"
    video = Path(sys.argv[1]).resolve(strict=True)
    native_dpi()
    root = tk.Tk()
    root.withdraw()
    ReplayWindow(root, load_local(), video, autoplay="--ready" not in sys.argv[2:])
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] != "--ready":
        with (
            Path(sys.argv[2]).open("w", encoding="utf-8", buffering=1) as log,
            redirect_stdout(log),
            redirect_stderr(log),
        ):
            main()
    else:
        main()
