"""Read-only command-line search with a complete, exact V3 audit record.

Run ``python -m kuryentipid_v3.search_cli SCENARIO.json --seed 0``.
The GA and matched random-search control use the declared primary settings.
The original diagnostic command remains separate and does not run search.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
from pathlib import Path
import platform
import re
import subprocess
from time import perf_counter
from typing import Any, Sequence

from .cli import _display, _emit, _exact_json, _summary as _diagnostic_summary
from .model import (
    MODEL_VERSION, Scenario, ValidationError,
    loads_scenario, normalized_dict,
)
from .search import SearchResult, run_search


SEARCH_SCHEMA_VERSION = "kuryentipid.v3.search/1"
_SEED = re.compile(r"(?:0|[1-9][0-9]*)\Z")
_COMMIT = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValidationError(f"command line: {message}")


def _seed(token: str) -> int:
    if _SEED.fullmatch(token) is not None and len(token) <= 20:
        value = int(token)
        if value < 2**64:
            return value
    raise argparse.ArgumentTypeError("seed must be an unsigned 64-bit integer with no leading zeros")


def _commit(token: str) -> str:
    if _COMMIT.fullmatch(token) is None:
        raise argparse.ArgumentTypeError("source commit must be a complete 40- or 64-character hexadecimal hash")
    return token.lower()


def _parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        description="Run V3 GA or its matched random-search control with exact audit output.",
        allow_abbrev=False,
    )
    parser.add_argument("scenario", metavar="SCENARIO.json", help="V3 raw input JSON file")
    parser.add_argument("--seed", type=_seed, default=0, help="nonnegative master seed (core study: 0–29)")
    parser.add_argument("--arm", choices=("ga", "random"), default="ga", help="GA or matched no-evolution control")
    parser.add_argument(
        "--source-commit", type=_commit,
        help="explicitly declared source revision; source hashes remain authoritative",
    )
    return parser


def _source_revision(repository: Path, declared: str | None) -> dict[str, Any]:
    """Read local revision only from this actual checkout, never an ancestor."""
    if declared is not None:
        return {
            "commit": declared, "origin": "declared", "worktree_dirty": None,
            "verified": False,
            "notice": "Caller-supplied revision; it is not evidence that these working files match that commit.",
        }
    unknown = {
        "commit": None, "origin": "unknown", "worktree_dirty": None,
        "verified": False,
        "notice": "No verified local Git revision; implementation hashes identify the executed source files.",
    }
    if not (repository / ".git").exists():
        return unknown
    try:
        def git(*arguments: str) -> str:
            command = subprocess.run(
                ["git", "-C", str(repository), *arguments],
                capture_output=True, text=True, encoding="utf-8", check=True,
                timeout=2,
            )
            return command.stdout.strip()

        if Path(git("rev-parse", "--show-toplevel")).resolve() != repository.resolve():
            return unknown
        revision = git("rev-parse", "HEAD")
        if _COMMIT.fullmatch(revision) is None:
            return unknown
        dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
        return {
            "commit": revision.lower(), "origin": "local_git", "worktree_dirty": dirty,
            "verified": not dirty,
            "notice": "Local HEAD and worktree status; implementation hashes identify the executed source files.",
        }
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return unknown


def _software(declared_commit: str | None) -> dict[str, Any]:
    package = Path(__file__).resolve().parent
    return {
        "python_version": platform.python_version(),
        "module_sha256": {
            path.relative_to(package).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(package.rglob("*.py"))
        },
        "source_revision": _source_revision(package.parent, declared_commit),
    }


def _summary(scenario: Scenario, result: SearchResult) -> dict[str, Any]:
    best = result.final_best if result.status == "FEASIBLE" else None
    if best is not None:
        output = _diagnostic_summary(scenario, best.decoded)
        output["allocation_role"] = "verified best-search allocation"
        output["activity_hours_day"] = [
            {"activity_id": activity.activity_id, "hours_day": _display(units * scenario.unit_hours, scenario.hour_decimal_places)}
            for activity, units in zip(scenario.activities, best.units)
        ]
    elif result.precheck is not None:
        output = _diagnostic_summary(scenario, result.precheck)
        output["activity_hours_day"] = []
    else:
        output = {"notice": "No verified search allocation.", "activity_hours_day": []}
    output["interval_minutes"] = scenario.interval_minutes
    output["global_optimality_certified"] = False
    output["search_notice"] = (
        "The decoder is exact for each candidate's durations. Search does not certify the globally best durations."
    )
    return output


def _envelope(scenario, raw_input, input_digest, arm, seed, software, elapsed=None):
    return {
        "schema_version": SEARCH_SCHEMA_VERSION,
        "model_version": MODEL_VERSION,
        "operation": "search",
        "arm": arm,
        "seed": seed,
        "scenario_id": scenario.scenario_id if scenario is not None else None,
        "scenario_sha256": scenario.fingerprint if scenario is not None else None,
        "original_input_json": raw_input,
        "input_file_sha256": input_digest,
        "normalized_input": normalized_dict(scenario) if scenario is not None else None,
        "software": software,
        "elapsed_validation_and_search_seconds": elapsed,
        "timing_scope": "Input validation and planning; excludes file reading, source provenance and JSON serialization.",
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Print an audit JSON; return 0 for valid outcomes, 2 for input errors, 3 for failures."""
    scenario = None
    raw_input = None
    input_digest = None
    arm = "ga"
    seed = 0
    started = None
    software = {"python_version": platform.python_version(), "module_sha256": {}, "source_revision": None}
    try:
        args = _parser().parse_args(argv)
        arm, seed = args.arm, args.seed
        try:
            software = _software(args.source_commit)
        except Exception as exc:
            raise RuntimeError(f"source provenance: {type(exc).__name__}: {exc}") from exc
        input_bytes = Path(args.scenario).read_bytes()
        input_digest = hashlib.sha256(input_bytes).hexdigest()
        raw_input = input_bytes.decode("utf-8")
        started = perf_counter()
        scenario = loads_scenario(raw_input)
        result = run_search(scenario, seed=seed, arm=arm)
        elapsed = perf_counter() - started
        output = _envelope(scenario, raw_input, input_digest, arm, seed, software, elapsed)
        output.update(status=result.status, result=_exact_json(result), summary=_summary(scenario, result))
        code = 3 if result.status == "COMPUTATION_FAILURE" else 0
    except (ValidationError, OSError, UnicodeError) as exc:
        elapsed = perf_counter() - started if started is not None else None
        output = _envelope(scenario, raw_input, input_digest, arm, seed, software, elapsed)
        output.update(status="INVALID_INPUT", result={"error": f"{type(exc).__name__}: {exc}"}, summary=None)
        code = 2
    except Exception as exc:
        elapsed = perf_counter() - started if started is not None else None
        output = _envelope(scenario, raw_input, input_digest, arm, seed, software, elapsed)
        output.update(status="COMPUTATION_FAILURE", result={"error": f"{type(exc).__name__}: {exc}"}, summary=None)
        code = 3
    _emit(output)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
