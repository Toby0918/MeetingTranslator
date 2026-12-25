import json
import tempfile
import unittest
from pathlib import Path

from practice_deck import PracticeDeck


def entry(topic, cues):
    return dict(topic=topic, question=f"Tell me about {topic}?",
                answer=f"Example for {topic}.", note="练习要点", cues=cues)


class PracticeDeckTests(unittest.TestCase):
    def setUp(self):
        self.rows = [entry("framework", "playwright|typescript"),
                     entry("stability", "flaky tests|flaky playwright"),
                     entry("work", "remote")]
        self.deck = PracticeDeck(self.rows)

    def test_load_and_exact(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "cards.json"
            data.write_text(json.dumps(self.rows), encoding="utf-8")
            config = Path(folder) / "path.txt"
            config.write_text(str(data), encoding="utf-8-sig")
            deck = PracticeDeck.load(config)
            for i, card in deck.cards.items():
                self.assertEqual(deck.rank(card.question).choices, (i,))
                self.assertEqual(deck.notes[i], "练习要点")

    def test_specific_over_generic_and_asr(self):
        self.assertEqual(self.deck.rank("Do you know Type Script?").choices, (1,))
        self.assertEqual(self.deck.rank("Flaky Play Wright tests?").choices, (2,))
        self.assertEqual(self.deck.rank("What is this framework?").choices, ())

    def test_ambiguous_and_unknown(self):
        self.assertTrue(self.deck.rank("Remote TypeScript").uncertain)
        self.assertFalse(self.deck.rank("other topics").choices)

    def test_invalid_deck(self):
        for rows in ([], self.rows * 2, [entry("empty", "|")]):
            with self.assertRaises(ValueError):
                PracticeDeck(rows)
