"""Verify a saved reproduction bundle against the published V3 source and historical data."""
import argparse
from collections import Counter
import copy
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys

def digest(data):
    return sha256(data).hexdigest()

def git_blob(data):
    return sha1(b"blob " + str(len(data)).encode() + bytes([0]) + data).hexdigest()

def load(path):
    return json.loads(path.read_text())

def jsonl(data):
    return [json.loads(line) for line in data.splitlines()]

def interval_groups(path):
    result = {}
    for row in jsonl(path.read_bytes()):
        key = row["case"], row["interval_minutes"]
        assert key not in result, key
        row = copy.deepcopy(row)
        # Runtime varies with machines, load and concurrent worker scheduling.
        assert sorted(r["seed"] for r in row["runs"]) == list(range(10))
        for run in row["runs"]:
            assert isinstance(run.pop("seconds"), (int, float))
        result[key] = row
    assert len(result) == 16
    return result

def main():
    if not __debug__:
        raise SystemExit("Run verification without -O; assertions must be enabled.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=Path("."),
                   help="Integrated repository containing the byte-matched source and historical data.")
    p.add_argument("--bundle", type=Path, default=None)
    args = p.parse_args()
    root = args.repo.resolve()
    bundle = (args.bundle or root / "v3_results/reproduction/2026-12-17").resolve()
    meta = load(bundle / "provenance.json")
    for filename, expected in meta["bundle_sha256"].items():
        path = Path(filename)
        assert not path.is_absolute() and ".." not in path.parts
        assert digest((bundle / path).read_bytes()) == expected, filename
    # Check exact file content against the public snapshot's blob IDs and SHA-256.
    for row in meta["public_blob_matches"]:
        data = (root / row["path"]).read_bytes()
        assert len(data) == row["bytes"] and git_blob(data) == row["github_git_blob_sha1"] and digest(data) == row["sha256"], row["path"]
    history = root / "v3_results/sequential"
    replay = bundle / "sequential"
    historical_provenance = load(history / "provenance.json")
    assert historical_provenance["run_source_commit"] is None
    assert historical_provenance["environment"] is None
    for filename, expected in historical_provenance["output_sha256"].items():
        assert digest((history / filename).read_bytes()) == expected, filename
    for name, expected in historical_provenance["input_sha256"].items():
        assert digest((root / name).read_bytes()) == expected, name
    # Reconcile the newly captured runner's own provenance with the compressed copy.
    run = load(replay / "runner_provenance.json")
    assert run["working_tree_dirty_at_start"] is False
    assert run["run_source_commit"] == meta["execution"]["local_checkout_commit"]
    assert run["input_sha256"] == historical_provenance["input_sha256"]
    assert run["settings"] == historical_provenance["settings"]
    for filename, expected in run["output_sha256"].items():
        data = gzip.decompress((replay / "trajectories.jsonl.gz").read_bytes()) if filename == "trajectories.jsonl" else (replay / filename).read_bytes()
        assert digest(data) == expected, filename
    files = ("design.json", "summary.json", "outages.json")
    assert all((history / f).read_bytes() == (replay / f).read_bytes() for f in files)
    original = gzip.decompress((history / "trajectories.jsonl.gz").read_bytes())
    reproduced = gzip.decompress((replay / "trajectories.jsonl.gz").read_bytes())
    assert original == reproduced
    rows = jsonl(reproduced)
    catalog = [r for r in rows if r["profile"] == "catalog"]
    assert catalog == load(history / "catalog_trajectories.json")
    assert len(rows) == 279 and len(catalog) == 9
    assert len(load(replay / "outages.json")) == 20
    assert load(replay / "summary.json")["optimizer_calls"] == 197
    counts = Counter((r["policy"], "STOPPED" if r["status"] != "COMPLETED" else ("OVER" if r["terminal_breach"] else "WITHIN")) for r in rows if r["profile"] != "catalog")
    assert counts == {("static", "WITHIN"):30, ("static", "OVER"):10, ("static", "STOPPED"):50,
                      ("once", "WITHIN"):60, ("once", "OVER"):10, ("once", "STOPPED"):20,
                      ("repeated", "WITHIN"):70, ("repeated", "STOPPED"):20}
    # The existing independent ledger verifier reconstructs physical feasibility and cost.
    sys.path.insert(0, str(root))
    from tools.verify_v3_sequential import verify
    assert verify(history) == verify(replay) == (279, 20)
    old_method = root / "v3_results/core/method_check.json"
    fresh_method = bundle / "core_reference_check.json"
    assert old_method.read_bytes() == fresh_method.read_bytes()
    method = load(fresh_method)
    assert method["status"] == "PASS" and method["scenarios"] == 27
    assert method["method_matrices_before_shared_caps"] == 310527
    old_raw = load(root / "v3_results/core/verification.json")
    fresh_raw = load(bundle / "core_raw_verification.json")
    assert old_raw["status"] == fresh_raw["status"] == "PASS" and not fresh_raw["errors"]
    old_counts, new_counts = dict(old_raw["checks"]), dict(fresh_raw["checks"])
    old_files, new_files = old_counts.pop("artifact_files"), new_counts.pop("artifact_files")
    assert old_counts == new_counts and new_counts["actual_runs"] == 1620 and new_counts["allocations_checked"] == 247914
    assert new_files == len(load(root / "v3_results/core/artifact_manifest.json")["files"])
    old_interval = interval_groups(root / "v3_results/interval_sensitivity/results.jsonl")
    new_interval = interval_groups(bundle / "interval_replay.jsonl")
    assert old_interval == new_interval
    interval_counts = {m: sum(r["exact"] for (_, minutes), case in new_interval.items() if minutes == m for r in case["runs"]) for m in (30, 15)}
    assert interval_counts == {30:73, 15:70}
    assert (bundle / "budget_verification.txt").read_text().strip() == "PASS 33 990 900 900"
    assert (bundle / "results_reaggregation.json").read_bytes() == (root / "docs/v3/RESULTS_INTERPRETATION_VERIFICATION.json").read_bytes()
    assert (bundle / "catalog_rating_check.json").read_bytes() == (root / "docs/v3/CATALOG_RATING_SENSITIVITY.json").read_bytes()
    print(json.dumps({
        "status":"PASS",
        "scope":"Saved fresh artifacts checked; no new optimizer calls in this verifier. Timing fields excluded from interval equality.",
        "public_files_matched":len(meta["public_blob_matches"]),
        "bundle_files_checked":len(meta["bundle_sha256"]),
        "sequential":{"byte_identical_uncompressed_ledger":True,"rows":len(rows),"catalog_rows":len(catalog),"outages":20,"distinct_optimizer_calls":197,"identical_design_summary_outages":True,"both_ledgers_independently_verified":True,"historical_execution_metadata_unchanged":True},
        "core":{"exact_method_check_byte_identical":True,"candidate_matrices":method["method_matrices_before_shared_caps"],"reference_scenarios":method["scenarios"],"raw_records_verified":new_counts["actual_runs"],"allocations_checked":new_counts["allocations_checked"],"historical_artifact_files":old_files,"current_artifact_files":new_files,"raw_check_counts_match_except_artifact_count":True},
        "interval":{"case_grid_cells":len(new_interval),"distinct_matched_cases":8,"seed_runs":160,"non_runtime_fields_equal":True,"exact_matches_by_minutes":interval_counts},
        "supplementary":{"budget_archive_verified_calls":990,"budget_feasible_exact":900,"results_reaggregation_byte_identical":True,"catalog_rating_check_byte_identical":True},
    }, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
