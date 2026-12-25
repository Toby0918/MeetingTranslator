import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from deepseek_translation import OpenAITranslator
from interview_caption import load_practice
from practice_library import Library


class ReleaseTests(unittest.TestCase):
    def test_openai_routing(self):
        client = Mock()
        client.post.return_value.status_code = 200
        client.post.return_value.json.return_value = {
            "choices": [{"finish_reason": "stop", "message": {"content": "好的"}}]}
        agent = OpenAITranslator("test", client)
        self.assertEqual(agent.translate("OK"), "好的")
        self.assertEqual(client.post.call_args.args[0], "https://api.openai.com/v1/chat/completions")
        body = client.post.call_args.kwargs["json"]
        self.assertFalse(body["store"])
        self.assertNotIn("thinking", body)

    def test_clean_profile_can_save_and_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "practice-library.json"
            with patch("interview_caption.LIBRARY_CONFIG", config):
                self.assertEqual(len(load_practice(["--library"]).cards), 1)
                Library.append(config, "common", dict(topic="Example", question="How are you?",
                               answer="Fine.", note="问候", cues="how are you"))
                self.assertEqual(len(load_practice(["--library"]).cards), 2)
