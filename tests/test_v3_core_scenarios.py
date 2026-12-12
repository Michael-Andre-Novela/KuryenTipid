"""Checks of the frozen core inputs against the actual archived CSVs."""

import copy
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from experiments.v3.scenarios import (
    BUDGET_TYPES, PROTOCOL_PATH, SOURCE_PATHS, build_manifest, content_digest,
    load_manifest, validate_manifest, write_manifest,
)
from kuryentipid_v3.model import ValidationError, parse_scenario


ROOT = Path(__file__).resolve().parents[1]


def csv_rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class CoreScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = build_manifest(ROOT)
        cls.methods = csv_rows("inputs/activity_methods.csv")
        cls.households = {r["household_id"]: r for r in csv_rows("inputs/households.csv")}
        cls.budgets = {(r["household"], r["type"]): r for r in csv_rows("results/scenarios.csv")}

    def test_deterministic_complete_matrix_and_published_content_digest(self):
        m = self.manifest
        self.assertEqual(build_manifest(ROOT), m)
        self.assertEqual(len(m["scenarios"]), 27)
        self.assertEqual(len(m["cells"]), 30)
        self.assertEqual(len({c["case_id"] for c in m["cells"]}), 15)
        self.assertEqual(m["seeds"], list(range(30)))
        self.assertEqual(m["content_sha256"], content_digest(m))
        self.assertEqual(m["counts"]["maximum_new_runs_per_arm"], 810)
        self.assertEqual(m["counts"]["planned_reused_runs_per_arm"], 90)

    def test_every_activity_and_original_method_preserves_actual_archived_values(self):
        for cell in self.manifest["cells"]:
            with self.subTest(cell=cell["cell_id"]):
                raw = self.manifest["scenarios"][cell["scenario_id"]]
                hid = cell["household_id"]
                expected = [r for r in self.methods if r["household_id"] == hid and Fraction(r["desired_hours_day"]) > 0]
                activities = {r["activity_id"]: r for r in raw["activities"]}
                methods = {r["method_id"]: r for r in raw["methods"]}
                self.assertEqual(set(activities), {r["activity_id"] for r in expected})
                for row in expected:
                    actual = activities[row["activity_id"]]
                    self.assertEqual(actual["essential_hours"], row["essential_min_hours_day"])
                    self.assertEqual(actual["desired_hours"], row["desired_hours_day"])
                    method = methods[row["method_id"]]
                    self.assertEqual(method["average_watts"], row["assumed_avg_watts"])
                    self.assertEqual(method["max_hours_day"], row["max_method_hours_day"])
                    self.assertEqual(method["activity_id"], row["activity_id"])
                    self.assertEqual(method["appliance_id"], row["device_id"])
                    self.assertIs(method["approved"], True)

    def test_all_financial_anchors_and_budget_literals_match_actual_sources(self):
        for cell in self.manifest["cells"]:
            raw = self.manifest["scenarios"][cell["scenario_id"]]
            household = self.households[cell["household_id"]]
            source = self.budgets[(cell["household_id"], BUDGET_TYPES[cell["budget_level"]])]
            self.assertEqual(raw["budget_php"], source["budget_php"])
            self.assertEqual(raw["fixed_energy_kwh_day"], household["fixed_energy_kwh_per_day"])
            self.assertEqual(raw["rate_php_per_kwh"], household["assumed_effective_php_per_kwh"])
            self.assertEqual(raw["remaining_days"], int(household["billing_days"]))
            self.assertEqual(raw["incurred_php"], "0")
            self.assertEqual(raw["committed_energy_kwh_day"], "0")

    def test_no_inventory_added_and_laundry_placeholder_stays_outside_hafi(self):
        for cell in self.manifest["cells"]:
            raw = self.manifest["scenarios"][cell["scenario_id"]]
            expected = {r["device_id"] for r in self.methods
                        if r["household_id"] == cell["household_id"] and Fraction(r["desired_hours_day"]) > 0}
            self.assertEqual({r["appliance_id"] for r in raw["appliances"]}, expected)
            physical = [uid for r in raw["appliances"] for uid in r["physical_unit_ids"]]
            self.assertEqual(len(physical), len(set(physical)))
            self.assertEqual(len(physical), len(expected))
            self.assertTrue(all(r["quantity"] == 1 and r["reserved_device_hours"] == "0" for r in raw["appliances"]))
            self.assertNotIn("laundry", {r["activity_id"] for r in raw["activities"]})
            self.assertNotIn("washer", expected)
        excluded = self.manifest["excluded_rows"]
        self.assertEqual(len(excluded), 1)
        self.assertEqual((excluded[0]["household_id"], excluded[0]["activity_id"]), ("H03", "laundry"))

    def test_laptop_capacity_formulas_and_method_caps_are_distinct(self):
        expected = {("H02", "loose"): 11, ("H02", "binding"): 6,
                    ("H03", "loose"): 11, ("H03", "binding"): 5}
        for cell in self.manifest["cells"]:
            raw = self.manifest["scenarios"][cell["scenario_id"]]
            originals = {r["device_id"]: r for r in self.methods
                         if r["household_id"] == cell["household_id"] and Fraction(r["desired_hours_day"]) > 0}
            for device in raw["appliances"]:
                aid = device["appliance_id"]
                if aid == "laptop":
                    self.assertEqual(Fraction(device["available_hours_per_unit"]), expected[(cell["household_id"], cell["capacity_regime"])])
                    study = next(r for r in raw["methods"] if r["method_id"] == "laptop_55w")
                    self.assertEqual(study["max_hours_day"], "10")
                else:
                    self.assertEqual(device["available_hours_per_unit"], originals[aid]["max_method_hours_day"])

    def test_paired_models_differ_only_by_one_approval_and_h01_reuses_identical_input(self):
        cells = {c["cell_id"]: c for c in self.manifest["cells"]}
        reused = 0
        for cell in cells.values():
            if cell["model"] != "extended":
                continue
            restricted = cells[cell["case_id"] + "-restricted"]
            first = copy.deepcopy(self.manifest["scenarios"][restricted["scenario_id"]])
            second = copy.deepcopy(self.manifest["scenarios"][cell["scenario_id"]])
            if cell["household_id"] == "H01":
                self.assertEqual(cell["scenario_id"], restricted["scenario_id"])
                self.assertEqual(first, second)
                self.assertEqual(cell["reuse_of_cell_id"], restricted["cell_id"])
                reused += 1
            else:
                self.assertIsNone(cell["reuse_of_cell_id"])
                first.pop("scenario_id"); second.pop("scenario_id")
                one = next(r for r in first["methods"] if r["method_id"] == "entertainment_laptop")
                two = next(r for r in second["methods"] if r["method_id"] == "entertainment_laptop")
                self.assertIs(one["approved"], False)
                self.assertIs(two["approved"], True)
                self.assertEqual(one["average_watts"], "55")
                one["approved"] = True
                self.assertEqual(first, second)
        self.assertEqual(reused, 3)

    def test_source_hashes_are_of_original_bytes_and_build_does_not_change_them(self):
        paths = [*SOURCE_PATHS, PROTOCOL_PATH]
        before = {name: (ROOT/name).read_bytes() for name in paths}
        m = build_manifest(ROOT)
        for name in SOURCE_PATHS:
            self.assertEqual(m["source_files"][name]["sha256"], hashlib.sha256(before[name]).hexdigest())
        self.assertEqual(m["protocol_sha256"], hashlib.sha256(before[PROTOCOL_PATH]).hexdigest())
        self.assertEqual(before, {name: (ROOT/name).read_bytes() for name in paths})

    def test_all_raw_inputs_have_matching_normalized_hashes(self):
        for sid, payload in self.manifest["scenarios"].items():
            parsed = parse_scenario(payload)
            self.assertEqual(parsed.scenario_id, sid)
            self.assertEqual(parsed.fingerprint, self.manifest["scenario_sha256"][sid])

    def test_roundtrip_is_deterministic_and_formatting_is_not_part_of_content_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            first, second = Path(temporary)/"one.json", Path(temporary)/"two.json"
            write_manifest(first, self.manifest)
            write_manifest(second, self.manifest)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(load_manifest(first), self.manifest)
            second.write_text(json.dumps(self.manifest, separators=(",", ":")), encoding="utf-8")
            self.assertEqual(load_manifest(second), self.manifest)
            self.assertNotEqual(first.read_bytes(), second.read_bytes())

    def test_modified_payload_without_new_digest_is_rejected(self):
        modified = copy.deepcopy(self.manifest)
        modified["scenarios"][next(iter(modified["scenarios"]))]["budget_php"] = "1"
        with self.assertRaisesRegex(ValidationError, "content digest"):
            validate_manifest(modified)

    def test_rehashed_invalid_pair_or_reuse_is_rejected(self):
        altered = copy.deepcopy(self.manifest)
        sid = "h02-moderate-binding-extended"
        altered["scenarios"][sid]["methods"][0]["average_watts"] = "56"
        altered["scenario_sha256"][sid] = parse_scenario(altered["scenarios"][sid]).fingerprint
        altered["content_sha256"] = content_digest(altered)
        with self.assertRaises(ValidationError):
            validate_manifest(altered)
        altered = copy.deepcopy(self.manifest)
        next(c for c in altered["cells"] if c["reuse_of_cell_id"])["reuse_of_cell_id"] = None
        altered["content_sha256"] = content_digest(altered)
        with self.assertRaisesRegex(ValidationError, "reuse"):
            validate_manifest(altered)

    def test_duplicate_json_keys_nonfinite_values_and_wrong_settings_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"manifest.json"
            for value in ('{"schema_version": "x", "schema_version": "y"}', '{"schema_version": NaN}'):
                path.write_text(value)
                with self.assertRaises(ValidationError):
                    load_manifest(path)
        altered = copy.deepcopy(self.manifest)
        altered["settings"]["generations"] = 1
        altered["content_sha256"] = content_digest(altered)
        with self.assertRaisesRegex(ValidationError, "settings"):
            validate_manifest(altered)

    def test_source_budget_change_cannot_silently_redefine_the_frozen_case(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in [*SOURCE_PATHS, PROTOCOL_PATH]:
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT/name).read_bytes())
            budget_file = root/"results/scenarios.csv"
            budget_file.write_bytes(budget_file.read_bytes().replace(b"253.45", b"253.46"))
            with self.assertRaisesRegex(ValidationError, "budget literal"):
                build_manifest(root)


if __name__ == "__main__":
    unittest.main()
