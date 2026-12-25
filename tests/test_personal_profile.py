import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import personal_profile as pp
from interview_answers import practice_material
from runtime import data_dir


class ProfileTests(unittest.TestCase):
    def test_import_save_retrieve_delete(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(pp, "data_dir", return_value=Path(folder)):
            path = Path(folder) / "example.docx"
            with ZipFile(path, "w") as z:
                z.writestr("word/document.xml", '<d><p><t>I cataloged donated books. a@example.org</t></p></d>')
            text = pp.extract(path)
            self.assertNotIn("@", text)
            pp.save_profile("Librarian", text, "I played piano.")
            _, data = practice_material({"personal": pp.read_profile()}, None, "How did you organize donated books?")
            self.assertEqual(data["facts"], ["I cataloged donated books."])
            self.assertEqual(data["role"], "Librarian")
            pp.location().unlink()
            self.assertIsNone(pp.read_profile())

    def test_public_isolation(self):
        with patch("runtime.public_build", return_value=True):
            self.assertEqual(data_dir().name, "Profiles")

    def test_reject_private_information(self):
        for value in ("person@example.org", "1234567890", "https://example.org"):
            with self.assertRaises(ValueError):
                pp.compile_profile("", value, "")

    def test_guided_answer(self):
        obj = pp.compile_profile("", "我在学校参加了合唱团。", "协作 · 我请同学们分别提出方案。")
        self.assertEqual(pp.evidence(obj, "Describe a team conflict.")[1]["facts"],
                         ["协作 · 我请同学们分别提出方案。"])
