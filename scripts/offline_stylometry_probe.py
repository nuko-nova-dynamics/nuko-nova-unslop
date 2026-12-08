#!/usr/bin/env python3
"""Offline-only pure-stdlib stylometry & char n-gram editorial-state probe.

Trains a sparse L2-regularized multinomial logistic regression model (SGD with
cosine learning-rate decay and L2 regularization, deterministic seed) strictly
on the `dev` split of evals/dataset/v1/lint_corpus.jsonl to predict editorial
writing-state quality classes (`clean`, `slop`, `anti_slop_slop`), then compares
validation performance side-by-side against `unslop_lint.py`.

This is strictly an offline research and feature-discovery experiment for
editorial writing quality (never shipped at runtime and never used for
authorship attribution).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import eval_harness  # noqa: E402


REPO_ROOT = SCRIPT_DIR.parent
DEFAULT_DATASET = REPO_ROOT / "evals" / "dataset" / "v1" / "lint_corpus.jsonl"
DEFAULT_SCRIPT_DIR = REPO_ROOT / "skills" / "nuko-nova-unslop" / "scripts"
CLASSES = ("clean", "slop", "anti_slop_slop")

WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9'’-]+")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÜÑ0-9\"'«¿¡])|\n{2,}")
PUNCT_RE = re.compile(r"[,;:()]")
EXCL_Q_RE = re.compile(r"[!?]")

FUNCTION_WORDS = frozenset(
    {
        # English closed-class function words
        "the", "a", "an", "and", "or", "but", "if", "while", "because", "although",
        "in", "on", "at", "to", "for", "of", "with", "by", "from", "about", "as",
        "into", "through", "during", "before", "after", "above", "below", "between",
        "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
        "do", "does", "did", "will", "would", "shall", "should", "can", "could",
        "may", "might", "must", "that", "this", "these", "those", "it", "its",
        "we", "you", "they", "he", "she", "i", "our", "your", "their", "not", "no",
        # Spanish closed-class function words
        "el", "la", "los", "las", "un", "una", "unos", "unas", "y", "o", "pero",
        "sino", "si", "aunque", "porque", "en", "de", "del", "al", "con", "por",
        "para", "sin", "sobre", "entre", "hasta", "desde", "que", "es", "son",
        "fue", "ser", "está", "están", "su", "sus", "tu", "tus", "mi", "mis",
        "este", "esta", "estos", "estas", "se", "lo", "le", "les",
    }
)

STYLOMETRIC_NAMES = (
    "stylo:word_count_log",
    "stylo:mean_word_len",
    "stylo:sentence_count_log",
    "stylo:mean_sentence_len",
    "stylo:sentence_cv",
    "stylo:sentence_rmssd_norm",
    "stylo:short_sentence_ratio",
    "stylo:very_short_sentence_ratio",
    "stylo:max_staccato_run",
    "stylo:paragraph_uniformity_cv",
    "stylo:opener_repetition_rate",
    "stylo:em_dash_per_100w",
    "stylo:punct_density_per_100w",
    "stylo:excl_quest_per_100w",
    "stylo:function_word_ratio",
    "stylo:local_ttr",
)


def extract_stylometric_features(text: str) -> dict[str, float]:
    """Compute 16 dependency-free stylometric and structural features."""
    cleaned = text.replace("\r\n", "\n").strip()
    words = WORD_RE.findall(cleaned)
    n_words = max(1, len(words))
    lower_words = [w.lower().strip("'’-") for w in words if w.strip("'’-")]

    # Sentence segmentation
    raw_sents = [s.strip() for s in SENT_SPLIT_RE.split(cleaned) if s.strip()]
    sent_word_lists = [WORD_RE.findall(s) for s in raw_sents]
    sent_word_lists = [sw for sw in sent_word_lists if sw]
    if not sent_word_lists:
        sent_word_lists = [words or ["_"]]
    sent_lens = [len(sw) for sw in sent_word_lists]
    n_sents = len(sent_lens)
    mean_sl = sum(sent_lens) / n_sents

    if n_sents >= 2 and mean_sl > 0:
        var_sl = sum((x - mean_sl) ** 2 for x in sent_lens) / n_sents
        sent_cv = math.sqrt(var_sl) / mean_sl
        mad_succ = sum(abs(sent_lens[i + 1] - sent_lens[i]) for i in range(n_sents - 1)) / (n_sents - 1)
        sent_rmssd_norm = mad_succ / mean_sl
    else:
        sent_cv = 0.5
        sent_rmssd_norm = 0.5

    short_ratio = sum(1 for x in sent_lens if x <= 6) / n_sents
    very_short_ratio = sum(1 for x in sent_lens if x <= 4) / n_sents

    max_run = 0
    cur_run = 0
    for length in sent_lens:
        if length <= 5:
            cur_run += 1
            if cur_run > max_run:
                max_run = cur_run
        else:
            cur_run = 0

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    para_lens = [len(WORD_RE.findall(p)) for p in paragraphs if WORD_RE.findall(p)]
    if len(para_lens) >= 2:
        p_mean = sum(para_lens) / len(para_lens)
        p_var = sum((x - p_mean) ** 2 for x in para_lens) / len(para_lens)
        para_cv = math.sqrt(p_var) / p_mean if p_mean > 0 else 0.0
    else:
        para_cv = 0.0

    openers = [sw[0].lower() for sw in sent_word_lists if sw]
    if len(openers) >= 2:
        repeats = sum(1 for i in range(len(openers) - 1) if openers[i] == openers[i + 1])
        opener_rep = repeats / (len(openers) - 1)
    else:
        opener_rep = 0.0

    em_dashes = cleaned.count("—") + len(re.findall(r"(?<=\S)\s--\s(?=\S)", cleaned))
    punct_count = len(PUNCT_RE.findall(cleaned))
    excl_q_count = len(EXCL_Q_RE.findall(cleaned))
    fn_ratio = sum(1 for w in lower_words if w in FUNCTION_WORDS) / max(1, len(lower_words))

    window = 25
    if len(lower_words) <= window:
        local_ttr = len(set(lower_words)) / max(1, len(lower_words))
    else:
        ttrs = [
            len(set(lower_words[i : i + window])) / window
            for i in range(0, len(lower_words) - window + 1, 5)
        ]
        local_ttr = sum(ttrs) / len(ttrs)

    mean_word_len = sum(len(w) for w in lower_words) / max(1, len(lower_words))

    return {
        "stylo:word_count_log": math.log1p(n_words),
        "stylo:mean_word_len": mean_word_len,
        "stylo:sentence_count_log": math.log1p(n_sents),
        "stylo:mean_sentence_len": mean_sl,
        "stylo:sentence_cv": sent_cv,
        "stylo:sentence_rmssd_norm": sent_rmssd_norm,
        "stylo:short_sentence_ratio": short_ratio,
        "stylo:very_short_sentence_ratio": very_short_ratio,
        "stylo:max_staccato_run": float(max_run),
        "stylo:paragraph_uniformity_cv": para_cv,
        "stylo:opener_repetition_rate": opener_rep,
        "stylo:em_dash_per_100w": (em_dashes * 100.0) / n_words,
        "stylo:punct_density_per_100w": (punct_count * 100.0) / n_words,
        "stylo:excl_quest_per_100w": (excl_q_count * 100.0) / n_words,
        "stylo:function_word_ratio": fn_ratio,
        "stylo:local_ttr": local_ttr,
    }


def extract_char_ngrams(text: str, n_min: int = 3, n_max: int = 5) -> Counter[str]:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    padded = f" {norm} "
    counts: Counter[str] = Counter()
    length = len(padded)
    for n in range(n_min, n_max + 1):
        for i in range(max(0, length - n + 1)):
            counts[f"ng{n}:{padded[i : i + n]}"] += 1
    return counts


class SparseMultinomialProbe:
    """Pure-stdlib L2-regularized multinomial logistic regression via cosine SGD."""

    def __init__(
        self,
        classes: tuple[str, ...] = CLASSES,
        min_df: int = 2,
        epochs: int = 60,
        lr_init: float = 0.25,
        l2_decay: float = 1e-3,
        seed: int = 42,
    ) -> None:
        self.classes = classes
        self.class_to_idx = {c: i for i, c in enumerate(classes)}
        self.min_df = min_df
        self.epochs = epochs
        self.lr_init = lr_init
        self.l2_decay = l2_decay
        self.seed = seed

        self.idf: dict[str, float] = {}
        self.stylo_mean: dict[str, float] = {}
        self.stylo_std: dict[str, float] = {}
        self.weights: list[dict[str, float]] = [{} for _ in classes]
        self.bias: list[float] = [0.0 for _ in classes]

    def _featurize(self, text: str) -> dict[str, float]:
        # Sparse L2-normalized char 3-5-gram TF-IDF
        ng_counts = extract_char_ngrams(text)
        ng_vec: dict[str, float] = {}
        for feat, cnt in ng_counts.items():
            idf = self.idf.get(feat)
            if idf is not None:
                ng_vec[feat] = (1.0 + math.log(cnt)) * idf
        norm = math.sqrt(sum(v * v for v in ng_vec.values()))
        if norm > 0:
            scale = 1.0 / norm
            ng_vec = {k: v * scale for k, v in ng_vec.items()}

        # Standardized 16 stylometric features (weighted gently alongside char n-grams)
        raw_stylo = extract_stylometric_features(text)
        for name in STYLOMETRIC_NAMES:
            std = self.stylo_std.get(name, 1.0)
            z = (raw_stylo[name] - self.stylo_mean.get(name, 0.0)) / std
            ng_vec[name] = max(-4.0, min(4.0, z)) * 0.35
        return ng_vec

    def fit(self, rows: list[dict[str, Any]]) -> None:
        n_docs = len(rows)
        if n_docs == 0:
            raise ValueError("Cannot train probe on empty dev set.")

        df: Counter[str] = Counter()
        stylo_vals: dict[str, list[float]] = {name: [] for name in STYLOMETRIC_NAMES}
        for row in rows:
            for feat in extract_char_ngrams(row["text"]):
                df[feat] += 1
            st = extract_stylometric_features(row["text"])
            for name in STYLOMETRIC_NAMES:
                stylo_vals[name].append(st[name])

        self.idf = {
            feat: math.log((1.0 + n_docs) / (1.0 + count)) + 1.0
            for feat, count in df.items()
            if count >= self.min_df
        }
        for name, vals in stylo_vals.items():
            mean = statistics.mean(vals)
            std = statistics.pstdev(vals)
            self.stylo_mean[name] = mean
            self.stylo_std[name] = std if std > 1e-6 else 1.0

        features = [self._featurize(row["text"]) for row in rows]
        labels = [self.class_to_idx[row["label"]] for row in rows]

        # Inverse-frequency class weighting balances clean / slop / anti_slop_slop.
        label_counts = Counter(labels)
        n_classes = len(self.classes)
        class_weight = {
            c: n_docs / (n_classes * max(1, label_counts[c]))
            for c in range(n_classes)
        }

        self.weights = [{} for _ in self.classes]
        self.bias = [0.0 for _ in self.classes]
        rng = random.Random(self.seed)
        indices = list(range(n_docs))

        for epoch in range(self.epochs):
            # Cosine learning-rate schedule
            lr = 0.5 * self.lr_init * (1.0 + math.cos(math.pi * epoch / max(1, self.epochs)))
            lr = max(lr, self.lr_init * 0.02)
            rng.shuffle(indices)

            for idx in indices:
                x = features[idx]
                y = labels[idx]
                cw = class_weight[y]
                probs = self._softmax_vec(x)

                # L2 decay on active features + softmax gradient step
                for c in range(n_classes):
                    grad = (probs[c] - (1.0 if c == y else 0.0)) * cw
                    self.bias[c] -= lr * grad
                    w_c = self.weights[c]
                    for feat, val in x.items():
                        prev = w_c.get(feat, 0.0)
                        w_c[feat] = prev - lr * (grad * val + self.l2_decay * prev)

    def _softmax_vec(self, x: dict[str, float]) -> list[float]:
        logits = [
            self.bias[c] + sum(self.weights[c].get(f, 0.0) * v for f, v in x.items())
            for c in range(len(self.classes))
        ]
        m = max(logits)
        exps = [math.exp(z - m) for z in logits]
        s = sum(exps)
        return [e / s for e in exps]

    def predict_proba(self, text: str) -> dict[str, float]:
        probs = self._softmax_vec(self._featurize(text))
        return {c: round(probs[i], 4) for i, c in enumerate(self.classes)}

    def predict(self, text: str) -> str:
        probs = self._softmax_vec(self._featurize(text))
        best_idx = max(range(len(self.classes)), key=lambda i: probs[i])
        return self.classes[best_idx]

    def top_features(self, top_k: int = 8) -> dict[str, list[dict[str, Any]]]:
        summary: dict[str, list[dict[str, Any]]] = {}
        for idx, cls_name in enumerate(self.classes):
            ranked = sorted(self.weights[idx].items(), key=lambda kv: kv[1], reverse=True)[:top_k]
            summary[cls_name] = [{"feature": feat, "weight": round(val, 4)} for feat, val in ranked]
        return summary


def macro_f1(y_true: list[str], y_pred: list[str], labels: tuple[str, ...] = CLASSES) -> dict[str, Any]:
    per_class: dict[str, dict[str, float]] = {}
    f1s: list[float] = []
    for cls in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p != cls)
        prf = eval_harness.compute_prf(tp, fp, fn)
        per_class[cls] = prf
        f1s.append(prf["f1"])
    return {
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        "accuracy": round(eval_harness.safe_div(sum(1 for t, p in zip(y_true, y_pred) if t == p), len(y_true)), 4),
        "per_class": per_class,
    }


def evaluate_probe_vs_linter(
    dataset_path: Path = DEFAULT_DATASET,
    script_dir: Path = DEFAULT_SCRIPT_DIR,
    eval_split: str = "val",
    allow_holdout: bool = False,
    epochs: int = 60,
    lr_init: float = 0.25,
    l2_decay: float = 1e-3,
    seed: int = 42,
) -> dict[str, Any]:
    if eval_split == "holdout" and not allow_holdout:
        raise eval_harness.HoldoutGuardError(
            "Refusing to evaluate offline probe on 'holdout' without --allow-holdout."
        )
    if eval_split not in {"val", "holdout"}:
        raise ValueError("eval_split must be 'val' or 'holdout' (never evaluate on training split 'dev').")

    all_rows = eval_harness.load_jsonl(dataset_path)
    dev_rows = [r for r in all_rows if r.get("split") == "dev"]
    eval_rows = [r for r in all_rows if r.get("split") == eval_split]

    probe = SparseMultinomialProbe(epochs=epochs, lr_init=lr_init, l2_decay=l2_decay, seed=seed)
    probe.fit(dev_rows)

    linter = eval_harness.load_skill_module(script_dir, "unslop_lint")

    y_true = [r["label"] for r in eval_rows]
    probe_preds = [probe.predict(r["text"]) for r in eval_rows]
    probe_3cls = macro_f1(y_true, probe_preds)

    # Binary editorial-defect comparison: clean (negative) vs non-clean (slop or anti_slop_slop)
    def binary_metrics(is_flagged_fn) -> dict[str, Any]:
        tp = fp = tn = fn = 0
        clean_total = clean_flagged = 0
        ell_total = ell_flagged = 0
        for row, flagged in zip(eval_rows, is_flagged_fn):
            expected_pos = row["label"] != "clean"
            if expected_pos and flagged:
                tp += 1
            elif not expected_pos and flagged:
                fp += 1
            elif not expected_pos and not flagged:
                tn += 1
            else:
                fn += 1
            if row["label"] == "clean":
                clean_total += 1
                if flagged:
                    clean_flagged += 1
                if row.get("is_ell"):
                    ell_total += 1
                    if flagged:
                        ell_flagged += 1
        prf = eval_harness.compute_prf(tp, fp, fn)
        return {
            "precision": prf["precision"],
            "recall": prf["recall"],
            "f1": prf["f1"],
            "clean_fpr": round(eval_harness.safe_div(clean_flagged, clean_total), 4),
            "clean_flagged": f"{clean_flagged}/{clean_total}",
            "ell_fpr": round(eval_harness.safe_div(ell_flagged, ell_total), 4),
            "ell_flagged": f"{ell_flagged}/{ell_total}",
        }

    probe_binary = binary_metrics([pred != "clean" for pred in probe_preds])
    linter_flags = [bool(linter.lint_text(r["text"], r.get("profile", "balanced"))) for r in eval_rows]
    linter_binary = binary_metrics(linter_flags)

    return {
        "benchmark": "offline-stylometry-probe",
        "train_split": "dev",
        "train_cases": len(dev_rows),
        "eval_split": eval_split,
        "eval_cases": len(eval_rows),
        "vocab_char_ngrams": len(probe.idf),
        "stylometric_features": len(STYLOMETRIC_NAMES),
        "probe_3class": probe_3cls,
        "side_by_side_binary_non_clean": {
            "offline_probe": probe_binary,
            "unslop_lint": linter_binary,
        },
        "top_informative_features": probe.top_features(top_k=8),
    }


def format_probe_markdown(report: dict[str, Any]) -> str:
    pb = report["side_by_side_binary_non_clean"]["offline_probe"]
    lb = report["side_by_side_binary_non_clean"]["unslop_lint"]
    p3 = report["probe_3class"]
    lines = [
        f"### Offline Stylometry Probe vs. `unslop_lint.py` (train=`dev` [{report['train_cases']}], eval=`{report['eval_split']}` [{report['eval_cases']}])",
        "",
        "| System | Binary Precision | Binary Recall | Binary F1 | Clean FPR | ELL FPR |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        f"| Offline Linear Probe (char 3-5g + 16 stylo) | {pb['precision']:.4f} | {pb['recall']:.4f} | {pb['f1']:.4f} | {pb['clean_fpr']:.4f} ({pb['clean_flagged']}) | {pb['ell_fpr']:.4f} ({pb['ell_flagged']}) |",
        f"| `unslop_lint.py` (deterministic rules) | {lb['precision']:.4f} | {lb['recall']:.4f} | {lb['f1']:.4f} | {lb['clean_fpr']:.4f} ({lb['clean_flagged']}) | {lb['ell_fpr']:.4f} ({lb['ell_flagged']}) |",
        "",
        f"- Probe 3-class (`clean` / `slop` / `anti_slop_slop`) Macro-F1: **{p3['macro_f1']:.4f}** (Accuracy: {p3['accuracy']:.4f})",
        f"- Active sparse features: **{report['vocab_char_ngrams']}** char 3-5-grams + **{report['stylometric_features']}** stylometric features",
        "",
        "#### Top Informative Features by Editorial Writing-State Class",
    ]
    for cls_name, feats in report["top_informative_features"].items():
        top_str = ", ".join(f"`{item['feature']}` ({item['weight']:+.2f})" for item in feats[:6])
        lines.append(f"- **`{cls_name}`:** {top_str}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline pure-stdlib stylometry probe vs unslop_lint.py.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--script-dir", default=str(DEFAULT_SCRIPT_DIR))
    parser.add_argument("--eval-split", choices=("val", "holdout"), default="val")
    parser.add_argument("--allow-holdout", action="store_true")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--lr", type=float, default=0.25)
    parser.add_argument("--l2", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--format", choices=("markdown", "json", "both"), default="markdown")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    try:
        report = evaluate_probe_vs_linter(
            dataset_path=Path(args.dataset),
            script_dir=Path(args.script_dir),
            eval_split=args.eval_split,
            allow_holdout=args.allow_holdout,
            epochs=args.epochs,
            lr_init=args.lr,
            l2_decay=args.l2,
            seed=args.seed,
        )
    except eval_harness.HoldoutGuardError as exc:
        print(f"HOLDOUT GUARD: {exc}", file=sys.stderr)
        return 2
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    eval_harness.emit_report(report, format_probe_markdown(report), args.format, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
