import json
import tempfile
import unittest
from pathlib import Path

from practice_library import Library, PracticeQuestions, latest_take, requires_generation
from interview_match import Result


def row(key, question, cues, answer="Example"):
    return dict(
        key=key, topic=key, question=question, cues=cues, answer=answer, note="要点"
    )


class LibraryTests(unittest.TestCase):
    def test_scene_can_span_multiple_captions(self):
        for intro in ("Imagine a delivery is late.", "Suppose a delivery is late.",
                      "Picture a busy warehouse."):
            stream = PracticeQuestions()
            self.assertIsNone(stream.feed(intro, 1))
            self.assertIsNone(stream.feed("The team is short staffed.", 3))
            self.assertEqual(stream.feed("What would you check first?", 5),
                             intro + " The team is short staffed. What would you check first?")
            self.assertEqual(stream.feed("Who might disagree?", 7), "Who might disagree?")
            self.assertEqual(stream.feed(intro + " What would you check?", 10),
                             intro + " What would you check?")

    def test_abandoned_scene_is_not_reused(self):
        stream = PracticeQuestions()
        self.assertIsNone(stream.feed("Imagine a museum.", 1))
        self.assertEqual(stream.feed("Where would you start?", 20), "Where would you start?")
        self.assertIsNone(stream.feed("Suppose a delivery is late.", 22))
        self.assertEqual(stream.feed("Describe your ideal manager.", 24), "Describe your ideal manager.")

    def test_keep_conditions_before_question(self):
        for line in ("If your personality were a color, what would it be?",
                     "If a customer cannot log in, how would you help?",
                     "If the team were smaller, what would change?"):
            self.assertEqual(PracticeQuestions().feed(line, 1), line)
        stream = PracticeQuestions()
        self.assertIsNone(stream.feed("If your personality were a color,", 1))
        self.assertEqual(stream.feed("what would it be?", 2),
                         "If your personality were a color, what would it be?")

    def test_low_confidence_routes_to_generation(self):
        deck = Library({"common": [row("bug", "How do you report a bug?", "bug|report bug"),
                                   row("voice", "How do you test voice?", "voice")]}).deck("all")
        for q in ("How do you explain a bug to a child?", "What if someone disputes a bug?",
                  "How do you test voice with a noisy connection?"):
            self.assertTrue(deck.rank(q).choices)
            self.assertTrue(requires_generation(deck, deck.rank(q), q))
        self.assertTrue(requires_generation(deck, Result((1, 2), True), "What about voice and bug?"))
        for q in ("How do you report a bug?", "How would you report a bug?"):
            self.assertFalse(requires_generation(deck, deck.rank(q), q))

    def test_spoken_restarts(self):
        for prefix in ("Wha- Wha- Wha- ", "Wawawawa ", "What what ", "Wh- "):
            self.assertEqual(latest_take(prefix + "what did you do?"), "What did you do?")
        for q in ("How do you test end-to-end?", "What if you miss a deadline?", "How did you do it and what happened?"):
            self.assertEqual(latest_take(q), q)
        stream = PracticeQuestions()
        self.assertIsNone(stream.feed("Wha- Wha-", 1))
        self.assertEqual(stream.feed("What did you do?", 2), "What did you do?")

    def test_spoken_intents(self):
        deck = Library({"common": [row("greeting", "Hello", "hello"),
                                   row("time", "How do you prioritize tests?", "deadline")]}).deck("all")
        self.assertTrue(deck.rank("How do you feel in today?").choices)
        self.assertFalse(deck.rank("How do you feel for your first job?").choices)
        self.assertFalse(deck.rank("What if a teammate missed a deadline?").choices)

    def setUp(self):
        self.common = [
            row("pride", "An achievement outside your résumé?", "outside resume"),
            row("place", "Your favorite place?", "favorite place"),
            row("future", "What are your career goals?", "career goals"),
            row("analogy", "What song describes your journey?", "song life"),
            row("direction", "What work do you like?", "dream job"),
            row("initiative", "When did you take initiative?", "initiative"),
            row("analogy_follow", "What similarities do you see?", "similarities"),
        ]
        self.qa = [
            row("professional", "What achievement at work?", "achievement|project"),
            row(
                "future", "Where do you see yourself in five years?", "five years", "QA"
            ),
            row("test", "How do you test a browser?", "test browser|test"),
            row("learn", "How did you learn fast?", "took initiative"),
        ]
        self.groups = {
            "common": self.common,
            "qa": self.qa,
            "rpa": [
                row("future", "What are your long term goals?", "long term", "RPA"),
                row("bank", "Why this bank?", "why bank"),
            ],
        }
        self.library = Library(self.groups)
        self.deck = self.library.deck("qa")

    def test_shared_and_role_specific(self):
        self.assertEqual(len(self.deck.cards), 10)
        self.assertEqual(len(self.library.deck("all").cards), 11)
        self.assertEqual(self.deck.cards[2].answer, "QA")
        self.assertEqual(len(self.deck.variants[2]), 2)
        self.assertEqual(self.deck.rank("What are your career goals?").choices, (2,))
        self.assertEqual(self.library.deck("rpa").cards[1].answer, "RPA")
        self.assertFalse(self.deck.rank("Why this bank?").choices)
        self.assertFalse(self.library.deck("common").rank("Test browser").choices)

    def test_fallback_keeps_scope_and_prefers_current_role_for_shared_questions(self):
        other, result = self.deck.lookup("Why this bank?")
        self.assertEqual(other.role, "all")
        self.assertEqual(other.cards[result.choices[0]].topic, "bank")
        self.assertEqual(len(self.deck.cards), 10)
        self.assertTrue(self.deck.has_question("Why this bank?"))
        for prompt in ["What are your long term goals?", "What are your career goals?"]:
            view, result = self.deck.lookup(prompt)
            self.assertIs(view, self.deck)
            self.assertEqual(view.cards[result.choices[0]].answer, "QA")
        self.assertFalse(self.deck.lookup("How tall is that tree?")[1].choices)
        self.assertFalse(
            self.library.deck("common").lookup("Why this bank?")[1].choices
        )

    def test_automatic_company_disambiguation_and_role_isolation(self):
        lib = Library(self.groups, mentions={"qa": ["studio"], "rpa": ["bank"]})
        auto = lib.deck("all")
        self.assertTrue(auto.company_prompt("Why do you want to work here?"))
        self.assertFalse(auto.company_prompt("Why do you want to join our bank?"))
        self.assertFalse(auto.company_prompt("Where would you like to travel?"))
        view, result = lib.deck("qa").lookup("What are your career goals at this bank?")
        (n,) = result.choices
        j = view.answer_index(n, "What are your career goals at this bank?")
        self.assertEqual(view.variants[n][j][0], "rpa")

    def test_exact_external_question_beats_generic_keyword(self):
        self.groups["rpa"].append(
            row("finance", "What is your finance project?", "finance")
        )
        view, result = self.deck.lookup("What is your finance project?")
        self.assertEqual(view.cards[result.choices[0]].topic, "finance")
        self.assertEqual(self.deck.lookup("What project do you like?")[0].role, "qa")

    def test_same_question_without_explicit_key_and_new_role(self):
        two = dict(self.common[0], question="AN ACHIEVEMENT OUTSIDE YOUR RESUME!")
        del two["key"]
        lib = Library({"common": self.common, "new": [two]})
        self.assertEqual(len(lib.deck("new").cards), len(self.common))
        self.assertEqual(len(lib.deck("new").variants[1]), 2)

    def test_behavioral_specificity(self):
        for prompt, key in [
            (
                "What achievement are you most proud of that isn't on your resume?",
                "pride",
            ),
            ("Outside your CV, what accomplishment means the most to you?", "pride"),
            ("Close your eyes for five seconds. Where would you like to go?", "place"),
            ("If you could be anywhere right now, where would it be?", "place"),
            (
                "Where would you like to go in your career over the next five years?",
                "future",
            ),
            (
                "Where do you see yourself professionally a few years from now?",
                "future",
            ),
            ("What do you want to do after graduation?", "direction"),
            ("What movie character best represents your personal growth?", "analogy"),
            ("How are you similar to that character?", "analogy_follow"),
            ("Tell me about a time you took initiative.", "initiative"),
            (
                "What professional achievement in your project are you proud of?",
                "professional",
            ),
        ]:
            with self.subTest(prompt=prompt):
                result = self.deck.rank(prompt)
                self.assertFalse(result.uncertain)
                self.assertEqual(self.deck.cards[result.choices[0]].topic, key)

    def test_load_local_extension_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            config = base / "library.json"
            config.write_text(
                json.dumps({"sources": [{"role": "common", "file": "cards.json"}]})
            )
            (base / "cards.json").write_text(json.dumps(self.common))
            extra = base / "practice-extra.json"
            extra.write_text(json.dumps([dict(self.qa[2], role="example")]))
            self.assertEqual(len(Library.load(config).deck("example").cards), 8)
            extra.write_text(json.dumps([dict(self.qa[2], role="common")]))
            self.assertEqual(len(Library.load(config).deck("common").cards), 8)

    def test_preserve_aliases_within_role_and_avoid_unrelated_matches(self):
        rows = self.common + [row("future", "Where are you headed?", "headed")]
        deck = Library({"common": rows}).deck("common")
        self.assertEqual(len(deck.cards), len(self.common))
        self.assertEqual(deck.rank("Where are you headed?").choices, (3,))
        self.assertFalse(deck.rank("Will you need sponsorship in the future?").choices)
        self.assertFalse(deck.rank("How long will you work here?").choices)

    def test_split_constraints_expire_and_reset(self):
        stream = PracticeQuestions()
        stream.feed("What is your greatest achievement?", 0)
        prompt = stream.feed("Something that isn't listed on your résumé.", 3)
        self.assertEqual(self.deck.rank(prompt).choices, (self.deck.keys["pride"],))
        stream.feed("If you close your eyes for five seconds.", 8)
        stream.feed("You open them somewhere completely different.", 10)
        prompt = stream.feed("Where are you and why?", 12)
        self.assertEqual(self.deck.rank(prompt).choices, (self.deck.keys["place"],))
        stream.feed("Close your eyes.", 20)
        self.assertNotIn("eyes", stream.feed("Where are you and why?", 32))
        stream.feed("Close your eyes.", 40)
        stream.reset()
        self.assertNotIn("eyes", stream.feed("Where are you and why?", 41))

    def test_spoken_restart_in_one_or_two_chunks(self):
        q = "How did you check the inventory stay consistent?"
        first = "How did you check the inventories they consider-"
        stream = PracticeQuestions()
        self.assertEqual(stream.feed(first + " " + q, 1), q)
        self.assertIsNone(stream.feed(first, 3))
        self.assertEqual(stream.feed(q, 5), q)
        self.assertEqual(stream.feed(q + " " + q, 7), q)
        self.assertEqual(stream.feed("How did you prepare for the visit?", 8),
                         "How did you prepare for the visit?")

    def test_no_restart_on_genuine_followup(self):
        stream = PracticeQuestions()
        stream.feed("Tell me about a time you took initiative.", 1)
        prompt = stream.feed("What was the outcome?", 3)
        self.assertIn("initiative", prompt)
        self.assertIn("outcome", prompt)

    def test_named_employer_and_explicit_variant(self):
        lib = Library(self.groups, mentions={"qa": ["studio"], "rpa": ["bank"]})
        query = "What are your career goals at this bank?"
        self.assertFalse(lib.deck("qa").rank(query).choices)
        all_roles = lib.deck("all")
        for prompt in (query, self.groups["rpa"][0]["question"]):
            (n,) = all_roles.rank(prompt).choices
            j = all_roles.answer_index(n, prompt)
            self.assertEqual(all_roles.variants[n][j][0], "rpa")
        self.assertFalse(all_roles.rank("Studio or bank?").choices)

    def test_append_persists_and_preserves_sources_on_invalid_or_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            config = base / "library.json"
            config.write_text(
                json.dumps({"sources": [{"role": "common", "file": "cards.json"}]})
            )
            original = json.dumps(self.common)
            (base / "cards.json").write_text(original)
            question = row("new", "Do you play sports?", "")
            Library.append(config, "common", question)
            deck = Library.load(config).deck("common")
            self.assertEqual(deck.rank("Do you play sports?").choices, (8,))
            saved = (base / "practice-extra.json").read_bytes()
            for bad in [
                dict(question, question="DO YOU PLAY SPORTS!"),
                dict(question, question="What else?", answer=""),
            ]:
                with self.assertRaises(ValueError):
                    Library.append(config, "common", bad)
            self.assertEqual((base / "practice-extra.json").read_bytes(), saved)
            self.assertEqual((base / "cards.json").read_text(), original)
