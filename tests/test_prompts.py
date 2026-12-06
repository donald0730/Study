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
        self.assertIn("候選頁碼：3, 4", prompt)
        self.assertIn("[PDF 第 4 頁]\nExample", prompt)

    def test_followup_prompt_contains_page_lesson_history_and_latest_question(self):
        prompt = PAGE_FOLLOWUP_PROMPT.format(
            lecture_num=2,
            current_page=4,
            page_text="Page source concept",
            teaching_content="Original lesson",
            feedback="Grading feedback",
            user_answer="Student's submitted answer",
            conversation="Student: Explain the formula.\nTutor: It measures risk.",
            latest_message="Can you use a different example?",
        )

        for context in (
            "Lecture 2, Page 4",
            "Page source concept",
            "Original lesson",
            "Grading feedback",
            "Student's submitted answer",
            "Student: Explain the formula.",
            "Can you use a different example?",
        ):
            with self.subTest(context=context):
                self.assertIn(context, prompt)


if __name__ == "__main__":
    unittest.main()
