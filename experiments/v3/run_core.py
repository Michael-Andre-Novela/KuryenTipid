"""Frozen, resumable V3 core study with isolated sequential planner calls.

References are correctness evidence and are never available to search workers.
The worker times validation + planning, then measures RSS before serializing.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from time import perf_counter

from kuryentipid_v3.cli import _exact_json
from kuryentipid_v3.model import loads_scenario, parse_scenario
from kuryentipid_v3.search import SearchSettings, run_search
from .metrics import allocation_metrics
from .reference import enumerate_reference
from .scenarios import load_manifest


ROOT = Path(__file__).resolve().parents[2]
RUN_SCHEMA = "kuryentipid.v3.core-run/1"
TRACE_SCHEMA = "kuryentipid.v3.proposal-trace/1"


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def source_hashes(root=ROOT):
    return {path.relative_to(root).as_posix(): sha256_bytes(path.read_bytes())
            for directory in (root / "kuryentipid_v3", root / "experiments/v3")
            for path in sorted(directory.glob("*.py"))}


def peak_rss_kib():
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / 1024 if sys.platform == "darwin" else value


def proposal_digest(proposals):
    """Hash complete ordered proposal content as canonical JSON rows + LF.

    Fractions use [numerator,denominator]; step layout is reason, activity,
    before, after, HAFI loss, guaranteed saving. No measured timing is present.
    """
    def ratio(value):
        return [value.numerator, value.denominator] if value is not None else None
    digest = hashlib.sha256()
    for p in proposals:
        row = [p.index, p.generation, p.origin, p.raw_units, p.clipped_units,
               p.repaired_units, p.initial_status, p.initial_budget_violation,
               p.clipped_genes,
               [[s.reason, s.activity_id, s.before_units, s.after_units,
                 ratio(s.hafi_loss), ratio(s.guaranteed_saving_kwh)] for s in p.steps],
               [ratio(x) for x in p.final_fitness] if p.final_fitness else None,
               p.parents_units, p.error]
        digest.update(canonical(row) + b"\n")
    return digest.hexdigest()


def execute_one(raw, scenario_id, seed, arm, source_commit, input_manifest_sha256):
    """One isolated worker's record; tests may call this on tiny fixtures."""
    raw_text = json.dumps(raw, ensure_ascii=True, allow_nan=False)
    before_rss = peak_rss_kib()
    started = perf_counter()
    scenario = loads_scenario(raw_text)
    result = run_search(scenario, seed=seed, arm=arm)
    elapsed = perf_counter() - started
    peak = peak_rss_kib()
    initial = _exact_json(result.initial_records)
    metrics = (allocation_metrics(scenario, result.final_best.units,
               result.final_best.decoded.allocation_units) if result.final_best else None)
    record = {
        "schema_version": RUN_SCHEMA,
        "run_id": f"{scenario_id}:{arm}:{seed}",
        "scenario_id": scenario_id, "scenario_sha256": scenario.fingerprint,
        "source_commit": source_commit, "input_manifest_sha256": input_manifest_sha256,
        "arm": arm, "seed": seed, "status": result.status,
        "settings": _exact_json(result.settings), "settings_profile": result.settings_profile,
        "activity_order": result.activity_order, "seed_roles": _exact_json(result.seed_roles),
        "precheck": _exact_json(result.precheck),
        "essential_seed": _exact_json(result.essential_seed),
        "repaired_target": _exact_json(result.repaired_target),
        "initial_best": _exact_json(result.initial_best),
        "final_best": _exact_json(result.final_best),
        "initial_records": initial,
        "initial_records_sha256": sha256_bytes(canonical(initial)),
        "initial_records_reuse_of": None,
        "generations": _exact_json(result.generations),
        "attribution": _exact_json(result.attribution), "work": _exact_json(result.work),
        "metrics": _exact_json(metrics), "validated": result.validated,
        "skipped_reason": result.skipped_reason, "error": result.error,
        "proposal_count": len(result.proposals),
        "proposal_trace_sha256": proposal_digest(result.proposals),
        "proposal_trace_schema_version": TRACE_SCHEMA,
        "timing": {"validation_and_search_seconds": elapsed,
                   "process_peak_rss_kib": peak,
                   "prevalidation_peak_rss_kib": before_rss},
    }
    return record


def environment():
    cpu_model = None
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    return {"python_version": platform.python_version(), "platform": platform.platform(),
            "architecture": platform.machine(), "cpu_model": cpu_model,
            "logical_cpu_count": os.cpu_count(),
            "available_affinity_cpu_count": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            "workers_concurrent": 1, "dependencies": "Python standard library only",
            "clock": "time.perf_counter", "rss_source": "resource.getrusage(RUSAGE_SELF).ru_maxrss",
            "rss_units": "KiB", "rss_scope": "Whole-process peak through planning, including imports; before export"}


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_jsonl(path):
    if not path.exists():
        return []
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def append_pair(path, records):
    # A complete pair is committed atomically. Multiple gzip members are valid
    # and preserve earlier checkpoints without repeatedly recompressing them.
    data = b"".join(canonical(record) + b"\n" for record in records)
    member = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=member, mtime=0, compresslevel=6) as handle:
        handle.write(data)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as handle:
        if path.exists():
            with path.open("rb") as existing:
                for chunk in iter(lambda: existing.read(1024 * 1024), b""):
                    handle.write(chunk)
        handle.write(member.getvalue())
    temporary.replace(path)


def prepare_output(input_path, output, source_commit):
    catalog = load_manifest(input_path)
    digest = sha256_bytes(input_path.read_bytes())
    signature = {"input_manifest_sha256": digest, "source_commit": source_commit,
                 "source_module_sha256": source_hashes(),
                 "settings": _exact_json(SearchSettings()), "seeds": catalog["seeds"]}
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text())
        if any(existing.get(key) != value for key, value in signature.items()):
            raise ValueError("Cannot resume: input, source, commit, seed or settings differ")
    else:
        if output.exists() and any(output.iterdir()):
            raise ValueError("Refusing a nonempty output directory without matching provenance")
        output.mkdir(parents=True, exist_ok=True)
        atomic_json(manifest_path, {
            "schema_version": "kuryentipid.v3.core-study/1", **signature,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "input_manifest_path": "inputs/v3/core_manifest.json",
            "environment": environment(),
            "scope": "Core matched models and GA/random attribution; sequential financial experiment deferred",
            "input_counts": catalog["counts"],
            "export_policy": {"initial_records": "Once per seed pair; hash-verified control reuse",
                "generations": "Every generation including initialization",
                "post_initialization_proposals": "Canonical full-trace SHA256 plus work counts; replayable, not duplicated in export",
                "proposal_trace_schema_version": TRACE_SCHEMA,
                "logical_h01_reuse": "Manifest labels reuse actual runs; no added timing or memory samples"},
            "timing_scope": "Raw input validation + complete planner; excludes input file reading, metrics, provenance and export",
            "performance_target_seconds": 5,
        })
    (output / "runs").mkdir(exist_ok=True)
    return catalog, digest


def run_references(catalog, output):
    path = output / "references.jsonl"
    existing = read_jsonl(path)
    lookup = {row["scenario_id"]: row for row in existing}
    if len(lookup) != len(existing) or set(lookup) - set(catalog["scenarios"]):
        raise ValueError("Unexpected/duplicate exact reference checkpoint")
    for scenario_id, raw in sorted(catalog["scenarios"].items()):
        if scenario_id in lookup:
            if lookup[scenario_id]["scenario_sha256"] != catalog["scenario_sha256"][scenario_id]:
                raise ValueError("Stale reference checkpoint")
            continue
        scenario = parse_scenario(raw)
        result = enumerate_reference(scenario, max_vectors=100000)
        row = {"scenario_id": scenario_id, "scenario_sha256": scenario.fingerprint,
               "reference": _exact_json(result)}
        with path.open("ab") as handle:
            handle.write(canonical(row) + b"\n")
            handle.flush()
        lookup[scenario_id] = row
        print(json.dumps({"event": "reference", "scenario_id": scenario_id,
                          "status": result.status, "visited": result.visited_vectors}), flush=True)
    invalid = [sid for sid, row in lookup.items()
               if row["reference"]["status"] not in ("COMPLETE", "CERTIFIED_INFEASIBLE")]
    if invalid:
        raise RuntimeError(f"Exact correctness gate failed; preserved references: {invalid}")
    return lookup


def worker_record(input_path, scenario_id, seed, arm, source_commit, source_digest, input_digest):
    command = [sys.executable, "-m", "experiments.v3.run_core", "--worker", scenario_id,
               "--input", str(input_path), "--seed", str(seed), "--arm", arm,
               "--source-commit", source_commit, "--expected-source-hash", source_digest,
               "--expected-input-sha", input_digest]
    process = subprocess.run(command, cwd=ROOT, capture_output=True)
    if process.returncode != 0:
        return {"schema_version": RUN_SCHEMA, "run_id": f"{scenario_id}:{arm}:{seed}",
                "scenario_id": scenario_id, "arm": arm, "seed": seed,
                "status": "COMPUTATION_FAILURE", "validated": False,
                "error": "worker exited " + str(process.returncode) + ": " + process.stderr.decode("utf-8", "replace")[-4000:]}
    try:
        return json.loads(process.stdout)
    except (ValueError, UnicodeError) as exc:
        return {"schema_version": RUN_SCHEMA, "run_id": f"{scenario_id}:{arm}:{seed}",
                "scenario_id": scenario_id, "arm": arm, "seed": seed,
                "status": "COMPUTATION_FAILURE", "validated": False,
                "error": f"invalid worker output: {exc}"}


def run_matrix(catalog, digest, references, input_path, output, source_commit):
    frozen_sources = json.loads((output / "manifest.json").read_text())["source_module_sha256"]
    source_digest = sha256_bytes(canonical(frozen_sources))
    feasible = [sid for sid in sorted(catalog["scenarios"])
                if references[sid]["reference"]["status"] == "COMPLETE"]
    expected = len(feasible) * len(catalog["seeds"]) * 2
    completed = failures = 0
    for scenario_id in feasible:
        path = output / "runs" / (scenario_id + ".jsonl.gz")
        previous = read_jsonl(path)
        keys = [(r["seed"], r["arm"]) for r in previous]
        if len(set(keys)) != len(keys):
            raise ValueError("Duplicate run checkpoint")
        expected_prefix = [(seed, arm) for seed in catalog["seeds"] for arm in ("ga", "random")]
        if keys != expected_prefix[:len(keys)] or len(keys) % 2:
            raise ValueError("Run checkpoint is not a complete ordered pair prefix")
        for r in previous:
            if r.get("source_commit") != source_commit or r.get("input_manifest_sha256") != digest:
                raise ValueError("Stale or failed run checkpoint needs explicit inspection")
            if (r.get("scenario_id") != scenario_id or
                    r.get("scenario_sha256") != catalog["scenario_sha256"][scenario_id] or
                    r.get("run_id") != f"{scenario_id}:{r['arm']}:{r['seed']}" or
                    r.get("pairing_error")):
                raise ValueError("Checkpoint identity or pairing failure needs explicit inspection")
        completed += len(previous)
        failures += sum(r["status"] != "FEASIBLE" for r in previous)
        for seed in catalog["seeds"][len(previous)//2:]:
            if (source_hashes() != frozen_sources or sha256_bytes(input_path.read_bytes()) != digest):
                raise RuntimeError("Frozen source or input changed during execution; stopping")
            pair = [worker_record(input_path, scenario_id, seed, arm, source_commit, source_digest, digest)
                    for arm in ("ga", "random")]
            ga, control = pair
            if ga.get("initial_records_sha256") != control.get("initial_records_sha256"):
                # Keep both full records as failure evidence, never manufacture
                # matching initialization or omit the pair.
                for record in pair:
                    record["pairing_error"] = "Initial records differ between paired arms"
                failures += 1
            elif ga.get("initial_records") is not None and control.get("initial_records") is not None:
                control["initial_records"] = None
                control["initial_records_reuse_of"] = ga["run_id"]
            append_pair(path, pair)
            completed += 2
            failures += sum(r["status"] != "FEASIBLE" for r in pair)
            if completed % 10 == 0:
                print(json.dumps({"event": "progress", "completed": completed,
                                  "expected_actual_calls": expected, "scenario_id": scenario_id,
                                  "seed": seed, "failures": failures}), flush=True)
        print(json.dumps({"event": "scenario_complete", "scenario_id": scenario_id,
                          "completed": completed, "expected_actual_calls": expected}), flush=True)
    atomic_json(output / "execution_counts.json", {
        "actual_calls": completed, "expected_actual_calls": expected,
        "failed_calls_or_pairs": failures,
        "unique_scenarios": len(catalog["scenarios"]),
        "feasible_unique_scenarios": len(feasible),
        "skipped_unique_scenarios": len(catalog["scenarios"]) - len(feasible),
        "planned_logical_calls": len(catalog["cells"]) * len(catalog["seeds"]) * 2,
        "completed_logical_calls": sum(cell["scenario_id"] in feasible for cell in catalog["cells"]) * len(catalog["seeds"]) * 2,
        "reused_logical_calls": (sum(cell["scenario_id"] in feasible for cell in catalog["cells"]) - len(feasible)) * len(catalog["seeds"]) * 2,
    })
    if failures:
        raise RuntimeError("Core execution retained failures; inspect before drawing conclusions")


def artifact_manifest(output):
    files = {path.relative_to(output).as_posix(): {"sha256": sha256_bytes(path.read_bytes()), "bytes": path.stat().st_size}
             for path in sorted(output.rglob("*")) if path.is_file()
             and path.name not in ("artifact_manifest.json",) and not path.name.endswith(".tmp")}
    provenance = json.loads((output / "manifest.json").read_text())
    atomic_json(output / "artifact_manifest.json", {"schema_version": "kuryentipid.v3.artifacts/1",
        "input_manifest_sha256": provenance["input_manifest_sha256"],
        "source_commit": provenance["source_commit"], "files": files})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "inputs/v3/core_manifest.json")
    parser.add_argument("--output", type=Path, default=ROOT / "v3_results/core")
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--stage", choices=("references", "search", "all"), default="all")
    parser.add_argument("--worker")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--arm", choices=("ga", "random"), default="ga")
    parser.add_argument("--expected-source-hash")
    parser.add_argument("--expected-input-sha")
    args = parser.parse_args(argv)
    if len(args.source_commit) != 40 or any(c not in "0123456789abcdef" for c in args.source_commit):
        parser.error("source commit must be a full lowercase SHA-1")
    if args.worker:
        if args.expected_source_hash and sha256_bytes(canonical(source_hashes())) != args.expected_source_hash:
            raise RuntimeError("Worker source does not match the frozen parent signature")
        if args.expected_input_sha and sha256_bytes(args.input.read_bytes()) != args.expected_input_sha:
            raise RuntimeError("Worker input does not match the frozen parent signature")
        catalog = load_manifest(args.input)
        if args.worker not in catalog["scenarios"] or args.seed not in catalog["seeds"]:
            parser.error("worker scenario/seed outside frozen manifest")
        record = execute_one(catalog["scenarios"][args.worker], args.worker, args.seed,
                             args.arm, args.source_commit, sha256_bytes(args.input.read_bytes()))
        sys.stdout.buffer.write(canonical(record) + b"\n")
        return 0
    catalog, digest = prepare_output(args.input, args.output, args.source_commit)
    if args.stage in ("references", "all"):
        references = run_references(catalog, args.output)
    else:
        previous_artifacts = json.loads((args.output / "artifact_manifest.json").read_text())
        for name, metadata in previous_artifacts["files"].items():
            if sha256_bytes((args.output / name).read_bytes()) != metadata["sha256"]:
                raise RuntimeError(f"Published/checkpoint artifact changed before search: {name}")
        references = {r["scenario_id"]: r for r in read_jsonl(args.output / "references.jsonl")}
        if set(references) != set(catalog["scenarios"]) or any(r["reference"]["status"] not in
                ("COMPLETE", "CERTIFIED_INFEASIBLE") for r in references.values()):
            raise RuntimeError("Complete valid references required before search")
    if args.stage in ("search", "all"):
        run_matrix(catalog, digest, references, args.input, args.output, args.source_commit)
    artifact_manifest(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
