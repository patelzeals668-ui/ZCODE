"""Local onboarding window: transcripts are never sent to the chat model."""
import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from zcode_hr import FIELDS, REQUIRED, FrappeClient, FrappeProblem, config_path, preview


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
            client = FrappeClient.from_local_file(config_path())
        except (OSError, ValueError) as exc:
            set_status(str(exc) if isinstance(exc, ValueError) else "Could not read local Frappe configuration.")
            return
        details = "\n".join(f"{FIELDS.get(key, key.title())}: {val}" for key, val in result["payload"].items())
        if not messagebox.askyesno("Save one Employee in Frappe?", f"Target: {client.site}\n\n{details}\n\nMake this actual change?", parent=window, default="no"):
            set_status("Cancelled. Nothing was saved.")
            return
        locked = True
        set_status("Sending the approved record to Frappe…")
        background(lambda: client.create_employee(fields),
                   lambda employee_id: set_status(f"Saved in Frappe. Employee ID: {employee_id}"),
                   "Save was not confirmed. Check Employees in Frappe before trying again.")

    for row, (key, label) in enumerate(FIELDS.items()):
        ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(box, textvariable=states[key], width=26).grid(row=row, column=1, sticky="ew")
        button = ttk.Button(box, text="Dictate", command=lambda k=key: dictate(k))
        button.grid(row=row, column=2, padx=(6, 0))
        buttons.append(button)
    def next_field():
        missing = next_missing()
        if missing:
            dictate(missing)
        else:
            set_status("Required fields filled. Review the draft.", True)
    for col, (title, action) in enumerate((("Dictate next required", next_field), ("Review & save…", review))):
        button = ttk.Button(box, text=title, command=action)
        button.grid(row=len(FIELDS), column=col, sticky="w", pady=(12, 3))
        buttons.append(button)
    ttk.Label(box, textvariable=status, wraplength=475).grid(row=len(FIELDS)+1, columnspan=3, sticky="w")
    window.after(120, poll)
    set_status("Let's add an employee. First, enter or dictate the first name.", True)

