# ZCODE for Windows

A small talking companion for local development. The first release greets you, reads a local task list, answers with NVIDIA Nemotron, opens a folder you choose in VS Code, opens local media/documents with Windows, and proposes and applies reviewed code edits without Cline. It does **not** run arbitrary commands, apply changes without review, push or merge, connect to email, or listen to the microphone in the background. GitHub hosts the source; the app runs on your PC.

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
& '.\Start ZCODE.cmd'
```

Try **Today** to hear the local briefing. **Open IRS** and **Open zAutomation** remain optional shortcuts, not a project limit. Use **Open project…** (or say **Open project**) to choose any folder and open it in VS Code. Use **Open file / video…** (or say **Open video**) to pick a supported local media file, PDF, or text document. Programs, script files and shortcuts are not launched by the file picker.

### Edit source without Cline

1. Open **Edit code…** or say **Edit code**. Select a project folder, then one to four existing UTF-8 source files (40 KB total).
2. Enter the change you want. After approval, ZCODE sends only those files and your instruction to NVIDIA. Review the files for confidential content first. Obvious secret files and credential strings are rejected, but this is not a substitute for checking what you share with a hosted provider.
3. Review the proposed **before/after diff**. Choose **Apply reviewed changes** or **Discard proposal**. If a source file changed while you were reviewing, the proposal is rejected instead of overwriting it.
4. Run your test/build in VS Code, then review Source Control. ZCODE does not execute model commands, delete files, commit, or push. There is no Cline dependency.

- Edit `%LOCALAPPDATA%\ZCODE\projects.json` if your checkout paths differ.
- Edit `%LOCALAPPDATA%\ZCODE\tasks.json` to add real upcoming work. For example: `[{"title":"Check the latest PDF layout","state":"ready"}]`. Tasks marked ready appear in the greeting. Nothing is inferred from email or source trees.
- Optional sign-in startup: run `.\Set-Startup.ps1 -Action Enable`. It adds one shortcut for the current Windows account. Disable with `.\Set-Startup.ps1 -Action Disable`. Setup never enables startup on its own.
- No 30-agent runner or cloud worker is installed. The laptop must be awake for its local workspace to run.

## Optional: camera hand gestures

This reuses [HandGestureSoftware](https://github.com/Agni-glitch/HandGestureSoftware) as a second pinned submodule, not a new hand-tracking implementation. Install it only if you want it:

```powershell
.\Setup.ps1 -Gestures
& '.\Start ZCODE.cmd'
```

Click **Hand Control…** in ZCODE or say **Open Hand Control**. Approve opening its companion window, then press **Start** there. On first launch it is in **Practice mode**, so it will show recognized gestures without moving the mouse. Once you see your hand being recognized, turn Practice mode off. Point with your index finger to enter air-mouse mode, then pinch thumb to index to click. Use **Stop** in the Hand Gesture Control window to turn the camera off, or **Ctrl+Alt+G** to pause. Start with Windows is not enabled by this integration. Existing gesture settings are not overwritten.

Tracking runs locally on the CPU. Webcam frames are not sent to NVIDIA. The gesture helper has a separate Python environment so its OpenCV/MediaPipe packages do not interfere with ZCODE voice. Setup runs the upstream download script, which validates the MediaPipe model checksum. The helper and its MIT license are in `HandGestureSoftware`; its third-party notices remain intact. On a laptop, start with one hand and good lighting, and close other camera apps before testing.

## Update or test

```powershell
git pull --ff-only
.\Setup.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Re-run `Setup.ps1` after a pull to refresh the overlay. If PowerShell blocks a script, review it and use your normal trusted script workflow; do not change organization-wide execution policy. If the provider returns 401/403, recheck key and model access. HTTP 429 means wait, not repeated retries.

ZCODE references OpenUltron at one upstream revision and keeps its source and notices intact. The upstream project is licensed Apache-2.0; see `OpenUltron/LICENSE` and `OpenUltron/NOTICE` after setup. Stanford's original framework is [OpenJarvis](https://github.com/open-jarvis/OpenJarvis); this starter is independent.

## Frappe HR: create one Employee

No employee data is preloaded. Install local speech support with
`.\Setup.ps1 -Voice`, create a dedicated Frappe API user with the necessary
Employee permissions (not Administrator), and run `.\Set-FrappeConfig.ps1` to
enter your site's URL and its API key and secret locally. For your existing
installation, the URL may be `http://hrms.localhost:8000`. Keep the user-profile
configuration file private; it contains the credentials and is not a vault.
Start ZCODE, say "add employee" or select **Frappe HR…**. In the HR window,
use **Dictate next required** or type individual fields. Use YYYY-MM-DD for dates
and check names and dates before approving. Keep employee details in this window,
not in the general AI chat; HR-window dictation stays on-device. Review & save
shows the site and exact details; only choosing Yes sends the Employee create
request. Check the returned Employee ID in Frappe. If save is unconfirmed, check
the Employees list before retrying.

Optional local FastAPI preview bridge (can be called by a local tool such as a
separately configured OpenClaw client):

```powershell
.\Setup.ps1 -HRBridge
.\.venv\Scripts\python.exe .\OpenUltron\src\ultron\zcode_hr_api.py
```

`GET http://127.0.0.1:17321/health` reports preview-only mode.
`POST /v1/hr/employee/preview` accepts an object of Employee fields, e.g. `{}`,
with `Content-Type: application/json` and `X-ZCODE-Bridge: 1`. It reports missing
fields and a preview; there is no write endpoint. Do not expose this bridge
outside localhost or send real HR details through a cloud agent.

### Give the new employee portal access

In **Frappe HR…**, optionally tick **Give employee portal access** and type
their work email. The review shows the exact email and site before any write
and warns that Frappe may send a welcome email. ZCODE calls ERPNext's native
Create User action after creating the Employee and reads back the linked User ID.
It does not create a password, select admin roles, or change an existing User.
The dedicated API user must have the Frappe permissions required for both
operations. Test with the permissions and email configuration of your own
Frappe site; do not grant System Manager just to clear a permission error.

If the Employee is saved but login linking is not confirmed, check its
**User ID** in Frappe using the displayed Employee ID. Do not create a second
Employee. The employee accesses **/hrms** with their work email after setting
their password through Frappe. ZCODE does not verify email delivery.
