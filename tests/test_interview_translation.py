import unittest
from unittest.mock import Mock

from interview_translation import arrangement, translate_interview


class WorkArrangementTests(unittest.TestCase):
    def test_spoken_statement_and_previews(self):
        for line in (
            "This is an internship that's going to be fully remote.",
            "But it'll be, you know, fully remote.",
            "But it’ll be fully remote to be in this.",
            "But it'll be fully remote to be in this sort of internship.",
            "This is a fully remote RPA internship.",
            "The role is 100% remote.",
            "Fully-remote.",
        ):
            with self.subTest(line=line):
                mt = Mock(return_value="完全遥不可及")
                self.assertIn("完全远程办公", translate_interview(line, mt))
                mt.assert_not_called()

    def test_questions_and_alternatives(self):
        self.assertEqual(
            arrangement("Is this position fully remote or hybrid?"),
            "这个岗位是完全远程办公还是混合办公？",
        )
        self.assertEqual(
            arrangement("Will this internship be fully remote?"),
            "这份实习是完全远程办公吗？",
        )
        self.assertEqual(
            arrangement("Is this a fully remote job?"), "这个岗位是完全远程办公吗？"
        )

    def test_negation_and_office(self):
        for s in (
            "This isn't a fully remote role.",
            "We are not fully remote.",
            "The job will not be fully remote.",
            "It won't be fully remote.",
        ):
            self.assertIn("不是完全远程办公", arrangement(s))
        self.assertIn("混合办公", arrangement("This is a hybrid role."))
        self.assertIn("现场办公", arrangement("We work on-site."))

    def test_conditions_and_neighboring_sentences(self):
        mt = Mock(
            side_effect=lambda t: {
                "you must live in Boston.": "你必须住在波士顿。",
                "Does that work?": "这样可以吗？",
            }[t]
        )
        self.assertEqual(
            translate_interview(
                "The job is fully remote, but you must live in Boston. Does that work?",
                mt,
            ),
            "这个岗位采用完全远程办公模式，但你必须住在波士顿。 这样可以吗？",
        )
        self.assertEqual(
            translate_interview("It'll be fully remote. And I think to be.", mt),
            "完全远程办公。 我认为，要想……",
        )

    def test_unrelated_meanings_are_not_office_terms(self):
        for text in (
            "A remote village.",
            "The job requires remote access.",
            "The internship is in a remote area.",
            "This is a remote.",
            "There is a remote chance of rain.",
            "She bought a hybrid car.",
            "Use a remote control.",
            "The role involves a hybrid cloud.",
            "We have an on-site clinic.",
            "The server is fully remote.",
            "There will be an in-person interview.",
            "The job might not be fully remote.",
        ):
            with self.subTest(text=text):
                self.assertEqual(translate_interview(text, lambda t: t), text)

    def test_replay_and_live_use_the_same_interview_model(self):
        from interview_caption import InterviewModels, InterviewWindow
        from interview_replay import ReplayWindow
        from quick_caption import QuickModels, Window

        self.assertIs(InterviewWindow.model_class, InterviewModels)
        self.assertIs(ReplayWindow.model_class, InterviewModels)
        self.assertIs(Window.model_class, QuickModels)
