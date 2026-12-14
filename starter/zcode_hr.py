"""Local, explicit Employee onboarding for Frappe HR; no LLM is used for HR data."""
from __future__ import annotations

from datetime import date
import ipaddress
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

FIELDS = {
    "first_name": "First name",
    "last_name": "Last name",
    "company": "Company",
    "gender": "Gender (as configured in Frappe)",
    "date_of_birth": "Date of birth (YYYY-MM-DD)",
    "date_of_joining": "Date of joining (YYYY-MM-DD)",
    "department": "Department",
    "designation": "Designation",
}
REQUIRED = ("first_name", "company", "gender", "date_of_birth", "date_of_joining")
PORTAL_METHOD = "/api/method/erpnext.setup.doctype.employee.employee.create_user"
WORK_EMAIL = re.compile(r"[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+")
TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,120}$")


def preview(fields: dict) -> dict:
    if not isinstance(fields, dict) or set(fields).difference(FIELDS):
        raise ValueError("Send only supported Employee onboarding fields.")
    result = {}
    for name, label in FIELDS.items():
        raw = fields.get(name, "")
        if not isinstance(raw, str) or len(raw) > 140 or any(ord(ch) < 32 for ch in raw):
            raise ValueError(f"{label} must be a single line of text, up to 140 characters.")
        if raw.strip():
            result[name] = raw.strip()
    needed = [FIELDS[name] for name in REQUIRED if name not in result]
    if needed:
        return {"ready": False, "missing": needed, "payload": result}
    for key in ("date_of_birth", "date_of_joining"):
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", result[key]):
                raise ValueError
            date.fromisoformat(result[key])
        except ValueError:
            raise ValueError(f"{FIELDS[key]} must be a real date.") from None
    if result["date_of_birth"] >= result["date_of_joining"]:
        raise ValueError("Date of birth must come before the joining date.")
    return {"ready": True, "missing": [], "payload": {**result, "status": "Active"}}


def is_loopback(host: str) -> bool:
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def site_origin(value: str) -> str:
    try:
        url = urllib.parse.urlsplit(value)
        host = url.hostname
        port = url.port
    except (TypeError, ValueError, AttributeError):
        host = None
    if (not host or url.username is not None or url.password is not None or url.query or url.fragment
            or url.path not in {"", "/"} or any(c.isspace() for c in value)
            or url.scheme not in {"http", "https"} or (url.scheme == "http" and not is_loopback(host))):
        raise ValueError("Use an HTTPS Frappe origin, or HTTP on localhost only.")
    address = f"[{host}]" if ":" in host else host
    return f"{url.scheme}://{address}" + (f":{port}" if port else "")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class FrappeProblem(Exception):
    """An error that is safe to display without showing a token or employee record."""


def portal_email(value: str) -> str:
    email = value.strip() if isinstance(value, str) else ""
    if len(email) > 140 or not WORK_EMAIL.fullmatch(email):
        raise ValueError("Enter one valid work email for employee portal access.")
    return email


class FrappeClient:
    def __init__(self, site: str, key: str, secret: str, *, opener=None):
        self.site = site_origin(site)
        if not all(isinstance(s, str) and TOKEN.fullmatch(s) for s in (key, secret)):
            raise ValueError("Configure a valid Frappe API key and API secret.")
        self.auth = f"token {key}:{secret}"
        host = urllib.parse.urlsplit(self.site).hostname
        self.opener = opener or (urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
                                 if is_loopback(host) else urllib.request.build_opener(NoRedirect()))

    @classmethod
    def from_local_file(cls, file: Path):
        try:
            cfg = json.loads(file.read_text(encoding="utf-8-sig"))
            return cls(cfg["site"], cfg["api_key"], cfg["api_secret"])
        except (FileNotFoundError, KeyError, json.JSONDecodeError, TypeError):
            raise ValueError("Configure the test site first with Set-FrappeConfig.ps1.") from None

    def _call(self, path: str, method="GET", payload=None):
        headers = {"Accept": "application/json", "Authorization": self.auth}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.site + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=15) as res:
                return json.loads(res.read(64000))
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise FrappeProblem("Frappe denied the API token or the Employee permission.") from None
            if 300 <= exc.code < 400:
                raise FrappeProblem("Frappe attempted a redirect. Verify the configured site origin before continuing.") from None
            if exc.code in {400, 409, 417, 422}:
                raise FrappeProblem(f"Frappe rejected the record (HTTP {exc.code}). Check mandatory fields, company links and existing Employees in the test site.") from None
            if method == "POST":
                raise FrappeProblem(f"Frappe returned HTTP {exc.code}. Creation was not confirmed; check Employees before trying again.") from None
            raise FrappeProblem(f"Frappe returned HTTP {exc.code}.") from None
        except (OSError, ValueError, TypeError):
            tail = " Creation was not confirmed; check Employees before trying again." if method == "POST" else ""
            raise FrappeProblem("Could not verify the Frappe response." + tail) from None

    def identity(self):
        info = self._call("/api/method/frappe.auth.get_logged_user")
        who = info.get("message") if isinstance(info, dict) else None
        if not isinstance(who, str) or who.lower() in {"guest", "administrator"} or not who:
            raise FrappeProblem("Use a dedicated limited Frappe API account, not Guest or Administrator.")
        return who

    def create_employee(self, fields: dict, *, access_email: str | None = None) -> str:
        result = preview(fields)
        if not result["ready"]:
            raise ValueError("Complete all missing fields before approval.")
        payload = result["payload"]
        if access_email is not None:
            payload = {**payload, "company_email": portal_email(access_email), "create_user_permission": 1}
        self.identity()
        response = self._call("/api/resource/Employee", "POST", payload)
        data = response.get("data") if isinstance(response, dict) else None
        name = data.get("name") if isinstance(data, dict) else None
        if not isinstance(name, str) or not name or len(name) > 180 or any(ord(ch) < 32 for ch in name):
            raise FrappeProblem("Frappe did not return an Employee ID. Check existing Employees before trying again.")
        return name


    def onboard(self, fields: dict, access_email: str | None = None) -> tuple[str, str]:
        """Create once. Only use Frappe's native create-and-link workflow."""
        email = portal_email(access_email) if access_email is not None else None
        employee_id = self.create_employee(fields, access_email=email)
        if email is None:
            return employee_id, "Portal access was not requested."
        try:
            reply = self._call(PORTAL_METHOD, "POST", {"employee": employee_id, "email": email})
        except FrappeProblem:
            reply = None
        # Read back even after a network error: the server may already have saved.
        try:
            path = "/api/resource/Employee/" + urllib.parse.quote(employee_id, safe="")
            loaded = self._call(path)
            doc = loaded.get("data") if isinstance(loaded, dict) else None
            linked = doc.get("user_id") if isinstance(doc, dict) and doc.get("name") == employee_id else None
            if isinstance(linked, str) and linked.casefold() == email.casefold():
                return employee_id, "Portal user linked. Password setup/email delivery not verified."
        except FrappeProblem:
            pass
        # The original Employee is saved; never retry either POST automatically.
        if isinstance(reply, dict) and reply.get("message"):
            return employee_id, "Frappe replied to Create User, but the link could not be verified. Check User ID in Frappe."
        return employee_id, "Portal access not confirmed. Check this Employee's User ID in Frappe before retrying."


def config_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ZCODE" / "frappe-hr.json"
