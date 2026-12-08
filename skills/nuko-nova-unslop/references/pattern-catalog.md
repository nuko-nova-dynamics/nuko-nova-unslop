# Pattern catalog

Treat these as contextual signals. Diagnose clusters, purpose, and effect before editing; preserve quotes and valid genre conventions.

## Confidence levels

- **Leak:** Removable generation residue, not intended prose.
- **Strong:** Often weakens prose; confirm the span is not quoted, required, or genre-correct.
- **Contextual:** Edit only when repeating, obscuring meaning, or clashing with the voice.

## Generation leaks

| ID | Signal | Focused response |
| --- | --- | --- |
| `chatbot-artifact` | “Certainly,” “I hope this helps,” “let me know if,” pasted greetings | Cut wrapper; start with content. |
| `reasoning-artifact` | “Let's think step by step,” tool narration, hidden-process talk | Keep conclusion or action only. |
| `citation-leak` | Raw `oaicite`, `contentReference`, turn IDs, `utm_source=chatgpt.com`, broken markers | Repair from source or cut marker. |
| `placeholder-leak` | `[Your Name]`, “insert statistic,” `TODO`, `TBD`, template residue | Fill from supplied facts or flag gap. |
| `cutoff-disclaimer` | Training-cutoff wording or prose about missing info | Verify, state what is unknown, or cut. |

## Inflated meaning and authority

| ID | Signal | Focused response |
| --- | --- | --- |
| `significance-inflation` | “pivotal moment,” “testament to,” “marks a shift,” “plays a vital role” | State what happened and its supported consequence. |
| `promotional-fog` | “groundbreaking,” “world-class,” “game-changing,” “cutting-edge,” “vibrant” without proof | Name a supported feature, result, or constraint, or cut. |
| `vague-authority` | “experts say,” “studies show,” “industry reports suggest” without a source | Name a verified source or cut appeal. |
| `notability-list` | Media, customer, or award names stacked without context | Keep evidence advancing the point; invent nothing. |
| `generic-future` | “the future looks bright,” “exciting times lie ahead,” progress-as-destiny | End on plan, evidence, risk, or next action. |
| `formulaic-challenges` | “Despite challenges, X continues to thrive” | Name obstacle and sourced outcome. |
| `interpretive-label` | “This is crucial,” “this underscores,” “this signals that” | Let evidence carry weight or state judgment; keep literal technical uses. |
| `hedging-filler` | “It's worth noting that,” “it's important to note that” | State the point; drop setup. |

## Formula and staged rhetoric

| ID | Signal | Focused response |
| --- | --- | --- |
| `self-announcing-frame` | Announced roadmap, artificial legacy-vs-modern contrast, ungrounded stakes escalation | Open with answer or concrete claim; drop staging. |
| `signposting` | Throat-clearing (“let's dive in,” “without further ado,” “I hope this email finds you well”) | Start with substance. |
| `negative-reframe` | Staged “It's not X; it's Y” or “not X. Not Y. Just Z.” | State positive claim unless contrast informs; ordinary “not only... but also” is fine. |
| `via-negativa` | Value stated mainly as “No fees. No fuss. No surprises.” | State reader value from brief (strict in Nuko Nova). |
| `collaborative-cta` | Generic closer (“Let's build something together,” “Let's work together”) | Name concrete CTA (apply, book, start); strict in Nuko Nova. |
| `faux-conversational-opener` | Paragraph starting with “Honestly,” “Look,” “Let's be real,” | Cut staged opener and state claim (Strict, Nuko Nova). |
| `forced-three` | Three qualities, clauses, or fragments built for symmetry | Use natural number of supported points; keep real three-item sets. |
| `staccato-drama` | Runs of tiny sentences or choppy fragments built for punch | Join related thoughts; let one short sentence earn emphasis. |
| `colon-reveal` | Setup noun phrase before dramatic lowercase reveal | Use normal sentence; keep colons for lists, labels, quotes, explanations. |
| `fake-insider` | “Here's what nobody tells you,” “uncomfortable truth,” “part everyone misses” | Cut setup; let evidence carry claim. |
| `rhetorical-qa` | Question answered immediately for momentum | State answer unless question aids reader. |
| `false-range` | “From X to Y” whose endpoints form no real scale | Name actual scope, audience, or sequence. |
| `false-concession` | Staged “while X is important, what truly matters...” without tension | State actual trade-off or priority. |
| `generic-recap` | Final paragraph restating piece with “in conclusion,” “overall,” “ultimately” | Stop on last concrete point, consequence, or action. |
| `aphorism-formula` | “X is the currency of Y,” “in a world where...,” reusable mic-drop slogan | State concrete relationship. |

## Vague or assembled prose

| ID | Signal | Focused response |
| --- | --- | --- |
| `superficial-ing` | Trailing “highlighting,” “underscoring,” “showcasing,” “ensuring” clause | Cut or state supported mechanism or consequence. |
| `abstract-outcome` | “drive impact,” “unlock value,” “elevate experiences,” “transform workflows” | Name what changes, for whom, and how. |
| `portability-failure` | Sentence movable unchanged to another product, person, or sector | Add supported specifics or cut. |
| `copula-avoidance` | “serves as,” “stands as,” “boasts” dodging `is` or `has` | Use `is` or `has` unless role distinction matters. |
| `weak-verb-stack` | “has the ability to,” “make a decision,” nominalizations hiding action | Use `can`, `decide`, or direct verb. |
| `synonym-cycling` | Rotating labels for one person or system in one passage | Repeat clearest term. |
| `fake-specificity` | Exact-sounding number, quote, source, or anecdote absent from brief | Cut and restore honest uncertainty. |
| `corporate-therapist` | “lean into our strengths,” “foster alignment,” soft managerial abstractions | Name action, owner, decision, or behavior. |
| `spanish-calque` | English AI calques in Spanish (“en el mundo actual,” “profundicemos en,” “sin fisuras,” “desempeña un papel clave”) | Write natively in Spanish, keeping address form and exact terms. |

## Human without cringe

Never flatten an owned voice for being playful, intense, strange, or informal. Test cringe with four questions:

1. **Ownership:** Does this feeling, opinion, joke, or slang belong to an owned voice?
2. **Proportion:** Does intensity fit event, evidence, stakes, and relationship?
3. **Audience:** Would this author address this reader this way here?
4. **Substance:** Does the flourish carry meaning, or only perform humanity?

| ID | Signal | Focused response |
| --- | --- | --- |
| `fake-intimacy` | “We've all been there,” “you know the feeling,” “between you and me,” “trust me” | Drop claimed closeness unless relationship supports it. |
| `performative-personality` | Canned quirks (“plot twist,” “chef's kiss,” “mic drop,” “main character energy”) | Keep only if owned, audience-fit, substantive; else state fact. |
| `emotional-overreach` | Fake delight, outrage, urgency, or awe exceeding event | Lower temperature or add evidence; keep source emotion. |
| `faux-vulnerability` | Confession or intimate aside invented without source support | Cut; never donate feelings or experiences to a represented person. |
| `quirk-injection` | Unprompted slang, emojis, fragments, profanity, staged errors | Restore natural register; keep supported authorial quirks. |
| `motivational-uplift` | Unsolicited encouragement or life lessons tacked onto ordinary facts | Stop on fact, decision, or action unless uplift is the goal. |
| `narrative-cliche` | Stock body-language tells, melodramatic narrator glosses, theme-explaining endings | Show concrete action or sensory detail; let subtext stand. |

## Rhythm, structure, and formatting

| ID | Signal | Focused response |
| --- | --- | --- |
| `uniform-rhythm` | Sentences repeat one mid-length shape and cadence | Vary structure by meaning without filler. |
| `paragraph-uniformity` | Consecutive multi-sentence paragraphs mirror word count, sentence count, cadence | Vary paragraph weight to fit argument. |
| `opener-monotony` | Consecutive sentences in one paragraph repeat opening word | Vary clause openings naturally. |
| `tiny-sections` | Heading every few sentences or heading immediately restated | Merge into cohesive paragraphs or lead with substance. |
| `inline-label-list` | Repeated bold label, colon, and sentence echoing label | Use prose or cut echoing bold labels. |
| `list-addiction` | Bullets replace reasoning or narrative sequence | Use prose for sequence and causality; keep checklists and reference lists. |
| `decorative-emphasis` | Mechanical bolding, emoji headers, needless title case | Cut decoration adding no structure. |
| `dash-cluster` | Em dashes supply rhythm or fake punch | Restructure mutable prose via subordination, commas, colons, parentheses, or separate sentences before semicolons, never staccato fragments. Keep quoted, fixed, or requested dashes, en-dash ranges, and Spanish dialogue rayas (`—`). |
| `dash-substitute` | Spaced double hyphen (` -- `) standing in for em dash | Restructure; preserve CLI flags and fixed strings. |
| `transition-stack` | Repeated formulaic openers (“Moreover,” “Furthermore,” “Additionally,” “Sin embargo”) | Cut announcement transitions; link ideas directly. |
| `diff-anchored` | Docs narrate changes instead of current behavior | State current behavior unless writing changelog or migration guide. |

## Tone and relationship

| ID | Signal | Focused response |
| --- | --- | --- |
| `sycophancy` | Servile praise, agreement, performative delight | Answer substance; keep genuine warmth. |
| `permission-giving` | “Feel free to,” “don't hesitate,” “no dude en” diluting ask | State action, deadline, or contact path once. |
| `caveat-displacement` | Unrequested risk framing or process narration delaying answer | Lead with answer; keep caveats affecting accuracy, safety, legality, or next action. |
| `reader-context-gap` | Unfamiliar term, acronym, or choice lacks plain meaning and consequence | Explain unfamiliar terms first; skip glossing terms the audience knows. |
| `manufactured-soul` | Added opinion, first person, humor, or emotion absent from source | Cut invented stance; keep personality inside an owned voice. |
| `sterile-polish` | Every paragraph equally tidy despite distinctive source voice | Restore supported edge, uncertainty, asides, or unevenness. |
| `anti-slop-overcorrection` | Choppy fragment runs, cold minimalism, flattened voice, dodging domain terms | Restore subordination, ordinary warmth, owned voice, and exact terms. |

## Contextual word bank

Review `delve`, `landscape`, `robust`, `seamless`, `leverage`, `transform`, `foster`, `pivotal`, `nuanced`, `tapestry`, `testament`, `underscore`, `streamline`, `unlock`, `empower`, and `elevate` when clustered or displacing plainer words. None are banned in quotes, accurate technical usage (`robust` regression, financial `leverage`), historical prose, or established voice.

Passive voice, adverbs, parentheses, curly quotes, Oxford commas, hyphenated compounds, transitions, and three-item lists are normal language; flag observed failures, not mere presence.

## Signs to preserve

- unusual, verifiable detail
- mixed feelings or unresolved tension
- era-bound references and subcultural language
- defendable first-person judgments
- clear long sentences mixed with short ones
- genuine asides and self-corrections
- technically necessary terms and caveats
- deliberate repetition
- sample-supported punctuation (except mutable em dashes unless requested)

Good human writing may be polished, formal, complex, or grammatically perfect.

## Deterministic linter coverage

`scripts/unslop_lint.py` checks English and Spanish signals across 7 families (`leak`, `inflation`, `rhetoric`, `vagueness`, `cringe`, `rhythm_structure`, `lexical`). Paragraphs hitting 2+ families (or 3+ signals) cluster: `balanced` surfaces contextual rules (`info`) only when cluster-promoted (or label-echoing for `inline-label-list`), while `strict` and `nuko-nova` surface eligible contextual findings directly.

Deterministic checks cover all leak rules (including `utm_source=chatgpt.com`), strong and contextual phrases (`generic-conclusion` covers `generic-recap` and `generic-future`; `via-negativa` and `collaborative-cta` run in `nuko-nova`; `faux-conversational-opener` and `dash-substitute` run in `strict` and `nuko-nova`), `dash-cluster`, `transition-stack`, rhythm (`staccato-drama`, `uniform-rhythm`, `paragraph-uniformity`, `opener-monotony`), structure (`tiny-sections`, `inline-label-list`), and `watched-vocabulary`.

The linter masks code, URLs, link targets, frontmatter, HTML comments/tags, blockquotes, and quotes; exempts CLI `--` flags, owned/cited studies, technical/financial collocations (statistical `robust`, financial `leverage`, historical Spanish `revolucionario`, electrical `transformador`), balanced structural label dashes, and Spanish dialogue rayas (`—`) in all profiles; and supports `<!-- unslop:ignore [rule] -->`, `<!-- unslop:disable [rule] -->`, and `<!-- unslop:enable [rule] -->`. Voice ownership, emotional proportion, relationship fit, SlopShape framing, narrative clichés, caveat relevance, and reader context remain editorial judgments.
