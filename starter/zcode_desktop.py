"""ZCODE: local briefing, push-to-talk, and explicitly approved project shortcuts."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request

MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
API = "https://integrate.api.nvidia.com/v1/chat/completions"
ALIASES = {
    "irs": "irs", "open irs": "irs", "आईआरएस खोलो": "irs", "irs खोलो": "irs",
    "zautomation": "zautomation", "open zautomation": "zautomation",
    "zautomation खोलो": "zautomation", "ज़ेड ऑटोमेशन खोलो": "zautomation",
}
SECRET = re.compile(r"\b(?:nvapi-|sk-or-|ghp_|gho_|github_pat_)[A-Za-z0-9_-]+")


def home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ZCODE"


def read_json(name: str, fallback):
    path = home() / name
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else fallback


def route(command: str):
    text = " ".join(command.lower().strip().strip("!?।.").split())
    if text in ALIASES:
        return ("open", ALIASES[text])
    if text in {"today", "today's tasks", "आज का काम", "आज के काम", "आज के काम बताओ"}:
        return ("brief", None)
    return ("chat", None)


def briefing() -> str:
    tasks = read_json("tasks.json", [])
    items = [str(t.get("title", "")).strip() for t in tasks if isinstance(t, dict) and t.get("state") == "ready"]
    items = [x for x in items if x]
    return "Hello! " + ("Today’s ready tasks: " + "; ".join(items[:5]) if items else "No ready tasks are in your local task list.")


def api_key() -> str:
    path = home() / "cloud-keys.env"
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name == "NVIDIA_API_KEY":
            return value.strip()
    return ""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ask_nvidia(prompt: str, *, opener=None) -> str:
    key = api_key()
    if not key.startswith("nvapi-"):
        return "No NVIDIA key is configured. Run Set-NvidiaKey.ps1."
    safe = SECRET.sub("[redacted]", prompt.replace(key, "[redacted]"))[:4000]
    body = json.dumps({"model": MODEL, "max_tokens": 450, "messages": [
        {"role": "system", "content": "You are a brief bilingual desktop assistant. Answer in the user's language. You have no computer tools and have not executed any action. Never claim to have run a command, edited code, or pushed to GitHub."},
        {"role": "user", "content": safe},
    ]}).encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        client = opener or urllib.request.build_opener(NoRedirect())
        with client.open(req, timeout=35) as res:
            value = json.load(res)["choices"][0]["message"]["content"]
        return value.strip() if isinstance(value, str) and value.strip() else "The model returned no displayable text."
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            return "NVIDIA rejected the key or model access. Check the account and selected model."
        if exc.code == 429:
            return "NVIDIA's rate limit was reached. Wait and try again."
        return f"NVIDIA returned HTTP {exc.code}."
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return "Could not read a reply from NVIDIA. Check the network and try again."


def find_code() -> Path:
    values = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft VS Code" / "Code.exe",
    ]
    path = shutil.which("Code.exe")
    if path:
        values.append(Path(path))
    cli = shutil.which("code.cmd")
    if cli:
        values.append(Path(cli).parent.parent / "Code.exe")
    for candidate in values:
        if candidate.is_absolute() and candidate.is_file():
            return candidate
    raise FileNotFoundError("VS Code executable not found. Install VS Code or add it to PATH.")


def open_project(project_id: str) -> str:
    if project_id not in {"irs", "zautomation"}:
        raise ValueError("Project is not allowed.")
    cfg = read_json("projects.json", {})
    value = cfg.get(project_id, "")
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError("Enter an absolute project path in the local projects.json.")
    path = Path(value).resolve(strict=True)
    if not path.is_dir():
        raise ValueError("That project path is not a folder.")
    git = shutil.which("git.exe")
    if not git:
        raise FileNotFoundError("Git for Windows was not found.")
    result = subprocess.run([git, "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
    if result.returncode or Path(result.stdout.strip()).resolve() != path:
        raise ValueError("The selected folder is not the root of a Git checkout.")
    subprocess.Popen([str(find_code()), "--new-window", str(path)], shell=False)
    return f"Opened {project_id} in VS Code. No source files or Git refs changed."


def say(text: str):
    if os.name != "nt":
        return
    script = "[Console]::InputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; $s=[System.Speech.Synthesis.SpeechSynthesizer]::new(); try {$s.Speak([Console]::In.ReadToEnd())} finally {$s.Dispose()}"
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    pwsh = system / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if pwsh.is_file():
        subprocess.run([str(pwsh), "-NoProfile", "-NonInteractive", "-Command", script], input=text[:800], encoding="utf-8", capture_output=True, timeout=35)


stt_model = None


def transcribe() -> str:
    global stt_model
    import sounddevice as sd
    from faster_whisper import WhisperModel

    audio = sd.rec(16000 * 5, samplerate=16000, channels=1, dtype="float32")
    sd.wait()
    if stt_model is None:
        stt_model = WhisperModel("tiny", device="cpu", compute_type="int8")
    segments, _ = stt_model.transcribe(audio[:, 0].copy(), beam_size=1, vad_filter=True)
    return " ".join(x.text.strip() for x in segments).strip()


def main():
    import queue
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("ZCODE")
    root.geometry("690x430")
    result_queue = queue.SimpleQueue()
    history = tk.Text(root, state="disabled", wrap="word", height=15)
    history.pack(fill="both", expand=True, padx=14, pady=12)
    entry = ttk.Entry(root)
    entry.pack(fill="x", padx=14)
    controls = ttk.Frame(root, padding=12)
    controls.pack(fill="x")
    speak = tk.BooleanVar(value=True)
    busy = False

    def display(text, voice=True):
        history.configure(state="normal")
        history.insert("end", text + "\n\n")
        history.see("end")
        history.configure(state="disabled")
        if voice and speak.get():
            threading.Thread(target=say, args=(text,), daemon=True).start()

    def submit(command=None):
        nonlocal busy
        if busy:
            return
        prompt = (entry.get() if command is None else command).strip()
        if not prompt:
            return
        entry.delete(0, "end")
        action, target = route(prompt)
        if action == "brief":
            try:
                display(briefing())
            except (ValueError, OSError):
                display("Check the format of your local tasks.json.", False)
        elif action == "open":
            if messagebox.askyesno("Open VS Code?", f"Open {target} in a new VS Code window?"):
                try:
                    display(open_project(target))
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    display(str(exc), False)
        else:
            busy = True
            display("Asking NVIDIA…", False)
            threading.Thread(target=lambda: result_queue.put(("reply", ask_nvidia(prompt))), daemon=True).start()

    def mic():
        nonlocal busy
        if busy:
            return
        busy = True
        display("Recording for five seconds. First use downloads the small Whisper model.", False)
        def work():
            try:
                result_queue.put(("transcript", transcribe()))
            except Exception:
                result_queue.put(("reply", "Microphone unavailable. Check permissions and run Setup.ps1 -Voice. You can still type."))
        threading.Thread(target=work, daemon=True).start()

    def poll():
        nonlocal busy
        while not result_queue.empty():
            kind, text = result_queue.get_nowait()
            busy = False
            if kind == "transcript" and text:
                submit(text)
            elif kind == "transcript":
                display("No speech recognized. Try again or type.", False)
            else:
                display(text)
        root.after(150, poll)

    ttk.Button(controls, text="Send", command=submit).pack(side="left")
    ttk.Button(controls, text="Talk · 5 sec", command=mic).pack(side="left")
    ttk.Button(controls, text="IRS", command=lambda: submit("open irs")).pack(side="left")
    ttk.Button(controls, text="zAutomation", command=lambda: submit("open zautomation")).pack(side="left")
    ttk.Checkbutton(controls, text="Speak replies", variable=speak).pack(side="right")
    entry.bind("<Return>", lambda _: submit())
    try:
        display(briefing())
    except (ValueError, OSError):
        display("Hello! Check the format of your local tasks.json.", False)
    poll()
    entry.focus()
    root.mainloop()


if __name__ == "__main__":
    main()
