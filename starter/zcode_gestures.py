"""Launcher for the pinned MIT HandGestureSoftware checkout, not a tracking engine."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

UPSTREAM_REV = "03f010ca01e70ac0e4eb7a25caf02dba4c46742e"
MODEL = Path("models") / "hand_landmarker.task"
GESTURES = (
    "pointer_mode", "click", "double_click", "open_app", "open_website",
    "fist", "peace", "peace_left", "swipe_right", "swipe_left", "volume_mode",
)
PERMISSIONS = ("camera", "mouse", "keyboard", "volume", "open_apps", "websites", "typing", "startup")


def seed_mouse_profile(source: Path) -> bool:
    """Seed a non-running, mouse-only practice profile only on first launch."""
    path = source / "user_data" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "permissions": {key: key in {"camera", "mouse"} for key in PERMISSIONS},
        "bindings": {key: {"enabled": key in {"pointer_mode", "click"}, "steps": [],
                          "hold_frames": 8 if key == "pointer_mode" else 6}
                     for key in GESTURES},
        "custom": [], "apps": [],
        "general": {"start_engine_on_launch": False, "close_to_tray": False,
                    "practice_mode": True, "show_preview": True, "show_welcome": False},
    }
    try:
        with path.open("x", encoding="utf-8") as f:
            json.dump(profile, f, indent=2)
            f.write("\n")
        return True
    except FileExistsError:
        return False


def plan(root: Path) -> tuple[Path, Path]:
    root = root.resolve()
    source = root / "HandGestureSoftware"
    python = root / ".venv-gestures" / "Scripts" / "pythonw.exe"
    if not ((source / "app.pyw").is_file() and (source / MODEL).is_file() and python.is_file()):
        raise FileNotFoundError("Hand Control is not set up. Run .\\Setup.ps1 -Gestures and try again.")
    return python, source


def launch(root: Path):
    python, source = plan(root)
    seed_mouse_profile(source)
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"NVIDIA_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "PYTHONPATH", "PYTHONHOME"}}
    return subprocess.Popen([str(python), "-I", "-c",
                             "import runpy,sys; sys.path.insert(0, sys.argv[1]); runpy.run_path(sys.argv[2], run_name='__main__')",
                             str(source), str(source / "app.pyw")],
                            cwd=str(source), env=env, shell=False)
