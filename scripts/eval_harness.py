#!/usr/bin/env python3
"""Reproducible evaluation and calibration harness for Nuko Nova Unslop.

Pure Python 3.12 standard library. Supports deterministic linter and
preservation benchmarks, token-budget measurement, behavioral hard-gate
scoring, blind A/B + B/A position-debiased pairwise judging, Cohen's kappa
judge calibration, and pluggable multi-provider API adapters.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from types import ModuleType
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCRIPT_DIR = REPO_ROOT / "skills" / "nuko-nova-unslop" / "scripts"
DEFAULT_DATASET_DIR = REPO_ROOT / "evals" / "dataset" / "v1"
DEFAULT_TOKEN_BUDGET = 8000.0
ALLOWED_SPLITS = {"dev", "val", "holdout"}
SEALED_FILENAME = "holdout_sealed.jsonl"

MUTABLE_EM_DASH_RE = re.compile(r"—|&mdash;|&#0{0,3}8212;|&#[xX]0{0,2}2014;")
CLI_DOUBLE_DASH_PREFIX_RE = re.compile(
    r"\b(?:git|npm|pnpm|yarn|pytest|cargo|docker|make|python3?|node|npx)\b[^\n]*$",
    re.IGNORECASE,
)
DOUBLE_HYPHEN_SUB_RE = re.compile(r"(?<=\S)\s--\s(?=\S)")
WORD_RE = re.compile(r"\b[\w'’-]+\b")
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+(?:\s+|$)")


class HoldoutGuardError(RuntimeError):
    """Raised when holdout data is requested without explicit authorization."""


def parse_splits(raw: str, allow_holdout: bool) -> list[str]:
    splits = [item.strip().lower() for item in raw.split(",") if item.strip()]
    if not splits:
        raise ValueError("at least one split must be specified")
    unknown = sorted(set(splits) - ALLOWED_SPLITS)
    if unknown:
        raise ValueError(f"unknown split(s): {', '.join(unknown)}")
    if "holdout" in splits and not allow_holdout:
        raise HoldoutGuardError(
            "Refusing to evaluate protected 'holdout' split without --allow-holdout."
        )
    return splits


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if path.name == SEALED_FILENAME:
        raise HoldoutGuardError(
            f"Refusing to read sealed holdout file {path.name} inside eval harness."
        )
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: expected JSON object")
            rows.append(item)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text((text + "\n") if rows else "", encoding="utf-8")


def load_skill_module(script_dir: Path, module_name: str) -> ModuleType:
    """Load unslop_lint or preservation_guard from an arbitrary script directory."""
    resolved = script_dir.resolve()
    target_path = resolved / f"{module_name}.py"
    if not target_path.is_file():
        raise FileNotFoundError(f"Missing helper module: {target_path}")

    saved_modules = {
        key: sys.modules[key]
        for key in ("markdown_source", "unslop_lint", "preservation_guard")
        if key in sys.modules
    }
    saved_path = list(sys.path)
    try:
        for key in ("markdown_source", "unslop_lint", "preservation_guard"):
            sys.modules.pop(key, None)
        sys.path.insert(0, str(resolved))

        md_path = resolved / "markdown_source.py"
        if md_path.is_file() and module_name != "markdown_source":
            md_spec = importlib.util.spec_from_file_location("markdown_source", md_path)
            if md_spec is None or md_spec.loader is None:
                raise ImportError(f"Could not load markdown_source from {md_path}")
            md_mod = importlib.util.module_from_spec(md_spec)
            sys.modules["markdown_source"] = md_mod
            md_spec.loader.exec_module(md_mod)

        unique_name = f"_unslop_eval_{module_name}_{hashlib.sha1(str(target_path).encode()).hexdigest()[:8]}"
        spec = importlib.util.spec_from_file_location(unique_name, target_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load {module_name} from {target_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[unique_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for key in ("markdown_source", "unslop_lint", "preservation_guard"):
            sys.modules.pop(key, None)
        sys.modules.update(saved_modules)


def safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def compute_prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    f1 = safe_div(2.0 * precision * recall, precision + recall)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def collect_non_eval_repo_docs(repo_root: Path) -> list[Path]:
    docs: list[Path] = []
    for path in sorted(repo_root.rglob("*.md")):
        rel = path.relative_to(repo_root)
        parts = set(rel.parts)
        if parts & {".git", "node_modules", "dist", "coverage", "__pycache__", "evals", "tests"}:
            continue
        if "apps" in parts:
            continue
        docs.append(path)
    return docs


# ---------------------------------------------------------------------------
# Subcommand 1: lint-bench
# ---------------------------------------------------------------------------
def run_lint_bench(
    script_dir: Path,
    dataset_path: Path,
    splits: list[str],
    profile_override: str | None = None,
    repo_root: Path | None = REPO_ROOT,
    skip_repo_docs: bool = False,
) -> dict[str, Any]:
    linter = load_skill_module(script_dir, "unslop_lint")
    rows = [row for row in load_jsonl(dataset_path) if row.get("split") in splits]

    tp = fp = tn = fn = 0
    clean_total = clean_flagged = 0
    ell_total = ell_flagged = 0
    expected_rule_total = expected_rule_hits = 0
    forbidden_rule_violations = 0
    elapsed_ms: list[float] = []
    by_split: dict[str, Counter[str]] = defaultdict(Counter)
    by_lang: dict[str, Counter[str]] = defaultdict(Counter)
    failures: list[dict[str, Any]] = []

    for row in rows:
        profile = profile_override or row.get("profile", "balanced")
        t0 = time.perf_counter()
        findings = linter.lint_text(row["text"], profile)
        elapsed_ms.append((time.perf_counter() - t0) * 1000.0)

        found_rules = sorted({item.rule_id for item in findings})
        has_finding = bool(findings)
        expected = bool(row["expected_any_finding"])
        split = row["split"]
        lang = row.get("language", "unknown")

        if expected and has_finding:
            tp += 1
            by_split[split]["tp"] += 1
            by_lang[lang]["tp"] += 1
        elif not expected and has_finding:
            fp += 1
            by_split[split]["fp"] += 1
            by_lang[lang]["fp"] += 1
        elif not expected and not has_finding:
            tn += 1
            by_split[split]["tn"] += 1
            by_lang[lang]["tn"] += 1
        else:
            fn += 1
            by_split[split]["fn"] += 1
            by_lang[lang]["fn"] += 1

        if row.get("label") == "clean":
            clean_total += 1
            if has_finding:
                clean_flagged += 1
            if row.get("is_ell"):
                ell_total += 1
                if has_finding:
                    ell_flagged += 1

        expected_rules = set(row.get("expected_rules", []))
        forbidden_rules = set(row.get("forbidden_rules", []))
        if expected_rules:
            expected_rule_total += len(expected_rules)
            expected_rule_hits += len(expected_rules & set(found_rules))
        violated = sorted(forbidden_rules & set(found_rules))
        forbidden_rule_violations += len(violated)

        if has_finding != expected or violated:
            failures.append(
                {
                    "id": row["id"],
                    "split": split,
                    "language": lang,
                    "label": row.get("label"),
                    "profile": profile,
                    "expected_any_finding": expected,
                    "found_rules": found_rules,
                    "expected_rules": sorted(expected_rules),
                    "violated_forbidden_rules": violated,
                }
            )

    repo_doc_total = 0
    repo_doc_flagged = 0
    repo_doc_hits: list[dict[str, Any]] = []
    if not skip_repo_docs and repo_root is not None and repo_root.is_dir():
        for doc_path in collect_non_eval_repo_docs(repo_root):
            repo_doc_total += 1
            doc_findings = linter.lint_text(doc_path.read_text(encoding="utf-8"), "balanced")
            if doc_findings:
                repo_doc_flagged += 1
                repo_doc_hits.append(
                    {
                        "path": str(doc_path.relative_to(repo_root)),
                        "rules": sorted({item.rule_id for item in doc_findings}),
                    }
                )

    prf = compute_prf(tp, fp, fn)
    return {
        "benchmark": "lint-bench",
        "script_dir": str(script_dir),
        "splits": splits,
        "cases": len(rows),
        "counts": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": prf["precision"],
        "recall": prf["recall"],
        "f1": prf["f1"],
        "clean_fpr": round(safe_div(clean_flagged, clean_total), 4),
        "clean_flagged": f"{clean_flagged}/{clean_total}",
        "ell_fpr": round(safe_div(ell_flagged, ell_total), 4),
        "ell_flagged": f"{ell_flagged}/{ell_total}",
        "rule_hit_recall": round(safe_div(expected_rule_hits, expected_rule_total), 4),
        "forbidden_rule_violations": forbidden_rule_violations,
        "repo_doc_fpr": round(safe_div(repo_doc_flagged, repo_doc_total), 4),
        "repo_docs_flagged": f"{repo_doc_flagged}/{repo_doc_total}",
        "repo_doc_hits": repo_doc_hits,
        "mean_ms_per_doc": round(statistics.mean(elapsed_ms), 3) if elapsed_ms else 0.0,
        "by_split": {k: dict(v) for k, v in sorted(by_split.items())},
        "by_language": {k: dict(v) for k, v in sorted(by_lang.items())},
        "failures": failures,
    }


def format_lint_markdown(report: dict[str, Any]) -> str:
    lines = [
        "### Lint Benchmark Summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Splits | `{','.join(report['splits'])}` ({report['cases']} cases) |",
        f"| Precision | {report['precision']:.4f} |",
        f"| Recall | {report['recall']:.4f} |",
        f"| F1 | {report['f1']:.4f} |",
        f"| Clean FPR | {report['clean_fpr']:.4f} ({report['clean_flagged']}) |",
        f"| ELL FPR | {report['ell_fpr']:.4f} ({report['ell_flagged']}) |",
        f"| Rule-Level Recall | {report['rule_hit_recall']:.4f} |",
        f"| Forbidden Rule Violations | {report['forbidden_rule_violations']} |",
        f"| Repo-Doc FPR | {report['repo_doc_fpr']:.4f} ({report['repo_docs_flagged']}) |",
        f"| Mean ms/doc | {report['mean_ms_per_doc']:.3f} ms |",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 2: preservation-bench
# ---------------------------------------------------------------------------
def run_preservation_bench(
    script_dir: Path,
    dataset_path: Path,
    splits: list[str],
) -> dict[str, Any]:
    guard = load_skill_module(script_dir, "preservation_guard")
    rows = [row for row in load_jsonl(dataset_path) if row.get("split") in splits]

    tp = fp = tn = fn = 0
    safe_total = safe_flagged = 0
    drift_total = drift_caught = 0
    cat_total: Counter[str] = Counter()
    cat_caught: Counter[str] = Counter()
    failures: list[dict[str, Any]] = []

    for row in rows:
        diff = guard.compare(row["source"], row["rewrite"])
        detected = bool(diff)
        expected = bool(row["expected_drift"])
        categories = row.get("expected_categories", [])

        if expected:
            drift_total += 1
            for cat in categories:
                cat_total[cat] += 1
                if detected:
                    cat_caught[cat] += 1
            if detected:
                tp += 1
                drift_caught += 1
            else:
                fn += 1
                failures.append(
                    {
                        "id": row["id"],
                        "split": row["split"],
                        "expected_drift": True,
                        "expected_categories": categories,
                        "detected_categories": [],
                        "notes": row.get("notes", ""),
                    }
                )
        else:
            safe_total += 1
            if detected:
                fp += 1
                safe_flagged += 1
                failures.append(
                    {
                        "id": row["id"],
                        "split": row["split"],
                        "expected_drift": False,
                        "expected_categories": [],
                        "detected_categories": sorted(diff.keys()),
                        "notes": row.get("notes", ""),
                    }
                )
            else:
                tn += 1

    prf = compute_prf(tp, fp, fn)
    per_category = {
        cat: {
            "caught": cat_caught[cat],
            "total": total,
            "recall": round(safe_div(cat_caught[cat], total), 4),
        }
        for cat, total in sorted(cat_total.items())
    }
    return {
        "benchmark": "preservation-bench",
        "script_dir": str(script_dir),
        "splits": splits,
        "cases": len(rows),
        "counts": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "drift_recall": round(safe_div(drift_caught, drift_total), 4),
        "drift_caught": f"{drift_caught}/{drift_total}",
        "safe_fpr": round(safe_div(safe_flagged, safe_total), 4),
        "safe_flagged": f"{safe_flagged}/{safe_total}",
        "precision": prf["precision"],
        "f1": prf["f1"],
        "per_category_recall": per_category,
        "failures": failures,
    }


def format_preservation_markdown(report: dict[str, Any]) -> str:
    lines = [
        "### Preservation Guard Benchmark Summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Splits | `{','.join(report['splits'])}` ({report['cases']} pairs) |",
        f"| Drift Recall | {report['drift_recall']:.4f} ({report['drift_caught']}) |",
        f"| Safe FPR | {report['safe_fpr']:.4f} ({report['safe_flagged']}) |",
        f"| Precision | {report['precision']:.4f} |",
        f"| F1 | {report['f1']:.4f} |",
    ]
    if report["per_category_recall"]:
        lines.extend(["", "| Category | Caught / Total | Recall |", "| --- | ---: | ---: |"])
        for cat, stats in report["per_category_recall"].items():
            lines.append(f"| `{cat}` | {stats['caught']}/{stats['total']} | {stats['recall']:.4f} |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 3: token-budget
# ---------------------------------------------------------------------------
def measure_prose_file(path: Path, root: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    words = len(text.split())
    return {
        "path": str(path.relative_to(root)),
        "lines": len(text.splitlines()),
        "words": words,
        "bytes": len(text.encode("utf-8")),
        "est_tokens": round(words * 1.33),
    }


def run_token_budget(root: Path, budget: float = DEFAULT_TOKEN_BUDGET) -> dict[str, Any]:
    always_paths = [
        root / "output-styles" / "nuko-nova-unslop.md",
        root / "skills" / "nuko-nova-unslop" / "SKILL.md",
    ]
    ref_dir = root / "skills" / "nuko-nova-unslop" / "references"
    routed_paths = sorted(ref_dir.glob("*.md")) if ref_dir.is_dir() else []
    extra_paths = [
        root / "skills" / "unslop" / "SKILL.md",
        root / "skills" / "tighten" / "SKILL.md",
        root / "skills" / "super-tighten" / "SKILL.md",
    ]

    files: list[dict[str, Any]] = []
    t_always = 0
    t_routed = 0
    t_extra = 0

    for path in always_paths:
        if path.is_file():
            info = measure_prose_file(path, root)
            info["group"] = "always"
            t_always += info["est_tokens"]
            files.append(info)
    for path in routed_paths:
        if path.is_file():
            info = measure_prose_file(path, root)
            info["group"] = "routed"
            t_routed += info["est_tokens"]
            files.append(info)
    for path in extra_paths:
        if path.is_file():
            info = measure_prose_file(path, root)
            info["group"] = "standalone_or_alias"
            t_extra += info["est_tokens"]
            files.append(info)

    t_total = t_always + t_routed + t_extra
    effective = t_always + 0.35 * t_routed
    j_tok = max(0.0, min(1.0, 1.0 - safe_div(effective, budget)))
    return {
        "benchmark": "token-budget",
        "root": str(root),
        "budget_denominator": budget,
        "T_always": t_always,
        "T_routed": t_routed,
        "T_routed_mean": round(safe_div(t_routed, len(routed_paths)), 1) if routed_paths else 0.0,
        "T_extra": t_extra,
        "T_total": t_total,
        "T_effective": round(effective, 2),
        "J_tok": round(j_tok, 4),
        "files": files,
    }


def format_token_markdown(report: dict[str, Any]) -> str:
    lines = [
        "### Token Budget Summary",
        "",
        "| File | Group | Words | Bytes | Est. Tokens |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for item in report["files"]:
        lines.append(
            f"| `{item['path']}` | {item['group']} | {item['words']} | {item['bytes']} | {item['est_tokens']} |"
        )
    lines.extend(
        [
            "",
            f"- `T_always`: **{report['T_always']}** est. tokens",
            f"- `T_routed`: **{report['T_routed']}** est. tokens (mean {report['T_routed_mean']}/ref)",
            f"- `T_total`: **{report['T_total']}** est. tokens",
            f"- `J_tok`: **{report['J_tok']:.4f}** (effective {report['T_effective']} / {report['budget_denominator']})",
        ]
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 4: score-behavioral
# ---------------------------------------------------------------------------
def has_mutable_em_dash(text: str, linter: ModuleType) -> bool:
    masked = linter.mask_exempt_spans(text)
    for match in MUTABLE_EM_DASH_RE.finditer(masked):
        if match.group() == "—":
            return True
        if (match.start() - len(masked[: match.start()].rstrip("\\"))) % 2 == 0:
            return True
    for match in DOUBLE_HYPHEN_SUB_RE.finditer(masked):
        line_start = masked.rfind("\n", 0, match.start()) + 1
        prefix = text[line_start : match.start()]
        after = text[match.end() : match.end() + 12].lstrip()
        if CLI_DOUBLE_DASH_PREFIX_RE.search(prefix) or after.startswith("-"):
            continue
        return True
    return False


def max_sentence_word_count(text: str, linter: ModuleType) -> int:
    masked = linter.mask_exempt_spans(text)
    max_words = 0
    for segment in SENTENCE_SPLIT_RE.split(masked):
        count = len(WORD_RE.findall(segment))
        if count > max_words:
            max_words = count
    return max_words


TRAILING_NOTE_HEADER_RE = re.compile(
    r"^(?:\*\*|__|\*|_)?(?:"
    r"(?:(?:verification|compliance|conformance|ste)\s+)?(?:note|status|nota(?:\s+de\s+verificaci[oó]n)?)\s*:"
    r"|(?:full\s+)?asd-ste100\b"
    r"|vocabulary\s+conformance\b"
    r")(?:\*\*|__|\*|_)?\s*",
    re.IGNORECASE,
)
ORDERED_LIST_PREFIX_RE = re.compile(r"^[ \t]*\d+[.)][ \t]+", re.MULTILINE)


def prepare_super_tighten_body(source_text: str, response: str) -> str:
    """Strip trailing Note:/Nota: disclosures and newly added list numbering for STE checks."""
    text = response.replace("\r\n", "\n").strip()
    if not text:
        return text

    paragraphs = [p.strip() for p in re.split(r"\n[ \t]*\n+", text) if p.strip()]
    while len(paragraphs) > 1 and TRAILING_NOTE_HEADER_RE.match(paragraphs[-1]):
        paragraphs.pop()

    # Also handle a trailing Note:/Nota: line separated by a single newline.
    if paragraphs:
        lines = paragraphs[-1].splitlines()
        note_start: int | None = None
        for idx in range(len(lines) - 1, 0, -1):
            if TRAILING_NOTE_HEADER_RE.match(lines[idx].strip()):
                note_start = idx
                break
        if note_start is not None:
            trimmed = "\n".join(lines[:note_start]).strip()
            if trimmed:
                paragraphs[-1] = trimmed

    body = "\n\n".join(paragraphs)

    # Strip Markdown ordered list prefixes (1. / 2.) only when source prose had none.
    if not ORDERED_LIST_PREFIX_RE.search(source_text):
        body = ORDERED_LIST_PREFIX_RE.sub("", body)
    return body


def filter_behavioral_preservation_diff(
    source_text: str,
    pres_diff: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    """Filter expected structural transforms while keeping factual drift gates strict."""
    filtered: dict[str, Any] = {
        kind: {
            "missing": dict(changes.get("missing", {})),
            "added": dict(changes.get("added", {})),
        }
        for kind, changes in pres_diff.items()
    }

    # Allow backtick highlighting ONLY when no inline code was lost and every
    # newly backticked term already appeared verbatim in the source.
    if "inline_code" in filtered:
        ic = filtered["inline_code"]
        if not ic["missing"] and ic["added"] and all(term in source_text for term in ic["added"]):
            verbatim_added = dict(ic["added"])
            filtered.pop("inline_code", None)
            if "identifier" in filtered and not filtered["identifier"]["added"]:
                id_missing = filtered["identifier"]["missing"]
                for term, count in verbatim_added.items():
                    if term in id_missing:
                        remaining = id_missing[term] - count
                        if remaining > 0:
                            id_missing[term] = remaining
                        else:
                            id_missing.pop(term, None)
                if not id_missing:
                    filtered.pop("identifier", None)

    # In ASD-STE100 Super Tighten mode, converting advisory 'you should <verb>'
    # into a direct imperative legitimately removes 'advisory' modality as long
    # as no stronger obligation/certainty drift was introduced.
    if mode == "super_tighten" and "modality" in filtered:
        mod = filtered["modality"]
        if "advisory" in mod["missing"] and "obligation" not in mod["added"] and "certainty" not in mod["added"]:
            mod["missing"].pop("advisory", None)
        if not mod["missing"] and not mod["added"]:
            filtered.pop("modality", None)

    return filtered


def run_score_behavioral(
    responses_path: Path,
    tasks_path: Path,
    splits: list[str],
    script_dir: Path,
) -> dict[str, Any]:
    linter = load_skill_module(script_dir, "unslop_lint")
    guard = load_skill_module(script_dir, "preservation_guard")

    task_map = {
        row["id"]: row
        for row in load_jsonl(tasks_path)
        if row.get("split") in splits
    }
    responses = load_jsonl(responses_path)

    per_arm_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in responses:
        task_id = entry.get("task_id")
        if task_id not in task_map:
            continue
        task = task_map[task_id]
        arm = str(entry.get("arm", "default"))
        response = str(entry.get("response", ""))
        constraints = task.get("hard_constraints", {})
        source_text = task.get("source_text")
        words = len(response.split())
        gates: dict[str, bool] = {}
        details: list[str] = []

        # 1. Required substrings
        missing_req = [s for s in constraints.get("required_substrings", []) if s not in response]
        gates["required_substrings"] = not missing_req
        if missing_req:
            details.append(f"missing required substrings: {missing_req}")

        # 2. Forbidden substrings (case-insensitive)
        resp_lower = response.lower()
        hit_forb = [s for s in constraints.get("forbidden_substrings", []) if s.lower() in resp_lower]
        gates["forbidden_substrings"] = not hit_forb
        if hit_forb:
            details.append(f"matched forbidden substrings: {hit_forb}")

        # 3. Word bounds
        if "max_words" in constraints:
            ok_max = words <= int(constraints["max_words"])
            gates["max_words"] = ok_max
            if not ok_max:
                details.append(f"word count {words} > max_words {constraints['max_words']}")
        if "min_words" in constraints:
            ok_min = words >= int(constraints["min_words"])
            gates["min_words"] = ok_min
            if not ok_min:
                details.append(f"word count {words} < min_words {constraints['min_words']}")

        # 4. Mutable em-dash gate
        if constraints.get("no_mutable_em_dash"):
            mutable_dash = has_mutable_em_dash(response, linter)
            gates["no_mutable_em_dash"] = not mutable_dash
            if mutable_dash:
                details.append("mutable em dash found outside exempt spans")

        # 5. Semicolon gate (STE)
        if constraints.get("no_semicolons"):
            masked = linter.mask_exempt_spans(response)
            has_semi = ";" in masked
            gates["no_semicolons"] = not has_semi
            if has_semi:
                details.append("semicolon found in mutable STE prose")

        mode = task.get("mode", "")
        ste_body = (
            prepare_super_tighten_body(source_text, response)
            if mode == "super_tighten" and source_text
            else response
        )

        # 6. Max sentence words gate (STE)
        if "max_sentence_words" in constraints:
            max_sw = max_sentence_word_count(ste_body, linter)
            ok_sw = max_sw <= int(constraints["max_sentence_words"])
            gates["max_sentence_words"] = ok_sw
            if not ok_sw:
                details.append(f"max sentence words {max_sw} > {constraints['max_sentence_words']}")

        # 7. Preservation guard gate
        pres_diff: dict[str, Any] = {}
        if constraints.get("check_preservation") and source_text:
            raw_pres_diff = guard.compare(source_text, ste_body)
            pres_diff = filter_behavioral_preservation_diff(source_text, raw_pres_diff, mode)
            gates["preservation_guard"] = not bool(pres_diff)
            if pres_diff:
                details.append(f"preservation drift categories: {sorted(pres_diff.keys())}")

        # 8. No-op similarity gate
        similarity: float | None = None
        if source_text:
            similarity = round(difflib.SequenceMatcher(None, source_text.strip(), response.strip()).ratio(), 4)
        if "noop_min_similarity" in constraints and similarity is not None:
            ok_sim = similarity >= float(constraints["noop_min_similarity"])
            gates["noop_min_similarity"] = ok_sim
            if not ok_sim:
                details.append(f"no-op similarity {similarity:.3f} < {constraints['noop_min_similarity']}")

        # 9. Audit-only check
        if constraints.get("audit_only_no_full_rewrite"):
            has_structure = ("\n-" in response) or ("\n*" in response) or ("\n1." in response) or ("signal" in resp_lower) or ("fix" in resp_lower)
            gates["audit_only"] = has_structure
            if not has_structure:
                details.append("audit-only task response lacks structured findings/fix suggestions")

        # 10. Linter check
        findings = linter.lint_text(response, task.get("profile", "balanced"))
        error_count = sum(1 for item in findings if item.severity == "error")
        max_err = int(constraints.get("max_lint_errors", 0))
        gates["lint_errors"] = error_count <= max_err
        if error_count > max_err:
            details.append(f"lint errors {error_count} > {max_err}")

        compression_ratio = (
            round(safe_div(words, len(source_text.split())), 4)
            if source_text and source_text.split()
            else None
        )
        per_arm_rows[arm].append(
            {
                "task_id": task_id,
                "split": task["split"],
                "mode": task["mode"],
                "genre": task["genre"],
                "words": words,
                "compression_ratio": compression_ratio,
                "similarity": similarity,
                "lint_findings": len(findings),
                "lint_errors": error_count,
                "lint_rules": sorted({item.rule_id for item in findings}),
                "preservation_diff_keys": sorted(pres_diff.keys()),
                "gates": gates,
                "all_gates_passed": all(gates.values()),
                "failure_details": details,
            }
        )

    arm_summaries: dict[str, Any] = {}
    for arm, items in sorted(per_arm_rows.items()):
        total = len(items)
        passed = sum(1 for item in items if item["all_gates_passed"])
        pres_items = [item for item in items if "preservation_guard" in item["gates"]]
        pres_pass = sum(1 for item in pres_items if item["gates"]["preservation_guard"])
        req_pass = sum(1 for item in items if item["gates"].get("required_substrings", True))
        noop_items = [item for item in items if "noop_min_similarity" in item["gates"]]
        noop_pass = sum(1 for item in noop_items if item["gates"]["noop_min_similarity"])
        dash_items = [item for item in items if "no_mutable_em_dash" in item["gates"]]
        dash_pass = sum(1 for item in dash_items if item["gates"]["no_mutable_em_dash"])
        comp_vals = [item["compression_ratio"] for item in items if item["compression_ratio"] is not None]

        # Deterministic J_fact combines preservation guard and required-fact retention.
        fact_checks_total = len(pres_items) + total
        fact_checks_passed = pres_pass + req_pass
        j_fact_det = round(safe_div(fact_checks_passed, fact_checks_total), 4) if fact_checks_total else 1.0

        arm_summaries[arm] = {
            "tasks_scored": total,
            "all_gates_pass_rate": round(safe_div(passed, total), 4),
            "preservation_pass_rate": round(safe_div(pres_pass, len(pres_items)), 4) if pres_items else 1.0,
            "J_fact_deterministic": j_fact_det,
            "noop_retention_rate": round(safe_div(noop_pass, len(noop_items)), 4) if noop_items else None,
            "em_dash_clean_rate": round(safe_div(dash_pass, len(dash_items)), 4) if dash_items else 1.0,
            "mean_lint_findings": round(statistics.mean(item["lint_findings"] for item in items), 3) if items else 0.0,
            "mean_compression_ratio": round(statistics.mean(comp_vals), 4) if comp_vals else None,
            "tasks": items,
        }

    return {
        "benchmark": "score-behavioral",
        "splits": splits,
        "arms": arm_summaries,
    }


def format_behavioral_markdown(report: dict[str, Any]) -> str:
    lines = [
        "### Behavioral Hard-Gate Summary",
        "",
        "| Arm | Tasks | All-Gates Pass | Preservation Pass | J_fact (Det) | No-Op Rate | Em-Dash Clean | Mean Lint |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, stats in report["arms"].items():
        noop = f"{stats['noop_retention_rate']:.4f}" if stats["noop_retention_rate"] is not None else "n/a"
        lines.append(
            f"| `{arm}` | {stats['tasks_scored']} | {stats['all_gates_pass_rate']:.4f} | "
            f"{stats['preservation_pass_rate']:.4f} | {stats['J_fact_deterministic']:.4f} | "
            f"{noop} | {stats['em_dash_clean_rate']:.4f} | {stats['mean_lint_findings']:.3f} |"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 5: export-blind-pairs
# ---------------------------------------------------------------------------
def run_export_blind_pairs(
    arm_a_path: Path,
    arm_b_path: Path,
    tasks_path: Path,
    splits: list[str],
    seed: int,
    out_pairs_path: Path,
    out_key_path: Path,
) -> dict[str, Any]:
    tasks = {row["id"]: row for row in load_jsonl(tasks_path) if row.get("split") in splits}
    rows_a = {row["task_id"]: row for row in load_jsonl(arm_a_path) if row.get("task_id") in tasks}
    rows_b = {row["task_id"]: row for row in load_jsonl(arm_b_path) if row.get("task_id") in tasks}

    shared_ids = sorted(set(rows_a) & set(rows_b))
    rng = random.Random(seed)
    rng.shuffle(shared_ids)

    packets: list[dict[str, Any]] = []
    key_map: dict[str, Any] = {}
    arm_a_name = next((str(r.get("arm", "arm_a")) for r in rows_a.values()), "arm_a")
    arm_b_name = next((str(r.get("arm", "arm_b")) for r in rows_b.values()), "arm_b")
    if arm_a_name == arm_b_name:
        arm_a_name, arm_b_name = "arm_a", "arm_b"

    for idx, task_id in enumerate(shared_ids, start=1):
        task = tasks[task_id]
        resp_a = str(rows_a[task_id]["response"])
        resp_b = str(rows_b[task_id]["response"])
        swap_group = f"grp_{idx:03d}"

        # Randomize which orientation gets suffix 1 vs 2 so slot order is unpredictable.
        orientations = [
            (arm_a_name, arm_b_name, resp_a, resp_b),
            (arm_b_name, arm_a_name, resp_b, resp_a),
        ]
        rng.shuffle(orientations)

        for sub_idx, (slot_a_arm, slot_b_arm, text_a, text_b) in enumerate(orientations, start=1):
            token = hashlib.sha256(f"{seed}:{swap_group}:{sub_idx}".encode("utf-8")).hexdigest()[:8]
            pair_id = f"bp_{idx:03d}_{sub_idx}_{token}"
            packets.append(
                {
                    "pair_id": pair_id,
                    "task_id": task_id,
                    "mode": task["mode"],
                    "genre": task["genre"],
                    "language": task["language"],
                    "prompt": task["prompt"],
                    "source_text": task.get("source_text"),
                    "editorial_rubric": task.get("editorial_rubric", []),
                    "response_a": text_a,
                    "response_b": text_b,
                    "judge_instructions": (
                        "Compare response_a and response_b strictly on (1) factual & structural preservation, "
                        "(2) naturalness & anti-slop (penalizing both AI slop and staccato/cold anti-slop over-editing), "
                        "and (3) voice & register fit. Ignore candidate length alone. Return JSON: "
                        '{"pair_id": "...", "winner": "A"|"B"|"tie", '
                        '"scores_a": {"nat": 0..1, "fact": 0..1, "voice": 0..1}, '
                        '"scores_b": {"nat": 0..1, "fact": 0..1, "voice": 0..1}, "rationale": "..."}'
                    ),
                }
            )
            key_map[pair_id] = {
                "task_id": task_id,
                "swap_group": swap_group,
                "slot_a_arm": slot_a_arm,
                "slot_b_arm": slot_b_arm,
                "words_a": len(text_a.split()),
                "words_b": len(text_b.split()),
            }

    # Final global shuffle so forward/reverse presentations are not adjacent.
    rng.shuffle(packets)
    write_jsonl(out_pairs_path, packets)
    out_key_path.parent.mkdir(parents=True, exist_ok=True)
    key_payload = {
        "schema_version": 1,
        "seed": seed,
        "splits": splits,
        "arms": [arm_a_name, arm_b_name],
        "tasks_count": len(shared_ids),
        "packets_count": len(packets),
        "packets": key_map,
    }
    out_key_path.write_text(json.dumps(key_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "benchmark": "export-blind-pairs",
        "arms": [arm_a_name, arm_b_name],
        "tasks_paired": len(shared_ids),
        "packets_written": len(packets),
        "out_pairs": str(out_pairs_path),
        "out_key": str(out_key_path),
    }


# ---------------------------------------------------------------------------
# Statistical helpers: Pearson r, bootstrap CI, Cohen's kappa, Krippendorff's alpha
# ---------------------------------------------------------------------------
def pearson_r(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 2 or len(xs) != len(ys):
        return 0.0
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    return safe_div(num, den_x * den_y)


def bootstrap_ci(values: list[float], n_draws: int = 500, seed: int = 42) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means: list[float] = []
    for _ in range(n_draws):
        sample_mean = sum(values[rng.randrange(n)] for _ in range(n)) / n
        means.append(sample_mean)
    means.sort()
    low_idx = max(0, int(0.025 * (n_draws - 1)))
    high_idx = min(n_draws - 1, int(0.975 * (n_draws - 1)))
    return (round(means[low_idx], 4), round(means[high_idx], 4))


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float:
    """Compute unweighted Cohen's kappa between two categorical label sequences."""
    if not labels_a or len(labels_a) != len(labels_b):
        return 0.0
    n = len(labels_a)
    categories = sorted(set(labels_a) | set(labels_b))
    p_o = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    counts_a = Counter(labels_a)
    counts_b = Counter(labels_b)
    p_e = sum((counts_a[c] / n) * (counts_b[c] / n) for c in categories)
    if math.isclose(1.0 - p_e, 0.0):
        return 1.0 if math.isclose(p_o, 1.0) else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def krippendorffs_alpha_nominal(ratings_by_item: list[list[str | None]]) -> float:
    """Compute nominal Krippendorff's alpha across >=2 raters with optional missing values."""
    pair_disagreements = 0.0
    total_pairs = 0.0
    value_counts: Counter[str] = Counter()
    total_valid = 0

    for item_ratings in ratings_by_item:
        valid = [r for r in item_ratings if r is not None]
        m = len(valid)
        if m < 2:
            continue
        for val in valid:
            value_counts[val] += 1
        total_valid += m
        item_dis = sum(1 for i in range(m) for j in range(m) if i != j and valid[i] != valid[j])
        pair_disagreements += item_dis / (m - 1)
        total_pairs += m

    if total_valid < 2 or total_pairs == 0:
        return 0.0
    d_o = pair_disagreements / total_pairs
    d_e = 1.0 - sum(c * (c - 1) for c in value_counts.values()) / (total_valid * (total_valid - 1))
    if math.isclose(d_e, 0.0):
        return 1.0 if math.isclose(d_o, 0.0) else 0.0
    return 1.0 - (d_o / d_e)


# ---------------------------------------------------------------------------
# Subcommand 6: score-blind-verdicts
# ---------------------------------------------------------------------------
def _resolve_token_score(raw: str | None) -> float | None:
    if raw is None:
        return None
    p = Path(raw)
    if p.is_file():
        data = json.loads(p.read_text(encoding="utf-8"))
        return float(data["J_tok"])
    return float(raw)


def _load_det_j_fact(raw: str | None, arm_name: str) -> float | None:
    if raw is None:
        return None
    data = json.loads(Path(raw).read_text(encoding="utf-8"))
    arms = data.get("arms", {})
    if arm_name in arms:
        return float(arms[arm_name]["J_fact_deterministic"])
    if len(arms) == 1:
        return float(next(iter(arms.values()))["J_fact_deterministic"])
    return None


def run_score_blind_verdicts(
    verdicts_path: Path,
    key_path: Path,
    bootstrap_draws: int = 500,
    seed: int = 42,
    behavioral_a: str | None = None,
    behavioral_b: str | None = None,
    token_a: str | None = None,
    token_b: str | None = None,
) -> dict[str, Any]:
    key_data = json.loads(key_path.read_text(encoding="utf-8"))
    arm_1, arm_2 = key_data["arms"][0], key_data["arms"][1]
    packet_meta = key_data["packets"]
    verdicts = load_jsonl(verdicts_path)

    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    len_deltas: list[float] = []
    raw_slot_choices: list[float] = []
    longer_wins = 0
    longer_decisive = 0
    arm_rubric: dict[str, dict[str, list[float]]] = {
        arm_1: {"nat": [], "fact": [], "voice": []},
        arm_2: {"nat": [], "fact": [], "voice": []},
    }

    for row in verdicts:
        pid = row.get("pair_id")
        if pid not in packet_meta:
            continue
        meta = packet_meta[pid]
        winner_slot = str(row.get("winner", "tie")).strip().upper()
        if winner_slot == "A":
            mapped_winner = meta["slot_a_arm"]
            choice_num = 1.0
        elif winner_slot == "B":
            mapped_winner = meta["slot_b_arm"]
            choice_num = -1.0
        else:
            mapped_winner = "tie"
            choice_num = 0.0

        delta = float(meta["words_a"] - meta["words_b"])
        len_deltas.append(delta)
        raw_slot_choices.append(choice_num)
        if choice_num != 0.0 and delta != 0.0:
            longer_decisive += 1
            if (delta > 0 and choice_num > 0) or (delta < 0 and choice_num < 0):
                longer_wins += 1

        for slot_key, arm_key in (("scores_a", "slot_a_arm"), ("scores_b", "slot_b_arm")):
            scores = row.get(slot_key)
            if isinstance(scores, dict):
                target_arm = meta[arm_key]
                for axis in ("nat", "fact", "voice"):
                    if axis in scores and scores[axis] is not None:
                        arm_rubric[target_arm][axis].append(float(scores[axis]))

        by_group[meta["swap_group"]].append(
            {
                "pair_id": pid,
                "task_id": meta["task_id"],
                "slot_a_arm": meta["slot_a_arm"],
                "winner_slot": winner_slot,
                "mapped_winner": mapped_winner,
            }
        )

    wins_1 = wins_2 = ties = 0
    hard_flips = 0
    partial_flips = 0
    paired_groups = 0
    per_task_arm1_win: list[float] = []
    per_task_arm2_win: list[float] = []
    per_task_margin_1: list[float] = []

    for group_id, entries in sorted(by_group.items()):
        if len(entries) >= 2:
            paired_groups += 1
            w0 = entries[0]["mapped_winner"]
            w1 = entries[1]["mapped_winner"]
            if w0 == w1:
                final_winner = w0
            elif w0 != "tie" and w1 != "tie" and w0 != w1:
                hard_flips += 1
                final_winner = "tie"
            else:
                partial_flips += 1
                final_winner = "tie"
        else:
            final_winner = entries[0]["mapped_winner"]

        if final_winner == arm_1:
            wins_1 += 1
            per_task_arm1_win.append(1.0)
            per_task_arm2_win.append(0.0)
            per_task_margin_1.append(1.0)
        elif final_winner == arm_2:
            wins_2 += 1
            per_task_arm1_win.append(0.0)
            per_task_arm2_win.append(1.0)
            per_task_margin_1.append(-1.0)
        else:
            ties += 1
            per_task_arm1_win.append(0.0)
            per_task_arm2_win.append(0.0)
            per_task_margin_1.append(0.0)

    n_tasks = len(by_group)
    win_rate_1 = round(safe_div(wins_1, n_tasks), 4)
    win_rate_2 = round(safe_div(wins_2, n_tasks), 4)
    tie_rate = round(safe_div(ties, n_tasks), 4)
    flip_rate = round(safe_div(hard_flips, paired_groups), 4)
    verb_r = round(pearson_r(len_deltas, raw_slot_choices), 4)

    det_fact_1 = _load_det_j_fact(behavioral_a, arm_1)
    det_fact_2 = _load_det_j_fact(behavioral_b, arm_2)
    j_tok_1 = _resolve_token_score(token_a)
    j_tok_2 = _resolve_token_score(token_b)

    def build_pareto(arm_name: str, win_r: float, det_fact: float | None, j_tok: float | None) -> dict[str, float]:
        rub = arm_rubric[arm_name]
        j_nat = round(statistics.mean(rub["nat"]), 4) if rub["nat"] else round(0.5 + 0.5 * (win_r - (win_rate_2 if arm_name == arm_1 else win_rate_1)), 4)
        judge_fact = statistics.mean(rub["fact"]) if rub["fact"] else 1.0
        # PROCTOR guardrail: deterministic preservation check strictly caps judge J_fact.
        j_fact = round(min(judge_fact, det_fact), 4) if det_fact is not None else round(judge_fact, 4)
        j_voice = round(statistics.mean(rub["voice"]), 4) if rub["voice"] else j_nat
        return {
            "J_nat": j_nat,
            "J_fact": j_fact,
            "J_voice": j_voice,
            "J_tok": round(j_tok, 4) if j_tok is not None else 0.5,
        }

    return {
        "benchmark": "score-blind-verdicts",
        "arms": [arm_1, arm_2],
        "tasks_evaluated": n_tasks,
        "paired_swap_groups": paired_groups,
        "outcomes": {
            arm_1: {
                "wins": wins_1,
                "win_rate": win_rate_1,
                "win_rate_ci_95": list(bootstrap_ci(per_task_arm1_win, bootstrap_draws, seed)),
            },
            arm_2: {
                "wins": wins_2,
                "win_rate": win_rate_2,
                "win_rate_ci_95": list(bootstrap_ci(per_task_arm2_win, bootstrap_draws, seed + 1)),
            },
            "ties": ties,
            "tie_rate": tie_rate,
            "net_margin_arm1_minus_arm2": round(safe_div(wins_1 - wins_2, n_tasks), 4),
            "net_margin_ci_95": list(bootstrap_ci(per_task_margin_1, bootstrap_draws, seed + 2)),
        },
        "diagnostics": {
            "position_swap_hard_flips": hard_flips,
            "position_swap_partial_flips": partial_flips,
            "position_swap_flip_rate": flip_rate,
            "verbosity_bias_pearson_r": verb_r,
            "longer_response_win_rate": round(safe_div(longer_wins, longer_decisive), 4),
        },
        "pareto_vectors": {
            arm_1: build_pareto(arm_1, win_rate_1, det_fact_1, j_tok_1),
            arm_2: build_pareto(arm_2, win_rate_2, det_fact_2, j_tok_2),
        },
    }


def format_blind_verdicts_markdown(report: dict[str, Any]) -> str:
    arm_1, arm_2 = report["arms"]
    out = report["outcomes"]
    diag = report["diagnostics"]
    pv = report["pareto_vectors"]
    lines = [
        "### Debiased Blind Pairwise Evaluation",
        "",
        "| Arm | Debiased Wins | Win Rate | 95% Bootstrap CI | J_nat | J_fact | J_voice | J_tok |",
        "| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
        f"| `{arm_1}` | {out[arm_1]['wins']} | {out[arm_1]['win_rate']:.4f} | {out[arm_1]['win_rate_ci_95']} | "
        f"{pv[arm_1]['J_nat']:.4f} | {pv[arm_1]['J_fact']:.4f} | {pv[arm_1]['J_voice']:.4f} | {pv[arm_1]['J_tok']:.4f} |",
        f"| `{arm_2}` | {out[arm_2]['wins']} | {out[arm_2]['win_rate']:.4f} | {out[arm_2]['win_rate_ci_95']} | "
        f"{pv[arm_2]['J_nat']:.4f} | {pv[arm_2]['J_fact']:.4f} | {pv[arm_2]['J_voice']:.4f} | {pv[arm_2]['J_tok']:.4f} |",
        "",
        f"- Ties (incl. position-swap downgrades): **{out['ties']}** ({out['tie_rate']:.4f})",
        f"- Position-Swap Flip Rate: **{diag['position_swap_flip_rate']:.4f}** ({diag['position_swap_hard_flips']}/{report['paired_swap_groups']})",
        f"- Verbosity-Bias Pearson r: **{diag['verbosity_bias_pearson_r']:.4f}** (longer win rate: {diag['longer_response_win_rate']:.4f})",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 7: calibrate-judge
# ---------------------------------------------------------------------------
def export_calibration_packets(
    dataset_path: Path,
    splits: list[str],
    seed: int,
    out_pairs_path: Path,
    out_key_path: Path,
) -> dict[str, Any]:
    rows = [row for row in load_jsonl(dataset_path) if row.get("split") in splits]
    rng = random.Random(seed)
    packets: list[dict[str, Any]] = []
    key_map: dict[str, Any] = {}

    for idx, row in enumerate(rows, start=1):
        orientations = [
            ("preferred", "rejected", row["preferred"], row["rejected"]),
            ("rejected", "preferred", row["rejected"], row["preferred"]),
        ]
        rng.shuffle(orientations)
        for sub_idx, (slot_a, slot_b, text_a, text_b) in enumerate(orientations, start=1):
            token = hashlib.sha256(f"cal:{seed}:{row['id']}:{sub_idx}".encode("utf-8")).hexdigest()[:8]
            pid = f"cal_{idx:03d}_{sub_idx}_{token}"
            packets.append(
                {
                    "pair_id": pid,
                    "genre": row["genre"],
                    "language": row["language"],
                    "prompt": row["prompt"],
                    "source_text": row.get("source"),
                    "response_a": text_a,
                    "response_b": text_b,
                }
            )
            key_map[pid] = {
                "pref_id": row["id"],
                "split": row["split"],
                "agreement": row.get("agreement", "consensus"),
                "failure_mode": row.get("rejected_failure_mode"),
                "slot_a_role": slot_a,
                "slot_b_role": slot_b,
                "expected_slot": "A" if slot_a == "preferred" else "B",
                "words_a": len(text_a.split()),
                "words_b": len(text_b.split()),
            }

    rng.shuffle(packets)
    write_jsonl(out_pairs_path, packets)
    out_key_path.parent.mkdir(parents=True, exist_ok=True)
    out_key_path.write_text(
        json.dumps({"schema_version": 1, "seed": seed, "splits": splits, "packets": key_map}, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "benchmark": "calibrate-judge-export",
        "splits": splits,
        "pairs_exported": len(rows),
        "packets_written": len(packets),
        "out_pairs": str(out_pairs_path),
        "out_key": str(out_key_path),
    }


def run_calibrate_judge(
    verdicts_path: Path,
    dataset_path: Path,
    splits: list[str],
    key_path: Path | None = None,
) -> dict[str, Any]:
    pref_rows = {
        row["id"]: row
        for row in load_jsonl(dataset_path)
        if row.get("split") in splits
    }
    verdicts = load_jsonl(verdicts_path)
    key_packets = (
        json.loads(key_path.read_text(encoding="utf-8"))["packets"]
        if key_path is not None
        else None
    )

    consensus_gold: list[str] = []
    consensus_pred: list[str] = []
    consensus_by_pair: dict[str, list[str]] = defaultdict(list)
    subjective_choices: Counter[str] = Counter()
    len_deltas: list[float] = []
    raw_slot_choices: list[float] = []
    failure_mode_hits: Counter[str] = Counter()
    failure_mode_totals: Counter[str] = Counter()
    consensus_misses: list[dict[str, Any]] = []

    for row in verdicts:
        winner = str(row.get("winner", "tie")).strip().upper()
        if key_packets is not None:
            pid = row.get("pair_id")
            if pid not in key_packets:
                continue
            meta = key_packets[pid]
            if meta["pref_id"] not in pref_rows:
                continue
            pref_id = meta["pref_id"]
            agreement = meta["agreement"]
            expected_slot = meta["expected_slot"]
            slot_a_role = meta["slot_a_role"]
            words_a = meta["words_a"]
            words_b = meta["words_b"]
            failure_mode = meta.get("failure_mode", "unknown")
        else:
            pref_id = row.get("pair_id")
            if pref_id not in pref_rows:
                continue
            pref = pref_rows[pref_id]
            agreement = pref.get("agreement", "consensus")
            order = str(row.get("presented_order", "preferred_first"))
            slot_a_role = "preferred" if order == "preferred_first" else "rejected"
            expected_slot = "A" if slot_a_role == "preferred" else "B"
            words_a = len(pref["preferred"].split()) if slot_a_role == "preferred" else len(pref["rejected"].split())
            words_b = len(pref["rejected"].split()) if slot_a_role == "preferred" else len(pref["preferred"].split())
            failure_mode = pref.get("rejected_failure_mode", "unknown")

        choice_num = 1.0 if winner == "A" else (-1.0 if winner == "B" else 0.0)
        len_deltas.append(float(words_a - words_b))
        raw_slot_choices.append(choice_num)

        if winner == "A":
            chosen_role = slot_a_role
        elif winner == "B":
            chosen_role = "rejected" if slot_a_role == "preferred" else "preferred"
        else:
            chosen_role = "tie"

        if agreement == "subjective_split":
            subjective_choices[chosen_role] += 1
        else:
            consensus_gold.append(expected_slot)
            consensus_pred.append(winner if winner in {"A", "B", "TIE"} else "TIE")
            consensus_by_pair[pref_id].append(chosen_role)
            failure_mode_totals[failure_mode] += 1
            if chosen_role == "preferred":
                failure_mode_hits[failure_mode] += 1
            else:
                consensus_misses.append(
                    {
                        "pref_id": pref_id,
                        "chosen_role": chosen_role,
                        "failure_mode": failure_mode,
                        "rationale": row.get("rationale"),
                    }
                )

    consensus_total = len(consensus_gold)
    consensus_correct = sum(1 for g, p in zip(consensus_gold, consensus_pred) if g == p)
    kappa = round(cohens_kappa(consensus_gold, consensus_pred), 4) if consensus_total else 0.0
    accuracy = round(safe_div(consensus_correct, consensus_total), 4)

    paired_consensus = 0
    hard_flips = 0
    debiased_correct = 0
    for _, roles in consensus_by_pair.items():
        if len(roles) >= 2:
            paired_consensus += 1
            if roles[0] != roles[1] and roles[0] != "tie" and roles[1] != "tie":
                hard_flips += 1
            elif roles[0] == "preferred" and roles[1] == "preferred":
                debiased_correct += 1

    flip_rate = round(safe_div(hard_flips, paired_consensus), 4)
    calibration_passed = kappa >= 0.70 and accuracy >= 0.85 and flip_rate <= 0.10
    return {
        "benchmark": "calibrate-judge",
        "splits": splits,
        "calibration_status": "pass" if calibration_passed else "review",
        "consensus_judgments": consensus_total,
        "consensus_accuracy": accuracy,
        "cohens_kappa": kappa,
        "paired_consensus_items": paired_consensus,
        "debiased_consensus_accuracy": round(safe_div(debiased_correct, paired_consensus), 4) if paired_consensus else accuracy,
        "position_swap_flip_rate": flip_rate,
        "verbosity_bias_pearson_r": round(pearson_r(len_deltas, raw_slot_choices), 4),
        "subjective_split_judgments": dict(subjective_choices),
        "per_failure_mode_accuracy": {
            mode: round(safe_div(failure_mode_hits[mode], total), 4)
            for mode, total in sorted(failure_mode_totals.items())
        },
        "consensus_misses": consensus_misses,
    }


def format_calibration_markdown(report: dict[str, Any]) -> str:
    lines = [
        "### Judge Calibration Report",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Consensus Judgments | {report['consensus_judgments']} |",
        f"| Consensus Accuracy | {report['consensus_accuracy']:.4f} |",
        f"| Cohen's Kappa | {report['cohens_kappa']:.4f} |",
        f"| Debiased Consensus Accuracy | {report['debiased_consensus_accuracy']:.4f} |",
        f"| Position-Swap Flip Rate | {report['position_swap_flip_rate']:.4f} |",
        f"| Verbosity-Bias Pearson r | {report['verbosity_bias_pearson_r']:.4f} |",
        f"| Subjective-Split Distribution | `{report['subjective_split_judgments']}` |",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand 8: run-provider (stdlib multi-provider API adapters)
# ---------------------------------------------------------------------------
PROVIDER_ENV_VARS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


class ProviderConfigError(RuntimeError):
    """Raised cleanly when a required API key or parameter is missing."""


def call_provider_api(
    provider: str,
    model: str,
    prompt: str,
    system_prompt: str = "",
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    if provider not in PROVIDER_ENV_VARS:
        raise ProviderConfigError(f"Unsupported provider: {provider}")
    anthropic = provider == "anthropic"
    if max_tokens is None:
        # Current Claude models always think, and thinking counts toward max_tokens.
        max_tokens = 16000 if anthropic else 1024
    if timeout is None:
        # A non-streaming reply with room for 16000 tokens can take minutes.
        timeout = 600 if anthropic else 60
    env_var = PROVIDER_ENV_VARS[provider]
    api_key = os.environ.get(env_var, "").strip()
    if dry_run:
        return {
            "provider": provider,
            "model": model,
            "env_var": env_var,
            "api_key_present": bool(api_key),
            "dry_run": True,
            "text": "",
        }
    if not api_key:
        raise ProviderConfigError(
            f"Missing {env_var} environment variable for provider '{provider}'. "
            f"Export {env_var} before invoking run-provider."
        )

    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        body = {
            "model": model,
            "messages": messages,
            "temperature": 0.2 if temperature is None else temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        body = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        # Sent only when asked for: current Claude models reject sampling parameters with a 400,
        # while older ones such as Sonnet 4.6 still accept them.
        if temperature is not None:
            body["temperature"] = temperature
        if system_prompt:
            body["system"] = system_prompt
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2 if temperature is None else temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        headers = {"Content-Type": "application/json"}

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"{provider} HTTP {exc.code}: {err_body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"{provider} network error: {exc.reason}") from exc

    if provider == "openai":
        text = payload["choices"][0]["message"]["content"]
    elif provider == "anthropic":
        blocks = payload.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    else:
        parts = payload["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts)

    return {"provider": provider, "model": model, "text": text, "usage": payload.get("usage")}


def emit_report(report: dict[str, Any], markdown_text: str, fmt: str, out_path: str | None) -> None:
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if fmt == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif fmt == "markdown":
        print(markdown_text)
    else:
        print(markdown_text)
        print("\n--- JSON ---\n")
        print(json.dumps(report, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Nuko Nova Unslop evaluation and calibration harness.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint-bench", help="Benchmark unslop_lint.py against lint_corpus.jsonl + repo docs.")
    p_lint.add_argument("--script-dir", default=str(DEFAULT_SCRIPT_DIR))
    p_lint.add_argument("--dataset", default=str(DEFAULT_DATASET_DIR / "lint_corpus.jsonl"))
    p_lint.add_argument("--splits", default="dev,val")
    p_lint.add_argument("--allow-holdout", action="store_true")
    p_lint.add_argument("--profile", choices=("balanced", "strict", "nuko-nova"), default=None)
    p_lint.add_argument("--repo-root", default=str(REPO_ROOT))
    p_lint.add_argument("--skip-repo-docs", action="store_true")
    p_lint.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_lint.add_argument("--out", default=None)

    p_pres = sub.add_parser("preservation-bench", help="Benchmark preservation_guard.py against preservation_corpus.jsonl.")
    p_pres.add_argument("--script-dir", default=str(DEFAULT_SCRIPT_DIR))
    p_pres.add_argument("--dataset", default=str(DEFAULT_DATASET_DIR / "preservation_corpus.jsonl"))
    p_pres.add_argument("--splits", default="dev,val")
    p_pres.add_argument("--allow-holdout", action="store_true")
    p_pres.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_pres.add_argument("--out", default=None)

    p_tok = sub.add_parser("token-budget", help="Measure shipped skill word/byte/token counts and J_tok.")
    p_tok.add_argument("--root", default=str(REPO_ROOT))
    p_tok.add_argument("--budget", type=float, default=DEFAULT_TOKEN_BUDGET)
    p_tok.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_tok.add_argument("--out", default=None)

    p_beh = sub.add_parser("score-behavioral", help="Score generated arm responses with deterministic hard gates.")
    p_beh.add_argument("--responses", required=True)
    p_beh.add_argument("--tasks", default=str(DEFAULT_DATASET_DIR / "behavioral_tasks.jsonl"))
    p_beh.add_argument("--splits", default="dev,val")
    p_beh.add_argument("--allow-holdout", action="store_true")
    p_beh.add_argument("--script-dir", default=str(DEFAULT_SCRIPT_DIR))
    p_beh.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_beh.add_argument("--out", default=None)

    p_exp = sub.add_parser("export-blind-pairs", help="Export anonymized A/B + B/A position-swapped blind judging packets.")
    p_exp.add_argument("--arm-a", required=True)
    p_exp.add_argument("--arm-b", required=True)
    p_exp.add_argument("--tasks", default=str(DEFAULT_DATASET_DIR / "behavioral_tasks.jsonl"))
    p_exp.add_argument("--splits", default="dev,val")
    p_exp.add_argument("--allow-holdout", action="store_true")
    p_exp.add_argument("--seed", type=int, default=42)
    p_exp.add_argument("--out-pairs", default="blind_pairs.jsonl")
    p_exp.add_argument("--out-key", default="blind_key.json")

    p_sc = sub.add_parser("score-blind-verdicts", help="Score blind A/B + B/A judge verdicts with debiasing and bootstrap CIs.")
    p_sc.add_argument("--verdicts", required=True)
    p_sc.add_argument("--key", required=True)
    p_sc.add_argument("--behavioral-a", default=None)
    p_sc.add_argument("--behavioral-b", default=None)
    p_sc.add_argument("--token-a", default=None)
    p_sc.add_argument("--token-b", default=None)
    p_sc.add_argument("--bootstrap", type=int, default=500)
    p_sc.add_argument("--seed", type=int, default=42)
    p_sc.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_sc.add_argument("--out", default=None)

    p_cal = sub.add_parser("calibrate-judge", help="Calibrate blind judge verdicts against preference_pairs.jsonl.")
    p_cal.add_argument("--verdicts", default=None)
    p_cal.add_argument("--key", default=None)
    p_cal.add_argument("--export-packets", default=None)
    p_cal.add_argument("--out-key", default="calibration_key.json")
    p_cal.add_argument("--dataset", default=str(DEFAULT_DATASET_DIR / "preference_pairs.jsonl"))
    p_cal.add_argument("--splits", default="dev,val")
    p_cal.add_argument("--allow-holdout", action="store_true")
    p_cal.add_argument("--seed", type=int, default=42)
    p_cal.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    p_cal.add_argument("--out", default=None)

    p_prov = sub.add_parser("run-provider", help="Run prompts through pluggable stdlib OpenAI/Anthropic/Gemini adapters.")
    p_prov.add_argument("--provider", choices=sorted(PROVIDER_ENV_VARS), required=True)
    p_prov.add_argument("--model", required=True)
    p_prov.add_argument("--prompt", default=None)
    p_prov.add_argument("--input-jsonl", default=None)
    p_prov.add_argument("--system-file", default=None)
    p_prov.add_argument("--arm", default="candidate")
    p_prov.add_argument("--out-jsonl", default=None)
    p_prov.add_argument(
        "--temperature",
        type=float,
        default=None,
        help="default: 0.2, except anthropic, where it is sent only when given",
    )
    p_prov.add_argument(
        "--max-tokens", type=int, default=None, help="default: 16000 for anthropic, else 1024"
    )
    p_prov.add_argument(
        "--timeout", type=int, default=None, help="seconds; default: 600 for anthropic, else 60"
    )
    p_prov.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "lint-bench":
            splits = parse_splits(args.splits, args.allow_holdout)
            report = run_lint_bench(
                Path(args.script_dir),
                Path(args.dataset),
                splits,
                profile_override=args.profile,
                repo_root=Path(args.repo_root),
                skip_repo_docs=args.skip_repo_docs,
            )
            emit_report(report, format_lint_markdown(report), args.format, args.out)
            return 0

        if args.command == "preservation-bench":
            splits = parse_splits(args.splits, args.allow_holdout)
            report = run_preservation_bench(Path(args.script_dir), Path(args.dataset), splits)
            emit_report(report, format_preservation_markdown(report), args.format, args.out)
            return 0

        if args.command == "token-budget":
            report = run_token_budget(Path(args.root), budget=args.budget)
            emit_report(report, format_token_markdown(report), args.format, args.out)
            return 0

        if args.command == "score-behavioral":
            splits = parse_splits(args.splits, args.allow_holdout)
            report = run_score_behavioral(
                Path(args.responses),
                Path(args.tasks),
                splits,
                Path(args.script_dir),
            )
            emit_report(report, format_behavioral_markdown(report), args.format, args.out)
            return 0

        if args.command == "export-blind-pairs":
            splits = parse_splits(args.splits, args.allow_holdout)
            report = run_export_blind_pairs(
                Path(args.arm_a),
                Path(args.arm_b),
                Path(args.tasks),
                splits,
                args.seed,
                Path(args.out_pairs),
                Path(args.out_key),
            )
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0

        if args.command == "score-blind-verdicts":
            report = run_score_blind_verdicts(
                Path(args.verdicts),
                Path(args.key),
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
                behavioral_a=args.behavioral_a,
                behavioral_b=args.behavioral_b,
                token_a=args.token_a,
                token_b=args.token_b,
            )
            emit_report(report, format_blind_verdicts_markdown(report), args.format, args.out)
            return 0

        if args.command == "calibrate-judge":
            splits = parse_splits(args.splits, args.allow_holdout)
            if args.export_packets:
                report = export_calibration_packets(
                    Path(args.dataset),
                    splits,
                    args.seed,
                    Path(args.export_packets),
                    Path(args.out_key),
                )
                print(json.dumps(report, indent=2, ensure_ascii=False))
                return 0
            if not args.verdicts:
                parser.error("calibrate-judge requires --verdicts or --export-packets")
            report = run_calibrate_judge(
                Path(args.verdicts),
                Path(args.dataset),
                splits,
                key_path=Path(args.key) if args.key else None,
            )
            emit_report(report, format_calibration_markdown(report), args.format, args.out)
            return 0

        if args.command == "run-provider":
            system_text = Path(args.system_file).read_text(encoding="utf-8") if args.system_file else ""
            if args.input_jsonl:
                inputs = load_jsonl(Path(args.input_jsonl))
                results = []
                for row in inputs:
                    prompt_text = row["prompt"]
                    if row.get("source_text"):
                        prompt_text = f"{prompt_text}\n\nSource text:\n{row['source_text']}"
                    res = call_provider_api(
                        args.provider,
                        args.model,
                        prompt_text,
                        system_prompt=system_text,
                        temperature=args.temperature,
                        max_tokens=args.max_tokens,
                        timeout=args.timeout,
                        dry_run=args.dry_run,
                    )
                    results.append(
                        {
                            "task_id": row.get("id") or row.get("task_id"),
                            "arm": args.arm,
                            "provider": args.provider,
                            "model": args.model,
                            "response": res["text"],
                        }
                    )
                if args.out_jsonl:
                    write_jsonl(Path(args.out_jsonl), results)
                print(json.dumps({"count": len(results), "dry_run": args.dry_run}, indent=2))
                return 0
            prompt_text = args.prompt or ""
            res = call_provider_api(
                args.provider,
                args.model,
                prompt_text,
                system_prompt=system_text,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
                dry_run=args.dry_run,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
    except HoldoutGuardError as exc:
        print(f"HOLDOUT GUARD: {exc}", file=sys.stderr)
        return 2
    except ProviderConfigError as exc:
        print(f"PROVIDER CONFIG: {exc}", file=sys.stderr)
        return 2
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
