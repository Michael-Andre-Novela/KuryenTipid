"""Boundary checks for the separately versioned V3 input model."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
import json
import unittest

from kuryentipid_v3.model import (
    MAX_DECIMAL_DIGITS, MAX_DECIMAL_EXPONENT, MODEL_VERSION, SCHEMA_VERSION, ValidationError,
    loads_scenario, normalized_dict, parse_scenario,
)


def payload():
    return {
        "schema_version": SCHEMA_VERSION,
        "scenario_id": "schema-fixture",
        "budget_php": "100.00",
        "incurred_php": "10.01",
        "remaining_days": 30,
        "rate_php_per_kwh": "12.15",
        "fixed_energy_kwh_day": "0.10",
        "committed_energy_kwh_day": "0.05",
        "provenance": "Synthetic validator fixture; not measured household data.",
        "activities": [
            {"activity_id": "study", "essential_hours": "0.5", "desired_hours": "2"},
            {"activity_id": "entertainment", "essential_hours": "0", "desired_hours": "1"},
        ],
        "appliances": [
            {"appliance_id": "laptop", "quantity": 1, "available_hours_per_unit": "3",
             "reserved_device_hours": "0.5", "physical_unit_ids": ["laptop-1"]},
            {"appliance_id": "tv", "quantity": 1, "available_hours_per_unit": "2",
             "reserved_device_hours": "0", "physical_unit_ids": ["tv-1"]},
        ],
        "methods": [
            {"method_id": "study_laptop", "activity_id": "study", "appliance_id": "laptop",
             "approved": True, "max_hours_day": "2", "average_watts": "55.5"},
            {"method_id": "entertainment_tv", "activity_id": "entertainment", "appliance_id": "tv",
             "approved": True, "max_hours_day": "1", "average_watts": "70"},
            {"method_id": "entertainment_laptop", "activity_id": "entertainment", "appliance_id": "laptop",
             "approved": False, "max_hours_day": "1", "average_watts": "55.5"},
        ],
    }


class V3ModelTests(unittest.TestCase):
    def test_exact_values_units_and_disjoint_baseline(self):
        model = parse_scenario(payload())
        self.assertEqual(model.budget_php, Fraction(100))
        self.assertEqual(model.incurred_php, Fraction(1001, 100))
        self.assertEqual(model.rate_php_per_kwh, Fraction(243, 20))
        self.assertEqual(model.baseline_energy_kwh_day, Fraction(3, 20))
        self.assertEqual([(a.activity_id, a.essential_units, a.target_units) for a in model.activities],
                         [("entertainment", 0, 2), ("study", 1, 4)])
        laptop = model.appliances[0]
        self.assertEqual(laptop.capacity_units, 5)
        self.assertEqual(model.methods[-1].unit_energy_kwh, Fraction(111, 4000))

    def test_unapproved_method_keeps_metadata_and_has_no_capacity(self):
        method = parse_scenario(payload()).methods[0]
        self.assertFalse(method.approved)
        self.assertEqual(method.max_units, 2)
        self.assertEqual(method.capacity_units, 0)

    def test_integer_decimal_and_float_inputs_normalize(self):
        data = payload()
        data["budget_php"] = 100
        data["rate_php_per_kwh"] = Decimal("12.15")
        data["fixed_energy_kwh_day"] = 0.1
        self.assertEqual(parse_scenario(data), parse_scenario(payload()))

    def test_json_decimals_preserve_digits_beyond_binary_float_precision(self):
        text = json.dumps(payload()).replace('"100.00"', '100.0000000000000000001')
        result = loads_scenario(text)
        self.assertEqual(result.budget_php, Fraction(1000000000000000000001, 10**19))

    def test_duplicate_json_keys_are_rejected_at_any_depth(self):
        duplicate = json.dumps(payload()).replace('"approved": true', '"approved": true, "approved": false', 1)
        with self.assertRaisesRegex(ValidationError, "duplicate JSON key"):
            loads_scenario(duplicate)
        with self.assertRaisesRegex(ValidationError, "duplicate JSON key"):
            loads_scenario('{"schema_version":"a","schema_version":"b"}')

    def test_nonfinite_json_constants_rejected(self):
        for token in ["NaN", "Infinity", "-Infinity"]:
            with self.subTest(token=token), self.assertRaisesRegex(ValidationError, "nonfinite"):
                loads_scenario(json.dumps(payload()).replace('"100.00"', token))

    def test_nonfinite_numbers_are_rejected(self):
        for value in [float("nan"), float("inf"), float("-inf"), Decimal("NaN"), Decimal("Infinity"), "NaN", "inf"]:
            data = payload()
            data["budget_php"] = value
            with self.subTest(value=value), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_booleans_are_not_numeric(self):
        for field in ["budget_php", "incurred_php", "remaining_days", "rate_php_per_kwh", "fixed_energy_kwh_day", "committed_energy_kwh_day"]:
            data = payload()
            data[field] = True
            with self.subTest(field=field), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_negative_financial_or_energy_inputs_rejected(self):
        for field in ["budget_php", "incurred_php", "fixed_energy_kwh_day", "committed_energy_kwh_day"]:
            data = payload()
            data[field] = "-0.01"
            with self.subTest(field=field), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_exhausted_budget_is_valid_input(self):
        data = payload()
        data["incurred_php"] = "101"
        self.assertGreater(parse_scenario(data).incurred_php, parse_scenario(data).budget_php)

    def test_remaining_days_require_nonnegative_integer(self):
        for days in [-1, 1.0, Decimal("1"), "30", True, None]:
            data = payload()
            data["remaining_days"] = days
            with self.subTest(days=days), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_positive_rate_required_when_days_remain(self):
        for rate in [None, 0, "-1", True]:
            data = payload()
            data["rate_php_per_kwh"] = rate
            with self.subTest(rate=rate), self.assertRaises(ValidationError):
                parse_scenario(data)
        data = payload()
        del data["rate_php_per_kwh"]
        with self.assertRaises(ValidationError):
            parse_scenario(data)

    def test_completed_cycle_can_omit_rate(self):
        data = payload()
        data["remaining_days"] = 0
        del data["rate_php_per_kwh"]
        self.assertIsNone(parse_scenario(data).rate_php_per_kwh)
        data["rate_php_per_kwh"] = None
        self.assertIsNone(parse_scenario(data).rate_php_per_kwh)

    def test_empty_activity_baseline_only_scenario(self):
        data = payload()
        for field in ["activities", "appliances", "methods"]:
            del data[field]
        result = parse_scenario(data)
        self.assertEqual(result.activities, ())
        self.assertEqual(result.baseline_energy_kwh_day, Fraction(3, 20))

    def test_default_baseline_energy_and_model_version(self):
        data = payload()
        del data["fixed_energy_kwh_day"]
        del data["committed_energy_kwh_day"]
        result = parse_scenario(data)
        self.assertEqual(result.baseline_energy_kwh_day, 0)
        self.assertEqual(result.model_version, MODEL_VERSION)
        data["model_version"] = MODEL_VERSION
        self.assertEqual(parse_scenario(data), result)

    def test_unknown_schema_model_or_fields_rejected(self):
        for field, value in [("schema_version", "v2"), ("model_version", "next"), ("unsupported_feature", True)]:
            data = payload()
            data[field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                parse_scenario(data)
        for section in ["activities", "appliances", "methods"]:
            data = payload()
            data[section][0]["unknown"] = "not silently ignored"
            with self.subTest(section=section), self.assertRaisesRegex(ValidationError, "unknown"):
                parse_scenario(data)

    def test_missing_required_inputs_and_wrong_containers(self):
        for field in ["schema_version", "scenario_id", "budget_php", "incurred_php", "remaining_days", "provenance"]:
            data = payload()
            del data[field]
            with self.subTest(field=field), self.assertRaisesRegex(ValidationError, "missing"):
                parse_scenario(data)
        for value in [None, [], "scenario", 3]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                parse_scenario(value)
        for section in ["activities", "appliances", "methods"]:
            data = payload()
            data[section] = {}
            with self.subTest(section=section), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_invalid_ids_and_provenance_rejected(self):
        for identifier in ["", "a b", "a/b", "é", "a" * 65, None]:
            data = payload()
            data["scenario_id"] = identifier
            with self.subTest(identifier=identifier), self.assertRaises(ValidationError):
                parse_scenario(data)
        for origin in ["", "  ", 1, None]:
            data = payload()
            data["provenance"] = origin
            with self.subTest(origin=origin), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_all_duration_fields_require_half_hour_grid(self):
        fields = [("activities", "essential_hours"), ("activities", "desired_hours"),
                  ("appliances", "available_hours_per_unit"), ("appliances", "reserved_device_hours"),
                  ("methods", "max_hours_day")]
        for section, field in fields:
            data = payload()
            data[section][0][field] = "0.25"
            with self.subTest(section=section, field=field), self.assertRaisesRegex(ValidationError, "0.5"):
                parse_scenario(data)

    def test_activity_bounds(self):
        for essential, desired in [("1", "0.5"), ("0", "0"), ("-0.5", "2"), ("0", "24.5")]:
            data = payload()
            data["activities"][0].update(essential_hours=essential, desired_hours=desired)
            with self.subTest(essential=essential, desired=desired), self.assertRaises(ValidationError):
                parse_scenario(data)
        data = payload()
        data["activities"][0].update(essential_hours="24", desired_hours="24")
        self.assertEqual(parse_scenario(data).activities[-1].target_units, 48)

    def test_quantities_and_resource_reservations(self):
        for quantity in [-1, True, "1", 1.0]:
            data = payload()
            data["appliances"][0]["quantity"] = quantity
            with self.subTest(quantity=quantity), self.assertRaises(ValidationError):
                parse_scenario(data)
        data = payload()
        data["appliances"][0]["reserved_device_hours"] = "3.5"
        with self.assertRaisesRegex(ValidationError, "gross"):
            parse_scenario(data)
        data = payload()
        data["appliances"][0].update(quantity=2, available_hours_per_unit="24",
                                     reserved_device_hours="30", physical_unit_ids=["laptop-2", "laptop-1"])
        result = parse_scenario(data).appliances[0]
        self.assertEqual(result.capacity_units, 36)
        self.assertEqual(result.physical_unit_ids, ("laptop-1", "laptop-2"))

    def test_zero_quantity_or_zero_capacity_is_valid(self):
        data = payload()
        data["appliances"][0].update(quantity=0, reserved_device_hours="0", physical_unit_ids=[])
        self.assertEqual(parse_scenario(data).appliances[0].capacity_units, 0)
        data = payload()
        data["appliances"][0]["reserved_device_hours"] = "3"
        self.assertEqual(parse_scenario(data).appliances[0].capacity_units, 0)

    def test_unique_ids_and_physical_units(self):
        for section in ["activities", "appliances", "methods"]:
            data = payload()
            data[section].append(deepcopy(data[section][0]))
            with self.subTest(section=section), self.assertRaisesRegex(ValidationError, "duplicate"):
                parse_scenario(data)
        data = payload()
        data["appliances"][1]["physical_unit_ids"] = ["laptop-1"]
        with self.assertRaisesRegex(ValidationError, "duplicate"):
            parse_scenario(data)
        data = payload()
        data["appliances"][0].update(quantity=2, physical_unit_ids=["laptop-1", "laptop-1"])
        with self.assertRaisesRegex(ValidationError, "duplicate"):
            parse_scenario(data)
        data = payload()
        data["appliances"][0]["physical_unit_ids"] = []
        with self.assertRaisesRegex(ValidationError, "count"):
            parse_scenario(data)

    def test_method_references_and_boolean_approval(self):
        for field in ["activity_id", "appliance_id"]:
            data = payload()
            data["methods"][0][field] = "missing"
            with self.subTest(field=field), self.assertRaisesRegex(ValidationError, "unknown"):
                parse_scenario(data)
        for value in [0, 1, "true", None]:
            data = payload()
            data["methods"][0]["approved"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValidationError, "boolean"):
                parse_scenario(data)

    def test_zero_power_and_no_approved_route_remain_valid_states(self):
        data = payload()
        for method in data["methods"]:
            method["approved"] = False
            method["average_watts"] = 0
        result = parse_scenario(data)
        self.assertTrue(all(method.capacity_units == 0 and method.unit_energy_kwh == 0 for method in result.methods))
        data["methods"] = []
        self.assertEqual(parse_scenario(data).methods, ())

    def test_invalid_numeric_strings_and_nested_values(self):
        for value in ["1/3", "1_000", "", [], {}, None, "１２"]:
            data = payload()
            data["budget_php"] = value
            with self.subTest(value=value), self.assertRaises(ValidationError):
                parse_scenario(data)
        data = payload()
        data["budget_php"] = "1e2"
        self.assertEqual(parse_scenario(data).budget_php, 100)

    def test_negative_power_and_excess_method_or_per_unit_hours(self):
        for section, field, value in [("methods", "average_watts", "-1"),
                                      ("methods", "max_hours_day", "24.5"),
                                      ("appliances", "available_hours_per_unit", "24.5")]:
            data = payload()
            data[section][0][field] = value
            with self.subTest(section=section, field=field), self.assertRaises(ValidationError):
                parse_scenario(data)

    def test_fingerprint_is_order_and_numeric_notation_invariant(self):
        data = payload()
        for key in ["activities", "appliances", "methods"]:
            data[key].reverse()
        data["budget_php"] = "1e2"
        data["model_version"] = MODEL_VERSION
        first, second = parse_scenario(payload()), parse_scenario(data)
        self.assertEqual(first.fingerprint, second.fingerprint)
        self.assertEqual(len(first.fingerprint), 64)
        self.assertEqual(normalized_dict(first), normalized_dict(second))

    def test_fingerprint_changes_with_financial_physical_or_provenance_inputs(self):
        reference = parse_scenario(payload()).fingerprint
        modifications = [lambda p: p.update(budget_php="101"),
                         lambda p: p.update(incurred_php="11"),
                         lambda p: p.update(remaining_days=29),
                         lambda p: p.update(rate_php_per_kwh="13"),
                         lambda p: p.update(provenance="Another declared source"),
                         lambda p: p["methods"][0].update(average_watts="56"),
                         lambda p: p["methods"][0].update(approved=False),
                         lambda p: p["appliances"][0].update(reserved_device_hours="1")]
        for change in modifications:
            data = payload()
            change(data)
            self.assertNotEqual(parse_scenario(data).fingerprint, reference)

    def test_normalized_output_exact_and_independent(self):
        model = parse_scenario(payload())
        result = normalized_dict(model)
        self.assertEqual(result["rate_php_per_kwh"], {"numerator": 243, "denominator": 20})
        self.assertEqual(result["activities"][0]["target_units"], 2)
        original_hash = model.fingerprint
        result["activities"][0]["target_units"] = 99
        result["appliances"][0]["physical_unit_ids"].append("fake")
        self.assertEqual(model.fingerprint, original_hash)
        with self.assertRaises(ValidationError):
            parse_scenario(normalized_dict(model))

    def test_dataclasses_are_frozen_and_input_mutation_does_not_change_them(self):
        data = payload()
        model = parse_scenario(data)
        original_hash = model.fingerprint
        data["activities"][0]["desired_hours"] = "9"
        data["appliances"][0]["physical_unit_ids"].append("fake")
        self.assertEqual(model.fingerprint, original_hash)
        with self.assertRaises(FrozenInstanceError):
            model.remaining_days = 10
        with self.assertRaises(FrozenInstanceError):
            model.methods[0].approved = True

    def test_invalid_json_and_nontext_input(self):
        for text in ["{", "[]", "null", b"{}"]:
            with self.subTest(text=text), self.assertRaises(ValidationError):
                loads_scenario(text)

    def test_provenance_is_valid_utf8_for_canonical_hashing(self):
        data = payload()
        data["provenance"] = "Halimbawang datos para sa pag-aaral; \u2713"
        self.assertEqual(len(parse_scenario(data).fingerprint), 64)
        data["provenance"] = "\ud800"
        with self.assertRaisesRegex(ValidationError, "Unicode"):
            loads_scenario(json.dumps(data))

    def test_unrepresentable_json_number_is_a_validation_error(self):
        text = json.dumps(payload()).replace('"100.00"', "1e9999999999999999999999999999999999")
        with self.assertRaises(ValidationError):
            loads_scenario(text)

    def test_decimal_exponents_are_bounded_before_fraction_conversion(self):
        values = [Decimal("1e5000"), Decimal("1e-5000"), "1e101", "1e-101", 1e200, 1e-200]
        for value in values:
            data = payload()
            data["budget_php"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValidationError, "exponent"):
                parse_scenario(data)

    def test_decimal_coefficient_digit_limit(self):
        for value in ["1" * (MAX_DECIMAL_DIGITS + 1), Decimal("1" * (MAX_DECIMAL_DIGITS + 1))]:
            data = payload()
            data["budget_php"] = value
            with self.subTest(value_type=type(value).__name__), self.assertRaisesRegex(ValidationError, "coefficient digits"):
                parse_scenario(data)

    def test_huge_python_integers_rejected_without_string_conversion(self):
        enormous = 10 ** 5000
        for field in ["budget_php", "remaining_days", "quantity"]:
            data = payload()
            if field == "quantity":
                data["appliances"][0][field] = enormous
            else:
                data[field] = enormous
            with self.subTest(field=field), self.assertRaisesRegex(ValidationError, "decimal digits"):
                parse_scenario(data)

    def test_json_integer_digit_limit_precedes_builtin_conversion(self):
        text = json.dumps(payload()).replace('"100.00"', "1" * 5000)
        with self.assertRaisesRegex(ValidationError, "JSON integer representation"):
            loads_scenario(text)

    def test_allowed_representation_boundaries_hash_successfully(self):
        values = [
            int("9" * MAX_DECIMAL_DIGITS),
            Decimal("1e-" + str(MAX_DECIMAL_EXPONENT)),
            Decimal("1e" + str(MAX_DECIMAL_EXPONENT)),
            Decimal("9" * MAX_DECIMAL_DIGITS + "e" + str(MAX_DECIMAL_EXPONENT)),
            1e-100,
        ]
        for value in values:
            data = payload()
            data["budget_php"] = value
            model = parse_scenario(data)
            self.assertEqual(len(model.fingerprint), 64)
            json.dumps(normalized_dict(model), allow_nan=False)
        data = payload()
        data["budget_php"] = Decimal("1e-100")
        self.assertEqual(parse_scenario(data).budget_php, Fraction(1, 10**100))


if __name__ == "__main__":
    unittest.main()
