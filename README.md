# Nuko Nova Unslop

Nuko Nova Unslop is the human-writing standard for Codex, Claude Code, and ChatGPT. It keeps responses and prose direct, specific, and faithful to the writer and reader, without blanket word bans or invented details.

The plugin bundles an always-on writing standard, a forced Claude Code output style, explicit `unslop`, `tighten`, and standalone `super-tighten` commands, and dependency-free Python checks for surface patterns and protected facts. It supports Balanced (default), Strict, and Nuko Nova profiles across English, Spanish, and other languages.

Marketplace artwork lives in `assets/icon.png`, `assets/logo.png`, and `assets/logo-dark.png`.

## Runtime behavior

- Codex enables implicit invocation on human-facing writing tasks.
- Claude Code applies the forced output style across the main conversation and loads `nuko-nova-unslop` before substantive drafting, rewriting, auditing, file edits, linting, or preservation checks (except standalone `super-tighten`).
- Delegated prose returns to the parent as unreviewed source under the skill contract.
- The plugin ships no lifecycle hooks and never intercepts, blocks, rewrites, or delays a final answer.
- ChatGPT loads the same skill packages from a public, read-only MCP server and writes responses itself.

## Commands

Use the same base trigger across clients:

- **Unslop:** ChatGPT `@Unslop`, Codex `$unslop`, Claude Code `/unslop`
- **Tighten:** ChatGPT `@Unslop` + ask for Tighten mode, Codex `$tighten`, Claude Code `/tighten`
- **Super Tighten:** ChatGPT `@Unslop` (`load_super_tighten`), Codex `$super-tighten`, Claude Code `/super-tighten`

Claude Code accepts bare command names unless shadowed by another command; namespaced forms (`/nuko-nova-unslop:unslop`, `/nuko-nova-unslop:tighten`, `/nuko-nova-unslop:super-tighten`) always reach this plugin. Do not install separate user-skill copies: they shadow the plugin and go stale.

The standard and the linter are separate. The standard guides drafting automatically; the linter runs only when invoked on prose files, multi-paragraph deliverables, or sendable/publishable text.

### Tighten

Tighten runs only on explicit request (explicit-only in Codex). It completes the canonical Unslop workflow and active profile first, then applies a second-stage removal pass around one test: `"Make sure each word in this text justifies its existence."` A final compression-damage check restores any wording needed for accuracy, context, voice, or natural prose.

### Super Tighten

Super Tighten combines human writing, useful compression, and ASD-STE100 Simplified Technical English (Issue 9, January 2025) in one standalone `SKILL.md` with no dependency on the canonical skill or its references. It supports English, Spanish, and other languages (routing non-English prose through an internal English STE draft and returning the source language). Full conformance requires verifying against the official Issue 9 dictionary and justified technical terms; without them, the skill reports the verification limit rather than claiming compliance. The copyrighted standard is not bundled. See [skills/super-tighten/SKILL.md](skills/super-tighten/SKILL.md) and [research/super-tighten.md](research/super-tighten.md).

## Core safeguards

- Applies generation-time discipline, SlopShape awareness, and anti-slop guardrails (no cold minimalism, staccato fragments, voice flattening, or thesaurus dodging).
- Drafts and rewrites mutable prose with zero em dashes (`—`) or spaced double hyphens (` -- `) unless explicitly requested, preserving quotations, code, fixed strings, literary dialogue dashes, and en-dash ranges.
- Enforces no-cringe checks (voice ownership, proportion, reader fit, substance) and preserves owned voice across work, casual/WhatsApp, creative, technical, high-stakes, and Spanish/multilingual registers.
- Audits observable signals without rewriting and frames findings as writing signals, never proof of authorship.
- Respects narrow mechanical edit requests (spelling, typos, punctuation, grammar) without rewriting style.
- Runs local deterministic checks without network or model calls.

## Local checks

```bash
python3 skills/nuko-nova-unslop/scripts/unslop_lint.py --profile balanced draft.md
python3 skills/nuko-nova-unslop/scripts/preservation_guard.py source.md rewrite.md
```

Both helpers share Markdown source recognition in `markdown_source.py`, make no network or model calls, and never block client responses. `unslop_lint.py` checks English and Spanish deterministic signals across 7 families with cluster promotion and honors `<!-- unslop:ignore -->` directives; table prose stays lintable while `preservation_guard.py` checks code and tables for drift. Keep the bundled `scripts` directory together when copying helpers.

For development, run `pnpm install --frozen-lockfile` and `pnpm check`. See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

## ChatGPT MCP host

The Cloudflare Worker in `apps/mcp` serves a read-only doorway to the packaged skills. It runs no model, performs no rewrites, and accepts no user prose.

It speaks MCP `2026-07-28`, the stateless revision with no handshake, and still answers 2025-era clients such as ChatGPT through the SDK's stateless fallback. Both versions get the same tools, prompts, and skills.

- `load_nuko_nova_unslop` returns `skills/nuko-nova-unslop/SKILL.md`, version, commit SHA, and supporting reference names; `read_nuko_nova_reference` reads one named reference file (such as `tighten.md`).
- `load_super_tighten` returns the standalone `skills/super-tighten/SKILL.md` in one call.
- The `unslop`, `tighten`, and `super-tighten` prompts embed the same skill files for clients that offer prompts as commands. `unslop` takes an optional `profile` (`balanced`, `strict`, or `nuko-nova`) with argument completion. No prompt accepts prose.
- The official Skills extension (`io.modelcontextprotocol/skills`, SEP-2640), which ChatGPT's skill import uses, exposes `skills/list` and `skills/get` (each skill's frontmatter and a SHA-256 digest for every file), `resources/read` for `skill://` URIs, and `resources/directory/read` for skill folders.
- On `2026-07-28`, list and read results tell clients and shared caches they may reuse them for one hour; every result names the server.
- The server, its tools, and its prompts carry the Unslop icon, served at `/icon.png`. `/health` reports the skill version, source commit, and supported protocol versions.
- A Server Card (SEP-2127) at `/mcp/server-card`, listed in `/.well-known/ai-catalog.json`, lets clients and registries find the endpoint and its protocol versions before they connect.

Only files inside `skills/nuko-nova-unslop` and `skills/super-tighten` are embedded. Private transcripts, local paths, credentials, and automation data stay outside the package boundary.

```bash
pnpm install --frozen-lockfile
pnpm mcp:check
pnpm mcp:dev
```

Connect ChatGPT to the Worker's public `/mcp` URL with no authentication. After skill updates, rescan the MCP server and submit a new plugin version so ChatGPT imports the updated snapshot.

## Marketplace installation

Codex:

```bash
codex plugin marketplace upgrade nuko-nova-tools
codex plugin add nuko-nova-unslop@nuko-nova-tools
```

Claude Code:

```bash
claude plugin marketplace update nuko-nova-tools
claude plugin install nuko-nova-unslop@nuko-nova-tools --scope user
```

## Controlled evolution and source policy

`upstreams.lock.json` tracks reviewed commits for monitored public sources on a weekly review schedule. Upstream diffs are inspected manually before any behavioral change or pin acceptance (`scripts/check_upstreams.py --accept`). Third-party phrase corpora and external tools are not bundled. See [PROVENANCE.md](PROVENANCE.md), [NOTICE](NOTICE), and [docs/source-map.md](docs/source-map.md).

## Release boundary

A local commit is not a release until it is pushed, tagged, pinned by full SHA in both marketplace manifests, validated, and installed in each client. Render aligned marketplace entries after committing a release (`scripts/release_metadata.py` checks manifest, `CHANGELOG.md`, and `--ref` alignment):

```bash
python3 scripts/render_marketplace_entries.py \
  --sha <40-character-release-commit> \
  --ref nuko-nova-unslop-marketplace-v0.12.0
```

## License

Apache-2.0
