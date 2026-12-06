import unittest

from src.prompts import PAGE_FOLLOWUP_PROMPT


class TutorPromptTests(unittest.TestCase):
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
