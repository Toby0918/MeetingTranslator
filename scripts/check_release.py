"""Inspect the actual PyInstaller archive before publishing."""
import re
import sys
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from runtime import MODEL_FILES

archive = CArchiveReader(sys.argv[1])
names = {name.replace("\\", "/").lower() for name in archive.toc}
if "public-edition.txt" not in names or any("meeting-en_zh" in n for n in names):
    raise SystemExit("Expected isolated public edition and generic translation model")
for model in MODEL_FILES:
    if "models/" + model not in names:
        raise SystemExit("Missing bundled model")
for name in names:
    if (name.endswith((".xlsx", ".jsonl", ".gguf", ".wav", ".env"))
            or any(x in name for x in ("my-profile.json", ".bench/", "runtime-config", "settings.json",
                                        "practice-", "-path.txt", "key-source", "interview-facts"))):
        raise SystemExit("Unexpected local data in archive")
def scan(data):
    if re.search(rb"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}", data):
        raise SystemExit("Possible credential in code")


for name, entry in archive.toc.items():
    if entry[-1] in ("s", "z", "m", "M"):
        if entry[-1] == "z":
            pyz = archive.open_embedded_archive(name)
            for module in pyz.toc:
                scan(pyz.extract(module, raw=True) or b"")
        else:
            scan(archive.extract(name))
print("Checked", len(names), "archive entries")
