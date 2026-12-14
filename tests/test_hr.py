import io
import json
from pathlib import Path
import sys
import unittest
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starter"))
from zcode_hr import FrappeClient, FrappeProblem, PORTAL_METHOD, preview, site_origin
from zcode_hr_ui import is_hr_request

DRAFT = {"first_name": "Test", "company": "Example", "gender": "Female",
         "date_of_birth": "1995-06-01", "date_of_joining": "2026-12-14"}

class Fake:
    def __init__(self, reply=None, error=None):
        self.calls, self.reply, self.error = [], reply, error
    def open(self, req, timeout):
        self.calls.append(req)
        if req.method == "GET":
            return io.BytesIO(b'{"message":"desk@example.test"}')
        if self.error:
            raise self.error
        return io.BytesIO(json.dumps(self.reply).encode())

class HRTests(unittest.TestCase):
    def test_voice_route(self):
        for text in ("add an employee", "नया employee जोड़ो", "नया कर्मचारी बनाओ", "open Frappe HR"):
            self.assertTrue(is_hr_request(text))
        self.assertFalse(is_hr_request("open IRS"))
    def test_previews_and_bad_fields(self):
        self.assertFalse(preview({})["ready"])
        self.assertTrue(preview(DRAFT)["ready"])
        for fields in (dict(DRAFT, role="admin"), dict(DRAFT, date_of_birth="1995-02-31")):
            with self.assertRaises(ValueError):
                preview(fields)
    def test_origins(self):
        self.assertEqual(site_origin("http://hrms.localhost:8000/"), "http://hrms.localhost:8000")
        for site in ("http://erp.example", "https://x:y@erp.example", "https://erp.example/api"):
            with self.assertRaises(ValueError):
                site_origin(site)
    def test_create_with_identity_and_real_id(self):
        fake = Fake({"data":{"name":"HR-EMP-1"}})
        client = FrappeClient("http://localhost:8000", "testkey1", "testsecret1", opener=fake)
        self.assertEqual(client.create_employee(DRAFT), "HR-EMP-1")
        self.assertEqual([r.method for r in fake.calls], ["GET","POST"])
        self.assertEqual(fake.calls[1].full_url, "http://localhost:8000/api/resource/Employee")
    def test_no_unconfirmed_success_or_retry(self):
        for fake in (Fake({}), Fake(error=urllib.error.URLError("timeout"))):
            client = FrappeClient("http://localhost:8000", "testkey1", "testsecret1", opener=fake)
            with self.assertRaises(FrappeProblem):
                client.create_employee(DRAFT)
            self.assertEqual([r.method for r in fake.calls], ["GET","POST"])
    def test_no_write_with_invalid_draft(self):
        fake = Fake()
        client = FrappeClient("http://localhost:8000", "testkey1", "testsecret1", opener=fake)
        with self.assertRaises(ValueError):
            client.create_employee({})
        self.assertEqual(fake.calls, [])
    def test_portal_is_opt_in_and_records_link_after_native_call(self):
        class Client(FrappeClient):
            def _call(self, path, method="GET", payload=None):
                calls.append((path, method, payload))
                if path.endswith("get_logged_user"):
                    return {"message": "hr@example.test"}
                if path == "/api/resource/Employee":
                    return {"data": {"name": "HR-EMP-1"}}
                if path == PORTAL_METHOD:
                    return {"message": payload["email"]}
                return {"data": {"name": "HR-EMP-1", "user_id": link}}
        calls, link = [], "new.employee@example.test"
        client = Client("http://localhost:8000", "testkey1", "testsecret1")
        self.assertIn("not requested", client.onboard(DRAFT)[1])
        self.assertEqual(len(calls), 2)
        calls.clear()
        self.assertIn("linked", client.onboard(DRAFT, link)[1])
        self.assertEqual(calls[1][2]["create_user_permission"], 1)
        self.assertEqual(calls[2], (PORTAL_METHOD, "POST", {"employee": "HR-EMP-1", "email": link}))
        self.assertEqual(calls[3][1], "GET")
        calls.clear()
        with self.assertRaises(ValueError):
            client.onboard(DRAFT, "wrong-address")
        self.assertEqual(calls, [])
        self.assertIn("could not be verified", client.onboard(DRAFT, "other@example.test")[1])
        self.assertEqual(sum(method == "POST" for _, method, _ in calls), 2)

    def test_failed_portal_save_keeps_employee_id_and_does_not_repeat_post(self):
        class Client(FrappeClient):
            def _call(self, path, method="GET", payload=None):
                calls.append((path, method))
                if path.endswith("get_logged_user"):
                    return {"message": "hr@example.test"}
                if path == "/api/resource/Employee":
                    return {"data": {"name": "HR-EMP-1"}}
                if path == PORTAL_METHOD:
                    raise FrappeProblem("Denied")
                return {"data": {"name": "HR-EMP-1", "user_id": None}}
        calls = []
        client = Client("http://localhost:8000", "testkey1", "testsecret1")
        emp, message = client.onboard(DRAFT, "new.employee@example.test")
        self.assertEqual(emp, "HR-EMP-1")
        self.assertIn("not confirmed", message)
        self.assertEqual(calls.count((PORTAL_METHOD, "POST")), 1)

    def test_optional_bridge(self):
        try:
            from fastapi.testclient import TestClient
            from zcode_hr_api import app
        except ImportError:
            self.skipTest("Optional FastAPI test dependencies unavailable")
        t = TestClient(app, base_url="http://127.0.0.1:17321", client=("127.0.0.1", 49999))
        self.assertFalse(t.get("/health").json()["writes"])
        path = "/v1/hr/employee/preview"
        headers = {"x-zcode-bridge":"1"}
        self.assertFalse(t.post(path, json=DRAFT, headers=headers).json()["saved"])
        self.assertEqual(t.post(path, json=DRAFT).status_code, 403)
        self.assertEqual(t.post(path, json=DRAFT, headers={**headers,"origin":"https://example.com"}).status_code, 403)
        self.assertEqual(t.post("/v1/hr/employee/create", json=DRAFT, headers=headers).status_code, 404)
