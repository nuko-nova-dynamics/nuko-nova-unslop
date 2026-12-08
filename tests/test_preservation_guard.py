from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SCRIPT = ROOT / "skills" / "nuko-nova-unslop" / "scripts" / "preservation_guard.py"
sys.path.insert(0, str(SCRIPT.parent))
import preservation_guard as MODULE


class PreservationTests(unittest.TestCase):
    def test_bom_prefixed_first_fence_preserves_code(self) -> None:
        source = "\ufeff```text\nalpha\n```\n\nPlain text.\n"
        self.assertIn("fenced_code", MODULE.compare(source, source.replace("alpha", "bravo")))
        self.assertEqual(MODULE.compare(source, source.replace("Plain text.", "Clear prose.")), {})

    def test_safe_rewrite_preserves_surface_tokens(self) -> None:
        source = (FIXTURES / "protected-source.md").read_text(encoding="utf-8")
        rewrite = (FIXTURES / "protected-safe.md").read_text(encoding="utf-8")
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_drift_is_reported(self) -> None:
        source = (FIXTURES / "protected-source.md").read_text(encoding="utf-8")
        rewrite = (FIXTURES / "protected-drift.md").read_text(encoding="utf-8")
        differences = MODULE.compare(source, rewrite)
        self.assertIn("version", differences)
        self.assertIn("date", differences)
        self.assertIn("flag", differences)
        self.assertIn("number", differences)
        self.assertIn("quote", differences)

    def test_sentence_final_number_drift_is_reported(self) -> None:
        differences = MODULE.compare("Invalid files exit with code 2.", "Invalid files exit with code 3.")
        self.assertIn("number", differences)
        self.assertEqual(differences["number"]["missing"], {"2": 1})
        self.assertEqual(differences["number"]["added"], {"3": 1})

    def test_en_dash_range_corruption_is_reported(self) -> None:
        differences = MODULE.compare("Sales grew across 2019–2024.", "Sales grew across 2019-2024.")
        self.assertIn("range", differences)
        self.assertEqual(differences["range"]["missing"], {"2019–2024": 1})
        self.assertEqual(differences["range"]["added"], {"2019-2024": 1})

    def test_preserved_range_passes(self) -> None:
        self.assertEqual(
            MODULE.compare(
                "Sales grew across 2019–2024.",
                "Sales, to everyone's relief, grew across 2019–2024.",
            ),
            {},
        )

    def test_claim_scope_drift_is_reported(self) -> None:
        differences = MODULE.compare(
            "Only the first migration ran; both workers updated the cache simultaneously.",
            "The migration ran; the workers updated the cache.",
        )
        self.assertEqual(
            differences["claim_scope"]["missing"],
            {"only": 1, "first": 1, "both": 1, "simultaneously": 1},
        )
        self.assertEqual(differences["claim_scope"]["added"], {})

    def test_preserved_claim_scope_passes_case_changes(self) -> None:
        self.assertEqual(
            MODULE.compare(
                "Only the first migration ran; both workers finished at once.",
                "The first migration was the only one to run; at once, both workers finished.",
            ),
            {},
        )

    def test_nested_fence_edit_is_reported(self) -> None:
        source = (
            "Before.\n"
            "````markdown\n"
            "```python\n"
            "print('original')\n"
            "```\n"
            "````\n"
            "After.\n"
        )
        rewrite = source.replace("print('original')", "print('changed')")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(
            differences["fenced_code"],
            {
                "missing": {"block #1 original": 1},
                "added": {"block #1 rewrite": 1},
            },
        )

    def test_different_marker_does_not_close_fence(self) -> None:
        source = "```markdown\n~~~text\nprotected content\n~~~\n```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_indented_fence_closes_before_editable_prose(self) -> None:
        source = "   ~~~python\nprint('fixed')\n   ~~~\nOriginal prose.\n"
        rewrite = "   ~~~python\nprint('fixed')\n   ~~~\nRewritten prose.\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_unclosed_fence_edit_is_reported(self) -> None:
        source = "```text\nprotected content\n"
        rewrite = "```text\nchanged content\n"
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_fenced_code_line_ending_change_passes(self) -> None:
        source = "```text\r\nprotected content\r\n```\r\n"
        rewrite = "```text\nprotected content\n```\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_block_quote_fence_edit_is_reported(self) -> None:
        source = "> ```text\n> protected content\n> ```\nOutside prose.\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_list_item_fence_edit_is_reported(self) -> None:
        source = "1. item\n\n   ```text\n   protected content\n   ```\nOutside prose.\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_list_marker_fence_edit_is_reported(self) -> None:
        source = "- ```text\n  protected content\n  ```\nOutside prose.\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_fenced_code_values_are_redacted_from_generic_differences(self) -> None:
        source = '```text\nhttps://secret.example/v1.2.3 "private value"\n```\n'
        rewrite = '```text\nhttps://other.example/v9.8.7 "changed value"\n```\n'
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))
        self.assertNotIn("private value", str(differences))

    def test_backtick_in_info_string_is_not_a_fence_opener(self) -> None:
        source = "```bad`info\nOriginal prose.\n"
        rewrite = "```bad`info\nRewritten prose.\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_quote_marker_inside_top_level_fence_is_code(self) -> None:
        source = "```text\n> ```\nprotected content\n```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_deeper_quote_marker_inside_quoted_fence_is_code(self) -> None:
        source = "> ```text\n> > ```\n> protected content\n> ```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_quote_marker_inside_list_fence_is_code(self) -> None:
        source = "- ```text\n  > ```\n  protected content\n  ```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_list_containing_block_quote_fence_edit_is_reported(self) -> None:
        source = "- > ```text\n  > protected content\n  > ```\nOutside prose.\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_list_containing_block_quote_values_are_redacted(self) -> None:
        source = "- > ```text\n  > https://secret.example/v1.2.3\n  > ```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_fence_after_nested_list_returns_to_parent_container(self) -> None:
        source = (
            "1. parent\n"
            "   - child\n"
            "     child prose\n"
            "\n"
            "   ```text\n"
            "   protected content\n"
            "   ```\n"
            "Outside prose.\n"
        )
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_tab_indented_list_fence_values_are_redacted(self) -> None:
        source = "- ```text\n\thttps://secret.example/v1.2.3\n\t```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_tab_after_list_marker_opens_fence(self) -> None:
        source = "-\t```text\n\tprotected content\n\t```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_ordered_list_extra_spacing_fence_values_are_redacted(self) -> None:
        source = "1.  item\n    ```text\n    https://secret.example/v1.2.3\n    ```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_empty_list_item_can_contain_fence(self) -> None:
        source = "-\n  ```text\n  protected content\n  ```\n"
        rewrite = source.replace("protected content", "changed content")
        self.assertIn("fenced_code", MODULE.compare(source, rewrite))

    def test_quoted_tab_spaced_list_fence_values_are_redacted(self) -> None:
        source = "> -\t```text\n>   https://secret.example/v1.2.3\n>   ```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_tab_indented_list_marker_inside_quote_is_protected(self) -> None:
        source = "> \t- ```text\n>     https://secret.example/v1.2.3\n>     ```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_nested_quote_spacing_can_change_inside_list_fence(self) -> None:
        source = ">>- \t```text\n>>      https://secret.example/v1.2.3\n>>      ```\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_quote_space_can_belong_to_following_list_indentation(self) -> None:
        source = (
            " > -  > ```text\n"
            ">    > https://secret.example/v1.2.3\n"
            ">    > ```\n"
        )
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_quote_tab_overhang_is_preserved_for_list_indentation(self) -> None:
        source = (
            " > -  > ```text\n"
            ">\t >\thttps://secret.example/v1.2.3\n"
            ">    >```\n"
        )
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_nested_quote_spacing_can_change_inside_fence(self) -> None:
        source = (
            "> > ```text\n"
            ">     > https://secret.example/v1.2.3\n"
            "> > ```\n"
        )
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_nested_quote_tab_overhang_can_change_inside_fence(self) -> None:
        source = (
            "> > ```text\n"
            ">\t   > https://secret.example/v1.2.3\n"
            "> > ```\n"
        )
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"fenced_code"})
        self.assertNotIn("secret.example", str(differences))

    def test_markdown_table_cell_edit_is_reported(self) -> None:
        source = "| Name | Status |\n| --- | --- |\n| Alpha | Ready |\n"
        rewrite = source.replace("Ready", "Paused")
        self.assertEqual(
            MODULE.compare(source, rewrite)["markdown_table"],
            {
                "missing": {"original table": 1},
                "added": {"rewrite table": 1},
            },
        )

    def test_markdown_table_without_outer_pipes_is_protected(self) -> None:
        source = "Name | Status\n--- | ---\nAlpha | Ready\n"
        rewrite = source.replace("Alpha", "Beta")
        self.assertIn("markdown_table", MODULE.compare(source, rewrite))

    def test_markdown_table_formatting_only_change_passes(self) -> None:
        source = "Name|Status\n-|---\nAlpha|Ready\n"
        rewrite = "| Name | Status |\n| ----- | ------- |\n| Alpha | Ready |\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_markdown_table_alignment_change_is_reported(self) -> None:
        source = "Name | Status\n--- | ---\nAlpha | Ready\n"
        rewrite = "Name | Status\n:--- | ---:\nAlpha | Ready\n"
        self.assertIn("markdown_table", MODULE.compare(source, rewrite))

    def test_escaped_pipe_stays_inside_table_cell(self) -> None:
        source = "Name \\| alias | Status\n--- | ---\nAlpha \\| A | Ready\n"
        rewrite = source.replace("Alpha", "Beta")
        self.assertIn("markdown_table", MODULE.compare(source, rewrite))
        reformatted = "| Name \\| alias | Status |\n| --- | --- |\n| Alpha \\| A | Ready |\n"
        self.assertEqual(MODULE.compare(source, reformatted), {})

    def assert_not_a_table(self, text: str) -> None:
        self.assertEqual(MODULE.compare(text, text.replace("Alpha", "Beta")), {})

    def test_four_space_indented_pipe_text_is_not_a_table(self) -> None:
        self.assert_not_a_table("    Name | Status\n    --- | ---\n    Alpha | Ready\n")

    def test_bare_pipe_prose_is_not_a_table(self) -> None:
        source = "Use alpha | beta in the shell.\n"
        rewrite = "Use gamma | delta in the shell.\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_malformed_table_shape_is_not_protected(self) -> None:
        self.assert_not_a_table("Name | Status\n--- | --- | ---\nAlpha | Ready\n")

    def test_table_values_are_redacted_from_generic_differences(self) -> None:
        source = '| Endpoint | Note |\n| --- | --- |\n| https://secret.example/v1.2.3 | "private value" |\n'
        rewrite = source.replace(
            'https://secret.example/v1.2.3 | "private value"',
            'https://other.example/v9.8.7 | "changed value"',
        )
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"markdown_table"})
        self.assertNotIn("secret.example", str(differences))
        self.assertNotIn("private value", str(differences))

    def test_table_syntax_inside_fence_is_only_fenced_code(self) -> None:
        source = "```text\nName | Status\n--- | ---\nAlpha | Ready\n```\n"
        rewrite = source.replace("Ready", "Paused")
        self.assertEqual(set(MODULE.compare(source, rewrite)), {"fenced_code"})

    def test_markdown_table_line_ending_change_passes(self) -> None:
        source = "Name | Status\r\n--- | ---\r\nAlpha | Ready\r\n"
        rewrite = "Name | Status\n--- | ---\nAlpha | Ready\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_invalid_rewrite_table_does_not_leak_values(self) -> None:
        source = '| Endpoint | Note |\n| --- | --- |\n| https://secret.example/v1.2.3 | "private value" |\n'
        rewrite = 'Endpoint\nnot a delimiter\nhttps://other.example/v9.8.7 "changed value"\n'
        differences = MODULE.compare(source, rewrite)
        self.assertIn("markdown_table", differences)
        self.assertEqual(set(differences), {"markdown_table"})
        self.assertNotIn("secret.example", str(differences))
        self.assertNotIn("other.example", str(differences))
        self.assertNotIn("private value", str(differences))
        self.assertNotIn("changed value", str(differences))

    def test_newly_valid_table_does_not_leak_prior_values(self) -> None:
        source = 'Endpoint\nnot a delimiter\nhttps://secret.example/v1.2.3 "private value"\n'
        rewrite = '| Endpoint | Note |\n| --- | --- |\n| https://other.example/v9.8.7 | "changed value" |\n'
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"markdown_table"})
        self.assertNotIn("secret.example", str(differences))
        self.assertNotIn("other.example", str(differences))
        self.assertNotIn("private value", str(differences))
        self.assertNotIn("changed value", str(differences))

    def test_mixed_space_and_tab_indented_code_is_not_a_table(self) -> None:
        for indent in (" \t", "  \t", "   \t"):
            text = (
                f"{indent}Name | Status\n"
                f"{indent}--- | ---\n"
                f"{indent}Alpha | Ready\n"
            )
            with self.subTest(indent=indent):
                self.assert_not_a_table(text)

    def test_block_quote_table_cell_edit_is_reported(self) -> None:
        source = "> Name | Status\n> --- | ---\n> Alpha | Ready\n"
        rewrite = source.replace("Alpha", "Beta")
        self.assertEqual(set(MODULE.compare(source, rewrite)), {"markdown_table"})

    def test_list_table_formatting_only_change_passes(self) -> None:
        source = "- Name | Status\n  --- | ---\n  Alpha | Ready\n"
        rewrite = "- | Name | Status |\n  | ----- | ------- |\n  | Alpha | Ready |\n"
        self.assertEqual(MODULE.compare(source, rewrite), {})

    def test_nested_list_table_cell_edit_is_reported(self) -> None:
        source = (
            "- parent\n"
            "  - child\n"
            "    Name | Status\n"
            "    --- | ---\n"
            "    Alpha | Ready\n"
        )
        rewrite = source.replace("Alpha", "Beta")
        self.assertEqual(set(MODULE.compare(source, rewrite)), {"markdown_table"})

    def test_body_row_without_pipe_is_padded_and_protected(self) -> None:
        source = "Name | Status\n--- | ---\nhttps://secret.example/v1.2.3\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"markdown_table"})
        self.assertNotIn("secret.example", str(differences))

    def test_new_block_structure_ends_table(self) -> None:
        source = "Name | Status\n--- | ---\nAlpha | Ready\n> Quote | original\n"
        self.assertIn("markdown_table", MODULE.compare(source, source.replace("Alpha", "Beta")))
        self.assertEqual(MODULE.compare(source, source.replace("original", "changed")), {})

    def test_extra_body_cells_remain_protected_source(self) -> None:
        source = "Name | Status\n--- | ---\nAlpha | Ready | ignored\n"
        rewrite = "Name | Status\n--- | ---\nAlpha | Ready\n"
        self.assertIn("markdown_table", MODULE.compare(source, rewrite))

    def test_extra_body_cell_value_change_is_reported(self) -> None:
        source = "Name | Status\n--- | ---\nAlpha | Ready | https://secret.example/v1.2.3\n"
        rewrite = source.replace("secret.example/v1.2.3", "other.example/v9.8.7")
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(set(differences), {"markdown_table"})
        self.assertNotIn("secret.example", str(differences))

    def test_list_indented_code_is_not_a_table(self) -> None:
        self.assert_not_a_table("-\n      Name | Status\n      --- | ---\n      Alpha | Ready\n")

    def test_raw_script_and_pre_blocks_are_not_markdown_tables(self) -> None:
        for tag in ("script", "pre"):
            text = (
                f"<{tag}>\n"
                "Name | Status\n"
                "--- | ---\n"
                "Alpha | Ready\n"
                f"</{tag}>\n"
            )
            with self.subTest(tag=tag):
                self.assert_not_a_table(text)

    def test_unrelated_drift_remains_visible_when_table_breaks(self) -> None:
        source = (
            "Name | Status\n"
            "--- | ---\n"
            "Alpha | Ready\n"
            "\n"
            "See https://outside.example/v1.0.0.\n"
        )
        rewrite = (
            "Name | Status\n"
            "not a delimiter\n"
            "Alpha | Ready\n"
            "\n"
            "See https://changed.example/v2.0.0.\n"
        )
        differences = MODULE.compare(source, rewrite)
        self.assertIn("markdown_table", differences)
        self.assertEqual(
            differences["url"],
            {
                "missing": {"https://outside.example/v1.0.0": 1},
                "added": {"https://changed.example/v2.0.0": 1},
            },
        )

    def test_duplicate_table_drift_has_no_false_ordinal(self) -> None:
        source = (
            "| Endpoint |\n| --- |\n| https://secret.example/v1.2.3 |\n\n"
            "| Endpoint |\n| --- |\n| https://secret.example/v1.2.3 |\n"
        )
        rewrite = (
            "Endpoint\n---\nhttps://secret.example/v1.2.3\n\n"
            "| Endpoint |\n| --- |\n| https://secret.example/v1.2.3 |\n"
        )
        differences = MODULE.compare(source, rewrite)
        self.assertEqual(
            differences["markdown_table"],
            {"missing": {"original table": 1}, "added": {}},
        )
        self.assertNotIn("secret.example", str(differences))

    def test_raw_html_and_comments_are_not_markdown_tables(self) -> None:
        for text in (
            "<div>\nName | Status\n--- | ---\nAlpha | Ready\n</div>\n",
            "<!--\nName | Status\n--- | ---\nAlpha | Ready\n-->\n",
        ):
            with self.subTest(text=text):
                self.assert_not_a_table(text)

    def test_comment_markers_inside_code_do_not_hide_tables(self) -> None:
        source = (FIXTURES / "comment-marker-in-code.md").read_text(encoding="utf-8")
        self.assertEqual(MODULE.compare(source, source), {})
        for before, after in (("owner", "viewer"), ("east", "west")):
            with self.subTest(cell=before):
                self.assertEqual(
                    MODULE.compare(source, source.replace(before, after)),
                    {
                        "markdown_table": {
                            "missing": {"original table": 1},
                            "added": {"rewrite table": 1},
                        }
                    },
                )

    # --- Phase 2 regression tests: Markdown boundaries, quotes & semantics ---

    def test_blockquote_raw_html_block_closes_on_quote_blank_line(self) -> None:
        source = (
            "> <div>\n"
            "> text\n"
            ">\n"
            "> | A | B |\n"
            "> | --- | --- |\n"
            "> | 1 | 2 |\n"
        )
        rewrite = source.replace("| 1 | 2 |", "| 1 | 9 |")
        self.assertEqual(set(MODULE.compare(source, rewrite)), {"markdown_table"})

    def test_display_math_block_is_not_mistaken_for_a_table(self) -> None:
        source = "$$\nA | B\n--- | ---\nAlpha | Ready\n$$\n"
        self.assert_not_a_table(source)

    def test_inch_marks_do_not_trigger_false_quote_drift(self) -> None:
        self.assertEqual(
            MODULE.compare(
                'The 13" panel sits beside a 27" display.',
                'The 13" panel sits next to a 27" display.',
            ),
            {},
        )

    def test_guillemets_and_two_char_ui_labels_are_protected(self) -> None:
        self.assertEqual(
            MODULE.compare(
                'Click "OK" or press «Descargar recibo».',
                'Select "OK" or click «Descargar recibo».',
            ),
            {},
        )
        self.assertIn("quote", MODULE.compare('Click "OK" now.', 'Click "No" now.'))
        self.assertIn(
            "quote",
            MODULE.compare("Pulse «Descargar recibo».", "Pulse «Ver recibo»."),
        )

    def test_multi_backtick_inline_code_and_balanced_parenthesis_urls(self) -> None:
        src_code = "Use `` `delve` `` as an example."
        self.assertEqual(MODULE.compare(src_code, "Write `` `delve` `` here."), {})
        self.assertIn("inline_code", MODULE.compare(src_code, "Use `` `dig` `` as an example."))

        src_url = "See [Python](https://en.wikipedia.org/wiki/Python_(programming_language))."
        self.assertEqual(
            MODULE.compare(
                src_url,
                "Read [Python](https://en.wikipedia.org/wiki/Python_(programming_language)).",
            ),
            {},
        )
        diff = MODULE.compare(
            src_url,
            "See [Python](https://en.wikipedia.org/wiki/Python_(genus)).",
        )
        self.assertIn("markdown_target", diff)
        self.assertIn("url", diff)

    def test_modality_and_epistemic_upgrade_protection(self) -> None:
        # Epistemic upgrades and dropped uncertainty are caught.
        self.assertIn("modality", MODULE.compare("The unit may restart.", "The unit will restart."))
        self.assertIn("modality", MODULE.compare("This likely reduces errors.", "This reduces errors."))
        self.assertIn("modality", MODULE.compare("Estimated savings hit 12%.", "Savings hit 12%."))
        self.assertIn("modality", MODULE.compare("Access is subject to approval.", "Access is approved."))
        self.assertIn(
            "modality",
            MODULE.compare(
                "The unit may restart and could retry.",
                "The unit will restart and could retry.",
            ),
        )
        self.assertIn("modality", MODULE.compare("Teams must review logs.", "Teams should review logs."))

        # Safe edits preserve modality without false positives.
        self.assertEqual(
            MODULE.compare(
                "Editors may save drafts, but they may not publish them.",
                "Editors may save drafts but not publish them.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "We made a decision about whether to ship on May 15.",
                "We decided whether to ship on May 15.",
            ),
            {},
        )

    def test_negation_polarity_en_and_es(self) -> None:
        self.assertIn("negation", MODULE.compare("Do not open the drain valve.", "Open the drain valve."))
        self.assertIn(
            "negation",
            MODULE.compare("No abra la válvula de drenaje.", "Abra la válvula de drenaje."),
        )
        self.assertEqual(MODULE.compare("It does not retry.", "It doesn't retry."), {})
        self.assertEqual(MODULE.compare("Users cannot delete logs.", "Users can't delete logs."), {})

    def test_negative_numbers_units_postfix_currency_and_range_units(self) -> None:
        self.assertIn("number", MODULE.compare("Store at -5 °C.", "Store at -12 °C."))
        self.assertIn("number", MODULE.compare("Keep below 40 °C.", "Keep below 40 °F."))
        self.assertIn("number", MODULE.compare("Mantenga durante 8 segundos.", "Mantenga durante 8 minutos."))
        self.assertIn("number", MODULE.compare("Costs 420 €.", "Costs 420 $."))
        self.assertIn("range", MODULE.compare("Drop was 20-35%.", "Drop was 20-35 ms."))
        self.assertEqual(MODULE.compare("Latency fell 20-35% today.", "Latency dropped 20-35% today."), {})

    def test_spanish_and_ordinal_dates_plus_times_and_timezones(self) -> None:
        self.assertIn("date", MODULE.compare("Entrega el 3 de noviembre.", "Entrega el 3 de octubre."))
        self.assertIn("date", MODULE.compare("Ships on September 18th.", "Ships on September 19th."))
        self.assertIn("date", MODULE.compare("Due Sept. 18.", "Due Sept. 19."))
        self.assertIn("time", MODULE.compare("Retry at 15:00 UTC.", "Retry at 15:00 PST."))
        self.assertIn("time", MODULE.compare("Meeting at 2 p.m.", "Meeting at 2 a.m."))

    def test_claim_scope_comparatives_wildcard_versions_and_identifiers(self) -> None:
        self.assertIn(
            "claim_scope",
            MODULE.compare("Press and hold at the same time.", "Press, then hold."),
        )
        self.assertIn(
            "claim_scope",
            MODULE.compare("Solo ambos sensores operan a la vez.", "Los sensores operan después."),
        )
        self.assertIn(
            "comparative",
            MODULE.compare("Temperature is less than 40 °C.", "Temperature is more than 40 °C."),
        )
        self.assertEqual(
            MODULE.compare(
                "La temperatura sea inferior a 40 °C.",
                "La temperatura sea menor que 40 °C.",
            ),
            {},
        )
        self.assertIn("version", MODULE.compare("Supports 3.x releases.", "Supports 3.y releases."))
        diff = MODULE.compare(
            "Set max_retries in config.toml and parseConfig with API_KEY.",
            "Set max retries in settings.toml and parse config with api key.",
        )
        self.assertIn("identifier", diff)
        self.assertEqual(
            set(diff["identifier"]["missing"]),
            {"max_retries", "config.toml", "parseConfig", "API_KEY"},
        )

    def test_slop_boilerplate_negations_exempt_while_factual_negations_stay_protected(self) -> None:
        # Removing boilerplate negations during cleanup must not fail preservation.
        self.assertEqual(
            MODULE.compare(
                "Feel free to reach out, and don't hesitate to let me know your thoughts!",
                "Email me by Friday if you want changes.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "No dude en contactarnos en soporte@ejemplo.es si tiene preguntas.",
                "Escríbanos a soporte@ejemplo.es si tiene preguntas.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "It's not just an update; it's a pivotal moment for Harbor Street.",
                "Here is the Harbor Street schedule update.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "No surprises. No fluff. No scope creep.",
                "You receive weekly milestones and a fixed invoice.",
            ),
            {},
        )
        # Factual negations remain strictly protected.
        self.assertIn(
            "negation",
            MODULE.compare(
                "The contract guarantees no hidden fees on wire transfers.",
                "The contract covers wire transfers.",
            ),
        )
        self.assertIn(
            "negation",
            MODULE.compare("It is not just, it is unfair.", "It is fair."),
        )

    def test_directional_bound_equivalence_and_inversion(self) -> None:
        self.assertEqual(
            MODULE.compare("Reimbursement is no more than $50.", "Reimbursement is at most $50."),
            {},
        )
        self.assertEqual(
            MODULE.compare("Wait no less than 10 seconds.", "Wait at least 10 seconds."),
            {},
        )
        inversion = MODULE.compare(
            "Reimbursement is no more than $50.",
            "Reimbursement is at least $50.",
        )
        self.assertIn("comparative", inversion)
        self.assertEqual(inversion["comparative"]["missing"], {"upper_bound": 1})
        self.assertEqual(inversion["comparative"]["added"], {"lower_bound": 1})

        # Strict vs inclusive bound change is also caught.
        self.assertIn(
            "comparative",
            MODULE.compare("Pay at most $50.", "Pay less than $50."),
        )
        # Non-bound superlatives remain protected in claim_scope.
        self.assertIn(
            "claim_scope",
            MODULE.compare("Fix the most common setup bug.", "Fix the common setup bug."),
        )

    def test_backtick_promotion_documents_identifier_and_inline_code_boundary(self) -> None:
        # Wrapping a bare identifier in backticks shifts it from `identifier` to
        # `inline_code`; exact `inline_code` protection intentionally flags that boundary.
        diff = MODULE.compare(
            "Disable legacy_auth and set max_retries to 3.",
            "Disable `legacy_auth` and set `max_retries` to 3.",
        )
        self.assertEqual(diff["identifier"]["missing"], {"legacy_auth": 1, "max_retries": 1})
        self.assertEqual(diff["inline_code"]["added"], {"legacy_auth": 1, "max_retries": 1})

    def test_em_dash_negative_reframe_removal_does_not_fail_negation(self) -> None:
        self.assertEqual(
            MODULE.compare(
                "Our team isn't just building websites—we're unlocking growth.",
                "Our team builds fast marketing websites.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "We aren't merely shipping features — we're helping customers.",
                "We ship customer-requested features every month.",
            ),
            {},
        )

    def test_spanish_negative_reframe_exempts_solo_while_protecting_exclusivity(self) -> None:
        self.assertEqual(
            MODULE.compare(
                "Nuestra actualización no es solo un cambio visual, sino una experiencia revolucionaria.",
                "Nuestra actualización renueva el diseño de la pantalla principal.",
            ),
            {},
        )
        self.assertIn(
            "claim_scope",
            MODULE.compare(
                "Solo el propietario puede publicar cambios.",
                "El propietario puede publicar cambios.",
            ),
        )
        self.assertIn(
            "claim_scope",
            MODULE.compare(
                "Reinicie solo cuando la presión baje.",
                "Reinicie cuando la presión baje.",
            ),
        )

    def test_with_exception_of_normalizes_to_except(self) -> None:
        self.assertEqual(
            MODULE.compare(
                "Rotate all keys nightly, with the specific exception of sandbox accounts.",
                "Rotate all keys nightly, except sandbox accounts.",
            ),
            {},
        )
        self.assertEqual(
            MODULE.compare(
                "Migrate every table with the exception of audit logs.",
                "Migrate every table except audit logs.",
            ),
            {},
        )
        # Dropping the exception altogether is still caught as negation drift.
        self.assertIn(
            "negation",
            MODULE.compare(
                "Rotate all keys nightly, with the specific exception of sandbox accounts.",
                "Rotate all keys nightly.",
            ),
        )


if __name__ == "__main__":
    unittest.main()
