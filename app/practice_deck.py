"""Local interview practice decks. No model calls, credentials or transcripts."""
import json
import re
import unicodedata
from pathlib import Path

from interview_match import Card, Result, clean


def normalize(text):
    s = clean("".join(ch for ch in unicodedata.normalize("NFKD", text)
                      if not unicodedata.combining(ch)))
    for pattern, token in [
        (r"play (?:wright|right|write)|playright|playwrite", "playwright"),
        (r"java script", "javascript"), (r"type script", "typescript"),
        (r"q a|quality assurance", "qa"), (r"a p i|apis", "api"),
        (r"the interviews|theinterviews ai", "theinterviews"),
        (r"google test|gtest", "googletest"), (r"c i", "ci"),
        (r"c plus plus", "cpp"), (r"end to end", "e2e"),
        (r"front end", "frontend"), (r"back end", "backend"),
    ]:
        s = re.sub(r"\b(?:" + pattern + r")\b", token, s)
    return s


class PracticeDeck:
    def __init__(self, rows):
        self.cards, self.notes, self.exact, self.rules = {}, {}, {}, []
        for i, row in enumerate(rows, 1):
            topic, question, answer, note, cues = (
                row[k].strip() for k in ("topic", "question", "answer", "note", "cues")
            )
            if not all((topic, normalize(question), answer, note, cues)) or normalize(question) in self.exact:
                raise ValueError("Invalid or duplicate practice question")
            self.cards[i] = Card(i, topic, question, answer)
            self.notes[i] = note
            self.exact[normalize(question)] = i
            for cue in cues.split("|"):
                phrase = normalize(cue)
                if not phrase:
                    raise ValueError("Empty cue")
                self.rules.append((phrase, frozenset(phrase.split()), i))
        if not self.cards:
            raise ValueError("Empty deck")

    @classmethod
    def load(cls, config):
        path = Path(config.read_text(encoding="utf-8-sig").strip())
        return cls(json.loads(path.read_text(encoding="utf-8-sig")))

    def reset(self):
        pass  # No cross-question state.

    def rank(self, text):
        s = normalize(text[-650:])
        if s in self.exact:
            return Result((self.exact[s],))
        words = set(s.split())
        scores = {}
        for phrase, terms, i in self.rules:
            if terms <= words:
                contiguous = f" {phrase} " in f" {s} "
                score = 4 * len(terms) + 2 * contiguous
                scores[i] = max(scores.get(i, 0), score)
        if not scores:
            return Result()
        best = max(scores.values())
        top = tuple(i for i, score in scores.items() if score == best)[:3]
        return Result(top, len(top) > 1)
