import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starter"))
import zcode_edit as e


class EditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.one = self.root / "one.py"
        self.two = self.root / "two.py"
        self.one.write_bytes(b"\xef\xbb\xbfvalue = 1\r\n")
        self.two.write_text("count = 2\n")

    def tearDown(self):
        self.tmp.cleanup()

    def proposal(self, *edits):
        return e.parse_proposal(json.dumps({"edits": list(edits)}), e.snapshots(self.root, [self.one, self.two]))

    def test_preview_does_not_write_and_apply_preserves_line_endings(self):
        changes = self.proposal({"path": "one.py", "old": "value = 1", "new": "value = 3"},
                                {"path": "two.py", "old": "count = 2", "new": "count = 4"})
        self.assertIn("+value = 3", e.diff(changes))
        self.assertEqual(self.one.read_bytes(), b"\xef\xbb\xbfvalue = 1\r\n")
        e.apply_changes(self.root, changes)
        self.assertEqual(self.one.read_bytes(), b"\xef\xbb\xbfvalue = 3\r\n")
        self.assertEqual(self.two.read_text(), "count = 4\n")

    def test_stale_second_file_blocks_all_writes(self):
        changes = self.proposal({"path":"one.py","old":"value = 1","new":"value = 3"},
                                {"path":"two.py","old":"count = 2","new":"count = 4"})
        self.two.write_text("count = 9\n")
        with self.assertRaises(ValueError):
            e.apply_changes(self.root, changes)
        self.assertIn(b"value = 1", self.one.read_bytes())
        self.assertIn("count = 9", self.two.read_text())

    def test_proposal_rejects_unselected_file_and_whole_file_deletion(self):
        with self.assertRaises(ValueError):
            self.proposal({"path":"../secret.py","old":"a","new":"b"})
        with self.assertRaises(ValueError):
            self.proposal({"path":"two.py","old":"count = 2\n","new":""})

    def test_secrets_do_not_become_model_inputs(self):
        secret = self.root / "settings.json"
        secret.write_text('{"api_key":"abcdefghijklmnop"}')
        with self.assertRaises(ValueError):
            e.snapshots(self.root, [secret])

    def test_outside_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as other:
            out = Path(other) / "outside.py"; out.write_text("x = 1\n")
            link = self.root / "link.py"; link.symlink_to(out)
            with self.assertRaises(ValueError):
                e.snapshots(self.root, [link])

    def test_model_instructions_are_data_not_tools(self):
        messages = e.model_messages("Change value", e.snapshots(self.root, [self.one]))
        obj = json.loads(messages[1]["content"])
        self.assertEqual([f["path"] for f in obj["files"]], ["one.py"])
        self.assertNotIn("tools", obj)
