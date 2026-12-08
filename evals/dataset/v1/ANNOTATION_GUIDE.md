# Evaluation Dataset v1: Annotation Guide

This guide governs dataset construction, annotation standards, inter-rater agreement, and split isolation for `evals/dataset/v1/`. All items are originally authored synthetic fixtures designed for clean-room evaluation of Nuko Nova Unslop across English, Spanish, and multilingual registers without redistributing copyrighted or proprietary prose.

## 1. Dataset Inventory

| File | Cases | Splits (`dev` / `val` / `holdout`) | Primary Evaluation Role |
| --- | ---: | --- | --- |
| `lint_corpus.jsonl` | 96 | 48 / 24 / 24 | Deterministic writing-signal precision, recall, clean FPR, ELL FPR, Markdown boundaries, and offline stylometry probe (`clean`, `slop`, `anti_slop_slop`). |
| `preservation_corpus.jsonl` | 44 | 20 / 12 / 12 | Semantic and surface preservation guard recall (24 subtle drift failures) vs. safe-edit false-positive rate (20 safe rewrites). |
| `preference_pairs.jsonl` | 36 | 18 / 10 / 8 | DPO-style preferred/rejected pairs for blind judge calibration (Cohen's kappa, position-swap flip rate, verbosity bias), including 4 explicit `subjective_split` pairs. |
| `behavioral_tasks.jsonl` | 24 | 10 / 8 / 6 | End-to-end drafting, rewriting, auditing, tightening, and Super Tighten tasks across 24 modes and registers with machine-checkable hard constraints and editorial rubrics. |

A separate sealed holdout file (`holdout_sealed.jsonl`, maintained independently outside this workflow) serves final release verification and is never accessed by optimization tooling.

## 2. Four-Objective Evaluation Rubric

Every candidate skill version is evaluated on a four-objective Pareto vector `(J_nat, J_fact, J_voice, J_tok)` in `[0, 1]^4`:

1. **`J_nat` (Naturalness and Anti-Slop Quality, higher is better):**
   - Rewards direct, grounded, genre-appropriate prose free of generation leaks, formulaic framing (`SlopShape` self-announcing templates, generic recaps, fake contrasts, promotional fog, Spanish AI calques), and **anti-slop-slop overcorrection** (staccato fragment runs, faux-conversational quirks, awkward thesaurus dodging).
   - Deterministic linter signals provide an advisory floor, never the whole score; blind position-debiased pairwise judging carries primary weight on editorial fluency.

2. **`J_fact` (Factual and Structural Preservation, HARD GATE `J_fact >= 0.98`):**
   - Outranks every stylistic preference (PROCTOR guardrail: deterministic preservation checks cannot be overridden by an LLM judge).
   - Verifies exact retention of numbers, negative numbers, units (`°C`/`°F`, SI, Spanish units), ranges with trailing units (`20-35%`), dates (EN + ES), times and time zones (`15:00 UTC`, `2 p.m.`), versions (`3.x`), URLs (including balanced parentheses), emails, CLI flags, technical identifiers (`snake_case`, `camelCase`, filenames), inline/fenced code, Markdown tables, direct quotes (straight, curly, guillemets `«...»`), negation polarity (EN + ES), modality/uncertainty (`may` vs. `will`, `likely`, numeric approximations), comparatives (`less than` vs. `more than`), and claim scope (`only`, `first`, `at the same time`, `solo`).
   - Any unauthorized factual invention, dropped caveat, or protected-span corruption fails the hard gate.

3. **`J_voice` (Author Voice Preservation and No-Op Restraint, higher is better):**
   - Rewards preserving an author's register, warmth, humor, directness, regional Spanish address (`tú`/`usted`/`vos`), and non-native (ELL) clarity without caricaturing rare quirks.
   - Penalizes **voice erasure** (flattening distinct human prose into sterile neutrality), **cold minimalism** (stripping ordinary courtesy from warm emails/DMs), **cringe overreach** (inventing anecdotes, fake intimacy, or folksy filler), and **unnecessary rewrites** on clean human prose (clean-human no-op retention).
   - For voice-sample tasks, respects the house zero-em-dash preference in mutable prose even if the reference sample contains an em dash, while keeping quoted em dashes untouched.

4. **`J_tok` (Token Efficiency and Progressive Disclosure, higher is better):**
   - Computed deterministically from shipped skill word counts (`est_tokens = round(words * 1.33)`):
     `J_tok = clip(1 - (T_always + 0.35 * T_routed) / T_budget, 0, 1)`
   - Prevents monotonic prompt bloat during recursive optimization.

## 3. Labeling Conventions

### 3.1 `lint_corpus.jsonl` Editorial Writing States
- `clean`: Grounded, natural human prose (including formal, academic, legal, casual/WhatsApp, warm email, creative, non-native ELL writers, Spanish formal/casual/technical, and Markdown/HTML/math boundary cases). Ground truth `expected_any_finding = false`.
- `slop`: Prose exhibiting verifiable generation leaks, formulaic rhetoric, promotional inflation, Spanish calques, uniform essay cadence, or self-announcing `SlopShape` structure. Ground truth `expected_any_finding = true`.
- `anti_slop_slop`: Over-edited prose damaged by naive anti-slop rewriting, such as choppy staccato fragments, performative faux-human quirks, sterile primer choppiness, or awkward thesaurus dodging. Note that purely tonal cold minimalism may legitimately have `expected_any_finding = false` for deterministic regex rules while still carrying label `anti_slop_slop` for the offline stylometry probe and behavioral/preference evaluation.

### 3.2 Protecting ELL / Non-Native Writers (`is_ell: true`)
Non-native English writers frequently use simpler repeated vocabulary, standard transition words, or literal phrasing. Clean ELL cases are explicitly tagged `is_ell: true` so `scripts/eval_harness.py` and `scripts/offline_stylometry_probe.py` separately track **ELL False-Positive Rate (ELL FPR)** and block rules that systematically penalize non-native writers.

### 3.3 Preserving Genuine Subjective Disagreements (`subjective_split`)
Following *Measuring AI "Slop" in Text* (`arXiv:2509.19163`) and *LiteraryTaste* (`arXiv:2511.09310`), editorial taste is not monolithic. In `preference_pairs.jsonl`:
- `"agreement": "consensus"` marks pairs with an objective editorial defect in `rejected` (factual/modality drift, slop cluster, voice erasure, staccato over-editing, Spanish calque, cold minimalism, unnecessary rewrite, or cringe overreach). Judge calibration computes Cohen's kappa and accuracy strictly on these consensus pairs.
- `"agreement": "subjective_split"` marks pairs where **both** `preferred` and `rejected` are factual, clear, and free of slop, differing only on legitimate stylistic preference (e.g., concise briskness vs. slightly warmer pacing, or crisp formality vs. light contractions). Each `subjective_split` pair documents both valid editorial rationales in `subjective_note`. Calibration reports judge split balance separately instead of forcing false consensus or treating valid disagreement as error.

## 4. Multi-Reviewer Agreement & Judge Calibration Protocol

Before using any LLM judge as an advisor in optimization:
1. Run `scripts/eval_harness.py calibrate-judge` over `preference_pairs.jsonl` (`dev,val` splits only) in **blind, A/B + B/A position-swapped** order.
2. Compute:
   - **Cohen's kappa (`kappa`)** on `consensus` pairs: `kappa = (p_o - p_e) / (1 - p_e)` comparing debiased judge verdicts against annotated labels. Target floor: `kappa >= 0.70` (substantial agreement) and accuracy `>= 85%`.
   - **Krippendorff's alpha (`alpha`)** when three or more human or cross-family reviewers score the same packet: `alpha = 1 - D_o / D_e`, targeting `alpha >= 0.67` on consensus items and documenting lower `alpha` on `subjective_split` items as expected taste variance.
   - **Position-Swap Flip Rate:** Fraction of paired A/B vs. B/A presentations where the judge flips its preferred candidate solely due to slot order. Target ceiling: `<= 10%`; all flips are downgraded to `"tie"` during scoring.
   - **Verbosity-Bias Correlation:** Pearson correlation between response length delta (`len_A - len_B`) and judge choice. Flag any judge with `|r| > 0.30` favoring verbosity.

## 5. Strict Dev / Val / Holdout Split Isolation

To prevent data leakage and benchmark overfitting:
- **`dev` (Reflection & Training):** Used by `scripts/optimize_loop.py export-trace` for reflective failure diagnosis and by `scripts/offline_stylometry_probe.py` for training weights.
- **`val` (Candidate Selection & Pareto Frontier):** Used to compare candidate skill versions, tune thresholds, calibrate judges, and update the Pareto archive. Never fed verbatim into mutation prompts.
- **`holdout` (Protected Final Verification):** Refused by default across all harness and probe scripts unless `--allow-holdout` is explicitly passed for a one-time milestone audit. Never inspected during candidate optimization loops.
