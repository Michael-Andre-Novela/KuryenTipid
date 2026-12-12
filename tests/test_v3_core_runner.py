"""Integrity, export and restart checks for the bounded experiment harness."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.v3.run_core import (
    append_pair, artifact_manifest, canonical, execute_one, prepare_output,
    proposal_digest, read_jsonl, run_matrix, sha256_bytes,
)
from experiments.v3.scenarios import load_manifest
from kuryentipid_v3.model import loads_scenario
from kuryentipid_v3.search import SearchSettings, run_search


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "inputs/v3/core_manifest.json"
COMMIT = "a" * 40


class CoreRunnerTests(unittest.TestCase):
    def test_complete_worker_export_and_pair_digest_on_tiny_fixture(self):
        raw = json.loads((ROOT / "examples/v3/shared_device.json").read_text())
        ga = execute_one(raw, raw["scenario_id"], 0, "ga", COMMIT, "b" * 64)
        control = execute_one(raw, raw["scenario_id"], 0, "random", COMMIT, "b" * 64)
        self.assertEqual(ga["status"], "FEASIBLE")
        self.assertEqual(ga["proposal_count"], 4800)
        self.assertEqual(len(ga["generations"]), 101)
        self.assertEqual(len(ga["initial_records"]), 50)
        self.assertEqual(ga["initial_records_sha256"], control["initial_records_sha256"])
        self.assertEqual(ga["initial_records_sha256"], sha256_bytes(canonical(ga["initial_records"])))
        self.assertGreaterEqual(ga["timing"]["process_peak_rss_kib"], ga["timing"]["prevalidation_peak_rss_kib"])
        self.assertGreaterEqual(ga["timing"]["validation_and_search_seconds"], ga["work"]["elapsed_seconds"])

    def test_proposal_digest_is_deterministic_and_covers_mutation_or_repair(self):
        scenario = loads_scenario((ROOT / "examples/v3/shared_device.json").read_text())
        result = run_search(scenario, settings=SearchSettings(generations=1))
        from dataclasses import replace
        original = proposal_digest(result.proposals)
        self.assertEqual(original, proposal_digest(result.proposals))
        changed = list(result.proposals)
        changed[0] = replace(changed[0], raw_units=(100, 100))
        self.assertNotEqual(original, proposal_digest(changed))
        self.assertNotEqual(original, proposal_digest(tuple(reversed(result.proposals))))

    def test_gzip_pair_checkpoints_are_deterministic_and_readable(self):
        with TemporaryDirectory() as temporary:
            a, b = Path(temporary)/"a.jsonl.gz", Path(temporary)/"b.jsonl.gz"
            pairs = [[{"seed": 0, "arm": "ga"}, {"seed": 0, "arm": "random"}],
                     [{"seed": 1, "arm": "ga"}, {"seed": 1, "arm": "random"}]]
            for pair in pairs:
                append_pair(a, pair)
                append_pair(b, pair)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(read_jsonl(a), pairs[0] + pairs[1])

    def test_output_provenance_refuses_changed_sources_or_commit(self):
        with TemporaryDirectory() as temporary:
            out=Path(temporary)/"study"
            prepare_output(INPUT, out, COMMIT)
            prepare_output(INPUT, out, COMMIT)
            with self.assertRaises(ValueError):
                prepare_output(INPUT, out, "c" * 40)
            with patch("experiments.v3.run_core.source_hashes", return_value={"changed": "x"}):
                with self.assertRaises(ValueError):
                    prepare_output(INPUT, out, COMMIT)

    def test_artifact_manifest_hashes_bytes_and_excludes_itself(self):
        with TemporaryDirectory() as temporary:
            out=Path(temporary)/"study"
            prepare_output(INPUT, out, COMMIT)
            (out/"sample.txt").write_bytes(b"test\n")
            artifact_manifest(out)
            saved=json.loads((out/"artifact_manifest.json").read_text())
            self.assertNotIn("artifact_manifest.json", saved["files"])
            self.assertEqual(saved["files"]["sample.txt"], {"sha256":sha256_bytes(b"test\n"),"bytes":5})

    def test_resume_rejects_a_wrong_scenario_identity(self):
        with TemporaryDirectory() as temporary:
            out=Path(temporary)/"study"
            catalog,digest=prepare_output(INPUT,out,COMMIT)
            sid=next(iter(catalog["scenarios"]))
            subset=deepcopy(catalog)
            subset["scenarios"]={sid:catalog["scenarios"][sid]}
            references={sid:{"reference":{"status":"COMPLETE"}}}
            records=[{"scenario_id":"wrong","scenario_sha256":catalog["scenario_sha256"][sid],
                      "run_id":f"{sid}:{arm}:0","arm":arm,"seed":0,"status":"FEASIBLE",
                      "source_commit":COMMIT,"input_manifest_sha256":digest} for arm in ("ga","random")]
            append_pair(out/"runs"/(sid+".jsonl.gz"),records)
            with self.assertRaisesRegex(ValueError,"identity"):
                run_matrix(subset,digest,references,INPUT,out,COMMIT)


if __name__ == "__main__":
    unittest.main()
