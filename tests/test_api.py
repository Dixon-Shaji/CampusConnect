"""End-to-end API tests for Smart Campus Management System."""

import base64
import io
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.database import init_db
from app.main import app


def _make_sample_png_data_url() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(37, 99, 235)).save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


class SmartCampusAPITest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmpdir.name)
        config.DB_PATH = tmp_path / "test_campus.db"
        config.UPLOAD_DIR = tmp_path / "uploads"
        init_db(config.DB_PATH, seed=True)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _login(self, email: str, password: str) -> str:
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["token"]

    def test_health_and_frontend_served(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("Smart Campus", index.text)

    def test_student_registration_and_duplicate_rejected(self) -> None:
        payload = {
            "name": "Rohan Verma",
            "email": "rohan@campus.edu",
            "password": "Password123",
            "department": "Mechanical",
        }
        res = self.client.post("/api/auth/register", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["user"]["role"], "student")
        self.assertTrue(data["token"])

        dup = self.client.post("/api/auth/register", json=payload)
        self.assertEqual(dup.status_code, 409)

    def test_end_to_end_complaint_workflow_and_persistence(self) -> None:
        student_token = self._login("student@campus.edu", "Student@123")
        admin_token = self._login("admin@campus.edu", "Admin@123")

        # Student submits complaint with optional image
        create_res = self.client.post(
            "/api/requests",
            headers={"Authorization": f"Bearer {student_token}"},
            json={
                "category": "Maintenance",
                "title": "Water cooler leaking in Block C",
                "location": "Block C Ground Floor",
                "description": "Water is pooling near the staircase beside the cooler.",
                "image_data": _make_sample_png_data_url(),
            },
        )
        self.assertEqual(create_res.status_code, 201, create_res.text)
        created = create_res.json()["request"]
        self.assertEqual(created["status"], "Pending")
        self.assertTrue(created["image_url"].startswith("/uploads/"))
        request_id = created["id"]

        # Uploaded image is reachable
        img_res = self.client.get(created["image_url"])
        self.assertEqual(img_res.status_code, 200)

        # Admin views all requests and updates status to In Progress -> Resolved
        admin_list = self.client.get(
            "/api/requests",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(admin_list.status_code, 200)
        ids = [item["id"] for item in admin_list.json()["requests"]]
        self.assertIn(request_id, ids)

        patch_res = self.client.patch(
            f"/api/requests/{request_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "status": "Resolved",
                "admin_remark": "Plumbing valve replaced and floor dried.",
            },
        )
        self.assertEqual(patch_res.status_code, 200, patch_res.text)
        self.assertEqual(patch_res.json()["request"]["status"], "Resolved")

        # Student sees the saved status update
        student_list = self.client.get(
            "/api/requests",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        self.assertEqual(student_list.status_code, 200)
        matching = [r for r in student_list.json()["requests"] if r["id"] == request_id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["status"], "Resolved")
        self.assertEqual(
            matching[0]["admin_remark"], "Plumbing valve replaced and floor dried."
        )

    def test_role_based_access_control_and_validation(self) -> None:
        student_token = self._login("student@campus.edu", "Student@123")

        # Student cannot update status
        forbidden_patch = self.client.patch(
            "/api/requests/1",
            headers={"Authorization": f"Bearer {student_token}"},
            json={"status": "Resolved", "admin_remark": "Self-approved"},
        )
        self.assertEqual(forbidden_patch.status_code, 403)

        # Student cannot publish announcement
        forbidden_ann = self.client.post(
            "/api/announcements",
            headers={"Authorization": f"Bearer {student_token}"},
            json={"title": "Unofficial Notice", "kind": "Announcement", "content": "Hello campus"},
        )
        self.assertEqual(forbidden_ann.status_code, 403)

        # Invalid image payload fails cleanly with 400
        bad_img = self.client.post(
            "/api/requests",
            headers={"Authorization": f"Bearer {student_token}"},
            json={
                "category": "Other",
                "title": "Test bad upload",
                "location": "Main Gate",
                "description": "Testing server validation for invalid image payload.",
                "image_data": "data:image/png;base64,not-valid-base64!!!",
            },
        )
        self.assertEqual(bad_img.status_code, 400)

    def test_announcements_publish_and_delete(self) -> None:
        student_token = self._login("student@campus.edu", "Student@123")
        admin_token = self._login("admin@campus.edu", "Admin@123")

        pub = self.client.post(
            "/api/announcements",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "title": "Coding Hackathon Orientation",
                "kind": "Event",
                "content": "Meet in Seminar Hall 1 at 9:30 AM sharp.",
                "event_date": "2026-12-22",
            },
        )
        self.assertEqual(pub.status_code, 201)
        ann_id = pub.json()["announcement"]["id"]

        student_view = self.client.get(
            "/api/announcements",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        self.assertEqual(student_view.status_code, 200)
        self.assertTrue(any(a["id"] == ann_id for a in student_view.json()["announcements"]))

        deleted = self.client.delete(
            f"/api/announcements/{ann_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(deleted.status_code, 200)


if __name__ == "__main__":
    unittest.main()
