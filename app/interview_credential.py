"""Read only the MeetingTranslator entry of a user-selected two-column workbook."""

import re
import os
from runtime import data_dir, public_build
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

BOOK = data_dir() / "interview-key-source.txt"


def read_project_key(path):
    with ZipFile(path) as book:

        def xml(name):
            if book.getinfo(name).file_size > 2_000_000:
                raise ValueError("oversized workbook")
            return ElementTree.fromstring(book.read(name))

        shared = (
            xml("xl/sharedStrings.xml")
            if "xl/sharedStrings.xml" in book.namelist()
            else []
        )

        def value(cell):
            if cell is None or cell.find("{*}f") is not None:
                return ""
            kind = cell.get("t")
            if kind == "inlineStr":
                entry = cell
            elif kind == "s":
                entry = shared[int(cell.findtext("{*}v"))]
            else:
                return ""
            return "".join(t.text or "" for t in entry.findall(".//{*}t")).strip()

        matches = []
        for row in xml("xl/worksheets/sheet1.xml").findall(".//{*}sheetData/{*}row"):
            idx = row.get("r")
            cells = {c.get("r"): c for c in row.findall("{*}c")}
            if value(cells.get("A" + idx)).casefold() == "meetingtranslator":
                matches.append(value(cells.get("B" + idx)))
        if len(matches) == 1 and re.fullmatch(r"sk-[a-zA-Z0-9_-]{18,}", matches[0]):
            return matches[0]
        return ""


_session_key = ""


def set_session_key(value):
    global _session_key
    _session_key = value.strip()


def dedicated_key():
    if _session_key:
        return _session_key
    if public_build():
        return os.environ.get("OPENAI_API_KEY", "").strip()
    try:
        target = Path(BOOK.read_text(encoding="utf-8-sig").strip())
        if target.is_absolute() and target.suffix.lower() == ".xlsx":
            if key := read_project_key(target):
                return key
    except Exception:
        pass
    return os.environ.get("OPENAI_API_KEY", "").strip()
