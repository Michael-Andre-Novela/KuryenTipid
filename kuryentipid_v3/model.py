"""Versioned, exact inputs for the V3 daily aggregate allocation model.

Use :func:`parse_scenario` or :func:`loads_scenario` at an input boundary.
The frozen dataclasses represent their normalized output. Decimal strings are
preferred for Python callers; JSON decimal tokens are parsed as ``Decimal``.
An already-created Python float is interpreted through its shortest decimal
string, so any precision lost before calling this module cannot be recovered.

Numeric representations are bounded before rational conversion: integers have
at most 100 decimal digits; Decimal representations have at most 100 coefficient
digits and an exponent from -100 through 100. These are parser/serialization
resource limits, not physical assumptions about households. They ensure that
accepted normalized scalar values remain safely serializable for fingerprinting.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import json
import math
import re
from typing import Any


SCHEMA_VERSION = "kuryentipid.v3.input/1"
MODEL_VERSION = "kuryentipid.v3.aggregate/1"
DEFAULT_INTERVAL_MINUTES = 30
SUPPORTED_INTERVAL_MINUTES = (15, 30)
MAX_DECIMAL_DIGITS = 100
MAX_DECIMAL_EXPONENT = 100
_INTEGER_BOUND = 10 ** MAX_DECIMAL_DIGITS

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


class ValidationError(ValueError):
    """The supplied payload cannot represent the supported input schema."""


@dataclass(frozen=True, slots=True)
class Activity:
    activity_id: str
    essential_units: int
    target_units: int


@dataclass(frozen=True, slots=True)
class Appliance:
    appliance_id: str
    quantity: int
    available_units_per_unit: int
    reserved_units: int
    physical_unit_ids: tuple[str, ...]

    @property
    def capacity_units(self) -> int:
        return self.quantity * self.available_units_per_unit - self.reserved_units


@dataclass(frozen=True, slots=True)
class Method:
    method_id: str
    activity_id: str
    appliance_id: str
    approved: bool
    max_units: int
    average_watts: Fraction
    interval_minutes: int = DEFAULT_INTERVAL_MINUTES

    @property
    def capacity_units(self) -> int:
        return self.max_units if self.approved else 0

    @property
    def unit_energy_kwh(self) -> Fraction:
        return self.average_watts * self.interval_minutes / 60_000


@dataclass(frozen=True, slots=True)
class Scenario:
    schema_version: str
    model_version: str
    scenario_id: str
    budget_php: Fraction
    incurred_php: Fraction
    remaining_days: int
    rate_php_per_kwh: Fraction | None
    fixed_energy_kwh_day: Fraction
    committed_energy_kwh_day: Fraction
    activities: tuple[Activity, ...]
    appliances: tuple[Appliance, ...]
    methods: tuple[Method, ...]
    provenance: str
    interval_minutes: int = DEFAULT_INTERVAL_MINUTES

    @property
    def unit_hours(self) -> Fraction:
        return Fraction(self.interval_minutes, 60)

    @property
    def hour_decimal_places(self) -> int:
        return 1 if self.interval_minutes == DEFAULT_INTERVAL_MINUTES else 2

    @property
    def baseline_energy_kwh_day(self) -> Fraction:
        return self.fixed_energy_kwh_day + self.committed_energy_kwh_day

    @property
    def fingerprint(self) -> str:
        encoded = json.dumps(
            normalized_dict(self), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


def _object(value: Any, allowed: set[str], required: set[str], path: str) -> dict:
    if not isinstance(value, dict):
        raise ValidationError(f"{path}: expected an object")
    if any(not isinstance(key, str) for key in value):
        raise ValidationError(f"{path}: object keys must be strings")
    unknown = set(value) - allowed
    if unknown:
        raise ValidationError(f"{path}: unknown field(s): {', '.join(sorted(unknown))}")
    missing = required - set(value)
    if missing:
        raise ValidationError(f"{path}: missing field(s): {', '.join(sorted(missing))}")
    return value


def _array(value: Any, path: str) -> list:
    if not isinstance(value, list):
        raise ValidationError(f"{path}: expected an array")
    return value


def _identifier(value: Any, path: str) -> str:
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise ValidationError(f"{path}: expected 1–64 ASCII letters, digits, underscores or hyphens")
    return value


def _integer(value: Any, path: str) -> int:
    # JSON integers and Python ints are accepted, but booleans and 1.0 are not.
    if type(value) is not int or value < 0:
        raise ValidationError(f"{path}: expected a nonnegative integer")
    _check_integer_size(value, path)
    return value


def _check_integer_size(value: int, path: str) -> None:
    # Comparisons avoid converting a huge Python integer to a decimal string.
    if value <= -_INTEGER_BOUND or value >= _INTEGER_BOUND:
        raise ValidationError(f"{path}: integer representation exceeds {MAX_DECIMAL_DIGITS} decimal digits")


def _number(value: Any, path: str, *, positive: bool = False) -> Fraction:
    if isinstance(value, bool):
        raise ValidationError(f"{path}: booleans are not numeric inputs")
    if isinstance(value, int):
        _check_integer_size(value, path)
        decimal = Decimal(value)
    elif isinstance(value, Decimal):
        decimal = value
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValidationError(f"{path}: expected a finite number")
        decimal = Decimal(str(value))
    elif isinstance(value, str):
        token = value.strip()
        if _DECIMAL.fullmatch(token) is None:
            raise ValidationError(f"{path}: expected a finite decimal number")
        try:
            decimal = Decimal(token)
        except InvalidOperation as exc:
            raise ValidationError(f"{path}: invalid decimal number") from exc
    else:
        raise ValidationError(f"{path}: expected an integer, decimal, numeric string or finite float")
    if not decimal.is_finite():
        raise ValidationError(f"{path}: expected a finite number")
    representation = decimal.as_tuple()
    if len(representation.digits) > MAX_DECIMAL_DIGITS:
        raise ValidationError(f"{path}: decimal representation exceeds {MAX_DECIMAL_DIGITS} coefficient digits")
    if abs(representation.exponent) > MAX_DECIMAL_EXPONENT:
        raise ValidationError(f"{path}: decimal exponent must be between -{MAX_DECIMAL_EXPONENT} and {MAX_DECIMAL_EXPONENT}")
    if decimal < 0 or (positive and decimal == 0):
        condition = "positive" if positive else "nonnegative"
        raise ValidationError(f"{path}: expected a {condition} number")
    return Fraction(decimal)


def _hours(value: Any, path: str, interval_minutes: int, *, cap_24: bool = True) -> int:
    hours = _number(value, path)
    if cap_24 and hours > 24:
        raise ValidationError(f"{path}: duration must not exceed 24 hours")
    units = hours * 60 / interval_minutes
    if units.denominator != 1:
        raise ValidationError(f"{path}: duration must be a multiple of {interval_minutes / 60:g} hours ({interval_minutes} minutes)")
    return units.numerator


def _unique(identifier: str, seen: set[str], path: str) -> None:
    if identifier in seen:
        raise ValidationError(f"{path}: duplicate identifier {identifier!r}")
    seen.add(identifier)


def parse_scenario(payload: Any) -> Scenario:
    """Validate raw input and return an immutable scenario with exact numbers.

    Financial exhaustion and physical infeasibility are valid model states,
    not schema errors. For example, incurred expense may exceed the budget,
    an activity may have no approved methods, and a device may have no capacity.
    """
    required = {
        "schema_version", "scenario_id", "budget_php", "incurred_php",
        "remaining_days", "provenance",
    }
    optional = {
        "model_version", "rate_php_per_kwh", "fixed_energy_kwh_day",
        "committed_energy_kwh_day", "activities", "appliances", "methods", "interval_minutes",
    }
    data = _object(payload, required | optional, required, "scenario")
    if data["schema_version"] != SCHEMA_VERSION:
        raise ValidationError(f"schema_version: expected {SCHEMA_VERSION!r}")
    if data.get("model_version", MODEL_VERSION) != MODEL_VERSION:
        raise ValidationError(f"model_version: expected {MODEL_VERSION!r}")
    interval = _integer(data.get("interval_minutes", DEFAULT_INTERVAL_MINUTES), "interval_minutes")
    if interval not in SUPPORTED_INTERVAL_MINUTES:
        raise ValidationError("interval_minutes: choose 15 or 30 minutes")
    scenario_id = _identifier(data["scenario_id"], "scenario_id")
    provenance = data["provenance"]
    if not isinstance(provenance, str) or not provenance.strip():
        raise ValidationError("provenance: expected a nonempty description of input origin")
    try:
        provenance.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError("provenance: expected valid Unicode text without unpaired surrogates") from exc
    budget = _number(data["budget_php"], "budget_php")
    incurred = _number(data["incurred_php"], "incurred_php")
    days = _integer(data["remaining_days"], "remaining_days")
    rate_value = data.get("rate_php_per_kwh")
    if rate_value is None:
        if days > 0:
            raise ValidationError("rate_php_per_kwh: a positive rate is required when days remain")
        rate = None
    else:
        rate = _number(rate_value, "rate_php_per_kwh", positive=True)
    fixed = _number(data.get("fixed_energy_kwh_day", 0), "fixed_energy_kwh_day")
    committed = _number(data.get("committed_energy_kwh_day", 0), "committed_energy_kwh_day")

    activities = []
    activity_ids: set[str] = set()
    activity_fields = {"activity_id", "essential_hours", "desired_hours"}
    for index, row in enumerate(_array(data.get("activities", []), "activities")):
        path = f"activities[{index}]"
        row = _object(row, activity_fields, activity_fields, path)
        activity_id = _identifier(row["activity_id"], f"{path}.activity_id")
        _unique(activity_id, activity_ids, f"{path}.activity_id")
        essential = _hours(row["essential_hours"], f"{path}.essential_hours", interval)
        target = _hours(row["desired_hours"], f"{path}.desired_hours", interval)
        if target == 0 or essential > target:
            raise ValidationError(f"{path}: require 0 <= essential_hours <= desired_hours and desired_hours > 0")
        activities.append(Activity(activity_id, essential, target))

    appliances = []
    appliance_ids: set[str] = set()
    physical_ids: set[str] = set()
    appliance_fields = {
        "appliance_id", "quantity", "available_hours_per_unit",
        "reserved_device_hours", "physical_unit_ids",
    }
    for index, row in enumerate(_array(data.get("appliances", []), "appliances")):
        path = f"appliances[{index}]"
        row = _object(row, appliance_fields, appliance_fields, path)
        appliance_id = _identifier(row["appliance_id"], f"{path}.appliance_id")
        _unique(appliance_id, appliance_ids, f"{path}.appliance_id")
        quantity = _integer(row["quantity"], f"{path}.quantity")
        available = _hours(row["available_hours_per_unit"], f"{path}.available_hours_per_unit", interval)
        reserved = _hours(row["reserved_device_hours"], f"{path}.reserved_device_hours", interval, cap_24=False)
        if reserved > quantity * available:
            raise ValidationError(f"{path}.reserved_device_hours: exceeds gross device availability")
        unit_ids = []
        for unit_index, unit in enumerate(_array(row["physical_unit_ids"], f"{path}.physical_unit_ids")):
            unit_path = f"{path}.physical_unit_ids[{unit_index}]"
            unit_id = _identifier(unit, unit_path)
            _unique(unit_id, physical_ids, unit_path)
            unit_ids.append(unit_id)
        if len(unit_ids) != quantity:
            raise ValidationError(f"{path}.physical_unit_ids: count must equal quantity")
        appliances.append(Appliance(appliance_id, quantity, available, reserved, tuple(sorted(unit_ids))))

    methods = []
    method_ids: set[str] = set()
    method_fields = {
        "method_id", "activity_id", "appliance_id", "approved",
        "max_hours_day", "average_watts",
    }
    for index, row in enumerate(_array(data.get("methods", []), "methods")):
        path = f"methods[{index}]"
        row = _object(row, method_fields, method_fields, path)
        method_id = _identifier(row["method_id"], f"{path}.method_id")
        _unique(method_id, method_ids, f"{path}.method_id")
        activity_id = _identifier(row["activity_id"], f"{path}.activity_id")
        appliance_id = _identifier(row["appliance_id"], f"{path}.appliance_id")
        if activity_id not in activity_ids:
            raise ValidationError(f"{path}.activity_id: unknown activity {activity_id!r}")
        if appliance_id not in appliance_ids:
            raise ValidationError(f"{path}.appliance_id: unknown appliance {appliance_id!r}")
        if type(row["approved"]) is not bool:
            raise ValidationError(f"{path}.approved: expected a boolean")
        maximum = _hours(row["max_hours_day"], f"{path}.max_hours_day", interval)
        watts = _number(row["average_watts"], f"{path}.average_watts")
        methods.append(Method(method_id, activity_id, appliance_id, row["approved"], maximum, watts, interval))

    return Scenario(
        SCHEMA_VERSION, MODEL_VERSION, scenario_id, budget, incurred, days, rate,
        fixed, committed, tuple(sorted(activities, key=lambda row: row.activity_id)),
        tuple(sorted(appliances, key=lambda row: row.appliance_id)),
        tuple(sorted(methods, key=lambda row: row.method_id)), provenance, interval,
    )


def _json_object(pairs: list[tuple[str, Any]]) -> dict:
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValidationError(f"duplicate JSON key {key!r}")
        value[key] = item
    return value


def _json_constant(token: str) -> None:
    raise ValidationError(f"nonfinite JSON number {token!r} is not supported")


def _json_integer(token: str) -> int:
    if len(token.lstrip("-")) > MAX_DECIMAL_DIGITS:
        raise ValidationError(f"JSON integer representation exceeds {MAX_DECIMAL_DIGITS} decimal digits")
    return int(token)


def loads_scenario(text: str) -> Scenario:
    """Read JSON without binary float coercion, duplicate keys or NaN constants."""
    if not isinstance(text, str):
        raise ValidationError("JSON input must be text")
    try:
        payload = json.loads(
            text, parse_int=_json_integer, parse_float=Decimal, parse_constant=_json_constant,
            object_pairs_hook=_json_object,
        )
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except ValidationError:
        raise
    except (InvalidOperation, OverflowError, ValueError) as exc:
        raise ValidationError("JSON number cannot be represented by the supported numeric parser") from exc
    return parse_scenario(payload)


def _fraction(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def normalized_dict(scenario: Scenario) -> dict[str, Any]:
    """Return a canonicalizable audit representation, not a raw input payload.

    Durations here are integer counts of the selected interval and exact scalar quantities are
    rational pairs. This explicit distinction prevents display rounding or
    re-import of audit units as raw hours. Mutable output containers are fresh.
    """
    return {
        # Retain the canonical form of archived 30-minute scenarios.
        **({"interval_minutes": scenario.interval_minutes}
           if scenario.interval_minutes != DEFAULT_INTERVAL_MINUTES else {}),
        "schema_version": scenario.schema_version,
        "model_version": scenario.model_version,
        "scenario_id": scenario.scenario_id,
        "budget_php": _fraction(scenario.budget_php),
        "incurred_php": _fraction(scenario.incurred_php),
        "remaining_days": scenario.remaining_days,
        "rate_php_per_kwh": None if scenario.rate_php_per_kwh is None else _fraction(scenario.rate_php_per_kwh),
        "fixed_energy_kwh_day": _fraction(scenario.fixed_energy_kwh_day),
        "committed_energy_kwh_day": _fraction(scenario.committed_energy_kwh_day),
        "activities": [
            {"activity_id": row.activity_id, "essential_units": row.essential_units, "target_units": row.target_units}
            for row in sorted(scenario.activities, key=lambda row: row.activity_id)
        ],
        "appliances": [
            {
                "appliance_id": row.appliance_id, "quantity": row.quantity,
                "available_units_per_unit": row.available_units_per_unit,
                "reserved_units": row.reserved_units,
                "physical_unit_ids": sorted(row.physical_unit_ids),
            }
            for row in sorted(scenario.appliances, key=lambda row: row.appliance_id)
        ],
        "methods": [
            {
                "method_id": row.method_id, "activity_id": row.activity_id,
                "appliance_id": row.appliance_id, "approved": row.approved,
                "max_units": row.max_units, "average_watts": _fraction(row.average_watts),
            }
            for row in sorted(scenario.methods, key=lambda row: row.method_id)
        ],
        "provenance": scenario.provenance,
    }
