import json
import unittest

from src.prompts import QUIZ_PROMPT
from src.quiz import (
    format_quiz_questions_for_history,
    parse_chapter_review_response,
    parse_quiz_response,
)


def make_quiz_payload():
    return {
        "questions": [
            {
                "question": f"Which statement is correct for question {index}?",
                "options": {
                    "A": "The first choice",
                    "B": "The second choice",
                    "C": "The third choice",
                    "D": "The fourth choice",
                },
                "correct_option": "B",
                "explanation_en": "The second choice follows from the lecture.",
                "explanation_zh": "第二個選項符合講義內容。",
                "source_page": "3",
            }
            for index in range(1, 6)
        ]
    }


class QuizResponseTests(unittest.TestCase):
    def test_parses_fenced_json_with_five_english_questions(self):
        response = f"```json\n{json.dumps(make_quiz_payload())}\n```"

        questions = parse_quiz_response(response)

        self.assertEqual(len(questions), 5)
        self.assertEqual(questions[0]["correct_option"], "B")
        self.assertEqual(questions[0]["options"]["B"], "The second choice")

    def test_parses_three_chapter_revision_questions_and_takeaways(self):
        payload = {
            "takeaways_markdown": "## Key Takeaways\n- Core concept",
            "questions": make_quiz_payload()["questions"][:3],
        }

        review = parse_chapter_review_response(json.dumps(payload))

        self.assertIn("Core concept", review["takeaways_markdown"])
        self.assertEqual(len(review["questions"]), 3)
        self.assertEqual(review["questions"][0]["correct_option"], "B")

    def test_rejects_chapter_review_with_wrong_question_count(self):
        payload = {
            "takeaways_markdown": "## Key Takeaways\n- Core concept",
            "questions": make_quiz_payload()["questions"][:2],
        }

        with self.assertRaisesRegex(ValueError, "正好有 3 題"):
            parse_chapter_review_response(json.dumps(payload))

    def test_rejects_non_english_question_or_options(self):
        payload = make_quiz_payload()
        payload["questions"][0]["question"] = "哪一個陳述正確?"

        with self.assertRaisesRegex(ValueError, "題目必須全英文"):
            parse_quiz_response(json.dumps(payload))

        payload = make_quiz_payload()
        payload["questions"][0]["options"]["A"] = "第一個選項"
        with self.assertRaisesRegex(ValueError, "選項必須全英文"):
            parse_quiz_response(json.dumps(payload))

    def test_history_contains_questions_without_answer_key_or_explanations(self):
        questions = parse_quiz_response(json.dumps(make_quiz_payload()))

        history = format_quiz_questions_for_history(questions)

        self.assertIn("Question 1:", history)
        self.assertNotIn("correct_option", history)
        self.assertNotIn("The second choice follows", history)
        self.assertNotIn("第二個選項", history)

    def test_prompt_formatting_escapes_json_braces(self):
        formatted = QUIZ_PROMPT.format(context="Expected return is the average outcome.")

        self.assertIn('"questions"', formatted)
        self.assertIn("Expected return is the average outcome.", formatted)


if __name__ == "__main__":
    unittest.main()
