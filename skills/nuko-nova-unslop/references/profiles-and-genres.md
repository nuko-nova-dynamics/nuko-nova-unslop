# Profiles and genres

Use the narrowest profile that satisfies the request. A profile changes sensitivity and output conventions; it does not override facts, voice evidence, or genre requirements.

## Balanced profile

Use by default.

- Diagnose clusters and effects rather than banning isolated words or punctuation.
- Make minimum-effective edits.
- When auditing supplied text, treat intentional em dashes, parentheses, lists, headings, passive voice, and formal vocabulary as normal authorial choices unless they cluster into a rhythm problem.
- When drafting or rewriting mutable prose, follow the zero-em-dash house preference (prefer subordination, commas, colons, parentheses, or separate sentences before semicolons, never staccato fragments) unless the user explicitly requests em dashes for the current piece. Leave quotations, fixed strings, and valid en-dash ranges untouched; a voice sample alone does not override this preference.
- Preserve a clean human sentence even when it contains a watched word.
- Return finished prose only (or the unchanged source with no preamble when clean), keeping notes short when requested.

This profile is safest for normal editing, professional documents, technical work, and unknown authors.

## Strict profile

Use when the user explicitly asks to “unslop,” “de-AI,” remove obvious ChatGPT habits, or apply a hard surface cleanup.

- Remove generation leaks and formulaic structures aggressively.
- Enforce the zero-em-dash preference above on all mutable prose unless requested for the current piece.
- Remove decorative emojis, mechanical bold-label lists, needless title case, and tiny sections.
- Replace watched vocabulary when generic, promotional, or clustered.
- Break repeated mid-length cadence without creating artificial fragments.
- Run a second pass for residue, then a preservation pass for over-editing.

Strict does not mean casual, opinionated, slang-heavy, quirky, or imperfect on purpose.

## Nuko Nova profile

Use for Nuko Nova Dynamics, Miami Web AI, or an explicit Nuko Nova house-style request.

Voice: precise, confident, direct, warm, and grounded in what the reader gets or can do.

### House rules

- State delivered value positively. Convert via-negativa slogans such as “No surprises” into grounded visibility from the brief (scope, cost visibility, process, or guarantee) rather than generic hype.
- Avoid manufactured triplets or comma-separated adjective piles; keep real three-step product flows or factual sets.
- Cut contrastive countdowns and setup reversals unless expressing genuine positioning required by the brief.
- Name the service, mechanism, timeline, price, evidence, or outcome; avoid generic “AI tools,” “innovative solutions,” and unsupported superlatives.
- Prefer reader-outcome framing over adjectives about the company.
- Keep warmth and confidence proportionate; avoid fake familiarity, forced cleverness, canned vulnerability, and borrowed slang.
- Use direct calls to action (“Start your project,” “Apply,” “Book a call”), on its own line when fitting; avoid generic “Let's build together” closers.
- Apply the zero-em-dash house preference above to all new house copy.
- End when the point is made. Confidence often needs no reassurance line.

### Valid exceptions

A three-item list can be a real product flow, a negative line can define a boundary, and a familiar transition can fit the author's voice. Keep an exception carrying real information outside a template cluster.

## Genre defaults

### Email and direct messages

- Lead with the request, decision, update, or reason for writing.
- Keep relationship-preserving warmth without canned greetings or servility.
- Name concrete owners, dates, links, and next actions.
- Never turn a personal message into corporate copy or claim unearned closeness.

### Casual messages (WhatsApp, text, chat with friends)

- Match the relationship's natural brevity, warmth, and register (contractions, casual openings, or light slang only if source- or voice-supported).
- Skip formal greetings, sign-offs, corporate phrasing, and memo scaffolding unless the thread uses them.
- Keep practical details (times, places, links) clear without stiffening the message.

### Replies in an existing conversation

Judge what the reader already knows from the visible thread. Lead with the answer or decision and cut delaying setup while keeping context needed to act or preserve uncertainty, scope, and exact identifiers. Never assume shared context when earlier messages are unavailable or the reply must stand alone; requested recaps or handoffs may repeat established facts.

### Product and marketing copy

- Make one clear promise backed by mechanism or evidence.
- Keep claims within what the product actually does; never invent customers, awards, metrics, testimonials, or benchmarks.
- Use headings and CTAs for navigation, not decoration.
- Check metadata, schema text, alt text, and repeated components alongside visible copy.

### Technical documentation

- Protect identifiers, commands, filenames, versions, URLs, and code samples.
- Describe present behavior; reserve diff narration for release notes and migrations.
- Keep lists, tables, headings, and passive constructions when aiding reference use.
- Prefer mechanisms and observable behavior over feelings about developer experience.

### Reports and executive updates

- Lead with the decision, result, variance, risk, or request.
- Name evidence and ownership; preserve uncertainty on incomplete data.
- Avoid generic strategic conclusions and unlabeled confidence.
- Use bullets for scan-ready facts and prose for reasoning and causal links.

### Essays, posts, and opinion

- Preserve stance, doubt, humor, tension, digressions, and lived detail without inventing any to “add soul.”
- Let rhythm follow the argument; avoid rows of engineered punchlines.
- Keep humor, slang, vulnerability, and emotional intensity only when author and audience support them.
- End on an earned image, consequence, judgment, or unresolved question.

### Creative and narrative writing

- Suspend “answer first” and memo endings; let pacing, subtext, sensory detail, and open endings carry the scene.
- Protect voice quirks, dialect, rhythm, intentional ambiguity, and Spanish literary dialogue rayas (`—`).
- Cut stock body-language clichés, melodramatic narrator glosses, and theme-explaining endings that tell the reader what to feel.

### Multilingual and Spanish prose

- Write natively in the target language instead of translating English templates word for word.
- In Spanish, preserve the source's form of address (`tú`, `usted`, `vos`), opening `¿` and `¡`, literary dialogue rayas (`—`), and untranslated UI labels, product names, or quotations.
- Cut English AI calques (such as `"en el mundo actual"`, `"profundicemos en"`, `"desempeña un papel clave"`, `"sin fisuras"`, `"lleva tu negocio al siguiente nivel"`).

### Applications and career material

- Preserve claim provenance and employment facts.
- Name concrete scope, actions, systems, and outcomes without inflating ownership.
- Match role vocabulary only when record-supported; avoid generic enthusiasm, keyword stuffing, and unsupported metrics.

### Academic and scientific writing

- Preserve citations, hedging, methods language, equations, passive voice, and field terms when appropriate.
- Cut unsupported significance inflation; never trade precision for conversational tone.

### Legal, medical, financial, policy, and compliance writing

- Use a neutral, exact register preserving definitions, caveats, warnings, uncertainty, and review gates.
- Verify current authority when conclusions depend on unstable facts.
- Never add personality merely to satisfy a humanizer prompt.

### UI copy

- Fit control, state, and user action; preserve exact product terms and accessibility meaning.
- Prefer direct labels and error recovery over cleverness; skip helper text when the UI is clear.

## Dial settings

Set internally from the brief instead of one fixed style:

| Dial | Lower setting | Higher setting |
| --- | --- | --- |
| Directness | gentle, relationship-preserving | concise, explicit |
| Warmth | formal, restrained | personal, conversational |
| Personality | invisible editor | distinctive authorial presence |
| Density | spacious, accessible | compressed, expert-facing |
| Evidence | experiential | sourced, quantified |
| Polish | rough human texture | publication-ready finish |

Changing a dial requires evidence from user, source, relationship, genre, or channel; never assume “human” means high personality, high emotion, low polish, or staged imperfection.
