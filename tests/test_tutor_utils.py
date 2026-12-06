import unittest

from src.pdf_parser import PDFChunk
from src.tutor_utils import (
    build_page_window,
    parse_teaching_output,
    split_page_window_by_history,
)


class TutorUtilsTests(unittest.TestCase):
    def setUp(self):
        self.chunks = [
            PDFChunk(text=f"Page {page} content", page=page, chunk_index=page)
            for page in range(1, 7)
        ]

    def test_window_exposes_limited_consecutive_pages_for_context(self):
        window = build_page_window(self.chunks, 2)

        self.assertEqual([chunk.page for chunk in window], [3, 4, 5, 6])

    def test_window_does_not_repeat_pages_already_in_the_conversation(self):
        window, previous, new_pages = split_page_window_by_history(
            self.chunks,
            start_idx=2,
            supplied_through_idx=3,
        )

        self.assertEqual([chunk.page for chunk in window], [3, 4, 5, 6])
        self.assertEqual([chunk.page for chunk in previous], [3, 4])
        self.assertEqual([chunk.page for chunk in new_pages], [5, 6])

    def test_window_sends_no_page_text_when_all_candidates_are_in_history(self):
        window, previous, new_pages = split_page_window_by_history(
            self.chunks,
            start_idx=2,
            supplied_through_idx=5,
        )

        self.assertEqual([chunk.page for chunk in previous], [3, 4, 5, 6])
        self.assertEqual(new_pages, [])
        self.assertEqual(len(window), 4)

    def test_valid_grouped_response_advances_through_the_reported_pages(self):
        output = parse_teaching_output(
            "COVERED_PAGES: 3-5\nSTATUS: TEACH\nA combined explanation.",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 4)
        self.assertEqual(output.content, "A combined explanation.")
        self.assertFalse(output.no_content)
        self.assertEqual(output.warning, "")

    def test_metadata_after_intro_and_markdown_still_confirms_grouped_teaching(self):
        output = parse_teaching_output(
            "以下是本輪教學。\n"
            "**COVERED_PAGES: 3-4**\n"
            "`STATUS: TEACH`\n"
            "把這幾頁的步驟連起來解釋。",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 3)
        self.assertIn("把這幾頁的步驟連起來解釋。", output.content)
        self.assertNotIn("COVERED_PAGES:", output.content)
        self.assertNotIn("STATUS:", output.content)
        self.assertFalse(output.no_content)
        self.assertEqual(output.warning, "")

    def test_title_only_result_never_claims_following_pages_as_covered(self):
        output = parse_teaching_output(
            "COVERED_PAGES: 3-5\nSTATUS: NO_CONTENT\n",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 2)
        self.assertTrue(output.no_content)

    def test_invalid_or_missing_metadata_falls_back_to_current_page(self):
        output = parse_teaching_output(
            "COVERED_PAGES: 3-9\nSTATUS: TEACH\nAn explanation.",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 2)
        self.assertTrue(output.warning)

    def test_missing_status_cannot_advance_over_unconfirmed_pages(self):
        output = parse_teaching_output(
            "COVERED_PAGES: 3-5\nAn explanation.",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 2)
        self.assertTrue(output.warning)

    def test_empty_model_response_is_treated_as_no_content(self):
        output = parse_teaching_output(
            "COVERED_PAGES: 3-3\nSTATUS: TEACH",
            build_page_window(self.chunks, 2),
            start_idx=2,
        )

        self.assertEqual(output.covered_end_idx, 2)
        self.assertTrue(output.no_content)
        self.assertTrue(output.warning)


if __name__ == "__main__":
    unittest.main()
