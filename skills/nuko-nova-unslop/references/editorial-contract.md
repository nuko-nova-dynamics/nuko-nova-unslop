# Writing and preservation contract

Use this reference for fact-dense, high-stakes, quoted, cited, technical, or heavily formatted work.

## Authority order

Apply instructions in this order:

1. The user's explicit constraints and fixed wording.
2. Source truth: facts, evidence, quotations, citations, numbers, uncertainty, and scope.
3. The user's applicable standing writing standards and current corrections.
4. A user-provided voice sample or named house style.
5. Genre, channel, and audience conventions.
6. The selected profile.
7. General anti-slop preferences.

A lower item never overrides a higher one. A voice sample informs cadence and syntax but does not repeal the zero-em-dash standing preference unless the user explicitly requests em dashes for the current piece. If a rule favors active voice but passive voice protects scientific or legal accuracy, keep the passive construction. When asked only for spelling, typos, punctuation, or grammar fixes, restrict edits to those mechanical errors and leave phrasing and style untouched.

## Preservation ledger

Before a material rewrite, identify these protected classes:

- names, organizations, locations, product names, and proper nouns
- numbers, dates, prices, percentages, units, versions, and ranges
- quotations, citations, footnotes, URLs, email addresses, and link targets
- code identifiers, commands, flags, filenames, API names, and exact UI labels
- legal definitions, regulatory language, warnings, commitments, and disclaimers
- modality and uncertainty: `may`, `likely`, `estimated`, `alleged`, `subject to`, and similar limits
- claim relationships: rankings, superlatives, exclusivity, and simultaneity, including `first`, `most`, `least`, `only`, `both`, `simultaneously`, and `at once`
- scope: who or what a claim covers, and what it excludes
- user-marked fixed language and contractual text

Preserve meaning as well as tokens. Changing “may” to “will” can be worse than dropping a number.

For file rewrites, run `scripts/preservation_guard.py` and check every missing or added protected token. Because the guard cannot catch semantic drift, swapped ownership, changed negation, or altered causality, compare meaning manually too.

## Missing facts

Specificity must come from the source or the user. When a useful sentence lacks a detail, ask if it blocks the task, insert a visible marker such as `[Q2 churn figure needed]`, state the limitation, or cut the unsupported claim.

Never invent a percentage, customer, date, study, quotation, benchmark, anecdote, inferred cause, or unsupported universal quantifier such as `"every"` or `"always"`. Do not turn `"experts say"` into a named authority unless verified.

## Voice calibration

With a sample, build an internal style fingerprint from evidence:

- sentence-length range and cadence
- paragraph length and openings
- plain versus formal vocabulary
- punctuation habits and contractions (except mutable em dashes unless requested)
- humor, bluntness, warmth, uncertainty, profanity, and first person
- asides, self-corrections, fragments, and repeated phrases
- typical density and polish

Match stable habits, cadence, and bluntness without caricaturing them or lifting literal adjectives, phrases, or anecdotes. A sample governs style, not facts or opinions; match its emotional range and reader relationship rather than performing its quirks.

Without a sample, infer only from draft, relationship, and channel. Use a clean, direct baseline without manufacturing personality, intimacy, vulnerability, humor, slang, or intensity. Personality belongs to an owned voice; editors never donate opinions, feelings, or anecdotes to a represented author.

## Meaning preservation

Check these failure modes after rewriting:

- a qualified claim became certain
- correlation became causation, or an unstated cause was inferred
- an example became a general rule, or an unsupported universal (`"every"`, `"always"`) appeared
- an attributed view became the author's view
- a future plan became a completed action, or a proposal became a commitment
- a group, geography, time period, or product scope widened
- a negative, exception, ranking, exclusivity, or simultaneity claim disappeared
- a useful detail became generic, or a real three-item list lost an item

The “rule of three” warns against forced symmetry, not real three-item sets.

## High-stakes registers

### Legal, policy, and compliance

Keep definitions, standards, citations, caveats, and approval boundaries exact. Do not make legal prose warmer or more opinionated for its own sake. If the task depends on current law or policy, verify it before editing the conclusion.

### Medical and financial

Preserve uncertainty, risk language, time horizons, units, eligibility, and source attribution. Do not replace technical terms with friendlier but less accurate language.

### Academic and scientific

Keep methodological passive voice, calibrated hedging, citations, equations, and disciplinary vocabulary when appropriate. Remove inflated significance only when it is unsupported.

### Technical documentation

Protect identifiers and present-tense behavior. Avoid narrating the diff unless the genre is a changelog, release note, or migration guide. Prefer the real system actor: compiler, server, client, parser, user, or team.

## Quotations and formatting

Never rewrite quoted material for containing a watched phrase, or alter code fences, inline code, YAML frontmatter, JSON, tables, citations, Markdown link targets, or HTML attributes during a prose pass. Punctuation inside quotations stays exact (including em dashes), and en dashes in numeric or date ranges stay en dashes.

Keep deliberate, functional headings, lists, bold text, tables, emojis, and typography; cut decorative or redundant ones.

## Safe outcomes

Valid outcomes include no change (returned cleanly without preamble), targeted edits, a plain audit without rewriting, a request for missing facts, or a rewrite noting an unresolved gap. Never rewrite aggressively just to prove the skill ran.
