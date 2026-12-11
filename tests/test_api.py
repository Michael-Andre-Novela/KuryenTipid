"""Transport and real-solver integration checks, using Flask's in-process client."""

from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from app import MAX_REQUEST_BYTES, create_app


def basic_request() -> dict:
    return {
        "householdId": "H01",
        "householdName": "Basic household",
        "budget": 310.46,
        "incurred": 0,
        "days": 30,
        "billingDays": 30,
        "rate": 12,
        "fixedEnergy": 0.4,
        "seed": 0,
        "activities": [
            {"id": "cooling", "name": "Cooling", "watts": 50, "minHours": 4, "targetHours": 8, "maxHours": 12},
            {"id": "lighting", "name": "Lighting", "watts": 9, "minHours": 3, "targetHours": 5, "maxHours": 8},
            {"id": "entertainment", "name": "Entertainment", "watts": 70, "minHours": 0, "targetHours": 3, "maxHours": 5},
        ],
    }


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="kuryentipid-api-test-")
        self.addCleanup(self.directory.cleanup)
        self.app = create_app(testing=True, database_path=Path(self.directory.name) / "test.sqlite3")
        self.addCleanup(self.app.extensions["kuryentipid_store"].close)
        self.client = self.app.test_client()

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.mimetype, "application/json")
        body = response.get_json()
        self.assertEqual(body["error"]["code"], code)
        self.assertIsInstance(body["error"]["fields"], list)
        self.assertNotIn("Traceback", response.get_data(as_text=True))
        return body

    def test_health_identifies_preserved_engine_and_settings(self):
        response = self.client.get("/api/health")
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["service"], "kuryentipid")
        self.assertEqual(body["apiVersion"], 1)
        self.assertEqual(body["engineSha256"], "458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7")
        self.assertEqual(body["gaSettings"]["populationSize"], 50)
        self.assertEqual(body["gaSettings"]["generations"], 100)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_actual_ga_plan_matches_known_basic_result(self):
        response = self.client.post("/api/plan", json=basic_request())
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "FEASIBLE")
        self.assertEqual(body["plan"]["allocationHours"], [4, 5, 3])
        self.assertAlmostEqual(body["plan"]["cost"], 307.8)
        self.assertAlmostEqual(body["plan"]["hafi"], 5 / 6)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_model_shortfall_is_a_successful_analytical_result(self):
        payload = basic_request()
        payload["budget"] = 210.31
        response = self.client.post("/api/plan", json=payload)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "ESSENTIAL_SHORTFALL")
        self.assertIsNone(body["plan"]["allocationHours"])
        self.assertAlmostEqual(body["plan"]["shortfall"], 15.41)

    def test_actual_recalculation_keeps_incurred_expense_fixed(self):
        payload = basic_request()
        payload.update(days=15, incurred=169.29, rate=14.4, previousAllocationHours=[4, 5, 3])
        response = self.client.post("/api/recalculate", json=payload)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["plan"]["incurred"], 169.29)
        self.assertAlmostEqual(body["comparison"]["continueCost"], 169.29 + 15 * 14.4 * 0.855)
        self.assertEqual(body["plan"]["allocationHours"], [4, 5, 0])

    def test_validation_errors_are_machine_readable(self):
        payload = basic_request()
        payload["rate"] = 0
        body = self.assert_error(self.client.post("/api/plan", json=payload), 422, "INVALID_INPUT")
        self.assertTrue(any(field["field"] == "rate" for field in body["error"]["fields"]))

    def test_recalculation_requires_previous_allocation(self):
        self.assert_error(self.client.post("/api/recalculate", json=basic_request()), 422, "INVALID_INPUT")

    def test_json_body_must_be_an_object(self):
        for payload in ([], None, True, "input"):
            with self.subTest(payload=payload):
                import json
                self.assert_error(
                    self.client.post("/api/plan", data=json.dumps(payload), content_type="application/json"),
                    422, "INVALID_INPUT",
                )

    def test_malformed_json_is_rejected(self):
        self.assert_error(
            self.client.post("/api/plan", data='{"budget":', content_type="application/json"),
            400, "INVALID_JSON",
        )

    def test_excessively_nested_json_is_rejected_cleanly(self):
        nested = '{"nested":' + '[' * 2000 + '0' + ']' * 2000 + '}'
        response = self.client.post("/api/plan", data=nested, content_type="application/json")
        # Parser recursion limits vary across Python builds; a successfully
        # parsed object must still fail the planner's input schema cleanly.
        self.assertIn(response.status_code, (400, 422))
        code = "INVALID_JSON" if response.status_code == 400 else "INVALID_INPUT"
        self.assert_error(response, response.status_code, code)

    def test_json_content_type_is_required(self):
        self.assert_error(self.client.post("/api/plan", data="{}", content_type="text/plain"), 415, "UNSUPPORTED_MEDIA_TYPE")

    def test_request_size_limit_is_enforced_before_planning(self):
        with patch("app.planner.calculate") as calculate:
            self.assert_error(
                self.client.post("/api/plan", data=" " * (MAX_REQUEST_BYTES + 1), content_type="application/json"),
                413, "PAYLOAD_TOO_LARGE",
            )
            calculate.assert_not_called()

    def test_unknown_api_and_wrong_method_return_json(self):
        self.assert_error(self.client.get("/api/missing"), 404, "NOT_FOUND")
        response = self.client.get("/api/plan")
        self.assert_error(response, 405, "METHOD_NOT_ALLOWED")
        self.assertIn("POST", response.headers["Allow"])

    def test_only_known_frontend_assets_are_served(self):
        for path in ("/", "/index.html", "/styles.css", "/app.js", "/demo-data.js"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()
        for path in ("/run_ga_study_v2.py", "/inputs/households.csv", "/README.md", "/../run_ga_study_v2.py", "/.env"):
            with self.subTest(path=path):
                self.assert_error(self.client.get(path), 404, "NOT_FOUND")

    def test_unexpected_errors_do_not_leak_exception_details(self):
        with patch("app.planner.calculate", side_effect=RuntimeError("private household input")), self.assertLogs(self.app.logger, level="ERROR") as logs:
            response = self.client.post("/api/plan", json=basic_request())
        self.assert_error(response, 500, "INTERNAL_ERROR")
        self.assertNotIn("private household input", response.get_data(as_text=True))
        self.assertNotIn("private household input", " ".join(logs.output))


if __name__ == "__main__":
    unittest.main()
