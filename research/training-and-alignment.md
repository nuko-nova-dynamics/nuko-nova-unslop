# LLM Writing Training, Alignment, and Weight-Free Translation for Nuko Nova Unslop

This synthesis maps empirical research on writing-model training, preference alignment, automatic evaluation, and reflective prompt optimization (2024-2026) directly into Nuko Nova Unslop's zero-dependency skill and evaluation architecture. All citations and baseline figures are indexed in [research-registry.json](research-registry.json).

## 1. Why aligned models generate slop, and why naive fixes create "anti-slop slop"

Post-training alignment creates recognizable writing habits through two compounding forces:

1. **Typicality bias in preference data:** Zhang et al. (2025, `arXiv:2510.01171`, *Verbalized Sampling*) trace alignment-induced mode collapse to human annotators systematically favoring familiar, predictable phrasing over grounded variety.
2. **Squeezing and likelihood displacement in off-policy DPO:** Ren & Sutherland (2024, `arXiv:2407.10490`) prove that pushing down a dispreferred token's logit under softmax coupling squeezes probability mass disproportionately onto the single highest-logit fallback rather than restoring natural breadth. Razin et al. (2024, `arXiv:2410.08847`) further show that margin-only DPO can drive down the likelihood of *both* preferred and rejected continuations when they share long common prefixes, which is the exact regime of prose editing.

Empirical measurements across 2,320 model-generated documents (1,200 analytical essays across 10 models and 1,120 creative-writing outputs across 35 checkpoints) confirm this substitution dynamic live:

- As OpenAI reduced em-dash density 4.4x from `gpt-5.2` (9.37 per 1k words) to `gpt-5.5` (2.12 per 1k words), stacked short fragments (`staccato-drama`) surged to **96.9%** of outputs alongside ~2x verbosity expansion.
- `qwen3-235b` to `qwen3.5-397b` showed the same em-dash-to-staccato shift (11.92 to 0.91 em dashes/1k words; staccato 62.5% to 78.1%), while `deepseek-r1` to `r1-0528` cut em dashes 85x while quadrupling trailing `superficial-ing` clauses.
- Across commercial web prose, Madler (2026, `arXiv:2609.15369`, *SlopShape*) showed that even after self-rewording strips surface vocabulary tells, **structural templates** (tidy, self-announcing organization, predictable evidence slots, and generic wrap-ups) remain 96.1 macro-F1 separable from pre-2022 human posts.

## 2. Core training and alignment findings

### 2.1 Curated human edits and subjective taste

- **Minimal human edits (LAMP):** Chakrabarty, Laban, & Wu (2024, `arXiv:2409.14509`) collected 1,057 professional writer edits across GPT-4o, Claude-3.5-Sonnet, and Llama-3.1-70B. All three families shared the same seven-category editorial defect profile, showing convergent post-training failure modes.
- **Latent editorial dimensions:** Shaib et al. (2025, `arXiv:2509.19163`, *Measuring AI "Slop" in Text*) established that while binary slop labels carry legitimate subjectivity, they correlate consistently with concrete editorial quality dimensions (coherence, relevance, specificity, originality, proportion). Slop is an editorial quality property, not an authorship category.
- **Divergent human taste:** Chung et al. (2025, `arXiv:2511.09310`, *LiteraryTaste*) showed that personal revealed reading preferences diverge substantially from collective averages (75.8% personal prediction accuracy vs. 67.7% collective) and from stated preferences. Aroca-Ouellette et al. (2025, `arXiv:2505.23815`, *PROSE*) showed that inferring structural preferences iteratively across user writing samples outperforms single-shot style extraction by +33%.

### 2.2 DPO vs. FTPO and reward-model design

- **FTPO (`arXiv:2510.15061`, Paech et al.):** Final-Token Preference Optimization achieves ~90% reduction in over-represented patterns without hurting general benchmarks via five surgical mechanisms: (1) shared-prefix, final-token-only gradients; (2) **1 rejected vs. k >= 4 min-p-filtered chosen alternatives** to prevent replacement-tic collapse; (3) margin-clipped softplus turning off gradient pressure past a 2-logit lead; (4) dual logit-space MSE tethering on non-target vocabulary; and (5) early stopping at 0.8-0.9 win rate rather than 1.0 over-suppression.
- **Edit-based writing rewards (WQRM):** Chakrabarty, Laban, & Wu (2025, `arXiv:2504.07532`) demonstrated that frontier reasoning LLMs score near chance on zero-shot writing-quality judgments across 4,729 pairs, whereas edit-trained Writing Quality Reward Models reach 74% accuracy and 66% human preference under best-of-N selection.
- **Length and position debiasing:** Dubois et al. (2024, `arXiv:2404.04475`, *Length-Controlled AlpacaEval*) proved that automatic LLM evaluators strongly favor longer responses unless length deltas are explicitly measured and controlled.

### 2.3 Constitutional AI, Self-Refine, and self-bias

Xu et al. (2024, `arXiv:2402.11436`, *Pride and Prejudice*) proved across six model families that blind multi-round Self-Refine amplifies a model's own stylistic self-bias while appearing superficially smoother. On clean human prose, ungrounded critique loops also trigger action bias (unnecessary rewrites), voice homogenization, and compounding factual drift.

Critique helps only when bounded by three constraints:
1. **External deterministic checks** (`unslop_lint.py` and `preservation_guard.py`).
2. **Explicit no-op authorization** treating zero edits as a preferred outcome on clean prose.
3. **At most one targeted verification pass** focused on verified defects rather than open-ended rewriting.

### 2.4 Contrastive examples and query-specific rubrics

Minimal-edit contrastive pairs isolate stylistic mechanism from topic confounds. Showing both *slop* and *anti-slop-slop overcorrection* beside a *surgical fix* defines both walls of the valid editorial corridor in ~50 tokens. Wu et al. (2025, `arXiv:2503.05244`, *WritingBench*) likewise demonstrated across 100 subdomains that query-specific constraints outperform generic one-size-fits-all writing rubrics.

### 2.5 Reflective optimization with deterministic guardrails (GEPA + PROCTOR)

- **GEPA (Agrawal et al., 2025, `arXiv:2507.19457`):** Evolves multi-component prompts from structured failure traces using a multi-objective Pareto archive and common-ancestor component crossover, outperforming RL (GRPO) with up to 35x fewer rollouts.
- **PROCTOR (Wahi, 2026, `arXiv:2609.02246`):** Documents 11 real evaluation failure modes in autonomous optimization loops (judge bias, harness/metric failures, ground-truth errors, reward hacking) and establishes the core architectural rule adopted by Unslop: **demote LLM-as-a-judge from oracle to advisor**. Every candidate promotion must pass deterministic verification checks that the judge cannot override, operate under frozen holdout isolation, and monitor judge calibration against human-labeled preference pairs.

## 3. Weight-free translation matrix for Nuko Nova Unslop

| Technique | Weight-Free Fit | Concrete Unslop Architecture Translation | What We Explicitly Reject |
| --- | --- | --- | --- |
| **FTPO multi-chosen neighborhood** | Structural | Pair every structural prohibition (e.g., em dash, negative reframe) with 3-5 concrete syntactic replacements to prevent staccato replacement collapse. | Runtime logit rewinding or massive in-prompt banned-word lists. |
| **FTPO soft-touch + MSE tether** | Strong | Minimal-edit anchoring + explicit clean-human no-op gate ("leave strong sentences intact; stop once verified defects clear"). | Forcing rewrites on clean prose to reach artificial perfection. |
| **LAMP minimal-edit contrastive pairs** | Very strong | Compact 3-way micro-triplets (`Slop` / `Anti-Slop-Slop` / `Surgical Fix`) and DPO-style `preference_pairs.jsonl` with explicit failure modes. | Unpaired topic-mismatched before/after passages. |
| **SlopShape structural analysis** | Strong | Target document-level templates (self-announcing setups, uniform grids, generic recaps) in skill guidance and `behavioral_tasks.jsonl`. | Brittle word-level blacklists or automatic prose classification at runtime. |
| **Verbalized Sampling anti-typicality** | Selective | Draft-first mental anchoring (reader, decision, concrete angle) for essays, marketing, and creative drafting; skip for strict legal/UI/procedural copy. | Random novelty injection in factual or controlled-language modes. |
| **WQRM + Length-Controlled judging** | Offline eval | Blind, position-swapped (A/B + B/A) pairwise evaluation with verbosity-bias correlation, 500x bootstrap CIs, and `calibrate-judge` kappa checks. | Uncalibrated single-order single-family LLM judges as oracles. |
| **CAI / Self-Refine** | Bounded 1-pass | Single deterministic verification pass (`unslop_lint` + `preservation_guard`) on substantive deliverables only. | Open-ended multi-round self-critique loops. |
| **PROSE + LiteraryTaste** | Strong | Voice-sample structural invariant calibration + explicit `subjective_split` tracking in annotation and calibration. | Monolithic chatty house persona; forcing false consensus on style trade-offs. |
| **GEPA + PROCTOR** | Offline loop | `scripts/optimize_loop.py` with 4-objective Pareto frontier `(J_nat, J_fact, J_voice, J_tok)`, deterministic `J_fact >= 0.98` floor, Dev-only trace export, checkpointing, and sealed holdout isolation. | Allowing LLM judge scores to override deterministic preservation or bundle-validator failures. |

## 4. Auxiliary local classifier assessment

Two engineering boundaries govern local tooling in Nuko Nova Unslop:

1. **Zero-dependency runtime core:** Shipped scripts under `skills/nuko-nova-unslop/scripts/` must stay pure Python 3 stdlib, fast, local, private, and span-grounded.
2. **Editorial quality signals only:** Dugan et al. (2024, `arXiv:2405.07940`, *RAID*) showed that automatic prose classifiers degrade severely across unseen domains, model checkpoints, and light paraphrasing. Unslop never builds or ships authorship classifiers.

To gather empirical evidence without violating runtime simplicity, `scripts/offline_stylometry_probe.py` implements an **offline-only pure-stdlib sparse L2-regularized multinomial logistic regression probe** over character 3-5-grams plus 16 stylometric/structural features. It trains strictly on `evals/dataset/v1/lint_corpus.jsonl` (`dev` split) to distinguish three editorial writing-state quality classes (`clean`, `slop`, and `anti_slop_slop`), then compares macro-F1, clean FPR, and ELL FPR side-by-side against `unslop_lint.py` on `val`. Its primary role is empirical feature discovery: identifying which statistical features genuinely separate subtle slop and anti-slop-slop without penalizing non-native (ELL) or formal human writers.

## 5. Falsifiable optimization hypotheses

1. **H1 (Contrastive Micro-Triplets):** Replacing repetitive prose explanations with 6-8 compact 3-way contrastive micro-triplets improves blind debiased Naturalness and Voice win rates while cutting staccato overcorrection at equal or lower token cost.
2. **H2 (Draft-First Anchoring):** Generation-time prefix anchoring (opening on concrete substance and locking register first) matches or beats two-pass self-editing on naturalness while improving clean-human no-op retention and cutting latency.
3. **H3 (Progressive Disclosure Token Budget):** Compressing always-on instructions and routing specialized genre/pattern guidance cuts active context tokens by >= 25% without regressing preservation or editorial quality.
4. **H4 (Calibrated Stdlib Rules vs. Offline Probe):** Upgrading deterministic masking, EN/ES coverage, rhythm segmentation, and cluster gating captures most of the editorial-defect recall of a sparse statistical linear model while staying span-grounded with lower clean-human and ELL false-positive rates.
5. **H5 (PROCTOR-Gated Pareto Evolution):** Requiring deterministic preservation (`J_fact >= 0.98`), bundle validation, and debiased blind judging prevents prompt bloat, factual regression, and reward hacking during recursive improvement iterations.
