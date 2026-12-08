# Research records

This directory stores versioned technical research, empirical baselines, and optimization experiment logs that inform Nuko Nova Unslop without bloating runtime skill prompts.

## Index

- [research-registry.json](research-registry.json): Machine-readable registry of 17 inspected open-source repositories (pinned by 40-character commit SHA and license boundary), 16 verified 2024-2026 academic publications, and empirical multi-model baselines across 2,320 documents.
- [training-and-alignment.md](training-and-alignment.md): Technical synthesis of LLM writing training, preference alignment, auxiliary quality evaluation, and recursive prompt optimization translated into weight-free skill design.
- [super-tighten.md](super-tighten.md): Primary-source research record for ASD-STE100 Issue 9 and the standalone Super Tighten skill.
- [experiments/ledger.jsonl](experiments/ledger.jsonl): Append-only optimization ledger managed by `scripts/optimize_loop.py` tracking hypotheses, deterministic gates, four-objective Pareto vectors, blind judging outcomes, and accept/reject decisions.

Related evaluation assets live under [../evals/dataset/v1/ANNOTATION_GUIDE.md](../evals/dataset/v1/ANNOTATION_GUIDE.md).

## Registry maintenance protocol

1. **Pin exact evidence.** Record the full 40-character commit SHA, inspection date, license, inspected paths, empirical findings, limitations, and explicit accept/reject hypotheses for every external repository.
2. **Verify every paper.** Confirm arXiv identifier, title, authors, publication year, and key quantitative findings directly from primary records before citing.
3. **Separate research from runtime.** Shipped prompts under `skills/` and `output-styles/` must remain lean; keep deep literature synthesis, benchmark tables, and experiment traces here.
4. **Preserve evaluation hygiene.** Never log holdout item text or leak holdout answers into `experiments/ledger.jsonl` or reflective mutation traces.

## Clean-room licensing rules

Nuko Nova Unslop is distributed under Apache-2.0. Maintain strict clean-room boundaries when reviewing external work:

- **Zero-reuse boundary (`CC-BY-SA-4.0`, `LGPL-2.1-or-later`, `NOASSERTION`):** Repositories such as `qzxcle/signs-of-ai-writing-skill` (`CC-BY-SA-4.0`), `languagetool-org/languagetool` (`LGPL-2.1-or-later`), `sam-paech/auto-antislop` (`NOASSERTION`), and `EQ-bench/creative-writing-bench` (`NOASSERTION`) are strictly **concept references only**. Never copy wording, prompts, word lists, fixtures, or code from them.
- **Permissive repositories (`MIT`, `Apache-2.0`, `BSD-3-Clause`):** Extract architectural lessons, failure modes, and empirical results, then author clean-room implementations and original synthetic test fixtures tailored to Nuko Nova Unslop.
- **Controlled standards:** Never redistribute copyrighted standards or dictionaries (such as ASD-STE100 Issue 9).
