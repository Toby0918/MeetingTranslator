"""Local retrieval from the numbered practice cards. No network or speech storage."""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path


@dataclass(frozen=True)
class Card:
    number: int
    topic: str
    question: str
    answer: str

    @property
    def title(self):
        return f"Q{self.number:02d}  {self.topic}"


class CardReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards = {}
        self.n = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "article" and re.fullmatch(r"q\d+", a.get("id") or ""):
            self.n = int(a["id"][1:])
            self.topic = self.question = self.field = ""
            self.lines = []
            self.answer = False
        elif self.n is not None:
            if tag == "details":
                self.answer = "ans" in (a.get("class") or "").split()
            if tag in ("small", "h2", "p"):
                self.field = tag
                self.buf = []

    def handle_data(self, data):
        if self.n is not None and self.field:
            self.buf.append(data)

    def handle_endtag(self, tag):
        if self.n is None:
            return
        if tag == self.field:
            value = "".join(self.buf).strip()
            if tag == "small" and not self.topic:
                self.topic = re.sub(r"^\d+\s*", "", value.split("/")[0]).strip()
            elif tag == "h2":
                self.question = value
            elif self.answer and value:
                self.lines.append(value if tag == "p" else f"【{value}】")
            self.field = ""
        if tag == "details":
            self.answer = False
        if tag == "article":
            if self.n in self.cards or not all((self.topic, self.question, self.lines)):
                raise ValueError("题卡重复或不完整")
            self.cards[self.n] = Card(
                self.n, self.topic, self.question, "\n".join(self.lines)
            )
            self.n = None


def read_cards(path):
    reader = CardReader()
    reader.feed(Path(path).read_text(encoding="utf-8-sig"))
    reader.close()
    if set(reader.cards) != set(range(1, 29)):
        raise ValueError("需要 28 题的练习卡片")
    return reader.cards


def clean(text):
    text = re.sub("[^a-z0-9]+", " ", text.lower()).strip()
    for pattern, word in [
        (r"r p a|r pa|our pa|rpa", "rpa"),
        (r"a i", "ai"),
        (r"e mail", "email"),
        (r"c p t", "cpt"),
        (r"twelve", "12"),
        (r"auto mation", "automation"),
        (r"rock land|rogue land", "rockland"),
        (r"de li fu|del[iy] fu|de lifu|the leaf|deli food", "delifu"),
    ]:
        text = re.sub(r"\b(?:" + pattern + r")\b", word, text)
    return text


# One row per topic. Strong signals represent an intent, weak ones only a subject.
RULES = {
    1: r"how (?:are you|s it going|is your day|have you been)|how do you do|how s your day",
    2: r"about yourself|introduce yourself|your (?:educational )?background|walk .* (?:resume|education)|studying|your major",
    3: r"why (?:did you |do you |this |are you |would you )?(?:apply|choose|rockland|rpa|want|interest)|interested in|drew you|attract\w* you|appeal\w* to you|motivated you|why .*internship|what interests you|apply for|why .*rockland|what made you (?:want|apply|choose)|interested .*role|why .*bank",
    4: r"hope to (?:learn|gain|get|take)|want to learn|get out of|hoping to|like to learn|learn this summer|goals for (?:this|the) (?:internship|summer)|skills .*develop",
    5: r"your (?:specific |personal |main )?(?:contributions?|role|responsibilit\w*)|personally (?:do|work|build|contribute)|what (?:part|parts) did you|which parts .*you|specific role|what was your involvement|how did you (?:build|develop|design)|what did you contribute",
    6: r"how (?:does|did) .*work|in production|deployed|how far along|being used|live yet|real (?:customers|business)|current (?:status|stage)|prototype|what does .*do|walk .*email",
    7: r"(?:biggest |technical |difficult |toughest )?(?:challenge\w*|problem|obstacle|bug|issue)|troubleshoot\w*|overcome|workaround|api|debug\w*|something went wrong",
    8: r"test\w*|quality assurance|verif\w*|validat\w*|ensure accuracy|check .*accurat\w*|attachments?|ocr",
    9: r"what (?:exactly )?(?:is|s) rpa|rpa (?:mean|stand)\w*|understanding of (?:rpa|robotic)|(?:define|explain|describe) (?:rpa|robotic)|robotic process automation|(?:help|benefit)\w* .*bank|bank\w* .*benefit|rpa .*bank\w*|how .*use rpa|what .*rpa do|how .*rpa work",
    10: r"automation any ?where|automation in word|ui ?path|blue prism|rpa (?:tools?|platforms?|experience)|experience .*rpa|used .*automation (?:software|tools?)",
    11: r"sensitive|confidential\w*|security|secure\w*|protect\w*|privacy|customer data|customer information|data safe",
    12: r"arduino|audrino|smart home|iot|(?:code|coding|program\w*) .*?(?:independent\w*|yourself|own|without)|(?:independent\w*|yourself|own) .*?(?:code|coding|program\w*)|without (?:using )?ai|wrote yourself|programming languages?",
    13: r"delif[uo]|deli fu|zhejiang|previous internship|last internship|internship experience|intern at|summer internship .*learn|past internship|prior internship|what did you .*internship|your internship at",
    14: r"teamwork|collaborat\w*|non technical|nontechnical|cross functional|different (?:professional )?background|worked with (?:someone|others|people|a team)|work with .*team|outside .*team|communicat\w* .*technical",
    15: r"(?:3|three|five|5|few|next) (?:to (?:5|five) )?years|career (?:goals|plans|aspirations)|long term|see yourself",
    16: r"12 weeks?|full time|commut\w*|on site|onsite|transportation|travel to|drive to|availability|available|start date|when can you start|commit to|come (?:in|to the office)|get to (?:rockland|the office|our office)|get here|make it to .*office",
    17: r"authori[sz]\w*|work (?:permit|eligibility|legally)|legally (?:allowed|permitted|able)|eligible to work|right to work|cpt|permission to work",
    18: r"sponsor\w*|work visa|visa support|visa assistance|(?:need|require) (?:a )?visa|h 1 b",
    # Q19 uses the Q18 cue plus a time restriction.
    20: r"questions? (?:for|about)|questions? do you have|any questions|like to ask|ask (?:me|us)|like to know|(?:know|hear) (?:more )?about the team|anything you(?: d)? (?:want|like) to",
    21: r"other questions?|more questions?|any (?:last|final) questions?|anything else|next steps|next round|hiring process|interview process",
    22: r"(?:thanks|thank you) (?:so much )?for (?:your time|coming|joining|meeting|speaking|taking the time)|great (?:talking|speaking) (?:to|with) you|have a (?:nice|great) day",
    23: r"other (?:personal |side |software )?projects?|what else .*work|outside (?:of )?(?:class|school)|side projects?|another project|personal projects?",
    24: r"meeting ?translat\w*|caption\w*|speech recognition|translation (?:app|tool)|live translat\w*",
    25: r"financial (?:analysis|statement\w*|reports?|dashboard)|finance project|accounting (?:project|tool)",
    26: r"s n c|snc|compar\w* .*spreadsheet\w*|reconcil\w*|(?:task|process) .*automate\w*|automated a (?:task|process)|excel (?:reports?|files?|spreadsheets?)",
    27: r"latch|suppliers?|procurement|business rule|compar\w* .*quotes?|minimum order",
    28: r"ai (?:actually |specifically )?(?:did|do|write|wrote|help|contribut\w*|generat\w*)|(?:how much|what part\w*) .*ai|(?:use|using|rely on|used) (?:generative )?ai(?: tools?| coding)?|role .*ai (?:play|have)|ai .*portion|part .*coding tools|ai assisted|coding (?:assistant|agent)\w*",
}
CUES = {n: re.compile(r"\b(?:" + p + r")\b") for n, p in RULES.items()}
QUESTION = re.compile(
    r"\b(?:how|what|why|where|when|who|which|tell|describe|explain|walk|give|share|wondering|talk|discuss|elaborate|(?:are|do|can|could|would|will|have|did|were|should) you|is (?:it|there)|any .*questions?)\b"
)
FUTURE = re.compile(
    r"\b(?:future|later|eventually|ever|long term|after graduation|down the (?:road|line)|now or|at any (?:point|time))\b"
)
SUMMER = re.compile(
    r"\b(?:this summer|this (?:specific )?internship|internship (?:alone|itself|only|specifically)|just for|summer internship|for the summer|for (?:this|the) (?:role|position)|during the internship)\b"
)


@dataclass(frozen=True)
class Result:
    choices: tuple = ()
    uncertain: bool = False


class Matcher:
    def __init__(self, cards):
        self.exact = {clean(c.question): n for n, c in cards.items()}
        self.reset()

    def reset(self):
        self.current_question = ""
        self.history = ""
        self.last = -100
        self.draft = ""

    def rank(self, text):
        text = text[-650:]
        s = clean(text)
        if not s:
            return Result()
        if s in self.exact:
            return Result((self.exact[s],))
        if not (QUESTION.search(s) or "?" in text or CUES[22].search(s)):
            return Result()
        if CUES[18].search(s):
            if CUES[17].search(s) and not FUTURE.search(s):
                return Result((17, 19, 18), True)
            if FUTURE.search(s):
                return Result((18, 19, 17))
            if SUMMER.search(s):
                return Result((19, 18, 17))
            return Result((18, 19, 17), True)
        if CUES[17].search(s):
            return Result((17, 18, 19))
        if FUTURE.search(s) and re.search(r"now or|will you .*require", s):
            return Result((18, 19, 17), True)
        scores = {n: 10 for n, p in CUES.items() if p.search(s)}
        if "email" in s or "mail assistant" in s:
            scores.setdefault(5, 7)
            scores.setdefault(6, 6)
        if (
            1 in scores
            and "how are you" in s
            and not re.search(r"how are you(?: doing| today| feeling| this|$)", s)
        ):
            scores.pop(1)
        if 2 in scores and 15 in scores:
            scores.pop(2)
        if 11 in scores and 5 in scores:
            scores[11] += 2
        if 3 in scores and (
            "apply" in s or "why" in s or "interest" in s or "attract" in s
        ):
            scores[3] += 5
        if 21 in scores and 20 in scores and "any" in s:
            scores[21] += 2
        if (
            16 in scores
            and 17 not in scores
            and re.search(r"commut|drive to|on site|12 weeks?", s)
        ):
            scores[16] += 3
        if (
            5 in scores
            and 6 in scores
            and re.search(r"personally|contribut|your role|your specific", s)
        ):
            scores[5] += 3
        if 10 in scores and re.search(r"automation any ?where|tools?|used|platform", s):
            scores[10] += 3
        if 3 in scores and 9 in scores:
            scores[3] += 3
        if 8 in scores and 7 in scores and re.search(r"challenge|overcome|solve", s):
            scores[7] += 2
        if 12 in scores and "without" in s:
            scores[12] += 5
        for n in (11, 13, 14, 15, 16, 21, 23, 24, 25, 26, 27, 28):
            if n in scores:
                scores[n] += 3
        if 14 in scores and 13 in scores:
            scores[14] += 1
        if (20 in scores or 21 in scores) and 22 in scores:
            scores.pop(22)
        if 28 in scores and 12 in scores and "without" in s:
            scores.pop(28)
        if (
            28 in scores
            and "email ai" in s
            and not re.search(r"how much|ai tools|ai coding|ai do|ai help|ai play", s)
        ):
            scores.pop(28)
        ordered = tuple(sorted(scores, key=scores.get, reverse=True)[:3])
        return Result(
            ordered, len(ordered) > 1 and scores[ordered[0]] == scores[ordered[1]]
        )

    def update(self, text, final, now):
        """Only finalized chunks enter history. Each draft replaces the prior draft."""
        if now - self.last > 5.5:
            self.reset()
        self.last = now
        if not final and self.draft == text:
            return None
        self.draft = "" if final else text
        if not text:
            return None
        # Use the last question if a greeting and two phrases arrive together.
        text = re.split(r"(?<=\?)\s+(?=[A-Za-z])", text)[-1]
        own = self.rank(text)
        prefix = self.history
        if prefix and (
            re.search(
                r"^(?:so |and |now )?(?:what|where|why|how|tell me|do you|are you|can you|have you|could you|would you|will you)\b",
                clean(text),
            )
            and (own.choices or "?" in text)
        ):
            prefix = ""
        combined = (prefix + " " + text).strip()
        self.current_question = combined
        result = self.rank(combined) if prefix else own
        if final:
            self.history = (
                ""
                if ("?" in text and not result.uncertain) or result.choices == (22,)
                else " ".join(combined.split()[-36:])
            )
        return result
