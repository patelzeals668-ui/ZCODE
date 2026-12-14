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

import zcode_edit
import zcode_gestures
import zcode_hr_ui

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
    if text in {"open project", "choose project", "प्रोजेक्ट खोलो"}:
        return ("choose", None)
    if text in {"open file", "open video", "फाइल खोलो", "वीडियो खोलो"}:
        return ("file", None)
    if text in {"hand control", "open hand control", "हैंड कंट्रोल"}:
        return ("gestures", None)
    if text in {"edit code", "change code", "कोड बदलो"}:
        return ("edit", None)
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


def request_nvidia(messages: list[dict], *, max_tokens: int = 450, opener=None) -> str:
    key = api_key()
    if not key.startswith("nvapi-"):
        raise ValueError("No NVIDIA key is configured. Run Set-NvidiaKey.ps1.")
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens, "messages": messages}).replace(key, "[redacted]").encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        client = opener or urllib.request.build_opener(NoRedirect())
        with client.open(req, timeout=65 if max_tokens > 450 else 35) as res:
            value = json.load(res)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            raise ValueError("NVIDIA rejected the key or model access.") from None
        if exc.code == 429:
            raise ValueError("NVIDIA's rate limit was reached. Wait and try again.") from None
        raise ValueError(f"NVIDIA returned HTTP {exc.code}.") from None
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        raise ValueError("Could not read a reply from NVIDIA. Check the network and try again.") from None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("The model returned no displayable text.")
    return value.strip()


def ask_nvidia(prompt: str, *, opener=None) -> str:
    try:
        return request_nvidia([
            {"role": "system", "content": "You are a brief bilingual desktop assistant. Answer in the user's language. You have no computer tools and have not executed any action."},
            {"role": "user", "content": SECRET.sub("[redacted]", prompt)[:4000]},
        ], opener=opener)
    except ValueError as exc:
        return str(exc)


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


def open_selected_folder(path: Path):
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Select an existing folder.")
    subprocess.Popen([str(find_code()), "--new-window", str(path)], shell=False)


def open_selected_file(path: Path):
    path = path.resolve(strict=True)
    safe = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".mp3", ".wav", ".flac",
            ".jpg", ".jpeg", ".png", ".webp", ".pdf", ".txt", ".md"}
    if not path.is_file() or path.suffix.lower() not in safe:
        raise ValueError("Choose a normal video, audio, image, PDF or text file. Programs and shortcuts cannot be opened.")
    if os.name != "nt":
        raise ValueError("Opening files in the default player requires Windows.")
    os.startfile(str(path))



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
    from tkinter import filedialog, messagebox, simpledialog, ttk

    root = tk.Tk()
    root.title("ZCODE")
    root.geometry("760x500")
    result_queue = queue.SimpleQueue()
    history = tk.Text(root, state="disabled", wrap="word", height=15)
    history.pack(fill="both", expand=True, padx=14, pady=12)
    entry = ttk.Entry(root)
    entry.pack(fill="x", padx=14)
    controls = ttk.Frame(root, padding=12)
    controls.pack(fill="x")
    speak = tk.BooleanVar(value=True)
    busy = False
    project = None

    def display(text, voice=True):
        history.configure(state="normal")
        history.insert("end", text + "\n\n")
        history.see("end")
        history.configure(state="disabled")
        if voice and speak.get():
            threading.Thread(target=say, args=(text,), daemon=True).start()

    def choose_project():
        nonlocal project
        if busy:
            return
        selected = filedialog.askdirectory(parent=root, title="Choose a folder to open in VS Code")
        if selected:
            try:
                project = Path(selected).resolve(strict=True)
                open_selected_folder(project)
                display(f"Opened {project.name} in VS Code.")
            except (OSError, ValueError) as exc:
                display(str(exc), False)

    def choose_file():
        if busy:
            return
        selected = filedialog.askopenfilename(parent=root, title="Choose a document or media file")
        if selected:
            try:
                open_selected_file(Path(selected))
                display("Opened the selected file in its default Windows app.", False)
            except (OSError, ValueError) as exc:
                display(str(exc), False)

    def preview(root_path, changes):
        dialog = tk.Toplevel(root)
        dialog.title("Review code changes — not applied")
        dialog.geometry("880x580")
        dialog.transient(root)
        dialog.grab_set()
        text = tk.Text(dialog, wrap="none", font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=text.yview)
        hscroll = ttk.Scrollbar(dialog, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=scrollbar.set, xscrollcommand=hscroll.set)
        frame = ttk.Frame(dialog, padding=8)
        frame.pack(side="bottom", fill="x")
        hscroll.pack(side="bottom", fill="x")
        scrollbar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True, padx=(8, 0), pady=8)
        text.insert("1.0", zcode_edit.diff(changes))
        text.configure(state="disabled")

        def approve():
            button.configure(state="disabled")
            try:
                zcode_edit.apply_changes(root_path, changes)
                display(f"Applied {len(changes)} reviewed file change(s). No commands, commits or pushes were run.")
            except (ValueError, OSError) as exc:
                display(str(exc), False)
            finally:
                dialog.destroy()

        button = ttk.Button(frame, text="Apply reviewed changes", command=approve)
        button.pack(side="right")
        ttk.Button(frame, text="Discard proposal", command=dialog.destroy).pack(side="right")

    def edit_code():
        nonlocal busy, project
        if busy:
            return
        if project is None:
            name = filedialog.askdirectory(parent=root, title="Choose the project folder")
            if not name:
                return
            project = Path(name).resolve()
        selected = filedialog.askopenfilenames(parent=root, initialdir=project, title="Select 1–4 UTF-8 source files")
        if not selected:
            return
        instruction = simpledialog.askstring("Describe the change", "What should ZCODE change in the selected files?", parent=root)
        if not instruction or not instruction.strip():
            return
        if not messagebox.askyesno("Send selected code to NVIDIA?", "Only the selected files and your instruction will be sent. Review them for private information. Continue?", parent=root):
            return
        try:
            scope = project
            files = zcode_edit.snapshots(scope, [Path(x) for x in selected])
            messages = zcode_edit.model_messages(instruction.strip(), files)
        except (ValueError, OSError) as exc:
            display(str(exc), False)
            return
        busy = True
        display("Preparing a code proposal. No files have changed.", False)

        def work():
            try:
                reply = request_nvidia(messages, max_tokens=2400)
                result_queue.put(("preview", (scope, zcode_edit.parse_proposal(reply, files))))
            except (ValueError, OSError) as exc:
                result_queue.put(("reply", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def hand_control():
        if busy:
            return
        if not messagebox.askyesno("Open Hand Control?", "This opens the offline Hand Gesture Control app. Its camera starts only after you press Start. Continue?", parent=root):
            return
        try:
            install_root = Path(__file__).resolve().parents[3]
            zcode_gestures.launch(install_root)
            display("Hand Control opened. Click Start in its window; first run begins in Practice mode. Use Stop in that window to turn off the camera.", False)
        except (ValueError, OSError) as exc:
            display(str(exc), False)

    def open_hr():
        zcode_hr_ui.show_hr(root, transcribe, lambda text: threading.Thread(target=say, args=(text,), daemon=True).start() if speak.get() else None)

    def submit(command=None):
        nonlocal busy
        if busy:
            return
        nonlocal project
        prompt = (entry.get() if command is None else command).strip()
        if not prompt:
            return
        entry.delete(0, "end")
        if zcode_hr_ui.is_hr_request(prompt):
            open_hr()
            return
        action, target = route(prompt)
        if action == "brief":
            try:
                display(briefing())
            except (ValueError, OSError):
                display("Check the format of your local tasks.json.", False)
        elif action == "choose":
            choose_project()
        elif action == "file":
            choose_file()
        elif action == "edit":
            edit_code()
        elif action == "gestures":
            hand_control()
        elif action == "open":
            if messagebox.askyesno("Open VS Code?", f"Open {target} in a new VS Code window?"):
                try:
                    display(open_project(target))
                    project = Path(read_json("projects.json", {})[target]).resolve(strict=True)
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
            elif kind == "preview":
                preview(*text)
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
    tools = ttk.Frame(root, padding=(12, 0, 12, 12))
    tools.pack(fill="x")
    ttk.Button(tools, text="Open project…", command=choose_project).pack(side="left")
    ttk.Button(tools, text="Open file / video…", command=choose_file).pack(side="left", padx=6)
    ttk.Button(tools, text="Edit code…", command=edit_code).pack(side="left")
    ttk.Button(tools, text="Hand Control…", command=hand_control).pack(side="left", padx=6)
    ttk.Button(tools, text="Frappe HR…", command=open_hr).pack(side="left")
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
