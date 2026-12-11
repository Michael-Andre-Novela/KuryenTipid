"""Persistence and audit-integrity checks; no GA execution is needed here."""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kuryentipid.storage import ConflictError, NotFoundError, StorageError, Store


def configuration() -> dict:
    return {
        "householdId": "CUSTOM", "householdName": "Test household",
        "budget": 100.0, "incurred": 0.0, "days": 30, "billingDays": 30,
        "rate": 12.0, "fixedEnergy": 0.0, "seed": 0,
        "activities": [{"id": "lighting", "name": "Lighting", "device": "Lamp",
                        "watts": 10.0, "minHours": 1.0, "targetHours": 2.0, "maxHours": 4.0}],
    }


def result() -> dict:
    request = configuration()
    return {
        "status": "FEASIBLE", "input": request,
        "profile": {"activities": copy.deepcopy(request["activities"])},
        "plan": {"budget": 100.0, "cost": 7.2, "hafi": 1.0, "shortfall": 0.0,
                 "incurred": 0.0, "days": 30, "rate": 12.0, "seed": 0,
                 "allocationHours": [2.0]},
        "comparison": None,
        "provenance": {"engineSha256": "fixture-only", "generatedAt": "2026-12-12T00:00:00Z"},
    }


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "instance" / "saved.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

    def test_household_and_record_survive_new_store_instance(self):
        household = self.store.create_household("Home", configuration())
        calculated = result()
        meta = self.store.record_calculation(calculated, kind="plan", saved_household_id=household["id"])
        self.store.close()
        with Store(self.path) as reopened:
            self.assertEqual(reopened.get_household(household["id"]), household)
            self.assertEqual(reopened.get_record(meta["id"]), {"record": meta, "result": calculated})
            self.assertEqual(reopened.list_records()["total"], 1)

    def test_household_update_conflict_preserves_latest_configuration(self):
        household = self.store.create_household("Home", configuration())
        updated_configuration = {**configuration(), "budget": 150.0}
        updated = self.store.update_household(household["id"], "Updated home", updated_configuration, 1)
        self.assertEqual(updated["version"], 2)
        self.assertEqual(updated["createdAt"], household["createdAt"])
        with self.assertRaises(ConflictError):
            self.store.update_household(household["id"], "Stale name", configuration(), 1)
        self.assertEqual(self.store.get_household(household["id"]), updated)

    def test_competing_updates_do_not_overwrite_each_other(self):
        household = self.store.create_household("Home", configuration())

        def update(name):
            try:
                self.store.update_household(household["id"], name, configuration(), 1)
                return "saved"
            except ConflictError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(update, ["First", "Second"]))
        self.assertCountEqual(outcomes, ["saved", "conflict"])
        self.assertEqual(self.store.get_household(household["id"])["version"], 2)

    def test_history_keeps_original_household_name_version_and_result(self):
        household = self.store.create_household("Original home", configuration())
        original = result()
        meta = self.store.record_calculation(original, kind="plan", saved_household_id=household["id"])
        self.store.update_household(household["id"], "New name", {**configuration(), "budget": 200.0}, 1)
        original["plan"]["allocationHours"][0] = 1.0
        reopened = self.store.get_record(meta["id"])
        self.assertEqual(reopened["record"]["householdName"], "Original home")
        self.assertEqual(reopened["record"]["householdVersion"], 1)
        self.assertEqual(reopened["result"]["plan"]["allocationHours"], [2.0])
        self.assertEqual(reopened["result"]["input"]["budget"], 100.0)

    def test_snapshot_hash_is_canonical_and_record_envelope_is_not_nested(self):
        calculated = result()
        calculated["input"]["householdName"] = "Bahay ni José"
        calculated["record"] = {"id": "client-envelope"}
        before = copy.deepcopy(calculated)
        meta = self.store.record_calculation(calculated, kind="plan")
        expected = {key: value for key, value in calculated.items() if key != "record"}
        encoded = json.dumps(expected, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        self.assertEqual(meta["resultSha256"], hashlib.sha256(encoded.encode()).hexdigest())
        self.assertEqual(self.store.get_record(meta["id"])["result"], expected)
        self.assertEqual(calculated, before)

    def test_missing_entities_and_references_are_not_silently_created(self):
        for read in (self.store.get_household, self.store.get_record):
            with self.assertRaises(NotFoundError):
                read("missing")
        with self.assertRaises(NotFoundError):
            self.store.update_household("missing", "Home", configuration(), 1)
        with self.assertRaises(NotFoundError):
            self.store.record_calculation(result(), kind="plan", saved_household_id="missing")
        with self.assertRaises(NotFoundError):
            self.store.record_calculation(result(), kind="recalculate", previous_record_id="missing")
        self.assertEqual(self.store.list_records()["total"], 0)

    def test_previous_calculation_link_is_preserved(self):
        first = self.store.record_calculation(result(), kind="plan")
        revised = result()
        revised["plan"].update(seed=10000, days=15, incurred=3.6)
        second = self.store.record_calculation(revised, kind="recalculate", previous_record_id=first["id"])
        self.assertEqual(second["previousRecordId"], first["id"])
        self.assertEqual(self.store.get_record(second["id"])["result"], revised)
        with self.assertRaises(StorageError):
            self.store.record_calculation(result(), kind="plan", previous_record_id=first["id"])

    def test_pagination_and_household_filter_have_consistent_totals(self):
        first_home = self.store.create_household("One", configuration())
        second_home = self.store.create_household("Two", configuration())
        first = self.store.record_calculation(result(), kind="plan", saved_household_id=first_home["id"])
        self.store.record_calculation(result(), kind="plan", saved_household_id=first_home["id"])
        self.store.record_calculation(result(), kind="plan", saved_household_id=second_home["id"])
        self.store.record_calculation(result(), kind="plan")
        households = self.store.list_households(limit=1, offset=1)
        self.assertEqual(households["total"], 2)
        self.assertEqual(households["items"][0]["id"], first_home["id"])
        self.assertEqual(households["items"][0]["activityCount"], 1)
        self.assertNotIn("configuration", households["items"][0])
        records = self.store.list_records(limit=1, offset=1, saved_household_id=first_home["id"])
        self.assertEqual(records["total"], 2)
        self.assertEqual(records["items"][0]["id"], first["id"])
        self.assertEqual(records["items"][0]["hafi"], 1.0)
        self.assertEqual(records["items"][0]["activityCount"], 1)
        self.assertNotIn("result", records["items"][0])
        self.assertEqual(self.store.list_records()["total"], 4)

    def test_integrity_failure_blocks_opening_and_listing_changed_payload(self):
        saved = self.store.record_calculation(result(), kind="plan")
        with sqlite3.connect(self.path) as connection:
            connection.execute("UPDATE calculations SET result_json = ? WHERE id = ?", ('{"changed":true}', saved["id"]))
        with self.assertRaises(StorageError):
            self.store.get_record(saved["id"])
        with self.assertRaises(StorageError):
            self.store.list_records()

    def test_unknown_schema_and_unrelated_database_are_preserved(self):
        self.store.close()
        with sqlite3.connect(self.path) as connection:
            connection.execute("PRAGMA user_version = 2")
        with self.assertRaises(StorageError):
            Store(self.path)
        with sqlite3.connect(self.path) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
        other = Path(self.directory.name) / "unrelated.sqlite3"
        with sqlite3.connect(other) as connection:
            connection.execute("CREATE TABLE sqliteX_unrelated(value TEXT)")
        with self.assertRaises(StorageError):
            Store(other)
        with sqlite3.connect(other) as connection:
            self.assertEqual(connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [("sqliteX_unrelated",)])

    def test_memory_stores_retain_operations_but_are_isolated(self):
        with Store(":memory:") as memory, Store(":memory:") as other:
            household = memory.create_household("Memory home", configuration())
            self.assertEqual(memory.get_household(household["id"])["name"], "Memory home")
            self.assertEqual(other.list_households()["total"], 0)
        with self.assertRaises(StorageError):
            memory.list_households()

    def test_quote_containing_names_and_identifiers_cannot_change_sql(self):
        name = "Andre's home'; DROP TABLE households; --"
        saved = self.store.create_household(name, configuration())
        self.assertEqual(self.store.get_household(saved["id"])["name"], name)
        with self.assertRaises(NotFoundError):
            self.store.get_household("' OR 1=1 --")
        self.assertEqual(self.store.list_households()["total"], 1)

    def test_shortfall_snapshot_keeps_null_allocation_and_metrics(self):
        shortfall = result()
        shortfall["status"] = "ESSENTIAL_SHORTFALL"
        shortfall["plan"].update(cost=None, hafi=None, allocationHours=None, shortfall=5.0)
        saved = self.store.record_calculation(shortfall, kind="plan")
        item = self.store.list_records()["items"][0]
        self.assertEqual(item["status"], "ESSENTIAL_SHORTFALL")
        self.assertEqual(item["shortfall"], 5.0)
        self.assertIsNone(item["cost"])
        self.assertIsNone(self.store.get_record(saved["id"])["result"]["plan"]["allocationHours"])

    def test_nonfinite_json_and_invalid_pagination_do_not_write(self):
        with self.assertRaises(StorageError):
            self.store.create_household("Home", {**configuration(), "budget": float("nan")})
        bad = result()
        bad["plan"]["cost"] = float("inf")
        with self.assertRaises(StorageError):
            self.store.record_calculation(bad, kind="plan")
        for limit, offset in ((0, 0), (101, 0), (True, 0), (10, -1)):
            with self.subTest(limit=limit, offset=offset), self.assertRaises(StorageError):
                self.store.list_records(limit, offset)
        self.assertEqual(self.store.list_households()["total"], 0)
        self.assertEqual(self.store.list_records()["total"], 0)


if __name__ == "__main__":
    unittest.main()
