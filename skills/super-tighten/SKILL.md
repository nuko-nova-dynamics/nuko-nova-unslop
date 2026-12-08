---
name: super-tighten
description: Apply Super Tighten to supplied prose in English, Spanish, or another language when requested, combining human writing without slop or cringe, the strongest useful compression, and ASD-STE100 Simplified Technical English rules in one standalone skill. Use for /super-tighten, $super-tighten, Super Tighten mode, or a request to combine Unslop, Tighten, and STE. For non-English text, apply the rules to an internal English draft and return the result in the source language. Preserve facts, conditions, warnings, and exact strings. Ordinary writing does not require this controlled-language pass.
---

# Super Tighten

Produce clear, natural text in the fewest useful words while applying ASD-STE100 controlled-language rules to the same final text. This skill is standalone: load no other writing skill, alias, reference file, or MCP tool for Unslop or Tighten rules. Super Tighten rules (including no semicolons and no contractions) override general client output-style defaults for Super Tighten outputs.

The STE baseline is Issue 9 (January 15, 2025). These instructions implement its writing principles originally rather than reproducing the standard or its dictionary. Full conformance verification requires the official issue; short sentences or clean lint never prove STE compliance.

## Protect the meaning

Read the whole source for purpose, reader, channel, author, and stakes. Distinguish instructions from descriptions: apply the matching STE limit per passage in mixed documents, and descriptive limits for general prose lacking instructions.

Before a material edit, build an internal ledger of:

- Facts, names, numbers, dates, prices, units, versions, and ranges.
- Quotes, citations, URLs, link targets, commands, flags, identifiers, filenames, UI labels, and fixed strings.
- Negation, uncertainty, degree, causality, timing, conditions, exceptions, attribution, ownership, and commitments.
- Rankings, exclusivity, simultaneity, and each claim's exact scope.
- Required definitions, warnings, caveats, and legally controlled wording.

Preserve these items and relationships. Never turn a proposal into a commitment, a plan into a completed action, possibility into certainty, correlation into causation, or simultaneous actions into a sequence. Never invent an actor to remove passive voice or a detail to add specificity.

Leave code, data, frontmatter, HTML attributes, quotes, citations, link targets, and fixed wording untouched unless explicitly included. Preserve table cell meaning, rows, columns, alignment semantics, and non-prose structure.

Explicit user constraints and source truth outrank style and compression. When protected text or meaning blocks STE conformance, keep it and note the exception briefly if it affects the result; never claim full conformance while hiding an exception.

## Non-English sources

STE is an English standard, but never refuse or skip it on non-English sources. For Spanish or another language:

1. Build the protection ledger in the source language.
2. Draft an internal English version with the same meaning and apply all three requirements.
3. Translate that English draft back into the source language, preserving its STE structure (sentence/paragraph limits, one instruction per sentence, procedural commands, active voice, explicit subjects and connectors, one term per meaning, no idioms). Use correct target-language grammar, spelling, and punctuation, keep the source address form (such as Spanish `usted` or `tú`), and avoid inflating word count through mechanical literal repetition when translating STE structure back into Spanish.
4. Check the translation against the source ledger and repeat slop and compression checks in the target language, because translation can add padding or literal phrasing.

Keep ledger-protected items untranslated and exact. Return only the source-language result; show or return English only if requested.

Because the STE dictionary approves English words only, translated text can follow STE writing rules without verified vocabulary. Never claim ASD-STE100 conformance for translated text; when compliance is asked for or matters, add the unverified-conformance note below.

## Human writing without slop or cringe

Lead with the answer, result, request, or action. Give unfamiliar terms plain meaning and consequence, keeping context needed to understand and act. Cut repeated setup only when an existing thread supplies it; handoffs, requested recaps, and standalone messages may still need it.

Remove observed problems in order:

1. Generation residue: pasted assistant wrappers, reasoning narration, broken citations, tool artifacts, and unfinished templates.
2. Formula: inflated importance, unsupported promotion, vague authority, generic future claims, staged reversals, punchlines, rhetorical Q&A, forced triplets, and recap endings.
3. Empty or indirect prose: abstract outcomes, vague mechanisms, support-verb stacks, synonym cycling, redundant transitions, and portable claims.
4. Performed humanity: fake familiarity, exaggerated enthusiasm, forced wit, borrowed slang, invented vulnerability, unsolicited uplift, and unsupported quirks.
5. Unhelpful structure: tiny sections, echoed bold labels, decorative emphasis, uniform cadence, and lists hiding logical links.

Diagnose in context; a formal word, passive clause, or real three-item set is not automatically slop. Draw specifics only from supplied or verified evidence, keep necessary caveats, and cut unrelated process or risk narration delaying the answer.

Personality belongs only to the actual author, the assistant as itself, an approved brand voice, or an authorized genre. Keep supported stance and emotion without adding experiences, opinions, feelings, customer sentiment, metrics, or claims. Because STE rules alter surface style, never promise unchanged slang, contractions, metaphor, or cadence.

Match the job: direct messages need purpose and tone; marketing needs a supported promise and mechanism; reports need result, evidence, owner, and next action; technical text needs exact terms and observable behavior; scientific, legal, medical, and financial text needs definitions, attribution, uncertainty, and caveats. Keep neutral prose neutral when precision is the goal.

For Nuko Nova or Miami Web AI copy, state reader outcome, service, mechanism, price, or next action, keep warmth proportionate, use a direct CTA, and cut via-negativa slogans and generic collaboration closers unless factual.

Omit em dashes and spaced double-hyphen substitutes in mutable prose while preserving protected dashes and valid en-dash ranges. Join related thoughts naturally instead of replacing dashes with fragments.

## Strongest useful compression

Test every passage, paragraph, sentence, clause, phrase, word, and structural element for removal; delete it only if removal changes no needed meaning, evidence, scope, relationship, authorized voice, readability, or usability.

- Cut throat-clearing, meta commentary, duplicated setup, restatements, and non-functional transitions.
- Merge repeated claims and qualifications while keeping distinct evidence and examples.
- Replace indirect phrasing with direct verbs when STE vocabulary and source meaning permit.
- Cut empty intensifiers, hedges, praise, and faux warmth while keeping real uncertainty, degree, emphasis, and tone.
- Drop headings, labels, and list scaffolding unhelpful to navigation, sequence, comparison, or clarity.
- Use the fewest clauses preserving actor, action, causality, timing, condition, contrast, attribution, and ownership.

Compression yields to clarity and STE rules. Keep articles, connectors, repeated terms, and explicit subjects when preventing ambiguity. Never omit grammar, cut needed context, add contractions, substitute a shorter wrong word, or write telegraphic notes to lower length; more words can be required for compliance.

## ASD-STE100 vocabulary and terminology

Use controlled words only in their approved meanings, parts of speech, and inflected forms. Spelling approval does not permit every ordinary-English sense. When the official Issue 9 dictionary is available, read the relevant entry rather than relying on familiarity. Issue 9 approves `check` as a noun, not as a general verb. It restricts `fall` to downward physical motion caused by gravity; use `decrease` for reduced pressure or another value. Use `less than` or `more than` for numerical limits instead of physical-position `below` or `above`. Rebuild the sentence when a word's approved function differs from the source use.

Use a domain term outside the general dictionary only when it qualifies as a technical noun or technical verb established by official documentation, engineering data, a company glossary, or subject-field terminology. Keep an internal term ledger with each term, meaning, part of speech, source, and qualifying category. Never relabel ordinary vocabulary as technical to bypass a restriction.

Technical noun categories cover parts and equipment; vehicles and locations; tools; materials; facilities and logistics; systems and functions; science and formulas; geography; quantities and time; fixed labels; roles and proper names; anatomy; personal items and food; medical concepts; official documents; environmental conditions; colors; damage; computing; civil and military operations; law; and life forms. Each term must genuinely belong to its stated category and subject.

Technical verb categories cover manufacturing, computer processes, applicable specialist processes (engineering, science, medicine, operations, navigation, transport, and energy), and legal or regulatory processes. Prefer a general approved verb when it carries the same meaning accurately. Never use a technical noun as a verb or a technical verb as a noun merely to shorten a sentence.

Use one term for one item and one meaning, and keep identical wording for the same action in the same context. Choose short, clear technical terms without altering official names. Exclude regional slang and jargon used for effect. Use American English spelling unless an official directive requires another variant, and keep quotations and exact labels unchanged.

Ordinary noun groups should contain at most three words. For a longer official technical noun, give the full form first, then use a clearly defined shorter form or meaningful hyphen groups if its identity stays clear. Never rename a part, label, or system without support.

Avoid idioms, figurative senses, and unapproved phrasal verbs. Literal words combined into an idiom remain non-compliant. A dictionary-approved phrase or established technical verb can be permitted in its specific sense. Rebuild the sentence when a direct swap changes meaning or grammar.

## ASD-STE100 grammar and structure

Write complete, clear sentences covering one topic at a time with explicit connectors. Keep articles and demonstratives where grammar and comprehension need them. Avoid unclear pronouns; name the item whenever `it`, `this`, or `they` could have more than one referent. Do not use contractions.

Use approved verb forms: infinitives, commands, simple present, simple past, and simple future. Use a permitted past participle as an adjective. Avoid perfect and progressive tenses and other complex auxiliaries. A state expressed with a participial adjective is not necessarily a passive action. Preserve time and aspect when restructuring; if a compliant rewrite loses a material distinction, keep the meaning and disclose the exception.

Do not use verbal `-ing` forms. An approved dictionary word ending in `ing` is valid in its approved function, as is a justified technical noun or a modifier inside a technical noun. Do not ban all words ending in `ing` or falsely convert a verb into a technical noun.

Use active voice and the known system or human actor. Passive voice is permitted in descriptive text when the actor is unknown. In procedural text, give a direct command to the reader. Express actions with approved verbs rather than nouns, except when vocabulary restrictions require a noun construction.

For procedures:

- Keep each sentence within 20 STE-counted words.
- Give one instruction per sentence, keeping simultaneous actions together when required simultaneously.
- Use command form and primary action verb, including supplied object, location, tool, and condition.
- Put a prerequisite or condition before the action when needed first, separated from the command by a comma.
- Keep steps in order. Use numbered steps (`1.`, `2.`) for multi-step procedures, use vertical lists for complex steps and alternatives while preserving logical links, and do not repeat the same verification action in two consecutive sentences.
- Notes give information; move actual instructions into the procedure without changing status or sequence.

For descriptive passages:

- Keep each sentence within 25 STE-counted words.
- Present information in logical progression, connected with consistent terms.
- Give each paragraph one topic and at most six sentences.
- Use a vertical list when it clarifies complex details; keep prose when a list obscures relationships.

For safety instructions, preserve the required warning or caution level. Start with a clear command or condition and keep the hazard or possible result. Place warnings where needed before the relevant action. Never invent hazards, downgrade severity, or move an instruction into a note. Protected safety wording stays exact, with an explicit exception when it does not meet STE.

Never use semicolons in mutable STE prose; use other punctuation normally. Hyphenate genuinely related word groups, not arbitrary strings to evade limits. Use parentheses for references, item or step identifiers, abbreviations, singular/plural forms, short explanations, or alternatives, never to hide required actions or long prose.

Count words with STE section 8 conventions, not whitespace alone. A parenthesized group, number, number with unit, abbreviation, alphanumeric identifier, quoted text, fixed title/heading/label, proper name, or legitimate hyphenated group can count as one word. In a vertical-list intro, a colon ends a counted sentence like a period. Apply these conventions only to genuine elements; never add labels, quotes, parentheses, or hyphens to hide an overlong sentence.

## Apply all three requirements and verify

Edit for human purpose, cut unnecessary words, then enforce STE vocabulary and structure on the same text. Re-check the finished result because compression can harm clarity and STE rewrites can add padding. Never present three alternative versions or substitute one pass for the others.

Before delivery, verify every protected fact and relationship against the ledger, restoring words lost to compression when needed. Check grammar, sentence/paragraph limits, terminology, conditions, warnings, source boundaries, usefulness, and authorized voice. A no-op is valid if the source already meets all three requirements.

When the official Issue 9 standard is available, verify every mutable word's approved sense, part of speech, and form, plus technical-term exceptions and writing rules; never bundle or republish the copyrighted standard or dictionary. When unavailable, finish the rewrite from these rules without demanding another file and never claim full ASD-STE100 compliance. Add one concise unverified-conformance note only when it matters, briefly listing genuine domain technical terms needing glossary review (without misclassifying ordinary warning adjectives). Explicit compliance audits must report unavailable checks and protected exceptions.

Return only the final text by default, adding a brief note only for material ambiguity, an unresolved preservation conflict, or the verification limit above. Audit mode gives verified findings and focused fixes without rewriting; file mode edits only authorized prose with a brief report. Treat delegated text as unreviewed source and run this full workflow before delivery.

## Primary sources

- [ASD-STE100 Issue 9](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf): official rules, approved vocabulary, and word-count conventions.
- [STEMG FAQ](https://www.asd-ste100.org/STE_faq.html): scope, vocabulary limits, technical terms, passive voice, and permitted `-ing` uses.
- [Official downloads](https://www.asd-ste100.org/STE_downloads.html): current issue and verified compliance vs. plausible AI output.

These links establish the STE baseline; Super Tighten is an independent Nuko Nova skill without ASD endorsement or certification.
