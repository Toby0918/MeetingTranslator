"""Local smoke tests. No audio streams, personal data or online requests."""
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from core import Caption
from studio import Studio, initial_page


class StudioTests(unittest.TestCase):
    def test_legacy_routes(self):
        for args, tab in (([], 0), (["--quick"], 1), (["--library"], 2),
                          (["--theinterviews"], 2), (["--interview"], 2)):
            self.assertEqual(initial_page(args), tab)

    def test_navigation_keeps_transcript_and_prevents_background_capture(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Display not available")
        root.withdraw()
        self.addCleanup(root.destroy)
        fake = ([{"name": "Mock"}], "Mock")
        with patch("app.list_sources", return_value=fake), patch("quick_caption.list_sources", return_value=fake), \
                patch("app.load_api_key", return_value=""), patch("core.Session.start") as start:
            studio = Studio(root)
            meeting = studio.pages[0]
            meeting.add_caption(Caption("10:00", "Hello", "你好", .1))
            studio.select(1)
            live = studio.pages[1]
            self.assertEqual(live.source.current(), 0)
            live.display("partial", "", False)
            live.display("complete", "完成", True)
            self.assertNotIn("partial", live.box.get("1.0", "end"))
            live.session = Mock()
            studio.select(0)
            self.assertEqual(studio.active, 1)
            live.session = None
            studio.select(0)
            self.assertIn("你好", meeting.text.get("1.0", "end"))
            self.assertEqual(meeting.input_kind(), "system")
            start.assert_not_called()
