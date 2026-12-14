import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starter"))
import zcode_gestures as z


class GestureLauncherTests(unittest.TestCase):
    def test_first_use_is_mouse_only_practice_and_no_auto_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertTrue(z.seed_mouse_profile(root))
            path = root / "user_data" / "settings.json"
            original = path.read_bytes()
            profile = json.loads(original)
            self.assertEqual({k for k, v in profile["permissions"].items() if v}, {"camera", "mouse"})
            self.assertEqual({k for k, v in profile["bindings"].items() if v["enabled"]}, {"pointer_mode", "click"})
            self.assertFalse(profile["general"]["start_engine_on_launch"])
            self.assertTrue(profile["general"]["practice_mode"])
            profile["general"]["practice_mode"] = False
            path.write_text(json.dumps(profile))
            self.assertFalse(z.seed_mouse_profile(root))
            self.assertFalse(json.loads(path.read_bytes())["general"]["practice_mode"])

    def test_not_installed_has_a_setup_instruction(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(FileNotFoundError, "Setup.ps1"):
                z.plan(Path(tmp))

    def test_launcher_starts_the_pinned_tool_without_cloud_key_or_shell(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"NVIDIA_API_KEY":"nvapi-test"}):
            root = Path(tmp)
            src = root / "HandGestureSoftware"
            (src / z.MODEL).parent.mkdir(parents=True)
            (src / z.MODEL).touch(); (src / "app.pyw").touch()
            py = root / ".venv-gestures" / "Scripts" / "pythonw.exe"
            py.parent.mkdir(parents=True); py.touch()
            with patch.object(z.subprocess, "Popen") as call:
                z.launch(root)
            args, kwargs = call.call_args
            self.assertEqual(Path(args[0][0]), py)
            self.assertEqual(Path(args[0][-1]), src / "app.pyw")
            self.assertFalse(kwargs["shell"])
            self.assertNotIn("NVIDIA_API_KEY", kwargs["env"])
            self.assertTrue((src / "user_data" / "settings.json").exists())
