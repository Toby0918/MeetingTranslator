"""Collect finalized ASR chunks into a question. No audio, disk or API access."""

import re

from interview_match import clean


def short_followup(text):
    return clean(text) in {"why", "why not", "how so", "what else", "then what", "and then", "which one"}


def intent(text):
    """Use the requested action and constraints, not an isolated noun."""
    s = clean(text)

    def has(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", s))

    if has(
        r"life (?:story|journey|journal|experience)|growing up|shaped (?:who|you)|changed (?:you|your life)"
    ) and not has(
        r"adversity|setback|struggle|challenge\w*|obstacle|overc\w*|hardship|difficult\w*|compar\w*|similar\w*|theme|song|character|proud|teach|initiative|what s a|journey to|academic journey|professional journey"
    ):
        return "motivation"
    if has(
        r"what (?:would|could|will) you teach|teach (?:anyone|somebody|someone|a stranger|one thing|any stranger|the world)|one (?:lesson|thing|skill) .*teach"
    ) and not has(r"teach .*?(?:python|coding|rpa|programming|sql|robotics)"):
        return "teach"
    if (
        has(
            r"journey|your story|your life|your path|your experience|represent\w* you|yourself|your growth"
        )
        and has(
            r"theme|song|music|public figure|movie|fictional|character|book|similarities|compare .*journey|soundtrack"
        )
    ) or has(r"song .*describe\w* you|theme song"):
        return "analogy"
    if has(
        r"where would you (?:be|go)(?: and why)?$|where would you want to (?:be|go)|what place would you|where .*anywhere|anywhere .*where|where .*spend .*day|where would you go (?:for fun|to relax|to unwind)"
    ) and not has(
        r"work|office|career|years|based|relocat\w*|internship|live|location of"
    ):
        return "place"
    if has(
        r"not (?:on|in|listed on) (?:your|the) (?:resume|cv)|outside (?:of )?your (?:resume|cv)"
    ) and has(r"proud|achievement|moment|accomplishment"):
        return "pride"
    if has(
        r"proud|proudest|pride|achievement|accomplishment|accomplished|not (?:on|in) your (?:resume|cv)|outside (?:of )?your resume"
    ) and not has(
        r"professional|at work|internship|academic|technical|software|at school|coding|project|on your team"
    ):
        return "pride"
    if has(
        r"initiative|took the lead|without (?:anyone )?being asked|without anyone asking|on your own initiative|self starter|proactive\w*|no one asked"
    ) and not has(
        r"at work|during .*internship|at .*company|at delifu|at school|in a team"
    ):
        return "initiative"
    if has(
        r"(?:good|great|strong|right|best|perfect) (?:fit|candidate)|why .*hire you|why .*choose you|why .*suited|qualifies you|qualified for|why .*fit .*role|what .*bring to (?:the team|this role)"
    ):
        return "fit"
    if has(
        r"(?:overcome|overcame|adversity|setbacks?|struggle\w*|challenge\w*|obstacle\w*|difficulty|difficulties|tough time|persever\w*|resilien\w*|failed|hardship\w*|difficult (?:moment|situation|time))"
    ) and has(
        r"(?:at|in|during|as a) (?:university|college|your studies|your college|a student)|academic|coursework"
    ):
        return "study"
    if has(
        r"skiing .*?(?:decision|learn|meaning|important)|(?:learn|why|choose|decision) .*skiing|family|parents?|dad|father|major decision|independent decision|own path|first big decision|personal decision|make your own decisions"
    ):
        return "motivation"
    if has(
        r"robot(?:ics)? (?:claw|gripper|design)|gripper|robotics competition|high school robot\w*"
    ):
        return "adversity"
    if (
        has(
            r"adversity|setbacks?|struggle\w*|challenge\w*|obstacle\w*|difficulty|difficulties|tough time|persever\w*|resilien\w*|hardship\w*|overcome|overcame|difficult (?:moment|situation|time)"
        )
        and (
            has(
                r"in (?:your )?life|life journey|life journal|personal (?:challenge|struggle|setback|obstacle)|growing up|life experience"
            )
            or not has(
                r"client|customer|technical|code|programming|project|arduino|work|internship|software|email|bot|automation|python|team|business|job|rpa|role|data|debug|ai|professional|during"
            )
        )
        and not has(
            r"how would you|what would you|how do you usually|how do you handle"
        )
    ):
        return "adversity"
    if has(
        r"hobb\w*|free time|outside (?:of )?(?:work|school|class)|for fun|skiing|outdoors|unwind|recharge|relax"
    ):
        return "outdoors"
    if has(
        r"personal projects?|side projects?|transcription|transcrib\w*|meeting translator|live captions?|real time captions?"
    ):
        return "projects"
    return ""


# ASR often inserts periods inside a single prompt or omits the question mark.
OPEN = re.compile(
    r"\b(?:if you (?:could|had|have|were|got|found)|^if(?=\s)|when you (?:think|look|reflect)|"
    r"you (?:could|can) introduce yourself|introduce yourself|i (?:wonder|am curious|want (?:you )?to know)|"
    r"(?:can|could|do|did|would|should|will|are|have|were|may) you|"
    r"what(?:'s)?|where|how|why|when (?:did|have|would|do)|who (?:would|is|do|did|has|was|inspired)|which|"
    r"tell (?:me|us)|describe|give (?:me|us)|explain|walk (?:me|us)|share (?:a|an|your)|"
    r"any (?:other |more |final )?questions?)\b",
    re.IGNORECASE,
)
FOLLOW = re.compile(
    r"^(?:and |so |then |but |like )*(?:what (?:was|were) the (?:result|outcome|impact)|what similarities|what makes you|how did (?:it|that)|why (?:is|was) that|why did you choose|what did you learn|what would you teach|why$|where would you (?:be|go)|who or what|what would be something that you re proud|what happened next|what would you change|how long|who helped|what was your role|what specifically|could you elaborate|what did you do first|how would you do it differently|how did you)\b"
)
ENDING = re.compile(
    r"\b(?:thank(?:s| you) (?:so much )?for your time|have a (?:nice|great) day)\b",
    re.IGNORECASE,
)
NOISE = re.compile(
    r"(?:\bright\?|\bcan (?:you|i) hear (?:me|you)(?: now)?[.?!]?|\b(?:sound|audio) (?:ok|okay)[.?!]?)$",
    re.IGNORECASE,
)
UNFINISHED = re.compile(
    r"\b(?:a|an|the|in|and|or|of|if|not|that|your|to|how|who|why would|what s|what was|what is|how did you|you would|you could|going to|such as|about|with|for|from)$"
)


class QuestionStream:
    """Keep short, relevant continuations across Whisper's up-to-six-second cuts."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.text = ""
        self.last = -100
        self.sent = ""

    def feed(self, line, now):
        line = line.strip()
        if not line:
            return
        if now - self.last > 8:
            self.reset()
        if NOISE.search(line):
            self.reset()
            return
        start = OPEN.search(line)
        if not start and ENDING.search(line):
            self.reset()
            return line
        s = clean(line)
        if (
            not start
            and not self.text
            and "?" in line
            and len(s.split()) >= 3
            and not re.search(r"\b(?:right|okay|yeah|you know)\?$", line, re.IGNORECASE)
        ):
            return line
        if not start and (
            not self.text
            or (
                self.sent
                and not re.match(
                    r"^(?:and|or|that|your|not|on|speak|like|but|without|outside|especially|in particular|specifically)\b",
                    s,
                )
            )
        ):
            if self.sent:
                self.reset()
            return
        continuation = self.text and (
            FOLLOW.search(s)
            or s.startswith(("and that of ", "speak to ", "and speak to "))
            or UNFINISHED.search(clean(self.text))
            or (not self.sent and clean(self.text).startswith(("if ", "when you")))
            or (start and start.start() > 0 and not self.sent)
        )
        if start and not continuation:
            # Retain a condition in the same sentence, but skip unrelated completed remarks.
            lead = re.split(r"(?<=[.!?])\s+", line[: start.start()])[-1].strip()
            self.text = (
                (lead + " " + line[start.start() :]).strip()
                if re.search(
                    r"\b(?:if|outside|apart from|other than|without|given|besides|in your|for this|at your|during|considering)\b",
                    lead,
                    re.IGNORECASE,
                )
                else line[start.start() :]
            )
            self.sent = ""
        else:
            self.text = (self.text + " " + line).strip()
        self.last = now
        if len(self.text) > 850:
            self.reset()
            return
        q = self.text
        key = intent(q)
        if UNFINISHED.search(clean(q)):
            return
        if clean(q).startswith("if ") and not re.search(
            r"\b(?:what|which|where|who|how|why|would you|could you|can you|will you)\b",
            q,
            re.IGNORECASE,
        ):
            return
        if clean(q).startswith("when you") and not re.search(
            r"\b(?:what|which|where|who|how|why|can you|could you)\b", q, re.IGNORECASE
        ):
            return
        if key == "pride" and re.search(
            r"\bor (?:an? )?(?:accomplished|accomplishment|achievement)\W*$",
            q,
            re.IGNORECASE,
        ):
            return
        # A rephrasing of the same question can still narrow the scope.
        # A result or comparison already covered by the answer need not restart it.
        if (
            self.sent
            and key
            and key == self.sent
            and not re.search(
                r"\b(?:how did|what did you learn|why did|what happened next|what would you change|how long|who helped|what was your role|what specifically|could you elaborate|what did you do first|how would you do it differently)\b",
                s,
            )
        ):
            return
        if self.sent and not start and not key:
            return
        self.sent = key or "complete"
        return q


class InterviewFlow:
    """Track what the interviewer has already explained in this session."""

    def __init__(self):
        self.process_explained = False
        self.duties_explained = False
        self.last = None
        self.last_closing = None

    def observe(self, line, now):
        s = clean(line)
        if "?" not in line:
            if re.search(
                r"\b(?:you (?:ll|will) meet with|next round of (?:this|the) (?:interview|internship)|(?:days?|weeks?) to hear back|we (?:will|ll) (?:contact|reach out|get back))\b",
                s,
            ):
                self.process_explained = True
            if re.search(
                r"\b(?:your (?:tasks|responsibilities|day to day)|you (?:ll|will) (?:be working on|work on|be responsible for)|within this internship|typical day (?:includes|involves|consists))\b",
                s,
            ):
                self.duties_explained = True
        gap = 0 if self.last is None else now - self.last
        self.last = now
        if "?" not in line and re.search(
            r"\b(?:thank you for your time|thanks for your time|have a (?:great|nice) day)\b",
            s,
        ):
            repeated = (
                self.last_closing is not None and 0 <= now - self.last_closing < 45
            )
            self.last_closing = now
            return "repeat_close" if repeated else ""
        if (
            gap > 10
            and re.match(
                r"^(?:(?:all right |okay |well )?(?:thank you|thanks)\b|all right$|okay$|if you (?:had|could|have)\b)",
                s,
            )
        ) or re.search(
            r"\b(?:now (?:let s|i d like to) (?:talk|move)|another (?:question|would be)|i want you to think about your life journey|a little information in regards|this is the (?:rpa )?internship)\b",
            s,
        ):
            return "listen"
        return ""

    def alternate(self, number):
        return (number == 20 and self.duties_explained) or (
            number == 21 and self.process_explained
        )
