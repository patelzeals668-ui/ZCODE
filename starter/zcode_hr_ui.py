"""Local onboarding window: transcripts are never sent to the chat model."""
import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from zcode_hr import FIELDS, REQUIRED, FrappeClient, FrappeProblem, config_path, portal_email, preview


def is_hr_request(text):
    return bool(re.search(r"\b(?:frappe(?:\s+hr)?|hr portal|(?:add|create|new)\s+(?:an?\s+)?employee|employee\s+(?:onboarding|जोड़ो|बनाओ))\b|(?:कर्मचारी|एम्प्लॉयी)|नया\s+employee", text, re.I))


def show_hr(root, transcribe, speak):
    window = tk.Toplevel(root)
    window.title("ZCODE · Frappe HR · New employee")
    window.transient(root)
    box = ttk.Frame(window, padding=16)
    box.grid(sticky="nsew")
    states = {key: tk.StringVar(window) for key in FIELDS}
    status = tk.StringVar(window, "Enter or dictate each field. Nothing is saved until you confirm.")
    grant_access = tk.BooleanVar(window, False)
    work_email = tk.StringVar(window)
    buttons = []
    jobs = queue.Queue()
    locked = False

    def set_status(message, voice=False):
        status.set(message)
        if voice:
            speak(message)

    def busy(state):
        for button in buttons:
            button.configure(state="disabled" if state else "normal")

    def background(action, on_done, fallback):
        busy(True)
        def work():
            try:
                jobs.put((on_done, action()))
            except (ValueError, FrappeProblem, OSError) as exc:
                jobs.put((lambda msg: set_status(msg), str(exc) if isinstance(exc, (ValueError, FrappeProblem)) else fallback))
            except Exception:
                jobs.put((lambda msg: set_status(msg), fallback))
        threading.Thread(target=work, daemon=True).start()

    def poll():
        if not window.winfo_exists():
            return
        try:
            callback, result = jobs.get_nowait()
        except queue.Empty:
            pass
        else:
            busy(False)
            callback(result)
        window.after(120, poll)

    def next_missing():
        return next((k for k in REQUIRED if not states[k].get().strip()), None)

    def dictate(key):
        set_status(f"Listening for {FIELDS[key]}. Speak the value only.")
        def fill(value):
            if not value.strip():
                set_status("No speech detected. Try again or type the value.")
                return
            states[key].set(value)
            missing = next_missing()
            hint = f"Next: {FIELDS[missing]}." if missing else "Required fields filled. Review the draft."
            set_status(hint, True)
        background(transcribe, fill, "Microphone unavailable. Use Setup.ps1 -Voice or type the value.")

    def review():
        nonlocal locked
        if locked:
            set_status("This draft was already submitted. Check Employees in Frappe before starting another.")
            return
        fields = {key: val.get() for key, val in states.items()}
        try:
            result = preview(fields)
            if not result["ready"]:
                set_status("Still needed: " + ", ".join(result["missing"]), True)
                return
            email = portal_email(work_email.get()) if grant_access.get() else None
            client = FrappeClient.from_local_file(config_path())
        except (OSError, ValueError) as exc:
            set_status(str(exc) if isinstance(exc, ValueError) else "Could not read local Frappe configuration.")
            return
        details = "\n".join(f"{FIELDS.get(key, key.title())}: {val}" for key, val in result["payload"].items())
        if email:
            details += f"\n\nCreate and link an Employee portal user: {email}\nFrappe may send a welcome email."
        else:
            details += "\n\nEmployee portal access: not requested."
        if not messagebox.askyesno("Approve Frappe onboarding?", f"Target: {client.site}\n\n{details}\n\nMake this actual change?", parent=window, default="no"):
            set_status("Cancelled. Nothing was saved.")
            return
        locked = True
        set_status("Sending the approved record to Frappe…")
        background(lambda: client.onboard(fields, email),
                   lambda result: set_status(f"Employee saved: {result[0]}. {result[1]}" + (f" Portal: {client.site}/hrms" if email else "")),
                   "Save was not confirmed. Check Employees in Frappe before trying again.")

    for row, (key, label) in enumerate(FIELDS.items()):
        ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(box, textvariable=states[key], width=26).grid(row=row, column=1, sticky="ew")
        button = ttk.Button(box, text="Dictate", command=lambda k=key: dictate(k))
        button.grid(row=row, column=2, padx=(6, 0))
        buttons.append(button)
    row = len(FIELDS)
    ttk.Checkbutton(box, text="Give employee portal access", variable=grant_access).grid(row=row, columnspan=3, sticky="w", pady=(10, 2))
    ttk.Label(box, text="Work email (for login)").grid(row=row+1, column=0, sticky="w")
    ttk.Entry(box, textvariable=work_email, width=26).grid(row=row+1, column=1, columnspan=2, sticky="ew")
    def next_field():
        missing = next_missing()
        if missing:
            dictate(missing)
        else:
            set_status("Required fields filled. Review the draft.", True)
    for col, (title, action) in enumerate((("Dictate next required", next_field), ("Review & save…", review))):
        button = ttk.Button(box, text=title, command=action)
        button.grid(row=len(FIELDS)+2, column=col, sticky="w", pady=(12, 3))
        buttons.append(button)
    ttk.Label(box, textvariable=status, wraplength=475).grid(row=len(FIELDS)+3, columnspan=3, sticky="w")
    window.after(120, poll)
    set_status("Let's add an employee. First, enter or dictate the first name.", True)

