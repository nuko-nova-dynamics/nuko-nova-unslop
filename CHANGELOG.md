# Changelog

## 0.12.0 - 2026-12-08

- The ChatGPT MCP host now speaks MCP `2026-07-28`, the stateless revision: clients can skip the handshake, discover the server with `server/discover`, and get `resultType` on every result. 2025-era clients, including ChatGPT, still connect as before.
- Serve skills through the MCP SDK's official Skills extension (SEP-2640) instead of hand-written `skills/list` and `skills/get` handlers. Skill folders can now be listed with `resources/directory/read`, and `resources/list` shows each skill's `SKILL.md`.
- Add `unslop`, `tighten`, and `super-tighten` prompts that embed the skill files. `unslop` takes an optional profile with argument completion. No prompt accepts prose.
- Add the Unslop icon to the server, tools, and prompts, plus the server's description and website. On `2026-07-28`, list and read results allow one hour of caching by any cache.
- Publish a Server Card (SEP-2127) at `/mcp/server-card` and an AI Catalog at `/.well-known/ai-catalog.json`, so clients and registries can find the endpoint before connecting. The card validates against the extension's JSON Schema, and a test keeps it consistent with `server/discover`.
- Move the MCP host to `@modelcontextprotocol/server` 2.5.0 and its own HTTP handler, which replaces the `agents` package. The `/mcp` route answers CORS preflight requests, so browser-based MCP clients can connect.

## 0.11.0 - 2026-12-08

- The linter checks English and Spanish with the same rules. It groups weak signals into 7 pattern families and reports a family only when its signals cluster. Spanish dialogue rayas and CLI `--` flags no longer count as em dashes. `<!-- unslop:ignore -->`, `disable`, and `enable` comments suppress rules for a line or a region.
- Shared Markdown recognition handles multi-backtick code spans, math blocks, and HTML block boundaries, so the linter and preservation guard skip more non-prose text.
- The preservation guard also flags changed modality (`must` to `may`), dropped negation, and altered numbers, dates, and units between a source and its rewrite.
- The canonical skill, its references, the output style, and Super Tighten were rewritten to resolve 5 conflicting instructions and to add Casual, Creative, and Spanish and other non-English registers. The always-loaded part of the skill is about 16% shorter.
- Add a versioned eval dataset (`evals/dataset/v1/` with dev, validation, and holdout splits), a blind A/B evaluation harness with OpenAI, Anthropic, and Gemini adapters, an offline stylometry probe, and an experiment ledger under `research/`. None of these ship in the skill package.
- Accept 6 reviewed upstream pins: `vale`, `avoid-ai-writing`, `cursor-unslop`, `better-writing`, `harper`, and `elithrar-anti-slop`.

## 0.10.6 - 2026-11-26

- Recognize a first-line code fence after a UTF-8 byte-order mark. The linter now skips its code, and the preservation guard detects edits inside it while retaining original source offsets.

## 0.10.5 - 2026-11-19

- Keep a three-dot ellipsis with a same-line lowercase continuation inside its sentence during rhythm checks. The linter previously dropped the words before the dots and could falsely report stacked short sentences. Preserve original finding locations and continue detecting actual short-sentence clusters.
- Exclude Markdown ATX section headings from sentence-rhythm checks. Short question headings in a troubleshooting guide no longer look like a cluster of prose fragments; other writing checks still inspect them.

## 0.10.4 - 2026-11-16

- Audits now present writing patterns as signals, not proof of who wrote the text. Drafts describe only what the brief states, with no added workflow steps, screen locations, or benefits. Both gaps came from eval runs in which a judge correctly failed answers that opened with a flat "Yes, it's AI" or that invented "pick the date when you create an invoice."
- Fix four eval graders. The `claude plugin eval` judge sees only the criterion and the agent's last message, never the prompt, and answers with one word. Graders that relied on the source failed correct answers. `email-rewrite` and `launch-post` now describe their whole source, `launch-post` no longer asks for a settings location the brief never gives, `audit-only` says that an ellipsis is not an em dash, and `chat-explain` says that a closing paragraph of new practical guidance is not a recap.
- With these changes, the full suite scores a mean 0.20 above the no-plugin arm over 3 runs per case. Plugin-arm judge votes rose from 57 to 68 of 81, and `chat-explain` passed 9 of 9 after its grader fix. Grader changes mean these numbers are not a strict before-and-after comparison.

## 0.10.3 - 2026-11-16

- The Claude Code output style now loads the `nuko-nova-unslop` skill directly, before substantive drafting, rewriting, auditing, or file edits. It used to point at the `unslop` alias, which costs an extra file read and often did not load at all. Over 3 runs of each eval case with the plugin, the skill loaded in 27 of 27 runs instead of 11 of 27, and judges passed 57 of 81 criteria votes instead of 43. Mean cost per run rose from about $0.107 to $0.116 because the skill now loads every time. `email-rewrite` still fails its criteria in every run.
- Check all four skills from one table in the bundle validator. Each entry states the skill's description rule, routes, size limit, standalone rule, display name, and invocation policy, and one loop applies them. Three rules are new: the canonical display name, the short-description length for every skill, and Super Tighten's implicit invocation.
- Move the workspace from pnpm 10.34.5 to 12.21.0, locally and in CI. The lockfile now also pins the pnpm binary. `allowBuilds` keeps the build scripts of `core-js-pure`, `esbuild`, and `workerd` skipped, as pnpm 10 did; pnpm 11 and later fail the install when they are undeclared.

## 0.10.2 - 2026-11-16

- Document the Claude Code commands by their bare names, `/tighten` and `/super-tighten`. Claude Code runs a plugin skill by its bare name unless another command already uses that name, so a separate user-skill copy is not needed. Such a copy takes the bare name, shadows the plugin, and stops updating with it: on November 16, a stale copy that refused non-English text competed with the 0.10.1 skill that accepts it.
- Add a `super-tighten-spanish` behavior eval. It checks that Super Tighten returns Spanish text in the source's form of address, keeps a button label and other fixed strings, and removes padding.
- Fail the bundle validator when a directory under `skills/` has no dedicated checks, so a new skill cannot ship unvalidated.
- Pin the upstream-review workflow's actions to commit SHAs, as the validate workflow already does.

## 0.10.1 - 2026-11-11

- Super Tighten now accepts Spanish and other non-English text instead of refusing it. It applies the rules to an internal English draft, translates the result back into the source language with the STE structure intact, keeps quotations and fixed strings unchanged, and does not claim STE vocabulary conformance for the translation.

## 0.10.0 - 2026-11-05

- Shorten the canonical skill from 2,503 to about 1,490 words. Each rule is stated once, the always-on standard and the contract come first, and the trigger description names the user's requests instead of maintainer tasks. The em-dash preference is now applied without being explained in the reply.
- Move the upstream review protocol and source map to `docs/`, outside the shipped skill and the MCP package.
- Add `claude plugin eval` cases under `evals/` that score eight writing tasks with and without the plugin. Replace the validator's exact-sentence checks on skill and output-style prose with structural checks, so wording can change against eval results.
- Review upstream sources weekly instead of every two days, and stop monitoring two sources that adapt catalogs already tracked here.
- Make `scripts/check_upstreams.py --accept` the only step that records a reviewed pin. `docs/source-map.md` no longer repeats commit SHAs or a research cutoff, and the bundle validator requires one linked source-map row per locked repository instead of a fixed source count.
- Read release metadata from one module, `scripts/release_metadata.py`, in both the bundle validator and the marketplace renderer. The validator now fails when the first `CHANGELOG.md` release heading or the README marketplace `--ref` names a different version than the manifests.
- Define the MCP host's served skills in one list in `apps/mcp/scripts/build-skill-packages.mjs`. Each entry names its skill, its load tool, and whether it is primary. The server registers load tools and resources by looping over the resulting descriptors. Tool names, schemas, `skills/list`, `skills/get`, and `resources/read` results are unchanged.
- Move MCP package building and import-limit validation into an exported builder. Tests now run every limit, the missing `SKILL.md` case, and served-skill conflicts against small fixture directories, check the NFC path conflict on in-memory resources, and compare the served version with `.codex-plugin/plugin.json` instead of a literal.
- Recognize Markdown source structure through one function, `source_structure(text)` in `markdown_source.py`. It resolves all structures with one precedence order, so an HTML comment opener inside inline or indented code no longer starts a comment. The preservation guard now reports edits to a table that follows `` `<!--` `` in prose or `<!--` in an indented code sample. Before this change it reported no difference.
- Measure fence opener indentation in columns, so a line indented with a space and a tab is indented code instead of an unclosed fence that hid the rest of the document from linting.
- Type-check the MCP tests with `@types/node` instead of hand-written declarations.
- Use the shared indented-code scanner in the linter. It measures tab stops in columns and strips list and block-quote containers first, so code indented with spaces and a tab, or code nested under a list item, no longer produces findings. Prose after an indented code sample that contains `<!--` is linted again.

## 0.9.1 - 2026-11-03

- Detect named and numeric HTML character references that render as em dashes in mutable Markdown prose, using the existing profile thresholds and original source locations.
- Preserve escaped ampersands, literal entity examples, code, quotations, link targets, and comments. Add synthetic coverage for valid references, malformed references, and protected boundaries.
- Advance five fully reviewed upstream pins. Accept only the encoded-punctuation safeguard; optional style configuration, grammar engines, language data, build dependencies, and evaluation changes remain outside the plugin.

## 0.9.0 - 2026-10-14

- Add Super Tighten as an independent skill with embedded human-writing, compression, and ASD-STE100 guidance. Preserve facts, scope, warnings, conditions, and simultaneous actions across all three requirements.
- Apply STE sentence limits, terminology consistency, approved word-use checks, grammar, counting conventions, and technical-term boundaries. Distinguish full conformance verification from a rewrite with unverified vocabulary.
- Expose the standalone skill through the MCP skill catalog and a dedicated read-only loader, without changing the existing Unslop tools.

## 0.8.5 - 2026-10-04

- Keep complete multiline HTML tags outside prose lint findings, including line breaks around attribute assignments and inside quoted values.
- Keep visible prose after a tag closer lintable without treating the closer as a blockquote. Preserve genuine blockquotes, nearby angle-bracket prose, and original source positions.
- Prevent tag matches from crossing protected Markdown source boundaries. Add synthetic regressions for attribute boundaries, duplicate visible text, incomplete tags, line endings, and short protected prefixes. Advance five fully reviewed upstream pins without importing parsers, phrase corpora, vocabulary scoring, or optional grammar rules.

## 0.8.4 - 2026-09-28

- Keep ordinary prose visible to linting when inch marks or quotes inside protected Markdown syntax would otherwise start a quotation; preserve genuine quoted prose and source locations.
- Stop treating ordinary “not only X but also Y” additions as negative reframes by themselves.
- Clarify reply editing against visible thread context: remove repeated setup without dropping necessary reminders, conditions, identifiers, requested recaps, or standalone context.
- Add synthetic lint regressions and editorial cases for each correction. Advance eight fully reviewed upstream pins without importing prompts, phrase corpora, optional grammar rules, or grading engines.

## 0.8.3 - 2026-09-22

- Share Markdown source recognition between the linter and preservation guard, removing duplicate fence, comment, and masking implementations.
- Keep nested list and quote fences outside lint findings while retaining visible prose after a closing fence or container exit; reject invalid backtick openers and preserve original line positions.
- Keep table prose lintable and retain the existing code and table preservation checks.
- Add synthetic regressions, checks for copied helper execution, and package validation for the shared module.
- Document the plugin blueprint and domain terms, and use one portable `pnpm check` command locally and in CI.

## 0.8.2 - 2026-09-18

- Protect Markdown table cell content during source-to-rewrite preservation checks.
- Recognize tables with or without outer pipes, compact delimiters, escaped pipes, block-quote and list containers, and body rows with missing or extra cells.
- Allow cell padding, delimiter width, and outer-pipe formatting changes while reporting content, alignment, row, and overflow-cell drift.
- Keep fenced code, indented code, comments, and raw HTML outside table parsing; report table drift without printing cell contents while preserving unrelated diagnostics.
- Add synthetic coverage for malformed transitions, duplicate tables, nested containers, source boundaries, line endings, redaction, and false-positive cases.
- Advance six fully reviewed upstream pins. Only the table-boundary safeguard changed local behavior; parser mechanics, grammar rules, language data, and evaluation-engine changes remain outside the plugin.

## 0.8.1 - 2026-09-16

- Protect complete fenced Markdown code blocks during source-to-rewrite preservation checks.
- Match closing fences only when their marker type matches the opener, their run is at least as long, and the closing line has no payload.
- Keep top-level, block-quote, list-item, indented, and unclosed fences protected; normalize CRLF and LF line endings; and report drift without printing code contents.
- Add synthetic coverage for nested, mixed-marker, container, indented, unclosed, redaction, invalid-opener, and cross-platform fence cases.
- Advance five fully reviewed upstream pins. Only the fence-boundary safeguard changed local behavior; repository churn, English mechanics, language-specific grammar data, and evaluation-engine details remain outside the plugin.

## 0.8.0 - 2026-09-11

- Make Tighten run the complete Nuko Nova Unslop workflow and applicable profile before its aggressive removal pass.
- Add second-stage rules for cutting throat-clearing, repetition, empty qualifiers, indirect phrasing, vague stacks, and unnecessary structural scaffolding.
- Add a counterfactual removal test at the passage, structural, sentence, clause, phrase, and word levels.
- Add a compression-damage check that restores language needed for accuracy, context, natural rhythm, voice, and usability.
- Keep the Codex command explicit-only and scope the Claude Code command description to requests that explicitly ask for Tighten or its strictest useful compression.
- Add synthetic regression cases for heavy compression and preservation of facts, claim scope, ownership, and voice.

## 0.7.0 - 2026-09-11

- Add `tighten` as a focused command for applying the strictest useful compression pass to supplied text.
- Define the command with one direct instruction: “Make sure each word in this text justifies its existence.”
- Keep the Codex `$tighten` entry point explicit-only so ordinary writing is not aggressively compressed.
- Keep facts, scope, voice, rhythm, readability, and necessary context intact instead of treating the shortest result as the best result.
- Align Codex default prompts with their literal `$skill` invocation names.

## 0.6.9 - 2026-09-11

- Publish the September 10 reviewed source state for Vale, Avoid AI Writing, Cursor pstack Unslop, Harper, LanguageTool, and Promptfoo.
- Keep writing behavior unchanged. The reviewed updates concerned optional tooling, guidance already covered by the plugin, packaging and catalog changes, language mechanics, and unrelated evaluation features.

## 0.6.8 - 2026-09-08

- Preserve ranking, exclusivity, and simultaneity claims when simplifying formulaic prose.
- Extend the local preservation guard to surface removed or added claim-scope markers for review, with synthetic coverage for real drift and harmless capitalization changes.
- Advance nine fully reviewed upstream pins. The accepted behavior generalizes one preservation safeguard; notebook tooling, style detectors, grammar rules, catalog changes, and unmonitored repository churn remain outside the plugin.

## 0.6.7 - 2026-09-06

- Explain unfamiliar terms, labels, cost models, and technical choices in plain language before adding detail.
- Give readers the practical consequence and missing context without flattening accurate terminology or overexplaining to experts.
- Add synthetic regression coverage for the reader-context rule.

## 0.6.6 - 2026-09-06

- Keep HTML tags, Markdown reference definitions, and top-level indented code outside deterministic prose findings while continuing to lint visible text around them.
- Preserve angle-bracket prose and indented list content through narrow syntax recognition and synthetic false-positive coverage.
- Advance seven fully reviewed upstream pins. The accepted behavior generalizes one Markdown-boundary safeguard; optional style machinery, language mechanics, detector catalogs, and unmonitored repository churn remain outside the plugin.

## 0.6.5 - 2026-08-30

- Keep caveats, risk framing, and process notes only when they materially affect accuracy, safety, legality, or the reader's next action.
- Prevent unrelated warnings or background from displacing the requested answer while preserving necessary high-stakes caveats.
- Add synthetic validation coverage for this scope-discipline rule.

## 0.6.4 - 2026-08-29

- Keep leading YAML frontmatter and Markdown HTML comments outside deterministic prose findings without shifting reported source locations.
- Preserve leading thematic breaks and visible prose when comment syntax appears inside an inline-code example.
- Advance seven fully reviewed upstream pins. The new behavior generalizes one markup-boundary lesson; unrelated language rules, optional grammar checks, rhetorical phrase corpora, and monitored-path no-ops remain outside the plugin.

## 0.6.3 - 2026-08-28

- Remove an unapproved restriction on how users may evaluate or optimize writing, together with equivalent audit, linter, contributor, provenance, and evolution language.
- Add seven reviewed anti-slop repositories to the controlled evolution source set, with exact commit pins, monitored paths, license findings, and derivative-lineage boundaries.
- Keep the plugin behavior unchanged because the useful guidance is already covered and the remaining proposals fail the existing false-positive, preservation, or evidence tests.

## 0.6.2 - 2026-08-21

- Keep fenced Markdown examples outside deterministic prose findings when an apparent closing fence carries an info string, uses a shorter delimiter, or remains unclosed.
- Add synthetic coverage for backtick and tilde fences so protected code cannot contaminate phrase or rhythm checks.

## 0.6.1 - 2026-08-20

- Fixed the root MCP deployment command so it runs the workspace script instead of pnpm's built-in deploy command.

## 0.6.0 - 2026-08-20

- Add `unslop` as the short explicit invocation alias while keeping Nuko Nova Unslop as the canonical writing standard.
- Present the plugin as Unslop in client selectors without changing its stable marketplace ID.
- Use `@Unslop` in ChatGPT and `/unslop` in Claude Code. Codex users can type `$unslop` to select the namespaced plugin skill.
- Keep the alias thin so writing behavior, references, scripts, and evolution remain in one canonical skill.

- Add a stateless Cloudflare MCP host for the existing Nuko Nova Unslop skill package.
- Expose the formal OpenAI skills extension through `skills/list`, `skills/get`, and `resources/read` with a digest for every packaged file.
- Add two read-only ChatGPT loader tools. Neither tool performs inference, rewrites text, or accepts prose to process.
- Keep transcripts, interaction-learning evidence, credentials, private paths, and automation data outside the generated public package.
- Add protocol, package-boundary, path-safety, Worker-route, and type checks for the MCP host.

## 0.5.1 - 2026-08-14

- Remove the `SessionStart`, `UserPromptSubmit`, `SubagentStart`, and `Stop` hooks from both clients.
- Remove automatic final-output scanning and correction after a technical Markdown bullet was incorrectly blocked as mutable prose.
- Keep the Codex skill, implicit invocation metadata, Claude Code output style, and explicit local linting without lifecycle interception.
- Add package gates that reject any future lifecycle-hook bundle.

## 0.5.0 - 2026-08-14

- Reframe the plugin as an always-on human-writing standard rather than an editorial layer.
- Define human writing as purposeful, audience-aware, emotionally proportionate prose, not automatic slang, quirks, fragments, casualness, or deliberate imperfection.
- Add an explicit no-cringe contract based on voice ownership, proportion, audience relationship, and substance.
- Reject fake intimacy, forced cleverness, canned vulnerability, motivational uplift, emotional overreach, theatrical reveals, and unsupported attempts to sound profound, cool, quirky, or relatable.
- Extend the session and subagent baselines so the same human and no-cringe standard reaches Codex, Claude Code, and delegated prose.
- Add contextual `fake-intimacy` and `performative-personality` linter signals without turning subjective taste into a hard final-output blocker.
- Add regression coverage for grounded personality, quoted language, legitimate technical usage, profile sensitivity, and unmistakable canned formulas.

## 0.4.0 - 2026-08-14

- Add one shared lifecycle-hook layer for Codex and Claude Code so the baseline no longer depends on optional Codex skill invocation or Claude's main-conversation-only output style.
- Inject the full standard at session boundaries, a compact contract when subagents start, and a small per-prompt reminder in Codex.
- Check main-agent final output locally for em dashes, spaced double hyphens, and clear assistant or artifact leaks, with one corrective pass and a loop guard.
- Exempt quoted Markdown blocks from punctuation and phrase checks in file audits and final output so protected source wording does not trigger the backstop.
- Document Codex's required hook-trust review and the exact clean-output versus corrective-pass latency trade-off.

## 0.3.0 - 2026-08-13

- Carry explicit writing corrections through a conversation without making the user repeat them.
- Keep task, file, project, audience, and genre constraints inside their demonstrated scope instead of silently promoting them to standing preferences.
- Reject typos, pasted text, tool output, quotations, and bare approvals as preference evidence.
- Resolve a contract contradiction so an author sample cannot silently override the standing zero-em-dash preference.
- Document the privacy boundary for interaction-derived improvements: generalized rules only, with synthetic public regressions.
- Rename the upstream cadence to every two days and recognize narrowly scoped, owner-authorized automations as valid release authorization.
- Require authorized automated releases to verify exact targets, pass every gate, publish immutable plugin and marketplace state, and update both clients. No-change reviews remain no-ops.

## 0.2.2 - 2026-08-13

- Add original light, dark, and compact marketplace artwork built from one Nuko Nova Unslop mark.
- Expose the artwork through the Codex plugin interface and preserve the same packaged assets for both client distributions.
- Validate PNG signatures, exact square dimensions, and manifest path alignment in the dependency-free bundle gate.
- Record the image-generation and deterministic compositing process in the provenance file.

## 0.2.1 - 2026-08-13

- Draft and rewrite mutable prose with zero em dashes or spaced double-hyphen substitutes, restructured into flowing sentences rather than staccato fragments. Preserve quotations, code, proper titles, contractual text, fixed strings, and en-dash ranges; a voice sample alone does not override the preference.
- Define voice ownership: judgment, warmth, humor, and point of view are allowed for the actual author, the assistant as itself, an approved brand voice, or an authorized genre, and are never invented for a represented person.
- Fix chatbot-artifact alternatives that could never match ("Certainly!", "Of course,") and scope "let me know if" to assistant offers so ordinary human email closers stop flagging as errors.
- Normalize curly apostrophes before phrase matching so typographic copy is checked like plain copy.
- Exempt typographic label separators from the balanced rhythm count and Markdown checklists from the staccato rule, while strict and house passes still flag em dashes in mutable prose.
- Exempt quoted spans from phrase and dash findings so exact source language remains untouched.
- Require parent agents to pass delegated prose through the skill before delivery because forced client styles do not necessarily propagate to subagents.
- Add cutoff-disclaimer and hedging-filler rules, extend interpretive-label to neutral connectors in strict and house profiles, add via-negativa nouns fees, fuss, prep, and guesswork, and add `to sum up` to the generic-conclusion rule.
- Track sentence-final numbers and hyphen or dash ranges in the preservation guard so en-dash corruption and trailing-number drift surface for review.
- Record the measured corpus evidence behind the confidence ordering and the em-dash stance in the pattern catalog and source map.

## 0.2.0 - 2026-08-13

- Make unslopped prose the default standard for every human-facing response and artifact.
- Enable implicit Codex invocation explicitly and broaden the skill trigger to all writing surfaces.
- Add a forced Claude Code output style that applies while the plugin is enabled and retains coding instructions.
- Define proportionate linting: internal checks for short chat, local linting for substantive prose, and preservation checks for fact-dense rewrites.
- Add regression gates for the always-on contract across both clients.

## 0.1.0 - 2026-08-13

- Add the shared Codex and Claude Code plugin manifests.
- Add draft, rewrite, audit, file, embedded, and evolution modes.
- Add balanced, strict, and Nuko Nova editing profiles.
- Add deterministic linting, protected-fact comparison, regression tests, and package validation.
- Add deliberate package-mutation tests for client drift, source pins, references, and cadence.
- Add a controlled every-other-day upstream review workflow.
