import threading
import unittest
from unittest.mock import patch
from interview_cue import sections
from interview_answers import Engine


class PracticeTests(unittest.TestCase):
    def test_short_cues_preserve_original_order(self):
        body = "First I checked the numbers. Then I read all the notes from our first review and talked to the person who had originally asked for the report."
        pages = sections(body)
        self.assertEqual(" ".join(pages), body)
        self.assertTrue(all(len(p.split()) <= 15 for p in pages))

    def test_alternative_is_not_spoken_as_one_answer(self):
        self.assertEqual(
            sections("First question?\n【或】\nAnother question?"), ["First question?"]
        )

    def test_cloud_is_independent_of_local_start(self):
        ready = threading.Event()
        release = threading.Event()

        def loading():
            ready.set()
            release.wait(5)

        with (
            patch("interview_answers.LocalModel") as model,
            patch("interview_answers.dedicated_key", return_value="dummy"),
            patch(
                "interview_answers.request_openai",
                return_value="I would check the numbers first.",
            ),
        ):
            model.return_value.start.side_effect = loading
            e = Engine()
            try:
                e.warm()
                self.assertTrue(ready.wait(1))
                e.ask({"facts": []}, True)
                self.assertEqual(e.events.get(timeout=2)[1], "OpenAI")
            finally:
                release.set()
                e.close()
