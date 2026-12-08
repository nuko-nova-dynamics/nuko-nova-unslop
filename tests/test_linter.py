from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SCRIPT = ROOT / "skills" / "nuko-nova-unslop" / "scripts" / "unslop_lint.py"
sys.path.insert(0, str(SCRIPT.parent))
import unslop_lint as MODULE


def rule_ids(text: str, profile: str) -> set[str]:
    return {finding.rule_id for finding in MODULE.lint_text(text, profile)}


class LinterTests(unittest.TestCase):
    def test_bom_prefixed_first_fence_masks_code_only(self) -> None:
        text = "\ufeff```text\ndelve\n```\n\ndelve\n"
        findings = [f for f in MODULE.lint_text(text, "strict") if f.rule_id == "watched-vocabulary"]
        self.assertEqual([(f.line, f.column) for f in findings], [(5, 1)])

    def test_eval_matrix(self) -> None:
        cases = json.loads((ROOT / "tests" / "eval-cases.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case=case["name"]):
                text = (FIXTURES / case["file"]).read_text(encoding="utf-8")
                findings = MODULE.lint_text(text, case["profile"])
                ids = {finding.rule_id for finding in findings}
                self.assertTrue(set(case["required_rules"]) <= ids, ids)
                self.assertFalse(set(case["forbidden_rules"]) & ids, ids)
                if "max_findings" in case:
                    self.assertLessEqual(len(findings), case["max_findings"], findings)

    def test_code_and_link_targets_are_exempt(self) -> None:
        text = "Use `delve` as the enum name. See [documentation](https://example.com/testament)."
        ids = rule_ids(text, "strict")
        self.assertNotIn("watched-vocabulary", ids)

    def test_fenced_code_requires_a_blank_matching_closer(self) -> None:
        for fence in ("```", "~~~"):
            with self.subTest(fence=fence):
                text = (
                    "Context before the sample is ordinary prose.\n"
                    f"{fence}\n"
                    f"{fence}python\n"
                    "The delve example stays protected.\n"
                    f"{fence}\n"
                    "The prose after the sample still says leverage.\n"
                )
                findings = MODULE.lint_text(text, "strict")
                vocabulary_lines = [
                    finding.line for finding in findings if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary_lines, [6])
                self.assertNotIn("staccato-drama", {finding.rule_id for finding in findings})

    def test_longer_and_unclosed_fences_keep_examples_protected(self) -> None:
        longer = (
            "Context before the sample is ordinary prose.\n"
            "````markdown\n"
            "```text\n"
            "The delve example stays protected.\n"
            "```\n"
            "````\n"
            "The prose after the sample still says leverage.\n"
        )
        longer_lines = [
            finding.line
            for finding in MODULE.lint_text(longer, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(longer_lines, [7])

        unclosed = (
            "Context before the sample is ordinary prose.\n"
            "```markdown\n"
            "The delve example stays protected to the end.\n"
        )
        self.assertNotIn("watched-vocabulary", rule_ids(unclosed, "strict"))

    def test_nested_markdown_fences_leave_following_prose_visible(self) -> None:
        text = (FIXTURES / "markdown-source.md").read_text(encoding="utf-8")
        vocabulary = [
            (finding.line, finding.column, finding.excerpt)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(
            vocabulary,
            [
                (6, 26, "The visible summary says leverage."),
                (13, 24, "The next sentence says streamline."),
                (18, 23, "A final sentence says empower."),
                (22, 10, "| Copy | seamless |"),
            ],
        )

    def test_fenced_code_in_list_and_quote_containers(self) -> None:
        cases = (
            ("- ```text\n  delve\n  ```\nOutside prose says leverage.\n", 4),
            ("1. item\n\n   ```text\n   delve\n   ```\nOutside prose says leverage.\n", 6),
            ("> ```text\n> delve\n> ```\nOutside prose says leverage.\n", 4),
            ("- > ```text\n  > delve\n  > ```\nOutside prose says leverage.\n", 4),
        )
        for text, visible_line in cases:
            with self.subTest(markdown=text):
                vocabulary = [
                    (finding.line, finding.excerpt)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(visible_line, "Outside prose says leverage.")])

    def test_unclosed_container_fence_ends_when_container_exits(self) -> None:
        for text in (
            "- ```text\n  delve\nOutside prose says leverage.\n",
            "> ```text\n> delve\nOutside prose says leverage.\n",
        ):
            with self.subTest(markdown=text):
                vocabulary_lines = [
                    finding.line
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary_lines, [3])

    def test_backtick_in_fence_info_string_does_not_hide_prose(self) -> None:
        text = "```bad`info\nThe prose says leverage.\n"
        vocabulary = [
            (finding.line, finding.column)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary, [(2, 16)])

    def test_nested_fence_crlf_offsets_follow_original_text(self) -> None:
        text = "- ```text\r\n  delve\r\n  ```\r\nOutside prose says leverage.\r\n"
        vocabulary = [
            (finding.line, finding.column, finding.excerpt)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary, [(4, 20, "Outside prose says leverage.")])

    def test_independent_table_prose_remains_lintable(self) -> None:
        text = "| Area | Description |\n| --- | --- |\n| Copy | leverage |\n"
        vocabulary = [
            (finding.line, finding.column)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary, [(3, 10)])

    def test_frontmatter_and_html_comments_are_exempt(self) -> None:
        text = (
            "\ufeff---\r\n"
            "title: Delve into the launch\r\n"
            "todo: TODO\r\n"
            "---\r\n"
            "<!-- Certainly! Leverage this hidden note. -->\r\n"
            "The visible prose says leverage.\r\n"
        )
        findings = MODULE.lint_text(text, "strict")
        vocabulary = [finding for finding in findings if finding.rule_id == "watched-vocabulary"]
        self.assertEqual([(finding.line, finding.excerpt) for finding in vocabulary], [(6, "The visible prose says leverage.")])
        ids = {finding.rule_id for finding in findings}
        self.assertNotIn("placeholder-leak", ids)
        self.assertNotIn("chatbot-artifact", ids)

    def test_non_prose_markdown_syntax_is_exempt(self) -> None:
        text = (
            "<section data-term='delve'>Visible copy says leverage.</section>\n"
            "\n"
            "[delve]: https://example.com/reference\n"
            "\n"
            "    delve = config['value']\n"
            "\n"
            "Visible prose says robust.\n"
        )
        findings = MODULE.lint_text(text, "strict")
        vocabulary = [finding for finding in findings if finding.rule_id == "watched-vocabulary"]
        self.assertEqual(
            [(finding.line, finding.column, finding.excerpt) for finding in vocabulary],
            [
                (1, 46, "<section data-term='delve'>Visible copy says leverage.</section>"),
                (7, 20, "Visible prose says robust."),
            ],
        )

    def test_angle_bracket_prose_is_not_mistaken_for_an_html_tag(self) -> None:
        text = 'For n < Node, the robust tail remains visible > baseline.'
        self.assertIn("watched-vocabulary", rule_ids(text, "strict"))

    def test_multiline_html_attributes_are_not_prose(self) -> None:
        for newline in ("\n", "\r\n"):
            for tag in ("input", "section"):
                with self.subTest(newline=newline, tag=tag):
                    text = newline.join((
                        f"<{tag}",
                        "  data-term='leverage'",
                        "  disabled",
                        ">Visible prose says leverage.",
                        f"</{tag}>",
                        "Visible prose says leverage.",
                        "",
                    ))
                    vocabulary = [
                        (finding.line, finding.column)
                        for finding in MODULE.lint_text(text, "strict")
                        if finding.rule_id == "watched-vocabulary"
                    ]
                    self.assertEqual(vocabulary, [(4, 21), (6, 20)])

    def test_multiline_html_values_and_self_closing_tags_are_exempt(self) -> None:
        for quote in ("'", '"'):
            with self.subTest(quote=quote):
                text = (
                    "<input\n"
                    "  data-term\n"
                    f"  = {quote}leverage\n"
                    f"TODO > delve{quote}\n"
                    "/>\n"
                    "Visible prose says leverage.\n"
                )
                findings = MODULE.lint_text(text, "strict")
                self.assertEqual(
                    [(finding.line, finding.column) for finding in findings
                     if finding.rule_id == "watched-vocabulary"],
                    [(6, 20)],
                )
                self.assertNotIn("placeholder-leak", {finding.rule_id for finding in findings})

    def test_multiline_tag_masking_preserves_offsets_and_line_endings(self) -> None:
        text = "<input\r\n\tdata-term='leverage'\r\n/>\r\nVisible prose says leverage.\r\n"
        masked = MODULE.mask_exempt_spans(text)
        self.assertEqual(len(masked), len(text))
        self.assertEqual(
            [(index, char) for index, char in enumerate(masked) if char in "\r\n"],
            [(index, char) for index, char in enumerate(text) if char in "\r\n"],
        )
        self.assertEqual(masked.index("leverage"), text.rindex("leverage"))

    def test_multiline_angle_prose_and_incomplete_tags_stay_visible(self) -> None:
        for text in (
            "For n < Node,\nthe robust tail remains visible > baseline.",
            "<input\n  data-term='leverage'\n",
            "<input\n  @invalid='leverage'\n/>",
            "<section\n  title='leverage\n>",
        ):
            with self.subTest(text=text):
                self.assertIn("watched-vocabulary", rule_ids(text, "strict"))

    def test_protected_prefix_does_not_invent_a_blockquote(self) -> None:
        for text in (
            "<b>>Visible prose says leverage.</b>\n",
            "`x`>Visible prose says leverage.\n",
        ):
            with self.subTest(text=text):
                vocabulary = [
                    (finding.line, finding.column)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(1, 24)])
        quoted = ">Visible prose says leverage.\nVisible prose says robust.\n"
        vocabulary = [
            (finding.line, finding.column)
            for finding in MODULE.lint_text(quoted, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary, [(2, 20)])

    def test_html_openers_in_protected_source_do_not_hide_later_prose(self) -> None:
        cases = (
            ('```html\n<input title="\n```\n', 4),
            ('`<input title="`\n', 2),
            ('<!-- <input title=" -->\n', 2),
            ('---\ntitle: <input title="\n---\n', 4),
            ('    <input title="\n\n', 3),
        )
        for prefix, line in cases:
            with self.subTest(prefix=prefix):
                text = prefix + 'Visible prose says leverage."> tail.\n'
                vocabulary = [
                    (finding.line, finding.column)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(line, 20)])

    def test_html_closers_in_protected_source_do_not_hide_earlier_prose(self) -> None:
        for suffix in ("`'>`\n", "```html\n'>\n```\n", "<!-- '> -->\n"):
            with self.subTest(suffix=suffix):
                text = "<input title='\nVisible prose says leverage.\n" + suffix
                vocabulary = [
                    (finding.line, finding.column)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(2, 20)])

    def test_literal_markup_inside_html_attributes_remains_exempt(self) -> None:
        cases = (
            ("<span data-term='leverage' data-code='`x`'>Visible prose says robust.</span>\n", 1, 63),
            ("<span data-term='leverage' title='<!-- note -->'>Visible prose says robust.</span>\n", 1, 69),
            ('<span title="leverage\n```text\nliteral\n```\n">Visible prose says robust.</span>\n', 5, 22),
        )
        for text, line, column in cases:
            with self.subTest(text=text):
                vocabulary = [
                    (finding.line, finding.column)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(line, column)])

    def test_indented_list_prose_remains_lintable(self) -> None:
        text = "- Review notes\n\n    This robust plan is still list prose.\n"
        self.assertIn("watched-vocabulary", rule_ids(text, "strict"))

    def test_leading_thematic_break_is_not_frontmatter(self) -> None:
        text = "---\nDelve into the details.\n---\nThe rest is ordinary prose.\n"
        findings = MODULE.lint_text(text, "strict")
        vocabulary_lines = [
            finding.line for finding in findings if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary_lines, [2])

    def test_comment_marker_inside_inline_code_does_not_hide_prose(self) -> None:
        text = "Use `<!--` as the token. The visible prose says leverage."
        findings = MODULE.lint_text(text, "strict")
        vocabulary = [finding for finding in findings if finding.rule_id == "watched-vocabulary"]
        self.assertEqual(len(vocabulary), 1)
        self.assertEqual(vocabulary[0].line, 1)

    def test_indented_code_inside_list_containers_is_exempt(self) -> None:
        text = (FIXTURES / "indented-code.md").read_text(encoding="utf-8")
        vocabulary = [
            (finding.line, finding.excerpt)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(
            vocabulary,
            [
                (7, "The visible list prose says robust."),
                (9, "with seamless wrapped text."),
                (15, "The closing prose says empower."),
            ],
        )

    def test_indented_code_measures_tab_columns(self) -> None:
        # Fixtures cannot contain tabs, so these cases stay inline.
        cases = (
            "Intro prose.\n\n  \tdelve = config['tabs']\n\nVisible prose says robust.\n",
            "- Intro step.\n\n  \t  delve = config['tabs']\n\nVisible prose says robust.\n",
        )
        for text in cases:
            with self.subTest(text=text):
                vocabulary = [
                    (finding.line, finding.column)
                    for finding in MODULE.lint_text(text, "strict")
                    if finding.rule_id == "watched-vocabulary"
                ]
                self.assertEqual(vocabulary, [(5, 20)])

    def test_fence_opener_indentation_is_measured_in_columns(self) -> None:
        # A space plus a tab reaches column four, so this is indented code, not
        # an unclosed fence that would hide every later line.
        text = "Intro prose.\n\n \t```\n\nVisible prose says robust.\n"
        vocabulary = [
            (finding.line, finding.column)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary, [(5, 20)])

    def test_unclosed_html_comment_is_protected_to_end(self) -> None:
        text = "Visible leverage.\n<!-- TODO: delve into the hidden draft.\n"
        findings = MODULE.lint_text(text, "strict")
        vocabulary_lines = [
            finding.line for finding in findings if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(vocabulary_lines, [1])
        self.assertNotIn("placeholder-leak", {finding.rule_id for finding in findings})

    def test_sentence_initial_chatbot_openers_match(self) -> None:
        self.assertIn("chatbot-artifact", rule_ids("Certainly, the report is attached.", "balanced"))
        self.assertIn("chatbot-artifact", rule_ids("Of course! The rollout is on track.", "balanced"))

    def test_mid_sentence_of_course_is_not_flagged(self) -> None:
        self.assertNotIn("chatbot-artifact", rule_ids("She was, of course, right about the cache.", "balanced"))

    def test_human_email_closer_is_not_flagged(self) -> None:
        self.assertNotIn("chatbot-artifact", rule_ids("Let me know if Thursday still works for the handoff.", "balanced"))
        self.assertIn("chatbot-artifact", rule_ids("Let me know if you would like me to expand this section.", "balanced"))

    def test_curly_apostrophes_match_phrase_rules(self) -> None:
        self.assertIn("collaborative-cta", rule_ids("Let’s build something together.", "nuko-nova"))
        self.assertIn("negative-reframe", rule_ids("It’s not just a dashboard; it’s a platform.", "balanced"))

    def test_ordinary_correlatives_are_not_negative_reframes(self) -> None:
        text = (FIXTURES / "ordinary-correlatives.md").read_text(encoding="utf-8")
        for profile in ("balanced", "strict", "nuko-nova"):
            with self.subTest(profile=profile):
                self.assertNotIn("negative-reframe", rule_ids(text, profile))
                self.assertIn("negative-reframe", rule_ids(
                    "It's not just a calendar; it's a revolution.", profile
                ))

    def test_cutoff_disclaimer_is_flagged(self) -> None:
        self.assertIn("cutoff-disclaimer", rule_ids("As of my last knowledge update, the API had no retry limit.", "balanced"))

    def test_hedging_filler_is_flagged(self) -> None:
        self.assertIn("hedging-filler", rule_ids("It's worth noting that the deadline moved to Friday.", "balanced"))

    def test_interpretive_connector_is_profile_scoped(self) -> None:
        text = "This underscores the need for faster reviews."
        self.assertIn("interpretive-label", rule_ids(text, "strict"))
        self.assertNotIn("interpretive-label", rule_ids(text, "balanced"))
        self.assertNotIn("interpretive-label", rule_ids("This signals the scheduler to stop the worker.", "strict"))

    def test_via_negativa_covers_house_nouns(self) -> None:
        self.assertIn("via-negativa", rule_ids("No prep. No fuss. No fees.", "nuko-nova"))

    def test_en_dash_ranges_are_never_dash_findings(self) -> None:
        self.assertNotIn("dash-cluster", rule_ids("Sales grew 12% across 2019–2024 in every region.", "strict"))

    def test_structural_dashes_remain_contextual_in_balanced_profile(self) -> None:
        text = "- **Speed** — the build finishes in four seconds.\n## [3.21.0] — 2026-07-30\n"
        self.assertNotIn("dash-cluster", rule_ids(text, "balanced"))
        self.assertIn("dash-cluster", rule_ids(text, "strict"))

    def test_quoted_dashes_and_patterns_are_exempt(self) -> None:
        text = 'The contract says, “No prep — no fees.” Keep that language exact.'
        self.assertNotIn("dash-cluster", rule_ids(text, "nuko-nova"))
        self.assertNotIn("via-negativa", rule_ids(text, "nuko-nova"))

    def test_quote_boundaries_do_not_hide_visible_prose(self) -> None:
        text = (FIXTURES / "quote-boundaries.md").read_text(encoding="utf-8")
        expected_words = ["leverage"] * 5 + ["robust"] * 2
        expected = [
            (line_number, line.index(word) + 1)
            for line_number, (line, word) in enumerate(
                zip(text.splitlines(), expected_words), start=1
            )
        ]
        actual = [
            (finding.line, finding.column)
            for finding in MODULE.lint_text(text, "strict")
            if finding.rule_id == "watched-vocabulary"
        ]
        self.assertEqual(actual, expected)
        masked = MODULE.mask_exempt_spans(text)
        self.assertEqual(len(masked), len(text))
        self.assertEqual(
            [i for i, char in enumerate(masked) if char == "\n"],
            [i for i, char in enumerate(text) if char == "\n"],
        )

    def test_markdown_blockquotes_are_exempt(self) -> None:
        text = "> Certainly! No prep — no fees.\n\nThe quoted wording must remain exact."
        ids = rule_ids(text, "nuko-nova")
        self.assertNotIn("chatbot-artifact", ids)
        self.assertNotIn("dash-cluster", ids)
        self.assertNotIn("via-negativa", ids)

    def test_spaced_double_hyphen_is_not_a_dash_workaround(self) -> None:
        text = "The launch slipped -- the vendor missed the deadline."
        self.assertIn("dash-substitute", rule_ids(text, "strict"))
        self.assertNotIn("dash-substitute", rule_ids("Run npm install --save-dev today.", "strict"))

    def test_encoded_em_dashes_use_original_positions_and_protected_boundaries(self) -> None:
        entities = ("&mdash;", "&#8212;", "&#0008212;", "&#x2014;", "&#X002014;")
        for entity in entities:
            with self.subTest(entity=entity):
                text = f"Context.\nThe queue filled {entity} processing stopped."
                for profile in ("strict", "nuko-nova"):
                    findings = [f for f in MODULE.lint_text(text, profile) if f.rule_id == "dash-cluster"]
                    self.assertEqual([(f.line, f.column) for f in findings], [(2, 18)])
                self.assertNotIn("dash-cluster", rule_ids(text, "balanced"))
                for protected in (f"`{entity}`", f'"The queue {entity} stopped."',
                                  f"[queue](https://example.test/{entity})", f"<!-- {entity} -->"):
                    self.assertNotIn("dash-cluster", rule_ids(protected, "strict"))
        for literal in ("&amp;mdash;", "&MDASH;", "&#8212", "&#x2013;", "&#00008212;", "&#x0002014;", r"\&mdash;"):
            self.assertNotIn("dash-cluster", rule_ids(f"The queue {literal} stopped.", "strict"))
        self.assertIn("dash-cluster", rule_ids(r"The queue \\&mdash; stopped.", "strict"))
        cluster = " ".join(f"The queue {entity} stopped." for entity in entities)
        self.assertIn("dash-cluster", rule_ids(cluster, "balanced"))

    def test_single_prose_em_dash_flagged_in_house_profile(self) -> None:
        text = "The launch slipped a week — the vendor missed the deadline."
        self.assertIn("dash-cluster", rule_ids(text, "nuko-nova"))
        self.assertIn("dash-cluster", rule_ids(text, "strict"))
        self.assertNotIn("dash-cluster", rule_ids(text, "balanced"))

    def test_checklists_are_not_staccato(self) -> None:
        self.assertNotIn("staccato-drama", rule_ids("- Run tests.\n- Fix lint.\n- Ship it.\n", "balanced"))
        self.assertIn("staccato-drama", rule_ids("Fast. Simple. Powerful.", "balanced"))

    def test_ellipsis_continuations_keep_the_whole_sentence_in_rhythm_checks(self) -> None:
        for ellipsis in ("...", "…"):
            with self.subTest(ellipsis=ellipsis):
                text = f"We kept the lights on {ellipsis} just in case. Nobody came. We locked up."
                self.assertNotIn("staccato-drama", rule_ids(text, "balanced"))
                text += " Rain started."
                finding = next(f for f in MODULE.lint_text(text) if f.rule_id == "staccato-drama")
                self.assertEqual((finding.line, finding.column), (1, text.index(" Nobody came") + 1))
        self.assertIn("staccato-drama", rule_ids(
            "We kept the lights on ... Just in case. Nobody came. We locked up.", "balanced"))

    def test_section_headings_are_not_consecutive_prose_sentences(self) -> None:
        text = "## Is the cache ready?\n\n```sh\ncachectl ping\n```\n\n## Is the database ready?\n\n```sh\ndbctl ping\n```\n\n## Are workers registered?\n"
        self.assertNotIn("staccato-drama", rule_ids(text, "balanced"))
        self.assertIn("promotional-fog", rule_ids("## A game-changing launch!", "balanced"))
        text += "\nFast. Simple. Powerful."
        finding = next(f for f in MODULE.lint_text(text) if f.rule_id == "staccato-drama")
        self.assertEqual((finding.line, finding.column), (15, 1))

    def test_canned_personality_is_contextual_and_profile_scoped(self) -> None:
        text = "Plot twist: the migration worked. Chef's kiss."
        self.assertIn("performative-personality", rule_ids(text, "strict"))
        self.assertIn("performative-personality", rule_ids(text, "nuko-nova"))
        self.assertNotIn("performative-personality", rule_ids(text, "balanced"))

    def test_fake_intimacy_is_contextual_and_profile_scoped(self) -> None:
        text = "We've all been there. Trust me on this."
        self.assertIn("fake-intimacy", rule_ids(text, "strict"))
        self.assertIn("fake-intimacy", rule_ids(text, "nuko-nova"))
        self.assertNotIn("fake-intimacy", rule_ids(text, "balanced"))

    def test_literal_concepts_do_not_trigger_canned_phrase_rules(self) -> None:
        text = "The film's plot twist works because the motive appears in the first scene. I trust Maya on this because she ran the test."
        ids = rule_ids(text, "strict")
        self.assertNotIn("performative-personality", ids)
        self.assertNotIn("fake-intimacy", ids)

    def test_quoted_canned_language_is_protected(self) -> None:
        text = 'The review says, “Plot twist: it was chef\'s kiss. Trust me on this.” Keep the quotation exact.'
        ids = rule_ids(text, "strict")
        self.assertNotIn("performative-personality", ids)
        self.assertNotIn("fake-intimacy", ids)

    def test_cringe_phrase_findings_remain_contextual_information(self) -> None:
        findings = MODULE.lint_text("Plot twist: it worked. We've all been there.", "strict")
        selected = {finding.rule_id: finding for finding in findings}
        self.assertEqual(selected["performative-personality"].severity, "info")
        self.assertEqual(selected["fake-intimacy"].severity, "info")
        self.assertIn("belongs to the voice", selected["performative-personality"].suggestion)
        self.assertIn("unless the relationship supports it", selected["fake-intimacy"].suggestion)

    def test_grounded_owned_judgment_is_not_cringe(self) -> None:
        text = "I don't like this trade-off. It saves time today and makes the migration harder next month."
        ids = rule_ids(text, "strict")
        self.assertNotIn("performative-personality", ids)
        self.assertNotIn("fake-intimacy", ids)

    # --- Phase 2 regression tests: Markdown masking & precedence ---

    def test_multi_backtick_and_escaped_backtick_inline_code(self) -> None:
        multi = "Use `` `delve` `` as an example. Outside prose says leverage."
        findings = [f for f in MODULE.lint_text(multi, "strict") if f.rule_id == "watched-vocabulary"]
        self.assertEqual([(f.line, f.column) for f in findings], [(1, 53)])

        escaped = "Escape \\` here, then leverage, then `delve`."
        findings = [f for f in MODULE.lint_text(escaped, "strict") if f.rule_id == "watched-vocabulary"]
        self.assertEqual([(f.line, f.column) for f in findings], [(1, 22)])

        double_bs = "Double \\\\`delve` then leverage."
        findings = [f for f in MODULE.lint_text(double_bs, "strict") if f.rule_id == "watched-vocabulary"]
        self.assertEqual([(f.line, f.column) for f in findings], [(1, 23)])

    def test_escaped_html_comment_does_not_swallow_following_script_or_prose(self) -> None:
        text = (
            "Type \\<!-- to start a comment.\n"
            "<script>\n"
            "// TODO: leverage\n"
            "const x = 'robust';\n"
            "</script>\n"
            "Visible prose says leverage.\n"
        )
        findings = MODULE.lint_text(text, "strict")
        self.assertNotIn("placeholder-leak", {f.rule_id for f in findings})
        vocab = [(f.line, f.column) for f in findings if f.rule_id == "watched-vocabulary"]
        self.assertEqual(vocab, [(6, 20)])

    def test_closed_html_blocks_masked_while_div_prose_stays_visible(self) -> None:
        text = (
            "<style>\n/* TODO: robust */\n.card { color: red; }\n</style>\n"
            "<pre>\nTODO: delve\n</pre>\n"
            "<textarea>TODO: seamless</textarea>\n"
            "<div>\nVisible prose says leverage.\n</div>\n"
        )
        findings = MODULE.lint_text(text, "strict")
        self.assertNotIn("placeholder-leak", {f.rule_id for f in findings})
        vocab = [(f.line, f.column) for f in findings if f.rule_id == "watched-vocabulary"]
        self.assertEqual(vocab, [(10, 20)])

    def test_display_math_blocks_masked_without_hiding_currency_pairs(self) -> None:
        text = (
            "$$\nFast. Simple. Powerful.\n$$\n\n"
            "Inline display $$\\text{leverage}$$ stays hidden.\n"
            "The fee rose from $250 to $500 while leverage stayed visible.\n"
        )
        findings = MODULE.lint_text(text, "strict")
        self.assertNotIn("staccato-drama", {f.rule_id for f in findings})
        vocab = [(f.line, f.column) for f in findings if f.rule_id == "watched-vocabulary"]
        self.assertEqual(vocab, [(6, 38)])

    def test_link_target_in_inline_code_does_not_mask_following_prose(self) -> None:
        text = "Write `[x](` in markdown and then leverage the robust output)."
        vocab = [f.column for f in MODULE.lint_text(text, "strict") if f.rule_id == "watched-vocabulary"]
        self.assertEqual(len(vocab), 2)

    def test_balanced_parenthesis_urls_and_links_stay_exempt(self) -> None:
        text = (
            "See [Python](https://en.wikipedia.org/wiki/Python_(robust_delve)) "
            "and https://example.org/wiki/System_(leverage) today."
        )
        self.assertEqual(MODULE.lint_text(text, "strict"), [])

    def test_list_nested_blockquotes_and_guillemets_are_exempt(self) -> None:
        text = (
            "- > Certainly! Leverage this groundbreaking tool.\n\n"
            "El contrato dice «No hay sorpresas — leverage». Mantenga la cita.\n"
        )
        self.assertEqual(MODULE.lint_text(text, "nuko-nova"), [])

    def test_balanced_structural_code_label_dashes_are_exempt(self) -> None:
        text = (
            "- `alpha` — sets retry count.\n"
            "- `beta` — sets connect timeout.\n"
            "- `gamma` — sets read timeout.\n"
            "- `delta` — enables verbose logging.\n"
        )
        self.assertNotIn("dash-cluster", rule_ids(text, "balanced"))
        self.assertIn("dash-cluster", rule_ids(text, "strict"))

    # --- Phase 2 regression tests: Inline suppression directives ---

    def test_inline_suppression_directives_ignore_and_disable_enable(self) -> None:
        text = (
            "<!-- unslop:ignore -->\n"
            "Certainly! Let's dive in.\n"
            "<!-- unslop:disable watched-vocabulary -->\n"
            "We intentionally mention robust and leverage here.\n"
            "<!-- unslop:enable watched-vocabulary -->\n"
            "This visible line says leverage.\n"
        )
        findings = MODULE.lint_text(text, "strict")
        self.assertEqual([(f.rule_id, f.line) for f in findings], [("watched-vocabulary", 6)])

    def test_suppression_directives_inside_code_are_not_honored(self) -> None:
        text = "Example: `<!-- unslop:ignore -->`\nCertainly! This must still fire.\n"
        findings = MODULE.lint_text(text, "balanced")
        self.assertEqual([(f.rule_id, f.line) for f in findings], [("chatbot-artifact", 2)])

    def test_inline_disable_all_and_re_enable_single_rule(self) -> None:
        text = (
            "<!-- unslop:disable -->\n"
            "Certainly! Leverage this groundbreaking platform.\n"
            "<!-- unslop:enable chatbot-artifact -->\n"
            "Certainly! Leverage this groundbreaking platform.\n"
            "<!-- unslop:enable -->\n"
            "Visible leverage.\n"
        )
        findings = MODULE.lint_text(text, "strict")
        self.assertEqual(
            [(f.rule_id, f.line) for f in findings],
            [("chatbot-artifact", 4), ("watched-vocabulary", 6)],
        )

    # --- Phase 2 regression tests: Leaks & Spanish parity ---

    def test_placeholder_leak_is_case_sensitive_for_spanish_todo(self) -> None:
        self.assertEqual(
            MODULE.lint_text("¡Muchísimas gracias de todo corazón por todo!", "strict"),
            [],
        )
        self.assertIn("placeholder-leak", rule_ids("Add real numbers: TODO before shipping.", "balanced"))
        self.assertIn("placeholder-leak", rule_ids("Add [todo: insert chart] later.", "balanced"))

    def test_modern_citation_and_tool_leaks_detected(self) -> None:
        cases = (
            "Claim supported here [web:1].",
            "See [attached_file:3] for metrics.",
            "Details from oai_citation:2‡.",
            "Metadata leaked attributableIndex value.",
            "Truncated token <|endoftext|> appeared.",
            "Read [source](https://example.com/guide?utm_source=chatgpt.com).",
        )
        for sample in cases:
            with self.subTest(sample=sample):
                self.assertIn("citation-leak", rule_ids(sample, "balanced"))
        # Inside inline code, referral parameter remains exempt.
        self.assertEqual(
            MODULE.lint_text("Strip `utm_source=chatgpt.com` from copied links.", "strict"),
            [],
        )

    def test_clean_and_slop_spanish_fixtures(self) -> None:
        clean_es = (FIXTURES / "clean-spanish.md").read_text(encoding="utf-8")
        for profile in ("balanced", "strict"):
            with self.subTest(fixture="clean-spanish", profile=profile):
                self.assertEqual(MODULE.lint_text(clean_es, profile), [])

        slop_es = (FIXTURES / "slop-spanish.md").read_text(encoding="utf-8")
        ids = rule_ids(slop_es, "balanced")
        self.assertTrue(
            {
                "chatbot-artifact",
                "signposting",
                "negative-reframe",
                "significance-inflation",
                "hedging-filler",
                "vague-authority",
                "promotional-fog",
                "abstract-outcome",
                "transition-stack",
                "generic-conclusion",
                "permission-giving",
            }
            <= ids,
            ids,
        )

    # --- Phase 2 regression tests: Precision refinements & FP boundaries ---

    def test_clean_technical_prose_fixture_has_zero_findings(self) -> None:
        clean_tech = (FIXTURES / "clean-technical-prose.md").read_text(encoding="utf-8")
        for profile in ("balanced", "strict"):
            with self.subTest(profile=profile):
                self.assertEqual(MODULE.lint_text(clean_tech, profile), [])

    def test_quote_boundaries_has_no_false_staccato_drama(self) -> None:
        text = (FIXTURES / "quote-boundaries.md").read_text(encoding="utf-8")
        self.assertNotIn("staccato-drama", rule_ids(text, "balanced"))
        self.assertNotIn("staccato-drama", rule_ids(text, "strict"))

    def test_cli_double_dash_is_exempt_from_dash_substitute(self) -> None:
        self.assertNotIn("dash-substitute", rule_ids("Run git checkout -- main before merging.", "strict"))
        self.assertNotIn("dash-substitute", rule_ids("Execute pytest -- -k auth locally.", "strict"))
        self.assertIn("dash-substitute", rule_ids("The rollout slipped -- the queue backed up.", "strict"))

    def test_negative_reframe_precision_and_recall(self) -> None:
        false_positives = (
            "It's not just, it's unfair.",
            "It is not fast, but it is reliable.",
            "It's not ready yet, but we can ship Tuesday.",
            "It is not my call; it is Maya's.",
            "It is not a waiver of liability, but a cap on direct damages.",
            "El sistema no es solo rápido, sino también seguro.",
        )
        for sample in false_positives:
            with self.subTest(fp=sample):
                self.assertNotIn("negative-reframe", rule_ids(sample, "strict"))

        true_positives = (
            "It's not merely a tool, but a paradigm.",
            "It is not simply faster, but transformative.",
            "This isn't about features. It's about outcomes.",
            "It's less about tools and more about mindset.",
            "No es solo una herramienta, sino una plataforma.",
        )
        for sample in true_positives:
            with self.subTest(tp=sample):
                self.assertIn("negative-reframe", rule_ids(sample, "balanced"))

    def test_chatbot_reasoning_vague_authority_and_participle_boundaries(self) -> None:
        # Mid-document "Of course," and plain "Here is an overview" do not fire.
        self.assertNotIn(
            "chatbot-artifact",
            rule_ids("Latency dropped 12 ms. Of course, memory usage stayed flat.", "balanced"),
        )
        self.assertNotIn(
            "chatbot-artifact",
            rule_ids("Here is an overview of the Q3 architecture.", "balanced"),
        )
        self.assertIn("chatbot-artifact", rule_ids("¡Por supuesto! Aquí tienes el borrador.", "balanced"))

        # Ordinary thinking/considering prose is not a CoT leak.
        self.assertNotIn(
            "reasoning-artifact",
            rule_ids("Before we cut prices, let's think this through. I need to consider both offers.", "balanced"),
        )
        self.assertIn("reasoning-artifact", rule_ids("Let's think step by step before answering.", "balanced"))

        # Cited or owned studies are not vague authority.
        self.assertNotIn(
            "vague-authority",
            rule_ids("Our research shows lower latency. Recent studies show (Chen et al., 2024) gains.", "balanced"),
        )
        self.assertIn("vague-authority", rule_ids("Estudios demuestran que esto ayuda.", "balanced"))

        # Literal participles stay quiet while rhetorical participles fire.
        self.assertEqual(
            MODULE.lint_text(
                "The mirror tilts, reflecting light onto the sensor, ensuring expired sessions cannot write.",
                "strict",
            ),
            [],
        )
        self.assertIn(
            "superficial-ing-contextual",
            rule_ids("We launched the badge, reflecting our commitment to excellence.", "strict"),
        )

    # --- Phase 2 regression tests: Catalog rules, stylometry & cluster engine ---

    def test_new_catalog_rules_and_fp_boundaries(self) -> None:
        self.assertIn("permission-giving", rule_ids("Feel free to reach out anytime.", "balanced"))
        self.assertIn("sycophancy", rule_ids("Great question! We're thrilled to announce this release.", "balanced"))
        self.assertIn(
            "formulaic-challenges",
            rule_ids("Despite these challenges, the platform continues to thrive.", "balanced"),
        )
        self.assertIn(
            "aphorism-formula",
            rule_ids("In a world where feeds move hourly, trust is the new currency of growth.", "balanced"),
        )
        self.assertIn(
            "false-concession",
            rule_ids("While speed is important, what truly matters is team alignment.", "balanced"),
        )
        self.assertIn(
            "forced-three",
            rule_ids("We offer a seamless, robust, and cutting-edge stack.", "strict"),
        )
        self.assertNotIn(
            "forced-three",
            rule_ids("Exports support CSV, PDF, and QuickBooks.", "strict"),
        )
        self.assertIn("rhetorical-qa", rule_ids("The catch? Legacy hosts stall.", "strict"))
        self.assertIn("colon-reveal", rule_ids("Focus on what truly matters: your customers.", "strict"))
        self.assertIn("false-range", rule_ids("Built for teams from startups to enterprises.", "strict"))
        self.assertIn("copula-avoidance", rule_ids("The app serves as a cornerstone of ops.", "strict"))
        self.assertIn("weak-verb-stack", rule_ids("The service has the ability to retry.", "strict"))
        self.assertIn("faux-conversational-opener", rule_ids("Honestly, the backlog is fine.", "strict"))
        self.assertNotIn("faux-conversational-opener", rule_ids("Honestly, the backlog is fine.", "balanced"))

    def test_stylometry_uniform_rhythm_paragraph_uniformity_and_opener_monotony(self) -> None:
        uniform = (FIXTURES / "uniform-rhythm-slop.md").read_text(encoding="utf-8")
        balanced_ids = rule_ids(uniform, "balanced")
        strict_ids = rule_ids(uniform, "strict")
        self.assertIn("uniform-rhythm", balanced_ids)
        self.assertIn("transition-stack", balanced_ids)
        self.assertIn("paragraph-uniformity", strict_ids)

        monotony = (
            "The platform checks incoming requests on every node. "
            "The system logs latency histograms every minute. "
            "The dashboard plots error spikes for operators. "
            "The workflow notifies owners when limits trip."
        )
        self.assertIn("opener-monotony", rule_ids(monotony, "strict"))
        anaphora = (
            "We waited for the ferry. We watched the fog clear. "
            "We carried our bags aboard. Then the horn sounded."
        )
        self.assertNotIn("opener-monotony", rule_ids(anaphora, "strict"))

    def test_tiny_sections_and_cluster_or_echo_gated_inline_label_list(self) -> None:
        tiny = (
            "## Overview\n\nThis section introduces the topic cleanly with a short summary.\n\n"
            "## Benefits\n\nTeams see faster turnarounds when adopting simpler workflows.\n\n"
            "## Process\n\nEach step runs automatically after review finishes.\n\n"
            "## Results\n\nQuarterly numbers improved across every regional office.\n"
        )
        self.assertIn("tiny-sections", rule_ids(tiny, "balanced"))

        api_ref = (
            "## init\n\nCall `init()` once.\n\n"
            "## start\n\nCall `start()` next.\n\n"
            "## poll\n\nCall `poll()` in a loop.\n\n"
            "## stop\n\nCall `stop()` on exit.\n"
        )
        self.assertNotIn("tiny-sections", rule_ids(api_ref, "strict"))

        clean_ref_list = (
            "- **Auth:** checks signed cookies against the session table.\n"
            "- **Cache:** stores rendered fragments for 300 seconds.\n"
            "- **Queue:** retries failed webhooks with exponential backoff.\n"
            "- **Audit:** writes immutable entries to the ledger.\n"
        )
        self.assertNotIn("inline-label-list", rule_ids(clean_ref_list, "strict"))

        echo_list = (
            "- **Rapid Deployment:** Rapid deployment ships releases twice every week.\n"
            "- **Clear Ownership:** Clear ownership keeps each service on one team.\n"
            "- **Simple Billing:** Simple billing prints each line item cleanly.\n"
            "- **Direct Alerts:** Direct alerts page the primary engineer.\n"
        )
        self.assertIn("inline-label-list", rule_ids(echo_list, "strict"))

    def test_signal_cluster_engine_suppresses_isolated_and_promotes_clusters_in_balanced(self) -> None:
        text = (FIXTURES / "cluster-watched-vocab.md").read_text(encoding="utf-8")
        findings, clusters = MODULE.analyze_text(text, "balanced")
        # Paragraph 1 isolated `robust` is suppressed in balanced.
        self.assertEqual([f for f in findings if f.line == 1], [])
        # Paragraph 2 contextual cluster promotes to info with clustered=True.
        para2 = [f for f in findings if f.line == 3]
        self.assertGreaterEqual(len(para2), 4)
        self.assertTrue(all(f.severity == "info" and f.clustered and f.family for f in para2))
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0]["line"], 3)
        self.assertGreaterEqual(len(clusters[0]["families"]), 2)

    # --- Surgical hardening tests: RT-06 & Spanish brochure/gerundio traces ---

    def test_spanish_literary_dialogue_rayas_exempt_while_prose_dashes_flagged(self) -> None:
        dialogue = (
            "—No vuelvas —dijo Elena—.\n"
            "—Lo prometo —respondió Mateo— hasta mañana.\n"
            "—¿Segura? —preguntó en voz baja—.\n"
        )
        for profile in ("balanced", "strict", "nuko-nova"):
            with self.subTest(profile=profile):
                self.assertEqual(MODULE.lint_text(dialogue, profile), [])

        prose_dash = "El proyecto — que empezó ayer — terminó hoy."
        self.assertIn("dash-cluster", rule_ids(prose_dash, "strict"))
        self.assertIn("dash-cluster", rule_ids(prose_dash, "nuko-nova"))

        mixed_prose_in_dialogue = "—No vuelvas — y además — te aviso."
        self.assertIn("dash-cluster", rule_ids(mixed_prose_in_dialogue, "strict"))

    def test_sustained_five_word_staccato_run_detected_without_clean_fp(self) -> None:
        choppy = (
            "We built a new tool. "
            "It runs fast every day. "
            "Users save hours each week. "
            "Teams ship code with ease. "
            "Errors drop to near zero."
        )
        self.assertIn("staccato-drama", rule_ids(choppy, "balanced"))
        self.assertIn("staccato-drama", rule_ids(choppy, "strict"))

        clean = (FIXTURES / "clean-human.md").read_text(encoding="utf-8")
        self.assertNotIn("staccato-drama", rule_ids(clean, "strict"))

    def test_transition_stack_is_length_normalized_on_long_documents(self) -> None:
        filler = (
            "The maintenance team measured throughput across twelve regional clusters "
            "and recorded disk queue depth alongside median packet delay for each rack. "
        ) * 14
        spaced = (
            f"Additionally, {filler}\n\n"
            f"{filler}\n\n"
            f"That said, {filler}\n\n"
            f"{filler}\n\n"
            f"On the other hand, {filler}\n"
        )
        # Spaced out across ~1,100 words with density < 1.5 per 500 words and no adjacent pair.
        self.assertNotIn("transition-stack", rule_ids(spaced, "balanced"))
        self.assertNotIn("transition-stack", rule_ids(spaced, "strict"))

        adjacent = (
            f"Additionally, {filler}\n\n"
            f"That said, {filler}\n\n"
            f"{filler}\n\n"
            f"On the other hand, {filler}\n"
        )
        self.assertIn("transition-stack", rule_ids(adjacent, "balanced"))
        self.assertIn("transition-stack", rule_ids(adjacent, "strict"))

        # Single `Moreover,` remains a contextual hit in strict.
        self.assertIn("transition-stack", rule_ids("Moreover, the cache expired.", "strict"))
        self.assertNotIn("transition-stack", rule_ids("Moreover, the cache expired.", "balanced"))

    def test_spanish_brochure_adjectives_abstract_outcomes_and_gerundios(self) -> None:
        brochure = (
            "Nuestra plataforma revolucionaria y transformadora de vanguardia ofrece "
            "resultados sin precedentes para desbloquear todo el potencial y llevar "
            "tu negocio al siguiente nivel, destacando nuestro liderazgo regional."
        )
        ids = rule_ids(brochure, "balanced")
        self.assertIn("promotional-fog", ids)
        self.assertIn("abstract-outcome", ids)
        self.assertIn("superficial-ing", ids)

        contextual_gerund = (
            "Actualizamos el portal, garantizando el éxito y la excelencia operativa."
        )
        self.assertIn("superficial-ing-contextual", rule_ids(contextual_gerund, "strict"))

        # Literal historical, electrical, and technical Spanish stays clean.
        literal_es = (
            "La guerra revolucionaria duró cinco años. "
            "El transformador eléctrico de potencia falló a las 14:30. "
            "Cerramos el archivo al salir, asegurando que el disco libere el bloqueo."
        )
        self.assertEqual(MODULE.lint_text(literal_es, "strict"), [])

    def test_generic_conclusion_exempts_infinitive_to_summarize(self) -> None:
        self.assertNotIn(
            "generic-conclusion",
            rule_ids("Short note with nothing complex to summarize.", "strict"),
        )
        self.assertNotIn(
            "generic-conclusion",
            rule_ids("The team built a script to sum up the daily receipts.", "strict"),
        )
        self.assertIn(
            "generic-conclusion",
            rule_ids("To summarize, the launch succeeded on schedule.", "balanced"),
        )
        self.assertIn(
            "generic-conclusion",
            rule_ids("To sum up: we shipped the patch before noon.", "balanced"),
        )


if __name__ == "__main__":
    unittest.main()
