# ZCODE for Windows

A small talking companion for local development. The first release greets you, reads a local task list, answers with NVIDIA Nemotron, and opens approved Git projects in VS Code. It does **not** run arbitrary commands, edit source automatically, push or merge, connect to email, or listen to the microphone in the background. GitHub hosts the source; the app runs on your PC. Use the opened VS Code workspace and your existing Cline setup for coding.

## 1. Clone and set up

Requires Windows 10/11, Git for Windows, VS Code, and Python 3.11, 3.12, or 3.13 with Tcl/Tk. Python 3.12 is a good default. No Ollama, Docker, Node.js or dedicated GPU is required for the ZCODE starter.

```powershell
Set-Location 'D:\PROJECTS'
git clone https://github.com/patelzeals668-ui/ZCODE.git
Set-Location .\ZCODE
.\Setup.ps1 -Voice
.\Set-NvidiaKey.ps1
```

Skip `-Voice` for a smaller typed-chat and offline spoken-reply setup. To enable the microphone later, run `.\Setup.ps1 -Voice`. The first mic use downloads the small multilingual Whisper model. The mic button records **one five-second clip**, then stops. Local Whisper transcribes it on the CPU; the recording is not sent to NVIDIA. Non-command text you submit goes to NVIDIA for replies. Windows speech synthesis uses your installed Windows voice; Hindi voice availability depends on your PC.

The setup initializes the pinned [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) checkout under `OpenUltron` and installs the ZCODE overlay there. Upstream is pinned; we do not start its stock server or broad desktop/email tools in this starter. The NVIDIA key is stored only in `%LOCALAPPDATA%\ZCODE\cloud-keys.env` outside the repo. Do not share or commit it. The app uses `nvidia/nemotron-3.5-super-vl-120b-a12b` through NVIDIA's developer endpoint. Provider quota and rate limits still apply.

## 2. Run

Double-click **Start ZCODE.cmd**. Or from PowerShell:

```powershell
.\'Start ZCODE.cmd'
```

Try **Today** in the input to hear the local briefing, then say or type **Open IRS** or **Open zAutomation**. You will be asked before a new VS Code window opens. Only those two configured Git roots are supported. Opening a project does not run builds or edit files. For replies without a microphone, type a question and press **Send**.

- Edit `%LOCALAPPDATA%\ZCODE\projects.json` if your checkout paths differ.
- Edit `%LOCALAPPDATA%\ZCODE\tasks.json` to add real upcoming work. For example: `[{"title":"Check the latest PDF layout","state":"ready"}]`. Tasks marked ready appear in the greeting. Nothing is inferred from email or source trees.
- Optional sign-in startup: run `.\Set-Startup.ps1 -Action Enable`. It adds one shortcut for the current Windows account. Disable with `.\Set-Startup.ps1 -Action Disable`. Setup never enables startup on its own.
- No 30-agent runner or cloud worker is installed. The laptop must be awake for its local workspace to run.

## Update or test

```powershell
git pull --ff-only
.\Setup.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Re-run `Setup.ps1` after a pull to refresh the overlay. If PowerShell blocks a script, review it and use your normal trusted script workflow; do not change organization-wide execution policy. If the provider returns 401/403, recheck key and model access. HTTP 429 means wait, not repeated retries.

ZCODE references OpenUltron at one upstream revision and keeps its source and notices intact. The upstream project is licensed Apache-2.0; see `OpenUltron/LICENSE` and `OpenUltron/NOTICE` after setup. Stanford's original framework is [OpenJarvis](https://github.com/open-jarvis/OpenJarvis); this starter is independent.
