#!/usr/bin/env python3
"""GEPA + PROCTOR recursive optimization loop manager for Nuko Nova Unslop.

Pure Python 3.12 standard library. Manages skill checkpoints, validated
experiment ledger records, four-objective Pareto frontier tracking with a hard
J_fact >= 0.98 floor, Dev-only reflective failure-trace export, and safe rollback.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import eval_harness  # noqa: E402


REPO_ROOT = SCRIPT_DIR.parent
DEFAULT_LEDGER = REPO_ROOT / "research" / "experiments" / "ledger.jsonl"
DEFAULT_CHECKPOINTS_DIR = REPO_ROOT / "research" / "experiments" / "checkpoints"
FACT_FLOOR = 0.98
OBJECTIVES = ("J_nat", "J_fact", "J_voice", "J_tok")

TRACKED_SKILL_GLOBS = (
    "output-styles/nuko-nova-unslop.md",
    "skills/nuko-nova-unslop/SKILL.md",
    "skills/nuko-nova-unslop/references/*.md",
    "skills/unslop/SKILL.md",
    "skills/tighten/SKILL.md",
    "skills/super-tighten/SKILL.md",
)
TRACKED_SCRIPT_GLOBS = ("skills/nuko-nova-unslop/scripts/*.py",)


class OptimizationGuardError(RuntimeError):
    """Raised when a PROCTOR or split-isolation guardrail blocks an operation."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect_tracked_files(root: Path, include_scripts: bool = True) -> list[Path]:
    patterns = TRACKED_SKILL_GLOBS + (TRACKED_SCRIPT_GLOBS if include_scripts else ())
    found: set[Path] = set()
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                found.add(path)
    return sorted(found)


def run_git_capture(root: Path, args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.stdout.strip()
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Subcommand 1: checkpoint
# ---------------------------------------------------------------------------
def run_checkpoint(
    iter_id: str,
    root: Path = REPO_ROOT,
    checkpoints_dir: Path = DEFAULT_CHECKPOINTS_DIR,
    include_scripts: bool = True,
    note: str = "",
) -> dict[str, Any]:
    if not iter_id or "/" in iter_id or "\\" in iter_id or ".." in iter_id:
        raise ValueError(f"invalid iter_id: {iter_id!r}")

    dest = checkpoints_dir / iter_id
    files_dir = dest / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    tracked = collect_tracked_files(root, include_scripts=include_scripts)
    file_hashes: dict[str, str] = {}
    for src in tracked:
        rel = src.relative_to(root)
        target = files_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        file_hashes[str(rel)] = sha256_file(src)

    script_dir = root / "skills" / "nuko-nova-unslop" / "scripts"
    dataset_dir = root / "evals" / "dataset" / "v1"
    token_report = eval_harness.run_token_budget(root)

    lint_report = None
    pres_report = None
    if script_dir.is_dir() and (dataset_dir / "lint_corpus.jsonl").is_file():
        lint_report = eval_harness.run_lint_bench(
            script_dir,
            dataset_dir / "lint_corpus.jsonl",
            splits=["dev", "val"],
            repo_root=root,
        )
    if script_dir.is_dir() and (dataset_dir / "preservation_corpus.jsonl").is_file():
        pres_report = eval_harness.run_preservation_bench(
            script_dir,
            dataset_dir / "preservation_corpus.jsonl",
            splits=["dev", "val"],
        )

    git_head = run_git_capture(root, ["rev-parse", "HEAD"])
    git_stat = run_git_capture(root, ["diff", "--stat"])
    git_diff = run_git_capture(root, ["diff", "--", "skills/", "output-styles/"])
    if git_diff:
        (dest / "diff.patch").write_text(git_diff + "\n", encoding="utf-8")

    manifest = {
        "schema_version": 1,
        "iter_id": iter_id,
        "created_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": note,
        "git_head": git_head,
        "git_diff_stat": git_stat,
        "file_count": len(file_hashes),
        "file_hashes": file_hashes,
        "deterministic_metrics": {
            "token_budget": {
                "T_always": token_report["T_always"],
                "T_routed": token_report["T_routed"],
                "T_total": token_report["T_total"],
                "J_tok": token_report["J_tok"],
            },
            "lint_dev_val": {
                "f1": lint_report["f1"],
                "precision": lint_report["precision"],
                "recall": lint_report["recall"],
                "clean_fpr": lint_report["clean_fpr"],
                "ell_fpr": lint_report["ell_fpr"],
                "repo_doc_fpr": lint_report["repo_doc_fpr"],
            }
            if lint_report
            else None,
            "preservation_dev_val": {
                "f1": pres_report["f1"],
                "drift_recall": pres_report["drift_recall"],
                "safe_fpr": pres_report["safe_fpr"],
            }
            if pres_report
            else None,
        },
    }
    (dest / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


# ---------------------------------------------------------------------------
# Subcommand 2: record
# ---------------------------------------------------------------------------
def validate_ledger_entry(entry: dict[str, Any]) -> dict[str, Any]:
    required_top = {
        "iter_id",
        "timestamp",
        "parent_id",
        "hypothesis",
        "changed_files",
        "split_scope",
        "deterministic_gates",
        "pareto_vector",
        "blind_judge_verdict",
        "decision",
        "lessons_learned",
    }
    missing = sorted(required_top - set(entry))
    if missing:
        raise ValueError(f"ledger entry missing required field(s): {', '.join(missing)}")

    decision = entry["decision"]
    if decision not in {"baseline", "accept", "reject"}:
        raise ValueError(f"invalid decision: {decision!r}")

    split_scope = entry["split_scope"]
    if not isinstance(split_scope, list) or not split_scope:
        raise ValueError("split_scope must be a non-empty list")
    phase = entry.get("phase", "optimization")
    if "holdout" in split_scope and phase != "final_release_audit":
        raise OptimizationGuardError(
            "Refusing to record holdout split in optimization ledger unless phase='final_release_audit'."
        )

    pv = entry["pareto_vector"]
    for obj in OBJECTIVES:
        if obj not in pv:
            raise ValueError(f"pareto_vector missing {obj}")
        val = float(pv[obj])
        if not 0.0 <= val <= 1.0:
            raise ValueError(f"pareto_vector.{obj}={val} outside [0, 1]")

    gates = entry["deterministic_gates"]
    if not isinstance(gates, dict):
        raise ValueError("deterministic_gates must be an object")
    validate_ok = bool(gates.get("validate_bundle_pass", False))
    fact_ok = float(pv["J_fact"]) >= FACT_FLOOR

    if decision == "accept":
        if not validate_ok:
            raise OptimizationGuardError(
                "PROCTOR guardrail: cannot accept iteration when validate_bundle_pass is False."
            )
        if not fact_ok:
            raise OptimizationGuardError(
                f"PROCTOR guardrail: cannot accept iteration when J_fact ({pv['J_fact']}) < {FACT_FLOOR}."
            )
    return entry


def load_ledger(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.is_file():
        return []
    return eval_harness.load_jsonl(ledger_path)


def run_record(entry: dict[str, Any], ledger_path: Path = DEFAULT_LEDGER) -> dict[str, Any]:
    validated = validate_ledger_entry(entry)
    existing = load_ledger(ledger_path)
    if any(row.get("iter_id") == validated["iter_id"] for row in existing):
        raise ValueError(f"duplicate iter_id in ledger: {validated['iter_id']}")
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(validated, ensure_ascii=False) + "\n")
    return validated


# ---------------------------------------------------------------------------
# Subcommand 3: pareto
# ---------------------------------------------------------------------------
def dominates(vec_a: dict[str, float], vec_b: dict[str, float]) -> bool:
    """Return True if vec_a Pareto-dominates vec_b across all four objectives."""
    ge_all = all(float(vec_a[k]) >= float(vec_b[k]) for k in OBJECTIVES)
    gt_one = any(float(vec_a[k]) > float(vec_b[k]) for k in OBJECTIVES)
    return ge_all and gt_one


def compute_pareto_frontier(
    entries: list[dict[str, Any]],
    fact_floor: float = FACT_FLOOR,
) -> dict[str, Any]:
    eligible: list[dict[str, Any]] = []
    ineligible: list[dict[str, Any]] = []

    for row in entries:
        gates = row.get("deterministic_gates", {})
        pv = row.get("pareto_vector", {})
        is_ok = (
            bool(gates.get("validate_bundle_pass", False))
            and float(pv.get("J_fact", 0.0)) >= fact_floor
            and row.get("decision") != "reject"
        )
        if is_ok:
            eligible.append(row)
        else:
            ineligible.append(row)

    frontier_ids: list[str] = []
    dominated_by: dict[str, list[str]] = {}
    for cand in eligible:
        cid = cand["iter_id"]
        dominators = [
            other["iter_id"]
            for other in eligible
            if other["iter_id"] != cid and dominates(other["pareto_vector"], cand["pareto_vector"])
        ]
        if dominators:
            dominated_by[cid] = dominators
        else:
            frontier_ids.append(cid)

    rows_summary = []
    for row in entries:
        cid = row["iter_id"]
        pv = row["pareto_vector"]
        status = (
            "frontier"
            if cid in frontier_ids
            else ("dominated" if cid in dominated_by else "ineligible_or_rejected")
        )
        rows_summary.append(
            {
                "iter_id": cid,
                "parent_id": row.get("parent_id"),
                "decision": row.get("decision"),
                "status": status,
                "J_nat": float(pv["J_nat"]),
                "J_fact": float(pv["J_fact"]),
                "J_voice": float(pv["J_voice"]),
                "J_tok": float(pv["J_tok"]),
                "dominated_by": dominated_by.get(cid, []),
            }
        )

    return {
        "fact_floor": fact_floor,
        "total_iterations": len(entries),
        "eligible_count": len(eligible),
        "frontier_ids": frontier_ids,
        "dominated_by": dominated_by,
        "progression": rows_summary,
    }


def format_pareto_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"### Pareto Frontier Progression (hard floor: `J_fact >= {report['fact_floor']:.2f}`)",
        "",
        "| Iter ID | Parent | Decision | Status | J_nat | J_fact | J_voice | J_tok |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for item in report["progression"]:
        lines.append(
            f"| `{item['iter_id']}` | `{item['parent_id']}` | {item['decision']} | "
            f"**{item['status']}** | {item['J_nat']:.4f} | {item['J_fact']:.4f} | "
            f"{item['J_voice']:.4f} | {item['J_tok']:.4f} |"
        )
    lines.append("")
    lines.append(f"- Non-dominated frontier: `{report['frontier_ids']}`")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 4: export-trace (strictly DEV-only reflective mutation bundle)
# ---------------------------------------------------------------------------
def run_export_trace(
    root: Path = REPO_ROOT,
    script_dir: Path | None = None,
    dataset_dir: Path | None = None,
    behavioral_report_path: Path | None = None,
    verdicts_path: Path | None = None,
    key_path: Path | None = None,
    max_failures: int = 12,
    out_path: Path | None = None,
) -> dict[str, Any]:
    sdir = script_dir or (root / "skills" / "nuko-nova-unslop" / "scripts")
    ddir = dataset_dir or (root / "evals" / "dataset" / "v1")

    # Strictly DEV split only: Val and Holdout must NEVER enter mutation prompts.
    lint_dev = eval_harness.run_lint_bench(
        sdir,
        ddir / "lint_corpus.jsonl",
        splits=["dev"],
        repo_root=root,
        skip_repo_docs=True,
    )
    pres_dev = eval_harness.run_preservation_bench(
        sdir,
        ddir / "preservation_corpus.jsonl",
        splits=["dev"],
    )

    dev_task_ids = {
        row["id"]
        for row in eval_harness.load_jsonl(ddir / "behavioral_tasks.jsonl")
        if row.get("split") == "dev"
    }

    behavioral_failures: list[dict[str, Any]] = []
    if behavioral_report_path and behavioral_report_path.is_file():
        beh = json.loads(behavioral_report_path.read_text(encoding="utf-8"))
        for arm, stats in beh.get("arms", {}).items():
            for item in stats.get("tasks", []):
                if item.get("task_id") not in dev_task_ids:
                    continue
                if not item.get("all_gates_passed"):
                    behavioral_failures.append(
                        {
                            "arm": arm,
                            "task_id": item["task_id"],
                            "mode": item.get("mode"),
                            "genre": item.get("genre"),
                            "failure_details": item.get("failure_details", []),
                        }
                    )

    judge_rationales: list[dict[str, Any]] = []
    if verdicts_path and verdicts_path.is_file() and key_path and key_path.is_file():
        key_packets = json.loads(key_path.read_text(encoding="utf-8")).get("packets", {})
        for row in eval_harness.load_jsonl(verdicts_path):
            meta = key_packets.get(row.get("pair_id"))
            if not meta or meta.get("task_id") not in dev_task_ids:
                continue
            if row.get("rationale"):
                judge_rationales.append(
                    {
                        "task_id": meta["task_id"],
                        "winner_slot": row.get("winner"),
                        "rationale": row["rationale"],
                    }
                )

    bundle = {
        "schema_version": 1,
        "split_isolation": "dev_only",
        "forbidden_splits_verified_excluded": ["val", "holdout", "holdout_sealed"],
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dev_summary": {
            "lint_dev_f1": lint_dev["f1"],
            "lint_dev_clean_fpr": lint_dev["clean_fpr"],
            "lint_dev_ell_fpr": lint_dev["ell_fpr"],
            "preservation_dev_f1": pres_dev["f1"],
            "preservation_dev_recall": pres_dev["drift_recall"],
            "preservation_dev_safe_fpr": pres_dev["safe_fpr"],
        },
        "diagnostics": {
            "lint_failures": lint_dev["failures"][:max_failures],
            "preservation_failures": pres_dev["failures"][:max_failures],
            "behavioral_failures": behavioral_failures[:max_failures],
            "judge_rationales": judge_rationales[:max_failures],
        },
        "reflective_mutation_contract": {
            "constitutional_invariants": [
                "Never weaken factual/structural preservation or voice ownership.",
                "Never introduce any phrase forbidden by tests/validate_bundle.py or any tab character.",
                "Maintain validate_bundle.py exit code 0 and J_fact >= 0.98.",
                "Never tune against Val or Holdout items.",
            ],
            "high_leverage_operators": [
                "Replace repetitive prose rules with compact 3-way contrastive micro-triplets.",
                "Add multi-option syntactic replacements rather than bare bans.",
                "Tighten progressive-disclosure routing triggers to improve J_tok.",
                "Fix deterministic masking, segmentation, or semantic preservation blind spots.",
            ],
        },
    }
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return bundle


# ---------------------------------------------------------------------------
# Subcommand 5: rollback
# ---------------------------------------------------------------------------
def run_rollback(
    iter_id: str,
    root: Path = REPO_ROOT,
    checkpoints_dir: Path = DEFAULT_CHECKPOINTS_DIR,
    dry_run: bool = False,
) -> dict[str, Any]:
    ckpt_dir = checkpoints_dir / iter_id
    manifest_path = ckpt_dir / "manifest.json"
    files_dir = ckpt_dir / "files"
    if not manifest_path.is_file() or not files_dir.is_dir():
        raise FileNotFoundError(f"Checkpoint not found: {ckpt_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    file_hashes: dict[str, str] = manifest.get("file_hashes", {})
    restored: list[str] = []

    for rel_str, expected_hash in sorted(file_hashes.items()):
        rel_path = Path(rel_str)
        if rel_path.is_absolute() or ".." in rel_path.parts:
            raise OptimizationGuardError(f"Refusing unsafe checkpoint path: {rel_str}")
        src = files_dir / rel_path
        if not src.is_file():
            raise FileNotFoundError(f"Checkpoint file missing: {src}")
        actual_hash = sha256_file(src)
        if actual_hash != expected_hash:
            raise OptimizationGuardError(
                f"Checksum mismatch for checkpoint file {rel_str}: {actual_hash} != {expected_hash}"
            )
        dst = root / rel_path
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        restored.append(rel_str)

    return {
        "iter_id": iter_id,
        "dry_run": dry_run,
        "restored_count": len(restored),
        "restored_files": restored,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GEPA + PROCTOR recursive optimization loop manager.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ck = sub.add_parser("checkpoint", help="Snapshot current skill files and Dev/Val deterministic metrics.")
    p_ck.add_argument("--iter-id", required=True)
    p_ck.add_argument("--root", default=str(REPO_ROOT))
    p_ck.add_argument("--checkpoints-dir", default=str(DEFAULT_CHECKPOINTS_DIR))
    p_ck.add_argument("--no-scripts", action="store_true")
    p_ck.add_argument("--note", default="")

    p_rec = sub.add_parser("record", help="Append a validated experiment entry to research/experiments/ledger.jsonl.")
    p_rec.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    p_rec.add_argument("--entry-json", default=None, help="Path to JSON file containing a complete ledger entry.")
    p_rec.add_argument("--iter-id", default=None)
    p_rec.add_argument("--parent-id", default=None)
    p_rec.add_argument("--hypothesis", default="")
    p_rec.add_argument("--changed-files", default="")
    p_rec.add_argument("--splits", default="dev,val")
    p_rec.add_argument("--phase", default="optimization")
    p_rec.add_argument("--j-nat", type=float, default=0.0)
    p_rec.add_argument("--j-fact", type=float, default=0.0)
    p_rec.add_argument("--j-voice", type=float, default=0.0)
    p_rec.add_argument("--j-tok", type=float, default=0.0)
    p_rec.add_argument("--validate-pass", action="store_true")
    p_rec.add_argument("--unit-tests-pass", action="store_true")
    p_rec.add_argument("--decision", choices=("baseline", "accept", "reject"), default="reject")
    p_rec.add_argument("--lessons", default="")

    p_par = sub.add_parser("pareto", help="Compute non-dominated 4-objective Pareto frontier from ledger.jsonl.")
    p_par.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    p_par.add_argument("--fact-floor", type=float, default=FACT_FLOOR)
    p_par.add_argument("--format", choices=("markdown", "json"), default="markdown")

    p_tr = sub.add_parser("export-trace", help="Export Dev-only failure diagnostics for reflective mutation.")
    p_tr.add_argument("--root", default=str(REPO_ROOT))
    p_tr.add_argument("--script-dir", default=None)
    p_tr.add_argument("--dataset-dir", default=None)
    p_tr.add_argument("--behavioral-report", default=None)
    p_tr.add_argument("--verdicts", default=None)
    p_tr.add_argument("--key", default=None)
    p_tr.add_argument("--max-failures", type=int, default=12)
    p_tr.add_argument("--out", default=None)

    p_rb = sub.add_parser("rollback", help="Restore a checkpointed skill version safely.")
    p_rb.add_argument("--iter-id", required=True)
    p_rb.add_argument("--root", default=str(REPO_ROOT))
    p_rb.add_argument("--checkpoints-dir", default=str(DEFAULT_CHECKPOINTS_DIR))
    p_rb.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "checkpoint":
            manifest = run_checkpoint(
                args.iter_id,
                root=Path(args.root),
                checkpoints_dir=Path(args.checkpoints_dir),
                include_scripts=not args.no_scripts,
                note=args.note,
            )
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
            return 0

        if args.command == "record":
            if args.entry_json:
                entry = json.loads(Path(args.entry_json).read_text(encoding="utf-8"))
            else:
                if not args.iter_id:
                    parser.error("record requires --entry-json or --iter-id")
                entry = {
                    "iter_id": args.iter_id,
                    "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "parent_id": args.parent_id,
                    "phase": args.phase,
                    "hypothesis": args.hypothesis,
                    "changed_files": [f.strip() for f in args.changed_files.split(",") if f.strip()],
                    "split_scope": [s.strip() for s in args.splits.split(",") if s.strip()],
                    "deterministic_gates": {
                        "validate_bundle_pass": args.validate_pass,
                        "unit_tests_pass": args.unit_tests_pass,
                        "j_fact_floor_ok": args.j_fact >= FACT_FLOOR,
                    },
                    "pareto_vector": {
                        "J_nat": args.j_nat,
                        "J_fact": args.j_fact,
                        "J_voice": args.j_voice,
                        "J_tok": args.j_tok,
                    },
                    "blind_judge_verdict": None,
                    "decision": args.decision,
                    "lessons_learned": args.lessons,
                }
            saved = run_record(entry, ledger_path=Path(args.ledger))
            print(json.dumps(saved, indent=2, ensure_ascii=False))
            return 0

        if args.command == "pareto":
            entries = load_ledger(Path(args.ledger))
            report = compute_pareto_frontier(entries, fact_floor=args.fact_floor)
            if args.format == "json":
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print(format_pareto_markdown(report))
            return 0

        if args.command == "export-trace":
            bundle = run_export_trace(
                root=Path(args.root),
                script_dir=Path(args.script_dir) if args.script_dir else None,
                dataset_dir=Path(args.dataset_dir) if args.dataset_dir else None,
                behavioral_report_path=Path(args.behavioral_report) if args.behavioral_report else None,
                verdicts_path=Path(args.verdicts) if args.verdicts else None,
                key_path=Path(args.key) if args.key else None,
                max_failures=args.max_failures,
                out_path=Path(args.out) if args.out else None,
            )
            print(json.dumps(bundle, indent=2, ensure_ascii=False))
            return 0

        if args.command == "rollback":
            result = run_rollback(
                args.iter_id,
                root=Path(args.root),
                checkpoints_dir=Path(args.checkpoints_dir),
                dry_run=args.dry_run,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except OptimizationGuardError as exc:
        print(f"GUARDRAIL BLOCKED: {exc}", file=sys.stderr)
        return 2
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
