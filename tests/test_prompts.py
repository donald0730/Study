import unittest

from src.prompts import PAGE_FOLLOWUP_PROMPT, PAGE_TEACH_PROMPT


class TutorPromptTests(unittest.TestCase):
    def test_page_teach_prompt_accepts_page_window_context(self):
        prompt = PAGE_TEACH_PROMPT.format(
            lecture_num=2,
            current_page=3,
            total_pages=8,
            candidate_page_numbers="3, 4",
            page_text="[PDF 第 3 頁]\nExpected Return\n\n[PDF 第 4 頁]\nExample",
        )

        self.assertIn("Lecture 2", prompt)
        self.assertIn("Candidate pages in order: 3, 4", prompt)
        self.assertIn("[PDF 第 4 頁]\nExample", prompt)

    def test_followup_prompt_contains_page_and_latest_question(self):
        prompt = PAGE_FOLLOWUP_PROMPT.format(
            lecture_num=2,
            current_page=4,
            latest_message="Can you use a different example?",
        )

        for context in (
            "Lecture 2, Page 4",
            "Can you use a different example?",
        ):
            with self.subTest(context=context):
                self.assertIn(context, prompt)


if __name__ == "__main__":
    unittest.main()
