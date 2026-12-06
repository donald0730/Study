from __future__ import annotations

import json
import re
from typing import Any, TypedDict


CHOICE_LABELS = ("A", "B", "C", "D")
_CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


class QuizQuestion(TypedDict):
    question: str
    options: dict[str, str]
    correct_option: str
    explanation_en: str
    explanation_zh: str
    source_page: str


class ChapterReview(TypedDict):
    takeaways_markdown: str
    questions: list[QuizQuestion]


def _decode_json_response(response: str) -> dict[str, Any]:
    content = response.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content, count=1, flags=re.IGNORECASE)
        content = re.sub(r"\s*```$", "", content, count=1)

    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError("AI 回傳的內容不是有效 JSON，請重新生成。") from exc

    if not isinstance(payload, dict):
        raise ValueError("AI 回傳的內容格式錯誤，請重新生成。")
    return payload


def parse_quiz_response(
    response: str,
    expected_count: int = 5,
) -> list[QuizQuestion]:
    """Validate a structured quiz before rendering any answer key."""
    payload = _decode_json_response(response)
    if not isinstance(payload.get("questions"), list):
        raise ValueError("AI 回傳的題目缺少 questions 清單，請重新生成。")

    questions: list[QuizQuestion] = []
    for index, item in enumerate(payload["questions"], start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 題格式錯誤，請重新生成。")

        question = item.get("question")
        options = item.get("options")
        correct_option = item.get("correct_option")
        explanation_en = item.get("explanation_en")
        explanation_zh = item.get("explanation_zh")
        source_page = item.get("source_page", "")

        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"第 {index} 題沒有英文題目，請重新生成。")
        if _CJK_PATTERN.search(question):
            raise ValueError(f"第 {index} 題含有中文；題目必須全英文，請重新生成。")
        if not isinstance(options, dict) or set(options) != set(CHOICE_LABELS):
            raise ValueError(f"第 {index} 題必須有 A、B、C、D 四個選項。")
        if any(not isinstance(options[label], str) or not options[label].strip() for label in CHOICE_LABELS):
            raise ValueError(f"第 {index} 題有空白選項，請重新生成。")
        if any(_CJK_PATTERN.search(options[label]) for label in CHOICE_LABELS):
            raise ValueError(f"第 {index} 題的選項含有中文；選項必須全英文，請重新生成。")
        if correct_option not in CHOICE_LABELS:
            raise ValueError(f"第 {index} 題的正確答案必須是 A、B、C 或 D。")
        if not isinstance(explanation_en, str) or not explanation_en.strip():
            raise ValueError(f"第 {index} 題缺少英文解析，請重新生成。")
        if not isinstance(explanation_zh, str) or not explanation_zh.strip():
            raise ValueError(f"第 {index} 題缺少中文解析，請重新生成。")
        if not isinstance(source_page, (str, int)):
            raise ValueError(f"第 {index} 題的出處頁碼格式錯誤。")

        questions.append(
            {
                "question": question.strip(),
                "options": {label: options[label].strip() for label in CHOICE_LABELS},
                "correct_option": correct_option,
                "explanation_en": explanation_en.strip(),
                "explanation_zh": explanation_zh.strip(),
                "source_page": str(source_page).strip(),
            }
        )

    if len(questions) != expected_count:
        raise ValueError(f"選擇題必須正好有 {expected_count} 題，請重新生成。")
    return questions


def parse_chapter_review_response(response: str) -> ChapterReview:
    payload = _decode_json_response(response)
    takeaways = payload.get("takeaways_markdown")
    if not isinstance(takeaways, str) or not takeaways.strip():
        raise ValueError("章節複習缺少重點摘要，請重新生成。")

    questions = parse_quiz_response(
        json.dumps({"questions": payload.get("questions")}, ensure_ascii=False),
        expected_count=3,
    )
    return {
        "takeaways_markdown": takeaways.strip(),
        "questions": questions,
    }


def format_quiz_questions_for_history(questions: list[QuizQuestion]) -> str:
    """Format the quiz for history without exposing its answer key or explanations."""
    sections = ["Practice quiz"]
    for index, question in enumerate(questions, start=1):
        sections.append(f"\nQuestion {index}: {question['question']}")
        sections.extend(
            f"{label}. {question['options'][label]}" for label in CHOICE_LABELS
        )
        if question["source_page"]:
            sections.append(f"Source page: {question['source_page']}")
    return "\n".join(sections)
