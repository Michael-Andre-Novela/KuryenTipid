"""Read-only command-line diagnostics for the V3 aggregate model.

The default operation checks essential feasibility. ``--totals`` decodes
specified activity totals in units of the selected interval; neither operation searches for the
best activity totals. Results go to stdout and no result file is created.
"""

from __future__ import annotations

import argparse
from dataclasses import fields, is_dataclass
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import platform
import re
from typing import Any, Sequence

from .decoder import DecodeResult, PrecheckResult, decode, precheck
from .model import (
    MAX_DECIMAL_DIGITS, MODEL_VERSION, Scenario, ValidationError,
    loads_scenario, normalized_dict,
)


DIAGNOSTIC_SCHEMA_VERSION = "kuryentipid.v3.diagnostic/1"
_TOTAL = re.compile(r"([A-Za-z0-9_-]{1,64})=(0|[1-9][0-9]*)\Z")
_MODULE_NAMES = (
    "__init__.py", "model.py", "flow.py", "verify.py", "decoder.py", "cli.py", "__main__.py",
)


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValidationError(f"command line: {message}")


def _parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        description="Check V3 essentials or decode fixed activity totals; no GA is run.",
        allow_abbrev=False,
    )
    parser.add_argument("scenario", metavar="SCENARIO.json", help="V3 raw input JSON file")
    parser.add_argument(
        "--totals", nargs="+", metavar="ACTIVITY=UNITS",
        help="decode a complete set of nonnegative integer totals in units of the selected interval",
    )
    return parser


def _totals(tokens: list[str]) -> dict[str, int]:
    result = {}
    for token in tokens:
        match = _TOTAL.fullmatch(token)
        if match is None:
            raise ValidationError("totals: use ACTIVITY=UNITS with an unsigned integer and no leading zeros")
        activity_id, count = match.groups()
        if activity_id in result:
            raise ValidationError(f"totals: duplicate activity {activity_id!r}")
        if len(count) > MAX_DECIMAL_DIGITS:
            raise ValidationError("totals: integer representation is too long")
        result[activity_id] = int(count)
    return result


def _exact_json(value: Any) -> Any:
    if isinstance(value, Fraction):
        return {"numerator": value.numerator, "denominator": value.denominator}
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _exact_json(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return {key: _exact_json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_exact_json(item) for item in value]
    return value


def _display(value: Fraction | None, places: int) -> str | None:
    if value is None:
        return None
    # Sufficient precision to resolve rounding relative to the exact rational
    # denominator, even when a result lies close to a half-even boundary.
    with localcontext() as context:
        context.prec = max(50, len(str(abs(value.numerator))) + len(str(value.denominator)) + places + 10)
        number = Decimal(value.numerator) / Decimal(value.denominator)
        rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
        return format(rounded, f".{places}f")


def _summary(scenario: Scenario, result: DecodeResult | PrecheckResult) -> dict[str, Any]:
    decoded = result.decode_result if isinstance(result, PrecheckResult) else result
    successful = decoded is not None and decoded.status == "FEASIBLE"
    methods = {method.method_id: method for method in scenario.methods}
    allocations = []
    if successful:
        for method_id, count in decoded.allocation_units:
            if count > 0:
                method = methods[method_id]
                allocations.append({
                    "method_id": method_id,
                    "activity_id": method.activity_id,
                    "appliance_id": method.appliance_id,
                    "hours_day": _display(count * scenario.unit_hours, scenario.hour_decimal_places),
                })
    output = {
        "notice": "Rounded display values only; exact result is authoritative.",
        "rounding": "ROUND_HALF_EVEN",
        "display_decimal_places": {"php": 2, "kwh_day": 6, "hafi": 6, "hours_day": scenario.hour_decimal_places},
        "allocation_role": ("minimum-essential allocation" if isinstance(result, PrecheckResult)
                            else "requested-total allocation") if successful else None,
        "total_energy_kwh_day": _display(decoded.total_energy_kwh, 6) if successful else None,
        "projected_cost_php": _display(decoded.projected_cost_php, 2) if successful else None,
        "hafi": _display(decoded.hafi, 6) if successful else None,
        "hafi_floor": _display(decoded.hafi_floor, 6) if successful else None,
        "within_budget": decoded.within_budget if successful else None,
        "positive_method_allocations": allocations,
    }
    if isinstance(result, PrecheckResult):
        output.update({
            "minimum_energy_kwh_day": _display(result.minimum_energy_kwh, 6),
            "minimum_cost_php": _display(result.minimum_cost_php, 2),
            "shortfall_php": _display(result.shortfall_php, 2),
            "daily_allowance_kwh": _display(result.daily_allowance_kwh, 6),
            "remaining_budget_php": _display(result.remaining_budget_php, 2),
            "completed_cost_php": _display(result.completed_cost_php, 2),
            "completed_overrun_php": _display(result.completed_overrun_php, 2),
        })
    return output


def _software() -> dict[str, Any]:
    package = Path(__file__).resolve().parent
    return {
        "python_version": platform.python_version(),
        "module_sha256": {
            name: hashlib.sha256((package / name).read_bytes()).hexdigest()
            for name in _MODULE_NAMES
        },
    }


def _envelope(scenario: Scenario | None, operation: str, software: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": DIAGNOSTIC_SCHEMA_VERSION,
        "model_version": MODEL_VERSION,
        "scenario_id": scenario.scenario_id if scenario is not None else None,
        "scenario_sha256": scenario.fingerprint if scenario is not None else None,
        "operation": operation,
        "normalized_input": normalized_dict(scenario) if scenario is not None else None,
        "software": software,
    }


def _emit(document: dict[str, Any]) -> None:
    # Escaped Unicode is valid JSON and avoids locale-dependent console errors.
    print(json.dumps(document, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2))


def main(argv: Sequence[str] | None = None) -> int:
    """Return 0 for valid diagnostics, 2 for input errors, 3 for computation failures."""
    operation = "precheck"
    scenario = None
    software = {"python_version": platform.python_version(), "module_sha256": {}}
    try:
        software = _software()
    except Exception as exc:
        output = _envelope(None, operation, software)
        output.update(status="COMPUTATION_FAILURE", result={"error": f"module provenance: {type(exc).__name__}: {exc}"}, summary=None)
        _emit(output)
        return 3

    try:
        args = _parser().parse_args(argv)
        operation = "decode" if args.totals is not None else "precheck"
        scenario = loads_scenario(Path(args.scenario).read_text(encoding="utf-8"))
        result = decode(scenario, _totals(args.totals)) if args.totals is not None else precheck(scenario)
        output = _envelope(scenario, operation, software)
        output.update(status=result.status, result=_exact_json(result), summary=_summary(scenario, result))
        exit_code = 3 if result.status == "COMPUTATION_FAILURE" else 0
    except (ValidationError, OSError, UnicodeError) as exc:
        output = _envelope(scenario, operation, software)
        output.update(status="INVALID_INPUT", result={"error": f"{type(exc).__name__}: {exc}"}, summary=None)
        exit_code = 2
    except Exception as exc:
        output = _envelope(scenario, operation, software)
        output.update(status="COMPUTATION_FAILURE", result={"error": f"{type(exc).__name__}: {exc}"}, summary=None)
        exit_code = 3
    _emit(output)
    return exit_code
