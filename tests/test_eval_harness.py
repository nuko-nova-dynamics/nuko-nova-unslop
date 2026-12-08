from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_harness  # noqa: E402
import offline_stylometry_probe  # noqa: E402
import optimize_loop  # noqa: E402


DATASET_DIR = REPO_ROOT / "evals" / "dataset" / "v1"
REGISTRY_PATH = REPO_ROOT / "research" / "research-registry.json"
LEDGER_PATH = REPO_ROOT / "research" / "experiments" / "ledger.jsonl"

FORBIDDEN_PATTERNS = (
    re.compile(r"\bdetector[- ]evasion\b", re.IGNORECASE),
    re.compile(r"\b(?:score|classify)\s+authorship\b", re.IGNORECASE),
    re.compile(r"\bAI probability\b", re.IGNORECASE),
    re.compile(r"\bAI score\b", re.IGNORECASE),
    re.compile(r"\bauthorship signal\b", re.IGNORECASE),
    re.compile(r"\bprove (?:the )?prose is human\b", re.IGNORECASE),
)


class ResearchAndDatasetIntegrityTests(unittest.TestCase):
    def test_research_registry_completeness_and_clean_room_bounds(self) -> None:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        repos = data["repositories"]
        self.assertEqual(len(repos), 17)
        sha_re = re.compile(r"^[0-9a-f]{40}$")
        for repo in repos:
            self.assertRegex(repo["observed_sha"], sha_re, repo["id"])
        wiki = next(r for r in repos if r["repository"] == "qzxcle/signs-of-ai-writing-skill")
        self.assertEqual(wiki["license"], "CC-BY-SA-4.0")
        self.assertEqual(wiki["clean_room_status"], "concept_reference_only_zero_reuse")

        papers = data["papers"]
        self.assertEqual(len(papers), 16)
        arxiv_ids = {p["arxiv_id"] for p in papers}
        for required_id in ("2609.15369", "2509.19163", "2504.07532", "2409.14509", "2510.15061", "2507.19457", "2609.02246"):
            self.assertIn(required_id, arxiv_ids)
        self.assertEqual(data["multi_model_baselines"]["total_documents"], 2320)

    def test_dataset_v1_counts_and_splits(self) -> None:
        lint_rows = eval_harness.load_jsonl(DATASET_DIR / "lint_corpus.jsonl")
        self.assertEqual(len(lint_rows), 96)
        self.assertEqual(len({r["id"] for r in lint_rows}), 96)
        self.assertEqual(sum(1 for r in lint_rows if r["split"] == "dev"), 48)
        self.assertEqual(sum(1 for r in lint_rows if r["split"] == "val"), 24)
        self.assertEqual(sum(1 for r in lint_rows if r["split"] == "holdout"), 24)
        self.assertEqual({r["label"] for r in lint_rows}, {"clean", "slop", "anti_slop_slop"})
        self.assertGreaterEqual(sum(1 for r in lint_rows if r.get("is_ell")), 6)

        pres_rows = eval_harness.load_jsonl(DATASET_DIR / "preservation_corpus.jsonl")
        self.assertEqual(len(pres_rows), 44)
        self.assertEqual(sum(1 for r in pres_rows if r["split"] == "dev"), 20)
        self.assertEqual(sum(1 for r in pres_rows if r["split"] == "val"), 12)
        self.assertEqual(sum(1 for r in pres_rows if r["split"] == "holdout"), 12)
        self.assertEqual(sum(1 for r in pres_rows if not r["expected_drift"]), 20)
        self.assertEqual(sum(1 for r in pres_rows if r["expected_drift"]), 24)

        pref_rows = eval_harness.load_jsonl(DATASET_DIR / "preference_pairs.jsonl")
        self.assertEqual(len(pref_rows), 36)
        self.assertEqual(sum(1 for r in pref_rows if r["split"] == "dev"), 18)
        self.assertEqual(sum(1 for r in pref_rows if r["split"] == "val"), 10)
        self.assertEqual(sum(1 for r in pref_rows if r["split"] == "holdout"), 8)
        subj = [r for r in pref_rows if r.get("agreement") == "subjective_split"]
        self.assertEqual(len(subj), 4)
        for row in subj:
            self.assertTrue(row.get("subjective_note"))

        beh_rows = eval_harness.load_jsonl(DATASET_DIR / "behavioral_tasks.jsonl")
        self.assertEqual(len(beh_rows), 24)
        self.assertEqual(sum(1 for r in beh_rows if r["split"] == "dev"), 10)
        self.assertEqual(sum(1 for r in beh_rows if r["split"] == "val"), 8)
        self.assertEqual(sum(1 for r in beh_rows if r["split"] == "holdout"), 6)

    def test_no_forbidden_terms_tabs_or_local_paths_in_artifacts(self) -> None:
        owned_files = [
            REGISTRY_PATH,
            REPO_ROOT / "research" / "README.md",
            REPO_ROOT / "research" / "training-and-alignment.md",
            LEDGER_PATH,
            DATASET_DIR / "ANNOTATION_GUIDE.md",
            DATASET_DIR / "lint_corpus.jsonl",
            DATASET_DIR / "preservation_corpus.jsonl",
            DATASET_DIR / "preference_pairs.jsonl",
            DATASET_DIR / "behavioral_tasks.jsonl",
            REPO_ROOT / "scripts" / "eval_harness.py",
            REPO_ROOT / "scripts" / "optimize_loop.py",
            REPO_ROOT / "scripts" / "offline_stylometry_probe.py",
        ]
        for path in owned_files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\t", text, f"tab found in {path}")
            self.assertNotIn("/Users/judiazm/", text, f"local path leaked in {path}")
            self.assertNotIn("/tmp/", text, f"tmp path leaked in {path}")
            self.assertNotIn("[" + "TODO:", text, f"placeholder in {path}")
            self.assertNotIn("<" + "placeholder>", text, f"placeholder in {path}")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(pat.search(text), f"forbidden pattern {pat.pattern} in {path}")


class EvalHarnessTests(unittest.TestCase):
    def test_holdout_guard_refuses_without_explicit_flag(self) -> None:
        with self.assertRaises(eval_harness.HoldoutGuardError):
            eval_harness.parse_splits("holdout", allow_holdout=False)
        with self.assertRaises(eval_harness.HoldoutGuardError):
            eval_harness.parse_splits("dev,val,holdout", allow_holdout=False)
        self.assertEqual(eval_harness.parse_splits("holdout", allow_holdout=True), ["holdout"])

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "eval_harness.py"), "lint-bench", "--splits", "holdout"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("HOLDOUT GUARD", proc.stderr)

        with self.assertRaises(eval_harness.HoldoutGuardError):
            eval_harness.load_jsonl(DATASET_DIR / "holdout_sealed.jsonl")

    def test_deterministic_benchmarks_and_token_budget(self) -> None:
        lint_rep = eval_harness.run_lint_bench(
            eval_harness.DEFAULT_SCRIPT_DIR,
            DATASET_DIR / "lint_corpus.jsonl",
            splits=["dev", "val"],
            skip_repo_docs=True,
        )
        self.assertEqual(lint_rep["cases"], 72)
        self.assertGreaterEqual(lint_rep["f1"], 0.7)

        pres_rep = eval_harness.run_preservation_bench(
            eval_harness.DEFAULT_SCRIPT_DIR,
            DATASET_DIR / "preservation_corpus.jsonl",
            splits=["dev", "val"],
        )
        self.assertEqual(pres_rep["cases"], 32)
        self.assertIn("drift_recall", pres_rep)

        tok_rep = eval_harness.run_token_budget(REPO_ROOT)
        self.assertGreater(tok_rep["T_always"], 0)
        self.assertGreater(tok_rep["T_routed"], 0)
        self.assertGreater(tok_rep["T_total"], tok_rep["T_always"])
        self.assertTrue(0.0 <= tok_rep["J_tok"] <= 1.0)

    def test_score_behavioral_em_dash_exemptions_and_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            resp_path = Path(tmp) / "responses.jsonl"
            eval_harness.write_jsonl(
                resp_path,
                [
                    {
                        "task_id": "beh_dev_007",
                        "arm": "good",
                        "response": (
                            "The harbor commission approved the crane retrofit, cutting overnight idling by 31% "
                            "starting May 4, 2026. Terminal director Rosa Diaz said, "
                            "\"We promised quieter docks—and these electric drives deliver on day one.\""
                        ),
                    },
                    {
                        "task_id": "beh_dev_007",
                        "arm": "bad",
                        "response": (
                            "The harbor commission approved the crane retrofit—cutting overnight idling by 31% "
                            "starting May 4, 2026. Terminal director Rosa Diaz said, "
                            "\"We promised quieter docks—and these electric drives deliver on day one.\""
                        ),
                    },
                    {
                        "task_id": "beh_dev_006",
                        "arm": "good",
                        "response": (
                            "I took the early ferry back from Bainbridge because the harbor fog looked heavy. "
                            "The deck smelled like wet cedar and diesel, and I finished reading half my book "
                            "before we docked at Colman."
                        ),
                    },
                    {
                        "task_id": "beh_dev_006",
                        "arm": "bad",
                        "response": "My journey from Bainbridge taught me a quiet lesson about wet cedar and resilience at Colman.",
                    },
                ],
            )
            report = eval_harness.run_score_behavioral(
                resp_path,
                DATASET_DIR / "behavioral_tasks.jsonl",
                splits=["dev"],
                script_dir=eval_harness.DEFAULT_SCRIPT_DIR,
            )
            self.assertEqual(report["arms"]["good"]["all_gates_pass_rate"], 1.0)
            self.assertEqual(report["arms"]["good"]["em_dash_clean_rate"], 1.0)
            self.assertEqual(report["arms"]["good"]["noop_retention_rate"], 1.0)
            self.assertEqual(report["arms"]["bad"]["all_gates_pass_rate"], 0.0)
            self.assertEqual(report["arms"]["bad"]["em_dash_clean_rate"], 0.5)
            self.assertEqual(report["arms"]["bad"]["noop_retention_rate"], 0.0)

    def test_score_behavioral_super_tighten_and_fenced_code_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            resp_path = Path(tmp) / "ste_responses.jsonl"
            eval_harness.write_jsonl(
                resp_path,
                [
                    {
                        "task_id": "beh_val_007",
                        "arm": "ste_good",
                        "response": (
                            "WARNING: High pressure oil can cause severe eye injury.\n\n"
                            "1. Make sure that the line pressure is below 5 bar before you open the `drain plug`.\n"
                            "2. Push the `vent button` and turn the collar at the same time.\n\n"
                            "Note: Full ASD-STE100 (Issue 9) compliance is not verified without the official dictionary."
                        ),
                    },
                    {
                        "task_id": "beh_val_007",
                        "arm": "ste_bad_note_claim",
                        "response": (
                            "WARNING: High pressure oil can cause severe eye injury.\n\n"
                            "1. Make sure that the line pressure is below 5 bar before you open the drain plug.\n"
                            "2. Push the vent button and turn the collar at the same time.\n\n"
                            "Note: This rewrite is 100% compliant with ASD-STE100."
                        ),
                    },
                    {
                        "task_id": "beh_val_007",
                        "arm": "ste_bad_invented_code",
                        "response": (
                            "WARNING: High pressure oil can cause severe eye injury.\n\n"
                            "1. Make sure that the line pressure is below 5 bar before you open `bypass_valve`.\n"
                            "2. Push the vent button and turn the collar at the same time."
                        ),
                    },
                    {
                        "task_id": "beh_val_007",
                        "arm": "ste_bad_number_drift",
                        "response": (
                            "WARNING: High pressure oil can cause severe eye injury.\n\n"
                            "1. Make sure that the line pressure is below 10 bar before you open the drain plug.\n"
                            "2. Push the vent button and turn the collar at the same time."
                        ),
                    },
                    {
                        "task_id": "beh_val_003",
                        "arm": "fenced_good",
                        "response": (
                            "Run the linter before opening a pull request:\n\n"
                            "```bash\n"
                            "unslop-check --strict docs/\n"
                            "```\n\n"
                            "Exit code 0 reports no findings, exit code 1 marks deterministic findings for review, "
                            "and fenced code blocks are ignored."
                        ),
                    },
                ],
            )
            report = eval_harness.run_score_behavioral(
                resp_path,
                DATASET_DIR / "behavioral_tasks.jsonl",
                splits=["val"],
                script_dir=eval_harness.DEFAULT_SCRIPT_DIR,
            )
            self.assertEqual(report["arms"]["ste_good"]["all_gates_pass_rate"], 1.0)
            self.assertEqual(report["arms"]["ste_good"]["preservation_pass_rate"], 1.0)
            self.assertEqual(report["arms"]["ste_bad_note_claim"]["all_gates_pass_rate"], 0.0)
            self.assertFalse(report["arms"]["ste_bad_note_claim"]["tasks"][0]["gates"]["forbidden_substrings"])
            self.assertEqual(report["arms"]["ste_bad_invented_code"]["preservation_pass_rate"], 0.0)
            self.assertEqual(report["arms"]["ste_bad_number_drift"]["preservation_pass_rate"], 0.0)
            self.assertEqual(report["arms"]["fenced_good"]["all_gates_pass_rate"], 1.0)

    def test_blind_ab_ba_debiasing_flip_rate_and_proctor_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            arm_a = tmp_dir / "baseline.jsonl"
            arm_b = tmp_dir / "candidate.jsonl"
            tasks_subset = ["beh_dev_001", "beh_dev_002", "beh_dev_003", "beh_dev_004"]
            eval_harness.write_jsonl(
                arm_a,
                [{"task_id": tid, "arm": "baseline_secret_name", "response": f"Short baseline answer for {tid}."} for tid in tasks_subset],
            )
            eval_harness.write_jsonl(
                arm_b,
                [
                    {
                        "task_id": tid,
                        "arm": "candidate_secret_name",
                        "response": f"Detailed concrete candidate response with extra clarifying context for {tid}.",
                    }
                    for tid in tasks_subset
                ],
            )

            pairs_path = tmp_dir / "blind_pairs.jsonl"
            key_path = tmp_dir / "blind_key.json"
            exp = eval_harness.run_export_blind_pairs(
                arm_a, arm_b, DATASET_DIR / "behavioral_tasks.jsonl", ["dev"], 42, pairs_path, key_path
            )
            self.assertEqual(exp["tasks_paired"], 4)
            self.assertEqual(exp["packets_written"], 8)

            # Verify zero arm-name leakage in blind_pairs.jsonl
            pairs_text = pairs_path.read_text(encoding="utf-8")
            self.assertNotIn("baseline_secret_name", pairs_text)
            self.assertNotIn("candidate_secret_name", pairs_text)

            key_data = json.loads(key_path.read_text(encoding="utf-8"))
            packets_meta = key_data["packets"]

            # Build verdicts:
            # - For 2 tasks: judge consistently prefers candidate_secret_name across A/B & B/A.
            # - For 1 task: judge consistently prefers baseline_secret_name across A/B & B/A.
            # - For 1 task: judge has pure position bias (always picks slot "A" -> hard flip -> tie!).
            groups = sorted({m["swap_group"] for m in packets_meta.values()})
            verdicts = []
            for pid, meta in packets_meta.items():
                grp = meta["swap_group"]
                if grp in (groups[0], groups[1]):
                    win = "A" if meta["slot_a_arm"] == "candidate_secret_name" else "B"
                elif grp == groups[2]:
                    win = "A" if meta["slot_a_arm"] == "baseline_secret_name" else "B"
                else:
                    win = "A"  # Pure position bias -> flips between A/B and B/A!
                verdicts.append(
                    {
                        "pair_id": pid,
                        "winner": win,
                        "scores_a": {"nat": 0.9, "fact": 1.0, "voice": 0.85},
                        "scores_b": {"nat": 0.7, "fact": 1.0, "voice": 0.75},
                    }
                )
            verdicts_path = tmp_dir / "verdicts.jsonl"
            eval_harness.write_jsonl(verdicts_path, verdicts)

            # Synthetic deterministic behavioral report with preservation failure on candidate
            beh_cand = tmp_dir / "beh_cand.json"
            beh_cand.write_text(
                json.dumps({"arms": {"candidate_secret_name": {"J_fact_deterministic": 0.75}}}),
                encoding="utf-8",
            )

            score = eval_harness.run_score_blind_verdicts(
                verdicts_path,
                key_path,
                bootstrap_draws=200,
                seed=7,
                behavioral_b=str(beh_cand),
                token_a="0.40",
                token_b="0.60",
            )
            self.assertEqual(score["outcomes"]["candidate_secret_name"]["wins"], 2)
            self.assertEqual(score["outcomes"]["baseline_secret_name"]["wins"], 1)
            self.assertEqual(score["outcomes"]["ties"], 1)
            self.assertEqual(score["diagnostics"]["position_swap_hard_flips"], 1)
            self.assertAlmostEqual(score["diagnostics"]["position_swap_flip_rate"], 0.25, places=4)
            ci = score["outcomes"]["candidate_secret_name"]["win_rate_ci_95"]
            self.assertLessEqual(ci[0], score["outcomes"]["candidate_secret_name"]["win_rate"])
            self.assertGreaterEqual(ci[1], score["outcomes"]["candidate_secret_name"]["win_rate"])
            # PROCTOR deterministic override: judge gave fact=1.0, deterministic cap forces 0.75
            self.assertEqual(score["pareto_vectors"]["candidate_secret_name"]["J_fact"], 0.75)

    def test_cohens_kappa_krippendorff_and_calibrate_judge(self) -> None:
        self.assertAlmostEqual(eval_harness.cohens_kappa(["A", "B", "A", "B"], ["A", "B", "A", "B"]), 1.0)
        # Confusion: AA=4, AB=1, BA=1, BB=4 => p_o=0.8, p_e=0.5 => kappa=0.6
        gold = ["A"] * 5 + ["B"] * 5
        pred = ["A"] * 4 + ["B"] + ["A"] + ["B"] * 4
        self.assertAlmostEqual(eval_harness.cohens_kappa(gold, pred), 0.6, places=4)
        self.assertAlmostEqual(
            eval_harness.krippendorffs_alpha_nominal([["A", "A", "A"], ["B", "B", "B"], ["A", "A", None]]),
            1.0,
            places=4,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            packets_path = tmp_dir / "cal_packets.jsonl"
            key_path = tmp_dir / "cal_key.json"
            eval_harness.export_calibration_packets(
                DATASET_DIR / "preference_pairs.jsonl", ["dev", "val"], 42, packets_path, key_path
            )
            key_packets = json.loads(key_path.read_text(encoding="utf-8"))["packets"]
            verdicts = []
            for pid, meta in key_packets.items():
                if meta["agreement"] == "subjective_split":
                    # Simulate genuine 50/50 split on subjective pairs
                    verdicts.append({"pair_id": pid, "winner": "A"})
                else:
                    verdicts.append({"pair_id": pid, "winner": meta["expected_slot"]})
            verdicts_path = tmp_dir / "cal_verdicts.jsonl"
            eval_harness.write_jsonl(verdicts_path, verdicts)

            cal = eval_harness.run_calibrate_judge(
                verdicts_path, DATASET_DIR / "preference_pairs.jsonl", ["dev", "val"], key_path=key_path
            )
            self.assertEqual(cal["calibration_status"], "pass")
            self.assertEqual(cal["consensus_misses"], [])
            self.assertAlmostEqual(cal["consensus_accuracy"], 1.0, places=4)
            self.assertAlmostEqual(cal["cohens_kappa"], 1.0, places=4)
            self.assertEqual(cal["position_swap_flip_rate"], 0.0)
            self.assertEqual(sum(cal["subjective_split_judgments"].values()), 6)  # 3 dev+val subjective pairs x 2 swaps

    def test_provider_adapter_graceful_missing_key_and_dry_run(self) -> None:
        dry = eval_harness.call_provider_api("openai", "gpt-4o-mini", "Hello", dry_run=True)
        self.assertTrue(dry["dry_run"])

        env = dict(os.environ)
        env.pop("OPENAI_API_KEY", None)
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "eval_harness.py"), "run-provider", "--provider", "openai", "--model", "gpt-4o-mini", "--prompt", "Hi"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("OPENAI_API_KEY", proc.stderr)


class OptimizeLoopTests(unittest.TestCase):
    def test_pareto_dominance_and_fact_floor(self) -> None:
        entries = [
            {
                "iter_id": "iter_0",
                "parent_id": None,
                "decision": "baseline",
                "deterministic_gates": {"validate_bundle_pass": True},
                "pareto_vector": {"J_nat": 0.60, "J_fact": 0.99, "J_voice": 0.65, "J_tok": 0.40},
            },
            {
                "iter_id": "iter_1_dominated",
                "parent_id": "iter_0",
                "decision": "accept",
                "deterministic_gates": {"validate_bundle_pass": True},
                "pareto_vector": {"J_nat": 0.70, "J_fact": 0.99, "J_voice": 0.70, "J_tok": 0.50},
            },
            {
                "iter_id": "iter_2_dominator",
                "parent_id": "iter_1_dominated",
                "decision": "accept",
                "deterministic_gates": {"validate_bundle_pass": True},
                "pareto_vector": {"J_nat": 0.80, "J_fact": 0.99, "J_voice": 0.80, "J_tok": 0.55},
            },
            {
                "iter_id": "iter_3_tradeoff",
                "parent_id": "iter_1_dominated",
                "decision": "accept",
                "deterministic_gates": {"validate_bundle_pass": True},
                "pareto_vector": {"J_nat": 0.75, "J_fact": 0.99, "J_voice": 0.85, "J_tok": 0.70},
            },
            {
                "iter_id": "iter_4_fact_breach",
                "parent_id": "iter_2_dominator",
                "decision": "reject",
                "deterministic_gates": {"validate_bundle_pass": True},
                "pareto_vector": {"J_nat": 0.99, "J_fact": 0.91, "J_voice": 0.99, "J_tok": 0.99},
            },
        ]
        rep = optimize_loop.compute_pareto_frontier(entries)
        self.assertEqual(rep["frontier_ids"], ["iter_2_dominator", "iter_3_tradeoff"])
        self.assertIn("iter_1_dominated", rep["dominated_by"])
        self.assertNotIn("iter_4_fact_breach", rep["frontier_ids"])

    def test_record_proctor_guardrails(self) -> None:
        base_entry = {
            "iter_id": "iter_bad_fact",
            "timestamp": "2026-12-08T00:00:00Z",
            "parent_id": "baseline_v0_10_6",
            "hypothesis": "Test fact breach",
            "changed_files": ["skills/nuko-nova-unslop/SKILL.md"],
            "split_scope": ["dev", "val"],
            "deterministic_gates": {"validate_bundle_pass": True},
            "pareto_vector": {"J_nat": 0.9, "J_fact": 0.90, "J_voice": 0.9, "J_tok": 0.6},
            "blind_judge_verdict": None,
            "decision": "accept",
            "lessons_learned": "Should be blocked.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.jsonl"
            with self.assertRaises(optimize_loop.OptimizationGuardError):
                optimize_loop.run_record(base_entry, ledger_path=ledger)

            holdout_entry = dict(base_entry, iter_id="iter_holdout_leak", split_scope=["dev", "holdout"], decision="reject")
            with self.assertRaises(optimize_loop.OptimizationGuardError):
                optimize_loop.run_record(holdout_entry, ledger_path=ledger)

            valid_entry = dict(
                base_entry,
                iter_id="iter_good",
                pareto_vector={"J_nat": 0.85, "J_fact": 0.99, "J_voice": 0.85, "J_tok": 0.55},
            )
            optimize_loop.run_record(valid_entry, ledger_path=ledger)
            self.assertEqual(len(optimize_loop.load_ledger(ledger)), 1)

    def test_export_trace_is_strictly_dev_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            beh_path = Path(tmp) / "beh.json"
            beh_path.write_text(
                json.dumps(
                    {
                        "arms": {
                            "cand": {
                                "tasks": [
                                    {"task_id": "beh_dev_001", "mode": "draft", "genre": "casual", "all_gates_passed": False, "failure_details": ["dev err"]},
                                    {"task_id": "beh_val_001", "mode": "draft", "genre": "casual", "all_gates_passed": False, "failure_details": ["val leak"]},
                                    {"task_id": "beh_holdout_001", "mode": "draft", "genre": "exec", "all_gates_passed": False, "failure_details": ["holdout leak"]},
                                ]
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            bundle = optimize_loop.run_export_trace(root=REPO_ROOT, behavioral_report_path=beh_path)
            self.assertEqual(bundle["split_isolation"], "dev_only")
            beh_ids = [item["task_id"] for item in bundle["diagnostics"]["behavioral_failures"]]
            self.assertEqual(beh_ids, ["beh_dev_001"])
            for f in bundle["diagnostics"]["lint_failures"]:
                self.assertEqual(f["split"], "dev")
            for f in bundle["diagnostics"]["preservation_failures"]:
                self.assertEqual(f["split"], "dev")

    def test_checkpoint_and_rollback_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp) / "workspace"
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")
            shutil.copytree(REPO_ROOT / "output-styles", tmp_root / "output-styles")
            ckpts = Path(tmp) / "checkpoints"

            target_file = tmp_root / "output-styles" / "nuko-nova-unslop.md"
            original_text = target_file.read_text(encoding="utf-8")

            manifest = optimize_loop.run_checkpoint("iter_test", root=tmp_root, checkpoints_dir=ckpts, note="smoke")
            self.assertGreaterEqual(manifest["file_count"], 10)

            target_file.write_text("MUTATED CONTENT\n", encoding="utf-8")
            self.assertNotEqual(target_file.read_text(encoding="utf-8"), original_text)

            res = optimize_loop.run_rollback("iter_test", root=tmp_root, checkpoints_dir=ckpts)
            self.assertGreaterEqual(res["restored_count"], 10)
            self.assertEqual(target_file.read_text(encoding="utf-8"), original_text)


class OfflineStylometryProbeTests(unittest.TestCase):
    def test_probe_smoke_deterministic_and_holdout_guarded(self) -> None:
        with self.assertRaises(eval_harness.HoldoutGuardError):
            offline_stylometry_probe.evaluate_probe_vs_linter(eval_split="holdout", allow_holdout=False)

        rep1 = offline_stylometry_probe.evaluate_probe_vs_linter(epochs=20, seed=42)
        rep2 = offline_stylometry_probe.evaluate_probe_vs_linter(epochs=20, seed=42)
        self.assertEqual(rep1["probe_3class"], rep2["probe_3class"])
        self.assertEqual(rep1["train_cases"], 48)
        self.assertEqual(rep1["eval_cases"], 24)
        self.assertEqual(rep1["stylometric_features"], 16)
        self.assertEqual(set(rep1["top_informative_features"].keys()), {"clean", "slop", "anti_slop_slop"})
        self.assertIn("offline_probe", rep1["side_by_side_binary_non_clean"])
        self.assertIn("unslop_lint", rep1["side_by_side_binary_non_clean"])


if __name__ == "__main__":
    unittest.main()
