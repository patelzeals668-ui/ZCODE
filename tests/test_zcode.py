import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "starter" / "zcode_desktop.py"
sys.path.insert(0, str(MODULE.parent))
SPEC = importlib.util.spec_from_file_location("zcode_desktop", MODULE)
z = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(z)


class StarterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name})
        self.env.start()
        z.home().mkdir()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_only_explicit_approved_commands(self):
        self.assertEqual(z.route("Open IRS!"), ("open", "irs"))
        self.assertEqual(z.route("zAutomation खोलो"), ("open", "zautomation"))
        self.assertEqual(z.route("Open IRS and push main"), ("chat", None))
        self.assertEqual(z.route("आज का काम"), ("brief", None))

    def test_brief_only_reads_ready_local_tasks(self):
        (z.home() / "tasks.json").write_text(json.dumps([
            {"title": "Sample task", "state": "ready"},
            {"title": "Done task", "state": "done"},
        ]))
        self.assertIn("Sample task", z.briefing())
        self.assertNotIn("Done task", z.briefing())

    def test_key_stays_in_auth_header_and_no_tools_sent(self):
        token = "nvapi-TEST_ONLY_NOT_A_REAL_KEY"
        (z.home() / "cloud-keys.env").write_text("NVIDIA_API_KEY=" + token + "\n")

        class Mock:
            def open(self, req, timeout):
                self.req = req
                return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')

        client = Mock()
        self.assertEqual(z.ask_nvidia("test " + token, opener=client), "ok")
        self.assertEqual(client.req.full_url, z.API)
        self.assertIn("Bearer ", client.req.get_header("Authorization"))
        self.assertNotIn(token.encode(), client.req.data)
        self.assertNotIn("tools", json.loads(client.req.data))

    def test_missing_key_never_attempts_network(self):
        self.assertIn("No NVIDIA key", z.ask_nvidia("hello", opener=object()))

    def test_any_user_selected_folder_opens_without_shell(self):
        folder = Path(self.tmp.name).resolve()
        code = folder / "VSCode" / "Code.exe"
        with patch.object(z, "find_code", return_value=code), patch.object(z.subprocess, "Popen") as process:
            z.open_selected_folder(folder)
        process.assert_called_once_with([str(code), "--new-window", str(folder)], shell=False)

    def test_executables_and_shortcuts_cannot_be_launched_as_media(self):
        exe = Path(self.tmp.name) / "movie.mp4.exe"
        exe.touch()
        with self.assertRaises(ValueError):
            z.open_selected_file(exe)
        with self.assertRaises(ValueError):
            z.open_selected_folder(exe)

    def test_unauthorized_project_cannot_launch(self):
        with self.assertRaises(ValueError):
            z.open_project("anything-else")


if __name__ == "__main__":
    unittest.main()
