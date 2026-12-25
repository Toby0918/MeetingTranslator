import unittest

from interview_answers import validate
from interview_chinese import CaptionContext, fixed_translation
from interview_questions import InterviewFlow, QuestionStream, intent


class ReplayRegression(unittest.TestCase):
    def test_acknowledgment_after_answer_only(self):
        state = InterviewFlow()
        self.assertFalse(state.observe("When did that happen?", 0))
        self.assertFalse(state.observe("All right.", 3))
        self.assertEqual(state.observe("Thank you. Now let me ask...", 31), "listen")
        self.assertFalse(state.observe("Thank you for your time.", 65))
        self.assertEqual(state.observe("Thanks for your time!", 80), "repeat_close")
        self.assertFalse(state.observe("Thanks for your time! Any questions?", 85))

    def test_ask_about_unexplained_topics(self):
        state = InterviewFlow()
        state.observe("What are your responsibilities?", 5)
        self.assertFalse(state.alternate(20))
        state.observe("Your responsibilities include testing.", 10)
        self.assertTrue(state.alternate(20))
        self.assertFalse(state.alternate(21))
        state.observe("It could take a few days to hear back.", 14)
        self.assertTrue(state.alternate(21))
        self.assertFalse(state.alternate(22))

    def test_conditional_not_an_offer(self):
        fragment = "you make it to the next round of this internship process. You'll meet with leadership for about a half an hour."
        for text in [
            fragment,
            "If " + fragment,
            "If " + fragment + " through Microsoft Teams.",
        ]:
            zh = fixed_translation(text)
            self.assertIn("如果", zh)
            self.assertIn("半小时", zh)
        self.assertFalse(fixed_translation("You made it to the next round."))
        self.assertFalse(fixed_translation("We will not meet with leadership."))

    def test_options_survive_splits(self):
        c = CaptionContext()
        c.prepare(
            "If you could compare your journey to that of a public figure or a character or",
            1,
        )
        c.prepare("theme from a movie series.", 4)
        zh = fixed_translation(
            c.prepare("book or song. Who or what would you choose and why?", 7)
        )
        for item in ("公众人物", "角色", "书籍", "歌曲", "为什么"):
            self.assertIn(item, zh)

    def test_audio_lag_vs_progress(self):
        self.assertIn("卡", fixed_translation("You were lagging, as you were saying."))
        self.assertFalse(fixed_translation("You were lagging behind your goals."))
        self.assertIn(
            "听不到", fixed_translation("I lost you. I'm unable to hear you.")
        )

    def test_cut_condition(self):
        c = CaptionContext()
        c.prepare("Or a moment in your life that you're extremely proud of.", 1)
        self.assertTrue(fixed_translation(c.prepare("That is not.", 2)).endswith("…"))
        self.assertIn("简历上没写", fixed_translation(c.prepare("your resume.", 4)))

    def test_keep_only_needed_context(self):
        c = CaptionContext()
        c.prepare("We work in teams. You must be willing to", 1)
        self.assertEqual(
            c.prepare("think creatively.", 2),
            "You must be willing to think creatively.",
        )
        c.prepare("What are you proud of?", 3)
        self.assertEqual(c.prepare("With that being said.", 5), "With that being said.")
        c.prepare("I think to be.", 6)
        c.prepare("Um.", 7)
        self.assertIn(
            "第一点", fixed_translation(c.prepare("Successful is number one.", 8))
        )

    def test_theme_parallel(self):
        data = {"facts": ["I chose to ski independently."], "_focus": "analogy"}
        with self.assertRaises(ValueError):
            validate("I like songs about learning new skills.", data)
        ans = "I like songs about going my own way. I decided to ski, like carving my own route down a mountain."
        self.assertEqual(
            validate(ans, data),
            "I like songs about going my own way. I decided to ski.",
        )

    def test_real_follow_up_is_kept(self):
        q = QuestionStream()
        self.assertTrue(q.feed("What is one personal challenge you overcame?", 1))
        follow = q.feed("And how did you do it?", 5)
        self.assertIn("how did you", follow)
        self.assertEqual(intent(follow), "adversity")

    def test_discard_topic_before_next_question(self):
        q = QuestionStream()
        q.feed("Describe a personal challenge you overcame.", 1)
        self.assertEqual(intent(q.feed("What would you teach a stranger?", 5)), "teach")

    def test_reconnect_phrasal_verbs(self):
        for first, second, expected in [
            ("We want to help.", "out the team.", "help out the team"),
            ("Could you follow.", "up next week?", "follow up"),
            ("We need to come.", "up with a plan.", "come up with"),
        ]:
            c = CaptionContext()
            c.prepare(first, 1)
            self.assertIn(expected, c.prepare(second, 2))
            self.assertEqual(c.prepare("Thank you.", 3), "Thank you.")

    def test_no_false_carryover(self):
        c = CaptionContext()
        c.prepare("Can I help?", 1)
        self.assertEqual(
            c.prepare("Out of curiosity, what do you think?", 2),
            "Out of curiosity, what do you think?",
        )
