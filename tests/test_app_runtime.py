import unittest
from unittest.mock import patch

import streamlit as st

from src.app_runtime import _restore_snapshot, _snapshot_from_session


class SessionState(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class AppRuntimeTests(unittest.TestCase):
    def test_restore_snapshot_keeps_resume_state_and_rejects_invalid_values(self):
        state = SessionState()
        snapshot = {
            "home": {
                "current_pdf_record_id": "7",
                "knowledge_map": "Saved knowledge map",
                "quiz_answers": {"0": "B", "invalid": "E"},
                "quiz_questions": "invalid",
                "home_active_tab": "invalid",
            },
            "tutor": {
                "active": True,
                "phase": "checking",
                "pdf_record_id": "7",
                "current_page_idx": "2",
                "current_page_number": "3",
                "current_unit_end_idx": "4",
                "current_unit_end_page": "5",
                "total_pages": "5",
                "no_content": True,
                "coverage_warning": "Check the page range",
                "teaching_content": "Saved lesson",
                "api_history": [
                    {"role": "user", "content": "Teach pages 1-2"},
                    {"role": "assistant", "content": "Saved previous lesson"},
                    {"role": "system", "content": "Invalid history role"},
                ],
                "api_supplied_through_idx": "4",
                "user_answer": "Saved answer",
                "chapter_review_answers": {
                    "0": "A",
                    "1": "E",
                    "invalid": "B",
                },
                "chapter_review_submitted": True,
                "page_chat": [
                    {"role": "user", "content": "Explain it again"},
                    {"role": "system", "content": "Invalid role"},
                    "invalid message",
                ],
            },
        }

        with patch.object(st, "session_state", state):
            _restore_snapshot(snapshot)

        self.assertEqual(state.current_pdf_record_id, 7)
        self.assertEqual(state.knowledge_map, "Saved knowledge map")
        self.assertEqual(state.quiz_answers, {0: "B"})
        self.assertNotIn("quiz_questions", state)
        self.assertEqual(state.tutor["phase"], "checking")
        self.assertEqual(state.tutor["current_unit_end_idx"], 4)
        self.assertEqual(state.tutor["current_unit_end_page"], 5)
        self.assertTrue(state.tutor["no_content"])
        self.assertEqual(
            state.tutor["coverage_warning"], "Check the page range"
        )
        self.assertEqual(state.tutor["teaching_content"], "Saved lesson")
        self.assertEqual(
            state.tutor["api_history"],
            [
                {"role": "user", "content": "Teach pages 1-2"},
                {"role": "assistant", "content": "Saved previous lesson"},
            ],
        )
        self.assertEqual(state.tutor["api_supplied_through_idx"], 4)
        self.assertEqual(state.tutor["user_answer"], "Saved answer")
        self.assertEqual(state.tutor["chapter_review_answers"], {"0": "A"})
        self.assertTrue(state.tutor["chapter_review_submitted"])
        self.assertEqual(
            state.tutor["page_chat"],
            [{"role": "user", "content": "Explain it again"}],
        )

    def test_browser_snapshot_excludes_api_key_and_pdf_chunks(self):
        state = SessionState(
            authenticated=True,
            _remember_token="signed-token",
            deepseek_api_key="do-not-save",
            chunks=["pdf text"],
            knowledge_map="Saved map",
            tutor={
                "active": True,
                "teaching_content": "Saved lesson",
                "api_history": [
                    {"role": "user", "content": "Teach pages 1-2"},
                    {"role": "assistant", "content": "Saved previous lesson"},
                ],
                "api_supplied_through_idx": 4,
                "current_unit_end_idx": 4,
                "current_unit_end_page": 5,
                "no_content": True,
                "page_chat": [{"role": "user", "content": "Follow-up"}],
                "chapter_review_answers": {"0": "C", "1": "A"},
                "chapter_review_submitted": True,
            },
        )

        with patch.object(st, "session_state", state):
            snapshot = _snapshot_from_session("tutor")

        self.assertEqual(snapshot["auth_token"], "signed-token")
        self.assertEqual(snapshot["home"]["knowledge_map"], "Saved map")
        self.assertEqual(snapshot["tutor"]["teaching_content"], "Saved lesson")
        self.assertEqual(
            snapshot["tutor"]["api_history"],
            [
                {"role": "user", "content": "Teach pages 1-2"},
                {"role": "assistant", "content": "Saved previous lesson"},
            ],
        )
        self.assertEqual(snapshot["tutor"]["api_supplied_through_idx"], 4)
        self.assertEqual(snapshot["tutor"]["current_unit_end_idx"], 4)
        self.assertEqual(snapshot["tutor"]["current_unit_end_page"], 5)
        self.assertTrue(snapshot["tutor"]["no_content"])
        self.assertEqual(
            snapshot["tutor"]["chapter_review_answers"], {"0": "C", "1": "A"}
        )
        self.assertTrue(snapshot["tutor"]["chapter_review_submitted"])
        self.assertEqual(
            snapshot["tutor"]["page_chat"],
            [{"role": "user", "content": "Follow-up"}],
        )
        self.assertNotIn("deepseek_api_key", str(snapshot))
        self.assertNotIn("pdf text", str(snapshot))


if __name__ == "__main__":
    unittest.main()
