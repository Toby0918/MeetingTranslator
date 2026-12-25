import unittest
from unittest.mock import Mock
import numpy as np
from quick_caption import QuickSession, TranslationError


class QuickCaptionTest(unittest.TestCase):
    def setUp(self):
        self.m = Mock(gpu=True, fallback="")
        self.m.recognize.side_effect = lambda audio: str(len(audio))
        self.m.translate.return_value = "译文"
        self.events = []
        self.q = QuickSession(
            self.m, "offline", lambda k, v: self.events.append((k, v))
        )
        self.q.reset()
        self.events.clear()
        self.sound = np.full(1600, 0.03, dtype=np.float32)
        self.silence = np.zeros_like(self.sound)

    def push(self, n, **kwargs):
        for _ in range(n):
            self.q.feed(self.sound, **kwargs)

    def test_english_then_chinese_then_single_final(self):
        self.push(14)
        self.assertFalse(self.events)
        self.push(1)
        self.assertEqual(
            self.events, [("draft", ("24000", "")), ("draft", ("24000", "译文"))]
        )
        for _ in range(5):
            self.q.feed(self.silence)
        self.q.flush()
        self.assertEqual(
            [v for k, v in self.events if k == "line"], [("32000", "译文")]
        )

    def test_no_cloud_or_translation_in_english_only(self):
        self.q.bilingual = False
        self.push(60)
        self.m.translate.assert_not_called()
        self.assertEqual(self.events[-1], ("line", ("96000", "")))

    def test_cpu_and_capture_gap(self):
        self.m.gpu = False
        self.push(10)
        self.q.feed(None)
        self.events.clear()
        self.push(29)
        self.assertEqual(self.events, [])
        self.push(1)
        self.assertEqual(self.events[-1], ("line", ("48000", "译文")))

    def test_backlog_suppresses_previews_not_finals(self):
        self.push(36, caught_up=False)
        self.assertFalse(self.events)
        self.q.flush()
        self.assertEqual(self.events[-1][0], "line")

    def test_stop_during_decode(self):
        self.m.recognize.side_effect = lambda audio: self.q.stop() or "cancelled"
        self.push(15)
        self.assertFalse(self.events)

    def test_bad_preview_does_not_disable_translation(self):
        self.m.translate.side_effect = [TranslationError("partial"), "最终译文"]
        self.push(15)
        self.q.flush()
        self.assertEqual(self.events[-1], ("line", ("24000", "最终译文")))

    def test_gpu_failure_retries_same_phrase(self):
        self.m.recognize.side_effect = [RuntimeError("device lost"), "recovered"]
        self.push(8)
        self.q.flush()
        self.m.prepare.assert_called_once_with(False)
        self.assertEqual(self.events[-1], ("line", ("recovered", "译文")))
        self.assertEqual(self.q.seg.max_seconds, 3)
