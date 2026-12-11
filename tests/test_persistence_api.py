"""Saved-work API checks, with isolated databases and the real GA where relevant."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import MAX_REQUEST_BYTES, create_app
from kuryentipid.planner import SolverError
from kuryentipid.storage import StorageError
from tests.test_api import basic_request


class PersistenceApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="kuryentipid-persistence-api-")
        self.addCleanup(self.directory.cleanup)
        self.database_path = Path(self.directory.name) / "saved.sqlite3"
        self.app = self.make_app()
        self.client = self.app.test_client()
        self.store = self.app.extensions["kuryentipid_store"]

    def make_app(self):
        app = create_app(testing=True, database_path=self.database_path)
        self.addCleanup(app.extensions["kuryentipid_store"].close)
        return app

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.mimetype, "application/json")
        body = response.get_json()
        self.assertEqual(body["error"]["code"], code)
        self.assertIsInstance(body["error"]["fields"], list)
        self.assertNotIn("Traceback", response.get_data(as_text=True))
        return body

    def save_household(self, name="My household", configuration=None):
        response = self.client.post("/api/households", json={
            "name": name, "configuration": basic_request() if configuration is None else configuration,
        })
        self.assertEqual(response.status_code, 201)
        saved = response.get_json()
        self.assertEqual(response.headers["Location"], "/api/households/" + saved["id"])
        return saved

    def calculate(self, *, saved_household_id=None, **updates):
        payload = basic_request()
        payload.update(updates)
        if saved_household_id is not None:
            payload["savedHouseholdId"] = saved_household_id
        response = self.client.post("/api/plan", json=payload)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_health_reports_capability_without_database_path(self):
        body = self.client.get("/api/health").get_json()
        self.assertEqual(body["persistence"], {"enabled": True, "kind": "sqlite", "schemaVersion": 1})
        self.assertNotIn(str(self.database_path), json.dumps(body))
        for path in ("/instance/kuryentipid.sqlite3", "/kuryentipid/storage.py"):
            self.assert_error(self.client.get(path), 404, "NOT_FOUND")

    def test_testing_without_an_explicit_path_ignores_user_database_environment(self):
        user_path = Path(self.directory.name) / "do-not-touch.sqlite3"
        with patch.dict(os.environ, {"KURYENTIPID_DB": str(user_path)}):
            app = create_app(testing=True)
        self.addCleanup(app.extensions["kuryentipid_temporary_database"].cleanup)
        self.addCleanup(app.extensions["kuryentipid_store"].close)
        self.assertNotEqual(app.config["DATABASE_PATH"], str(user_path))
        self.assertFalse(user_path.exists())

    def test_configuration_save_and_read_do_not_run_ga(self):
        with patch("app.planner.calculate", side_effect=AssertionError("Unexpected GA calculation")):
            saved = self.save_household("  Nanay's bahay – demo  ")
            reopened = self.client.get("/api/households/" + saved["id"]).get_json()
        self.assertEqual(reopened, saved)
        self.assertEqual(saved["name"], "Nanay's bahay – demo")
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["configuration"]["budget"], 310.46)
        self.assertEqual(saved["configuration"]["activities"][0]["watts"], 50)
        self.assertEqual(self.client.get("/api/records").get_json()["total"], 0)

    def test_saved_configuration_rejects_remaining_cycle_or_invalid_inputs(self):
        for updates, field in (({"incurred": 1}, "configuration.incurred"),
                               ({"days": 15}, "configuration.days"),
                               ({"rate": 0}, "configuration.rate")):
            with self.subTest(updates=updates):
                configuration = basic_request()
                configuration.update(updates)
                body = self.assert_error(self.client.post("/api/households", json={
                    "name": "Home", "configuration": configuration,
                }), 422, "INVALID_INPUT")
                self.assertTrue(any(item["field"] == field for item in body["error"]["fields"]))
        self.assertEqual(self.client.get("/api/households").get_json()["total"], 0)
        # A correctly formed but unaffordable starting configuration is allowed.
        saved = self.save_household(configuration={**basic_request(), "budget": 1})
        self.assertEqual(saved["configuration"]["budget"], 1)

    def test_household_body_validation_and_transport_guards(self):
        for name in ("", " ", 1, None, "x" * 81):
            with self.subTest(name=name):
                self.assert_error(self.client.post("/api/households", json={
                    "name": name, "configuration": basic_request(),
                }), 422, "INVALID_INPUT")
        self.assert_error(self.client.post("/api/households", json=[]), 422, "INVALID_INPUT")
        self.assert_error(self.client.post("/api/households", data='{"name":', content_type="application/json"), 400, "INVALID_JSON")
        self.assert_error(self.client.post("/api/households", data="{}", content_type="text/plain"), 415, "UNSUPPORTED_MEDIA_TYPE")
        self.assert_error(self.client.post("/api/households", data=" " * (MAX_REQUEST_BYTES + 1), content_type="application/json"), 413, "PAYLOAD_TOO_LARGE")

    def test_real_calculation_survives_restart_and_get_does_not_recalculate(self):
        household = self.save_household()
        created = self.calculate(saved_household_id=household["id"])
        metadata = created["record"]
        snapshot = {key: value for key, value in created.items() if key != "record"}
        self.assertEqual(metadata["savedHouseholdId"], household["id"])
        self.assertEqual(metadata["householdVersion"], 1)
        canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        self.assertEqual(metadata["resultSha256"], hashlib.sha256(canonical.encode()).hexdigest())
        other = self.make_app().test_client()
        with patch("app.planner.calculate", side_effect=AssertionError("Stored reads must not run GA")):
            reopened = other.get("/api/records/" + metadata["id"]).get_json()
            listed = other.get("/api/records").get_json()
        self.assertEqual(reopened, {"record": metadata, "result": snapshot})
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["items"][0]["id"], metadata["id"])
        self.assertEqual(reopened["result"]["plan"]["allocationHours"], [4, 5, 3])
        self.assertEqual(reopened["result"]["plan"]["cost"], 307.8)

    def test_essential_shortfalls_are_saved_without_running_ga(self):
        with patch("app.engine.ga_run", side_effect=AssertionError("Shortfall must skip GA")):
            created = self.calculate(budget=210.31)
        reopened = self.client.get("/api/records/" + created["record"]["id"]).get_json()["result"]
        self.assertEqual(reopened["status"], "ESSENTIAL_SHORTFALL")
        self.assertIsNone(reopened["plan"]["allocationHours"])
        self.assertEqual(reopened["plan"]["shortfall"], 15.41)

    def test_export_preserves_reconstructible_checksum_and_never_reruns_ga(self):
        for budget in (310.46, 210.31):
            with self.subTest(budget=budget):
                created = self.calculate(budget=budget, householdName="Bahay ni Ana – demo")
                with patch("app.planner.calculate", side_effect=AssertionError("Export must not run GA")):
                    response = self.client.get("/api/records/" + created["record"]["id"] + "/export")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/json")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertIn("attachment; filename=kuryentipid-plan-", response.headers["Content-Disposition"])
                exported = json.loads(response.get_data(as_text=True))
                self.assertEqual(exported, created)
                metadata = exported.pop("record")
                canonical = json.dumps(exported, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                self.assertEqual(metadata["resultSha256"], hashlib.sha256(canonical.encode()).hexdigest())
                # An equivalent value with a different numeric type is not
                # interchangeable for this documented serialization checksum.
                self.assertIs(type(exported["input"]["rate"]), float)

    def test_export_reports_missing_or_corrupt_records_without_download_success(self):
        response = self.client.get("/api/records/missing/export")
        self.assert_error(response, 404, "NOT_FOUND")
        self.assertNotIn("Content-Disposition", response.headers)
        created = self.calculate()
        with patch.object(self.store, "get_record", side_effect=StorageError("bad checksum")), self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/api/records/" + created["record"]["id"] + "/export")
        self.assert_error(response, 500, "STORAGE_ERROR")
        self.assertNotIn("Content-Disposition", response.headers)

    def test_invalid_and_failed_calculations_do_not_enter_history(self):
        self.assert_error(self.client.post("/api/plan", json={**basic_request(), "rate": 0}), 422, "INVALID_INPUT")
        with patch("app.planner.calculate", side_effect=SolverError("private computation detail")), self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.post("/api/plan", json=basic_request())
        self.assert_error(response, 500, "SOLVER_ERROR")
        self.assertNotIn("private computation detail", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/records").get_json()["total"], 0)

    def test_household_update_is_versioned_and_past_result_is_immutable(self):
        household = self.save_household("Original household")
        calculation = self.calculate(saved_household_id=household["id"])
        original_record = self.client.get("/api/records/" + calculation["record"]["id"]).get_json()
        update = {"name": "Updated household", "configuration": {**basic_request(), "budget": 400}, "expectedVersion": 1}
        response = self.client.put("/api/households/" + household["id"], json=update)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["version"], 2)
        self.assert_error(self.client.put("/api/households/" + household["id"], json=update), 409, "VERSION_CONFLICT")
        self.assertEqual(self.client.get("/api/records/" + calculation["record"]["id"]).get_json(), original_record)
        self.assertEqual(original_record["record"]["householdName"], "Original household")
        self.assertEqual(original_record["record"]["householdVersion"], 1)
        self.assertEqual(original_record["result"]["input"]["budget"], 310.46)
        self.assertEqual(self.client.get("/api/households/" + household["id"]).get_json()["configuration"]["budget"], 400)
        for version in (None, True, 1.0, "2", 0):
            with self.subTest(version=version):
                self.assert_error(self.client.put("/api/households/" + household["id"], json={**update, "expectedVersion": version}), 422, "INVALID_INPUT")

    def test_linked_recalculation_preserves_lineage_and_past_spending(self):
        household = self.save_household()
        old = self.calculate(saved_household_id=household["id"])
        payload = {**basic_request(), "savedHouseholdId": household["id"], "previousRecordId": old["record"]["id"],
                   "previousAllocationHours": old["plan"]["allocationHours"], "incurred": 169.29, "days": 15, "rate": 14.4, "seed": 10000}
        response = self.client.post("/api/recalculate", json=payload)
        self.assertEqual(response.status_code, 200, response.get_json())
        updated = response.get_json()
        self.assertEqual(updated["record"]["kind"], "recalculate")
        self.assertEqual(updated["record"]["previousRecordId"], old["record"]["id"])
        self.assertEqual(updated["plan"]["incurred"], 169.29)
        self.assertAlmostEqual(updated["comparison"]["continueCost"], 169.29 + 15 * 14.4 * 0.855)
        self.assertEqual(self.client.get("/api/records").get_json()["total"], 2)

    def test_forged_lineage_is_rejected_before_ga(self):
        old = self.calculate()
        linked = {**basic_request(), "previousRecordId": old["record"]["id"], "previousAllocationHours": [4, 5, 3], "days": 15, "incurred": 150}
        changed_physical = copy.deepcopy(linked)
        changed_physical["activities"][0]["watts"] = 51
        for payload in ({**linked, "previousAllocationHours": [4.5, 5, 3]}, changed_physical):
            with self.subTest(payload=payload), patch("app.planner.calculate") as calculate:
                self.assert_error(self.client.post("/api/recalculate", json=payload), 422, "INVALID_INPUT")
                calculate.assert_not_called()
        self.assert_error(self.client.post("/api/plan", json={**basic_request(), "previousRecordId": old["record"]["id"]}), 422, "INVALID_INPUT")
        shortfall = self.calculate(budget=1)
        self.assert_error(self.client.post("/api/recalculate", json={**linked, "previousRecordId": shortfall["record"]["id"]}), 422, "INVALID_INPUT")
        self.assertEqual(self.client.get("/api/records").get_json()["total"], 2)

    def test_missing_and_malformed_references_fail_before_ga(self):
        for path in ("/api/households/missing", "/api/records/missing", "/api/records?household_id=missing"):
            self.assert_error(self.client.get(path), 404, "NOT_FOUND")
        with patch("app.planner.calculate") as calculate:
            self.assert_error(self.client.post("/api/plan", json={**basic_request(), "savedHouseholdId": "missing"}), 404, "NOT_FOUND")
            self.assert_error(self.client.post("/api/recalculate", json={**basic_request(), "previousAllocationHours": [4, 5, 3], "previousRecordId": "missing"}), 404, "NOT_FOUND")
            for value in (True, 1, "", " spaced ", "x" * 65):
                self.assert_error(self.client.post("/api/plan", json={**basic_request(), "savedHouseholdId": value}), 422, "INVALID_INPUT")
            calculate.assert_not_called()

    def test_history_filter_and_pagination_keep_stored_totals(self):
        first = self.save_household("First")
        self.save_household("Second")
        linked = self.calculate(saved_household_id=first["id"])
        self.calculate()
        listing = self.client.get("/api/households?limit=1&offset=1").get_json()
        self.assertEqual((listing["total"], listing["limit"], listing["offset"], len(listing["items"])), (2, 1, 1, 1))
        filtered = self.client.get("/api/records?household_id=" + first["id"]).get_json()
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["id"], linked["record"]["id"])
        beyond = self.client.get("/api/records?limit=1&offset=100").get_json()
        self.assertEqual(beyond["total"], 2)
        self.assertEqual(beyond["items"], [])

    def test_invalid_paging_is_rejected_as_input_error(self):
        for route in ("/api/households", "/api/records"):
            for query in ("limit=0", "limit=101", "limit=1.5", "offset=-1", "offset=word", "limit=1&limit=2", "offset=" + "9" * 25):
                with self.subTest(route=route, query=query):
                    self.assert_error(self.client.get(route + "?" + query), 422, "INVALID_INPUT")
        self.assert_error(self.client.get("/api/records?household_id=a&household_id=b"), 422, "INVALID_INPUT")

    def test_storage_failures_are_not_misreported_as_math_shortfalls(self):
        with patch.object(self.store, "record_calculation", side_effect=StorageError("secret SQL and household data")), self.assertLogs(self.app.logger, level="ERROR") as logs:
            response = self.client.post("/api/plan", json=basic_request())
        body = self.assert_error(response, 500, "STORAGE_ERROR")
        self.assertNotIn("status", body)
        self.assertNotIn("secret SQL", response.get_data(as_text=True))
        self.assertNotIn("secret SQL", " ".join(logs.output))
        self.assertEqual(self.client.get("/api/records").get_json()["total"], 0)


if __name__ == "__main__":
    unittest.main()
