# -*- coding: utf-8 -*-
"""錯題本頁面 (Phase 2)"""

from __future__ import annotations

import streamlit as st

from src.app_runtime import (
    initialize_page,
    save_and_rerun,
    save_browser_snapshot,
    stop_for_connection_error,
)

st.set_page_config(page_title="錯題本", page_icon="📝", layout="wide")
initialize_page("wrong_questions")

st.title("📝 錯題本")
st.caption("自動記錄答錯的題目，幫你集中攻克薄弱環節")

db = st.session_state.db

try:
    wrong_questions = db.get_wrong_questions(limit=100)
except Exception as exc:
    stop_for_connection_error("wrong_questions", "載入錯題本", exc)

if not wrong_questions:
    st.info("🎉 暫無錯題紀錄，繼續努力！")
else:
    st.subheader(f"📋 共 {len(wrong_questions)} 題錯題")

    # 統計
    mastered = sum(1 for wq in wrong_questions if wq["question"].startswith("✅"))
    unmastered = len(wrong_questions) - mastered
    col1, col2 = st.columns(2)
    with col1:
        st.metric("總錯題數", len(wrong_questions))
    with col2:
        st.metric("已掌握", mastered, delta=f"-{unmastered} 待攻克")

    st.divider()

    for wq in wrong_questions:
        is_mastered = wq["question"].startswith("✅")
        icon = "✅" if is_mastered else "❌"
        with st.expander(f"{icon} 題目 #{wq['id']}"):
            st.markdown(f"**題目：** {wq['question']}")
            st.markdown(f"**你的答案：** {wq['user_answer'] or '（未作答）'}")
            st.markdown(f"**正確答案：** {wq['correct_answer']}")
            if wq["explanation"]:
                st.markdown(f"**解析：** {wq['explanation']}")
            if wq["page_ref"]:
                st.caption(f"📖 出處頁碼：{wq['page_ref']}")

            if not is_mastered:
                if st.button(f"標記為已掌握 #{wq['id']}", key=f"master_{wq['id']}"):
                    db.mark_wrong_question_mastered(wq["id"])
                    save_and_rerun("wrong_questions")

save_browser_snapshot("wrong_questions")