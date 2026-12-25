"""Index local practice sources without changing the original documents."""

import json
import re
import tempfile
from functools import cached_property
from pathlib import Path

from interview_match import Result, read_cards
from interview_questions import QuestionStream, intent, short_followup
from practice_deck import PracticeDeck, normalize


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def source_rows(base, source):
    if source.get("starter"):
        yield dict(topic="澄清问题", question="Do you have any questions for us?",
                   answer="What would a successful first month look like in this role?",
                   note="询问第一个月的工作目标", cues="any questions for us")
        return
    if "pointer" in source:
        path = base / (base / source["pointer"]).read_text(encoding="utf-8-sig").strip()
    else:
        path = base / source["file"]
    if source.get("format") == "html":
        rows = [
            dict(topic=c.topic, question=c.question, answer=c.answer)
            for c in read_cards(path).values()
        ]
    else:
        rows = read_json(path)
    metadata = source.get("metadata", {})
    for row in rows:
        yield {**row, **metadata.get(normalize(row["question"]), {})}


class Library:
    def __init__(self, groups, labels=None, mentions=None):
        self.groups = groups
        self.labels = {"common": "通用 · 行为与生活", "all": "自动识别 · 全部岗位"}
        self.labels.update(labels or {})
        self.mentions = mentions or {}
        self.roles = ["common", *(k for k in groups if k != "common"), "all"]
        if not groups.get("common") or "all" in groups:
            raise ValueError("Invalid library roles")
        for role in groups:
            self.labels.setdefault(role, role)

    @classmethod
    def load(cls, config):
        settings = read_json(config)
        groups = {}
        for source in settings["sources"]:
            groups.setdefault(source["role"], []).extend(
                source_rows(config.parent, source)
            )
        extra = config.with_name("practice-extra.json")
        if extra.is_file():
            for row in read_json(extra):
                groups.setdefault(row.get("role", "common"), []).append(row)
        library = cls(groups, settings.get("labels"), settings.get("mentions"))
        library.descriptions = settings.get("descriptions", {})
        return library

    def deck(self, role):
        if role not in self.roles:
            raise ValueError("Unknown practice role")
        roles = list(self.groups) if role == "all" else [role]
        if "common" not in roles:
            roles.append("common")
        return LibraryDeck(self, role, roles)

    @classmethod
    def append(cls, config, role, row):
        """Validate against the latest sources, then replace only the local supplement."""
        library = cls.load(config)
        if role not in library.groups:
            raise ValueError("请选择具体岗位或通用题库。")
        question = normalize(row["question"])
        if not question or not all(row[k].strip() for k in ("topic", "answer", "note")):
            raise ValueError("请填写主题、英文问题、英文回答和中文要点。")
        if question in library.deck("all").exact:
            raise ValueError("这道题已在题库中，可在全部岗位中试匹配。")
        item = dict(row, role=role, cues=row["cues"].strip() or question)
        library.groups[role].append(item)
        library.deck("all")
        path = config.with_name("practice-extra.json")
        items = read_json(path) if path.exists() else []
        items.append(item)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
        try:
            temp.write_text(
                json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        return library


class LibraryDeck(PracticeDeck):
    def __init__(self, library, role, roles):
        self.library, self.role = library, role
        self.label = library.labels[role]
        self.variants = {}
        self.keys = {}
        aliases = {}
        # Group repeated wording and user-assigned intent keys before assigning view numbers.
        for scope in roles:
            for item in library.groups[scope]:
                q = normalize(item["question"])
                key = item.get("key") or q
                n = aliases.get(q) or self.keys.get(key) or len(self.variants) + 1
                if self.keys.get(key, n) != n:
                    raise ValueError("Conflicting question keys")
                aliases[q] = self.keys[key] = n
                versions = self.variants.setdefault(n, [])
                if item.get("preferred"):
                    versions.insert(0, (scope, item))
                else:
                    versions.append((scope, item))
        rows = []
        for versions in self.variants.values():
            cues = "|".join(dict.fromkeys(row["cues"] for _, row in versions))
            rows.append(dict(versions[0][1], cues=cues))
        super().__init__(rows)
        self.exact.update(aliases)

    def mentioned(self, s):
        return {
            role
            for role, phrases in self.library.mentions.items()
            if any(f" {normalize(p)} " in f" {s} " for p in phrases)
        }

    @cached_property
    def fallback(self):
        return self.library.deck("all") if self.role not in ("common", "all") else None

    def company_prompt(self, text):
        s = normalize(text)
        return (
            not self.mentioned(s)
            and not re.search(
                r"\b(qa|bank|testing|playwright|automation|software)\b", s
            )
            and bool(
                re.search(
                    r"\b(why (?:us|here|this (?:company|position|role|internship))|"
                    r"why .*?(?:work here|join us|choose us|our company|this company|apply|this role|this position|this internship)|"
                    r"(?:know|like|interests? you|attracted you).*?(?:our company|about us|this role|this position))\b",
                    s,
                )
            )
        )

    def has_question(self, text):
        s = normalize(text)
        return s in self.exact or (
            self.fallback is not None and s in self.fallback.exact
        )

    def lookup(self, text, primary=None):
        """Return the deck alongside its local card numbers, keeping the practice list intact."""
        if primary is None:
            primary = self.rank(text)
        if self.fallback is None:
            return self, primary
        s = normalize(text)
        if self.company_prompt(text):
            if not primary.choices and s.startswith("why "):
                primary = self.rank(
                    "Why this position?"
                    if re.search(r"\b(role|position|internship)\b", s)
                    else "Why us?"
                )
            return self, primary
        # An exact question from another role beats a loose keyword hit, but
        # keep this role's version when the same intent is already available.
        exact = self.fallback.exact.get(s)
        if exact and s not in self.exact and not self.mentioned(s):
            for _, row in self.fallback.variants[exact]:
                local = self.exact.get(normalize(row["question"]))
                if local:
                    return self, Result((local,))
            return self.fallback, Result((exact,))
        if not primary.choices:
            other = self.fallback.rank(text)
            if other.choices:
                return self.fallback, other
        return self, primary

    def answer_index(self, n, text):
        if self.role == "all":
            s = normalize(text)
            named = self.mentioned(s)
            for j, (role, _) in enumerate(self.variants[n]):
                if role in named:
                    return j
            if not self.variants[n][0][1].get("preferred"):
                for j, (_, row) in enumerate(self.variants[n]):
                    if normalize(row["question"]) == s:
                        return j
        return 0

    def rank(self, text):
        s = normalize(text[-650:])
        named = self.mentioned(s)
        if (
            not s
            or len(named) > 1
            or named
            and self.role != "all"
            and self.role not in named
        ):
            return Result()
        if named and self.role == "all":
            role = next(iter(named))
            if role not in self.library.groups:
                return Result()
            scoped = self.library.deck(role)
            result = scoped.rank(text)
            numbers = tuple(
                self.exact[normalize(scoped.cards[i].question)] for i in result.choices
            )
            return Result(numbers, result.uncertain)
        if s in self.exact:
            return Result((self.exact[s],))
        if re.fullmatch(r"what(?: s| is) (?:something|one thing) you(?: re| are) still working on", s):
            return super().rank("greatest weakness")
        key = behavioral_key(s)
        if (
            key == "pride"
            and "achievement" in self.keys
            and not re.search(
                r"\b(personal|life|outside|beyond|not on|not in|resume|cv|non work)\b",
                s,
            )
        ):
            key = "achievement"
        if key in self.keys:
            return Result((self.keys[key],))
        result = super().rank(s)
        # A missed handoff is different from prioritizing tests under time pressure.
        coworker = r"\b(?:teammate|team member|colleague|coworker)\b"
        if re.search(coworker, s) and re.search(r"\b(?:miss\w*|late|delay\w*)\b.*\bdeadline\b", s):
            choices = tuple(i for i in result.choices if re.search(coworker, normalize(self.cards[i].question)))
            return Result(choices, len(choices) > 1)
        return result


def requires_generation(deck, result, text, prior=""):
    """A cue locates a candidate, but cannot override the requested task."""
    if result.uncertain or len(result.choices) != 1:
        return True
    s = normalize(text)
    if (getattr(deck, "role", None) == "all" and not deck.mentioned(s)
            and re.search(r"\bfirst (?:month|week|(?:30|thirty|90|ninety) days)\b", s)
            and not re.search(r"\b(qa|rpa|testing|bank|automation)\b", s)):
        return True
    if prior and re.fullmatch(r"(?:and )?what would you do differently(?: next time)?", s):
        return True
    if s in deck.exact:
        return False
    card = deck.cards[result.choices[0]]
    question = normalize(card.question)
    if (re.fullmatch(r"what(?: s| is) (?:something|one thing) you(?: re| are) still working on", s)
            and "improve" in question):
        return False
    key = behavioral_key(s)
    if key == "analogy" and "song" in s and "theme" not in s:
        return True
    if re.search(r"\b(?:in|using|only) (?:\d+|one|two|three|four|five) words?\b", s):
        return True
    if key and key in getattr(deck, "keys", {}) and deck.keys[key] == card.number:
        return False
    # A comparison, a scenario, a request for a story and a definition are
    # different tasks even when they mention exactly the same technical term.
    for constraint in (
        r"difference|differ|versus|compare|vs",
        r"if|suppose|imagine|would you do",
        r"tell me about a time|give me an example|how did you",
        r"explain|teach",
        r"disagree\w*|conflict\w*",
        r"before|after|without|during|halfway|despite",
        r"with|under",
    ):
        pattern = r"\b(?:" + constraint + r")\b"
        if re.search(pattern, s) and not re.search(pattern, question):
            return True
    ignore = set("a an the this that it your our my their to of for on in at from and or you we me us do does did what how is are would could can please tell about now".split())
    words = set(s.split()) - ignore - {"greatest", "biggest", "main", "respond"}
    evidence = set(normalize(card.question + " " + card.answer).split())
    for _, terms, n in deck.rules:
        if n == card.number and terms <= set(s.split()):
            evidence.update(terms)
    return bool(words and len(words & evidence) / len(words) < .65)


RESTART = re.compile(
    r"\b(?:how|what|where|when|why|which|who|can|could|do|did|would|have|tell|describe|explain)\b",
    re.I,
)


def repeated_start(first, second):
    a, b = normalize(first).split(), normalize(second).split()
    if not a or not b or not RESTART.fullmatch(a[0]):
        return False
    return a == b or (min(len(a), len(b)) >= 4 and a[:4] == b[:4]) or (
        len(a) >= 2 and a == b[:len(a)]
    )


def latest_take(line):
    """Trim a restarted question, keeping genuine follow-ups and conditions."""
    # Only trim a stutter before a full question opener, never inside a name.
    start = re.match(r"^(?:[a-z]+[-–—,\s]+)+", line, re.I)
    if start:
        for match in reversed(list(RESTART.finditer(line))):
            if not match.start() or match.start() > start.end():
                continue
            parts = re.findall("[a-z]+", line[:match.start()].lower())
            word = match.group().lower()
            if parts and all(word.startswith(part) or
                             (part[0] == word[0] and re.fullmatch(r"([a-z]{1,3})\1{2,}", part))
                             for part in parts):
                line = line[match.start():]
                line = line[0].upper() + line[1:]
                break
    for match in reversed(list(RESTART.finditer(line))):
        first, last = line[:match.start()].strip(), line[match.start():].strip()
        if not first or not repeated_start(first, last):
            continue
        if (normalize(first) == normalize(last)
                or first.endswith(("-", "–", "—", "...", "…"))
                or normalize(last).startswith(normalize(first) + " ")):
            return last
    return line


SCENE = re.compile(r"^(?:(?:so|now|okay|let s say) )*(?:imagine|suppose|picture|let s say|consider (?:this|a)|say (?:a|you|we))\b")
SCENE_ASK = re.compile(r"\b(?:what|how|which|why|where|who|when|(?:would|can|could|should|do|did|will) you)\b")
SWITCH = re.compile(r"^(?:moving on|switching gears|new topic|next question|let s (?:move on|switch|talk about)|on another note)\b")


class PracticeQuestions(QuestionStream):
    """Keep a short-lived qualifier for split prompts without joining unrelated questions."""

    def reset(self):
        super().reset()
        self.context = ""
        self.context_time = -100
        self.scene = ""
        self.scene_time = -100

    def feed(self, line, now):
        line = latest_take(line)
        spoken = normalize(line)
        if short_followup(spoken) and not self.scene:
            self.reset()
            return line
        if now - self.scene_time > 12 or SWITCH.match(spoken):
            self.scene = ""
        if SCENE.match(spoken):
            self.reset()
            self.scene_time = now
            if line.rstrip().endswith("?") or SCENE_ASK.search(spoken):
                return line
            self.scene = line
            return None
        if self.scene:
            if re.match(r"^(?:tell me about|describe your|introduce yourself|if you could)\b", spoken):
                self.reset()
            else:
                combined = self.scene + " " + line
                if len(combined) > 700:
                    self.reset()
                elif line.rstrip().endswith("?") or SCENE_ASK.search(spoken):
                    self.reset()
                    return combined
                else:
                    self.scene = combined
                    return None
        # A complete follow-up is a new turn. The conversation layer supplies
        # its referents, instead of splicing two completed questions together.
        if self.sent and line.rstrip().endswith("?") and not re.match(
            r"^(?:and |or |something |outside |not |without |in particular |what (?:was|were) the (?:outcome|result)\b)", spoken
        ):
            super().reset()
        if re.match(r"^(?:who|which|why|knowing |given |looking back )\b", spoken) and line.rstrip().endswith("?"):
            self.reset()
            return line
        if self.text.endswith(("-", "–", "—")) and latest_take(self.text + " " + line) == line:
            self.reset()
        independent = (self.sent and re.match(r"how did you (?!.*\b(?:it|this|that|these|those|them|there)\b)",
                                              normalize(line)))
        if self.text and (repeated_start(self.text, line) or independent):
            self.reset()
        if line.rstrip().endswith(("-", "–", "—", "...", "…")):
            self.text = line.strip()
            self.last = now
            self.sent = ""
            return None
        s = normalize(line)
        stamp = self.context_time
        context = self.context if now - stamp <= 8 else ""
        if context and (
            re.search(r"\b(proud\w*|achievement\w*|accomplish\w*)\b", context)
            and re.search(r"\b(resume|cv)\b", s)
            and re.search(r"\b(not|outside|beyond|isn t|wouldn t|won t|missing)\b", s)
            or re.search(r"\b(close|shut|open) (?:your |both )?eyes\b", context)
            and re.search(r"\b(where|which place|what place)\b", s)
            and not re.search(r"\b(job|work|years|career|live|based)\b", s)
        ):
            self.reset()
            return context + " " + line
        prompt = super().feed(line, now)
        if re.search(
            r"\b(proud\w*|achievement\w*|accomplish\w*|(?:close|shut|open) (?:your |both )?eyes)\b",
            s,
        ):
            self.context, self.context_time = s, now
        elif prompt:
            self.context = ""
        elif context:
            self.context, self.context_time = context, stamp
        if not prompt and line.rstrip().endswith("?") and self.text:
            prompt = self.text
            super().reset()
        return prompt


def behavioral_key(s):
    """Prefer explicit constraints over broad cue words such as 'project' or 'future'."""
    if re.fullmatch(r"(?:hi |hello )?how (?:are you(?: doing| feeling)?|do you feel)(?: in)? today", s):
        return "greeting"

    def has(pattern):
        return re.search(r"\b(?:" + pattern + r")\b", s)

    if has(r"visa|sponsor\w*|authori[sz]\w*|cpt|opt|work permit|immigration"):
        if has(r"visa|sponsor\w*"):
            if has(r"this internship|internship alone|this summer") and not has(
                r"future|later|after graduation"
            ):
                return "summer"
            return "sponsorship"
        return ""
    if has(r"another|other|second") and has(r"accomplishment|achievement|proud moment"):
        return "pride_alt"
    if has(r"skiing|ski|ski race") and has(
        r"why|proud|meant|meaningful|learn\w*|sixth"
    ):
        return "ski_follow"
    if (
        has(r"resume|cv")
        and has(
            r"not|isn t|wasn t|wouldn t|won t|outside|beyond|off|apart from|besides|missing|left out"
        )
        and has(r"proud\w*|achievement\w*|accomplish\w*|moment|success|done")
    ):
        return "pride"
    if has(r"similarities|similar to|relate to|in common|alike|parallels") and not has(
        r"compare\w*|choose|which|what (?:movie|song|book)|api|ui|testing|playwright"
    ):
        return "analogy_follow"
    if has(
        r"character|book|movie|song|story|film|theme|public figure|soundtrack|metaphor|analogy"
    ) and has(
        r"journey|life|yourself|your growth|personal growth|growing up|career|represent\w*|compare\w*|path|describes you"
    ):
        return "analogy"
    if has(
        r"eyes|teleport\w*|dream destination|travel anywhere|anywhere in the world"
    ) or (
        has(r"where|what place|which place")
        and has(r"go|visit|travel|right now|anywhere|spend|destination|like to be")
        and not has(
            r"work|office|career|job|years|relocat\w*|internship|based|professionally|graduat\w*|commute|live|future|team|company|school|college"
        )
    ):
        return "place"
    if (
        has(
            r"career (?:goals?|plans?|aspirations?|path|direction)|long term goals?|future plans?|professional goals?"
        )
        or has(
            r"where|yourself|want to be|plan\w*|goals?|hope|like to be|want to do|like to accomplish"
        )
        and has(r"years|future|long term|professionally|your career")
    ):
        return "future"
    if has(
        r"dream job|ideal job|kind of (?:work|job)|type of (?:work|job)|what .*do after graduation|what .*do (?:when|after) you graduate|what .*want to do$|do for a living|want to become"
    ):
        return "direction"
    if has(r"any (?:other|more|additional|further|follow up) questions"):
        return "asknext"
    if has(
        r"any questions|questions for (?:me|us)|questions do you have for (?:me|us)|like to ask us"
    ):
        return "askteam"
    if has(r"enjoy doing|do for fun|not working|off the clock") and not has(
        r"project|work on|software|testing|code"
    ):
        return "outdoors"
    if has(r"what .*want to (?:do|learn)|success\w*") and has(
        r"this internship|in this role"
    ):
        return "learn_role"
    if has(r"what .*working on|what .*learning") and has(
        r"currently|these days|lately|recently|right now"
    ):
        return "now"
    key = intent(s)
    if key == "fit" and not has(
        r"introduce|introduction|which internship|about yourself|your background"
    ):
        return ""
    if key == "adversity" and has(
        r"playwright|typescript|tests?|testing|qa|javascript|api|automation|technical"
    ):
        return "technical_challenge"
    if key == "outdoors" and has(r"projects?|software|built|develop\w*"):
        return ""
    return key
