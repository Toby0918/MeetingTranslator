"""Checks shared by English suggestions, Chinese glosses and interim subtitles."""

import re

# A broken auxiliary followed by silence or filler is not evidence of inability.
BROKEN = re.compile(
    r"\b(?:did(?:n['’]t|\s+not)?\s+be\s+able\s+to|didn['’]t\s+mean\s+able\s+to|"
    r"i (?:wasn['’]t|was not|wouldn['’]t|couldn['’]t|didn['’]t)(?: be)?(?: able to)?(?:,?\s+(?:you know|um+|uh+))?[,.… ]*$)",
    re.IGNORECASE,
)
SKI = re.compile(r"\bski(?:s|ing|ed)?\b", re.IGNORECASE)
SOLO = re.compile(
    r"\b(?:ski(?:ing|ed)?|train(?:ed|ing)?|practice[ds]?|compete[ds]?|race[ds]?)\s+(?:all\s+)?"
    r"(?:by myself|on my own|alone|solo|independently|without (?:any )?(?:help|support|assistance))\b"
    r"|\b(?:solo|independently)\s+(?:ski|skied|skiing|train|compete)\b",
    re.IGNORECASE,
)
RANKS = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
]


def ungrounded(answer, data):
    facts = " ".join(data.get("facts", [])).casefold()
    s = answer.lower().replace("’", "'")
    if not facts.strip() and data.get("question"):
        # Unseen scenarios and explanations are still useful. Do not invent a
        # past, a degree or a personal preference when retrieval came up empty.
        if re.search(r"\b(?:i|my|we|our|me)\b", s) and not re.search(
            r"\b(?:i'd|i would|i could|i might|i'd like|let me clarify)\b", s
        ):
            return True
        if re.search(
            r"\b(?:i|we) (?:was|were|did|had|used|built|worked|led|won|studied|started|graduated|mentored|managed|achieved)\b",
            s,
        ):
            return True
    if not (SKI.search(facts) or SKI.search(s)):
        return False
    if not SKI.search(facts):
        return True
    if data.get("_focus") in {"pride", "analogy"} and not SKI.search(s):
        return True
    if not SKI.search(s):
        return False
    if re.search(
        r"\b(?:in high school|in college|during college|at university|as a child|when i was young)\b",
        s,
    ) and not re.search(r"\b(?:high school|college|university|child|young)\b", facts):
        return True
    if SOLO.search(s) and not SOLO.search(facts):
        return True
    # Neither discussing a choice nor receiving advice establishes who skied.
    if re.search(
        r"\bski(?:ing|ed)? (?:with|alongside|without|in|at) (?:my |a |the )?(?:parents?|father|dad|family|advisor|friends?|coach|team|[A-Z][a-z]+)\b",
        answer,
    ) and not re.search(r"\bski(?:ing|ed)? (?:with|alongside|without|in|at)\b", facts):
        return True
    rank = re.search(
        r"\b(?:placed|ranked|finished|came in|took|won)\s+(?:in\s+)?("
        + "|".join(RANKS)
        + r"|\d+(?:st|nd|rd|th))\b",
        s,
    )
    if rank and rank[1] not in facts:
        return True
    if any(
        word not in facts
        for word in re.findall(
            r"\b(?:medals?|champion(?:ship)?|podium|trophy|won|winner|victory|gold|silver|bronze|coach|trained|lessons|injury|solo|unassisted|self-taught)\b",
            s,
        )
    ):
        return True
    if data.get("_focus") == "analogy" and re.search(
        r"\b(?:taught me|made me|changed me|gave me|i became|transformed)\b", s
    ):
        return True
    return bool(
        data.get("_focus") == "pride"
        and "sixth" in facts
        and "first" in facts
        and (
            not re.search(r"\b(?:sixth|6th)\b", s)
            or not re.search(r"\bfirst (?:\w+ ){0,3}(?:decision|choice|time)\b", s)
        )
    )


def misleading(en, zh):
    if BROKEN.search(en):
        return True
    text = en.lower().replace("’", "'")
    if not re.search(r"\b(?:high school|secondary school)\b", text) and re.search(
        r"(?:读|上|在|念)高中|高中时|高中期间", zh
    ):
        return True
    if SKI.search(text):
        if (
            re.search(
                r"独自|单独|一个人|独立(?:地|去)?滑雪|自学滑雪|独力|独立参赛|自己一个人",
                zh,
            )
            and not re.search(r"\balone\b|\bsolo\b|\bby myself\b|self-taught", text)
            and not re.search(r"\bski(?:ing|ed)? (?:on my own|unaccompanied)\b", text)
        ):
            return True
        if re.search(
            r"奖牌|金牌|银牌|铜牌|冠军|夺冠|获奖|奖杯|赢得了?比赛", zh
        ) and not re.search(
            r"\b(?:medal|won|gold|silver|bronze|trophy|winner|champion|award)\b", text
        ):
            return True
        if re.search(r"\b(?:sixth|6th)\b", text) and not re.search(
            r"第\s*[六6]|名列\s*[六6]", zh
        ):
            return True
    if re.search(
        r"\b(?:couldn't|wasn't able to|could not|was unable to|was not able to)\b", text
    ) and not re.search("未|不|没|无法|难以", zh):
        return True
    return bool(
        re.search(
            r"\b(?:may|might|possibly|potentially|could take|if you make it)\b", text
        )
        and re.search("一定会|确[认定]了|已经通过|肯定|必定", zh)
    )
