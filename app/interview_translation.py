"""Short employment phrases for the interview caption and replay windows."""

import re

from translation_quality import sentence_units

_NOUN = r"(?:internship|position|role|job|work|team)"
_MODE = r"(?:(?:fully|completely|entirely|100\s*%)[ -]+remote|remote|hybrid|on[ -]?site|in[ -]person)"
_SUBJECT = r"(?:(?:this|the|that|your|our) (?:rpa )?" + _NOUN + r"|this|it|that|we|you)"
_PREDICATE = (
    r"(?:is|are|will be|is going to be|are going to be|will work|work|will be working)"
)
_TAIL = (
    r"(?: to (?:be(?: in(?: this(?: sort of(?: internship)?)?)?)?|work in this role))?"
)
_STATEMENT = re.compile(
    rf"(?P<subject>{_SUBJECT}) (?P<verb>{_PREDICATE}) (?P<neg>not )?"
    rf"(?:(?:a|an) (?:rpa )?{_NOUN} (?:that|which) (?:is|will be|is going to be) |(?:a|an) )?"
    rf"(?P<mode>{_MODE})(?: (?:rpa )?{_NOUN})?{_TAIL}"
)
_QUESTION = re.compile(
    rf"(?:is|are|will) (?P<subject>{_SUBJECT}) (?:be )?(?P<neg>not )?(?:an? )?"
    rf"(?P<mode>{_MODE})(?: (?:rpa )?{_NOUN})?(?: or (?P<other>{_MODE}))?"
)
_CONDITION = re.compile(
    r"\s+(but|provided that|as long as|and|if|because|only if)\s+", re.IGNORECASE
)
_LINKS = {
    "but": "但",
    "provided that": "前提是",
    "as long as": "只要",
    "and": "并且",
    "if": "如果",
    "because": "因为",
    "only if": "前提是",
}


def _mode(value):
    if value == "remote":
        return "远程办公"
    if value.endswith("remote"):
        return "完全远程办公"
    if value == "hybrid":
        return "混合办公"
    return "现场办公"


def arrangement(source):
    """Only rewrite complete, recognized constructions. Keep the source ASR unchanged."""
    text = source.lower().replace("’", "'").strip()
    question = text.endswith("?")
    text = re.sub(r"[,?.!]+", " ", text)
    text = re.sub(r"\b(?:you know|i mean|um|uh)\b", " ", text)
    text = re.sub(
        r"\b(it|that|this|internship|role|position|job|team)'s\b", r"\1 is", text
    )
    text = re.sub(r"\b(it|we|you|that)'ll\b", r"\1 will", text)
    text = (
        text.replace("we're", "we are")
        .replace("you're", "you are")
        .replace("isn't", "is not")
        .replace("aren't", "are not")
        .replace("won't be", "will be not")
    )
    text = " ".join(text.split()).removeprefix("but ").removeprefix("and ")
    text = text.replace("will not be ", "will be not ")
    text = re.sub(r"^(?:so |well |actually )+", "", text)
    if re.search(r"\ban? (?:remote|hybrid)$", text):
        return None  # a remote control or a hybrid vehicle
    if re.fullmatch(_MODE, text):
        return _mode(text) + ("？" if question else "。")
    ask = _QUESTION.fullmatch(text)
    match = ask or _STATEMENT.fullmatch(text)
    if not match:
        return None
    subject = match["subject"]
    if subject in {"we", "you"}:
        label = "我们" if subject == "we" else "你"
    elif "internship" in text:
        label = "这份实习"
    elif "team" in text:
        label = "这个团队"
    elif re.search(r"\b(?:position|role|job|work)\b", text):
        label = "这个岗位"
    else:
        label = ""
    if "rpa" in text:
        label = label[:2] + " RPA " + label[2:]
    mode = _mode(match["mode"])
    if ask and ask["other"]:
        return (
            label
            + ("不是" if ask["neg"] else "是")
            + mode
            + "还是"
            + _mode(ask["other"])
            + "？"
        )
    if match["neg"]:
        return label + "不是" + mode + ("吗？" if ask or question else "。")
    if ask or question:
        return label + "是" + mode + "吗？"
    if label and label not in {"我们", "你"}:
        return f"{label}采用{mode}模式。"
    return label + mode + "。"


def translate_interview(text, translate):
    """Pass unrelated speech through unchanged, including multi-sentence text."""
    if re.fullmatch(r"(?:all right|alright)[.!]?", text.strip(), re.IGNORECASE):
        return "好的。"
    if not re.search(
        r"\b(?:remote|hybrid|on[ -]?site|in[ -]person)\b", text, re.IGNORECASE
    ):
        return translate(text)
    translated = []
    for unit in sentence_units(text):
        if translated and re.fullmatch(
            r"(?:and )?i think to be[.]*", unit, re.IGNORECASE
        ):
            # A dangling spoken lead-in continues in the next ASR segment.
            translated.append("我认为，要想……")
            continue
        value = arrangement(unit)
        if not value:
            split = _CONDITION.split(unit, maxsplit=1)
            if (
                not unit.endswith("?")
                and len(split) == 3
                and (head := arrangement(split[0]))
                and split[2].strip()
            ):
                tail = translate(split[2])
                value = head.rstrip("。") + "，" + _LINKS[split[1].lower()] + tail
        translated.append(value or translate(unit))
    return " ".join(translated)
