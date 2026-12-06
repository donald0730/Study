# -*- coding: utf-8 -*-
"""複習提醒頁面 (Phase 2) - 間隔複習 (Spaced Repetition)"""

from __future__ import annotations

import streamlit as st

from src.scheduler import next_review_date, update_interval, get_interval_description
from src.app_runtime import (
    initialize_page,
    save_and_rerun,
    save_browser_snapshot,
    stop_for_connection_error,
)

st.set_page_config(page_title="複習提醒", page_icon="⏰", layout="wide")
initialize_page("review")

st.title("⏰ 複習提醒（間隔複習）")
st.caption("根據艾賴忘記曲線，自動提醒你什麼時候該複習哪些章節")

db = st.session_state.db

try:
    due_reviews = db.get_due_reviews()
except Exception as exc:
    stop_for_connection_error("review", "載入複習提醒", exc)

if not due_reviews:
    st.info("🎉 今天沒有需要複習的章節，好好休息吧！")
else:
    st.subheader(f"📅 今天需要複習的章節（共 {len(due_reviews)} 個）")

    for review in due_reviews:
        with st.expander(f"📖 {review['chapter_name']}（第 {review['interval_level']} 級複習）"):
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"📄 課件 ID：{review['pdf_record_id']}")
                st.write(f"📅 預定複習日期：{review['next_review_date']}")
                st.write(f"🔄 目前間隔等級：{review['interval_level']}（{get_interval_description(review['interval_level'])}）")
            with col2:
                remembered = st.radio(
                    "這次複習你記住了嗎？",
                    options=["記住了", "沒記住"],
                    key=f"remember_{review['id']}",
                    horizontal=True,
                )
                if st.button("更新複習進度", key=f"update_{review['id']}"):
                    new_level = update_interval(
                        review["interval_level"],
                        remembered == "記住了",
                    )
                    next_date = next_review_date(new_level)
                    db.update_review_level(review["id"], new_level, next_date)
                    st.success(f"✅ 已更新！下一次複習日期：{next_date}（第 {new_level} 級）")
                    save_and_rerun("review")

st.divider()
st.markdown("""
### 📚 間隔複習說明

| 等級 | 複習間隔 | 說明 |
|------|---------|------|
| 0 | 1 天 | 初次學習後，第二天複習 |
| 1 | 3 天 | 記住後，間隔變長 |
| 2 | 7 天 | 繼續記住，間隔更長 |
| 3 | 14 天 | 長期記憶形成中 |
| 4 | 30 天 | 幾乎長期記憶 |

**忘記了怎麼辦？** 如果某次複習沒記住，等級會歸回 0，重新從第一天開始複習。
""")

save_browser_snapshot("review")