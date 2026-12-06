# -*- coding: utf-8 -*-
"""進度儀表板頁面 (Phase 2)"""

from __future__ import annotations

import html

import streamlit as st
import streamlit.components.v1 as components

from src.app_runtime import (
    initialize_page,
    save_and_rerun,
    save_browser_snapshot,
    stop_for_connection_error,
)

st.set_page_config(page_title="進度儀表板", page_icon="📊", layout="wide")
initialize_page("dashboard")

st.title("📊 學習進度儀表板")
st.caption("查看所有已上傳課件的複習狀態與 Quiz 分數")

db = st.session_state.db
try:
    grouped_records = db.get_all_pdf_records_grouped_by_subject()
except Exception as exc:
    stop_for_connection_error("dashboard", "載入進度儀表板", exc)

if not grouped_records:
    st.info("📭 尚無上傳課件紀錄。請前往主頁面上傳 PDF 課件。")
else:
    st.subheader("📚 已上傳課件列表（按科目分組）")

    for subject, records in grouped_records.items():
        with st.expander(f"📘 {subject} （共 {len(records)} 個課件）", expanded=True):
            for rec in records:
                rec_id = rec["id"]
                filename = rec["filename"]
                total_pages = rec["total_pages"]
                upload_date = rec["upload_date"][:10]
                current_subject = rec.get("subject") or "未分類"

                # 科目輸入框（可編輯）
                new_subject = st.text_input(
                    "🏷️ 科目",
                    value=current_subject,
                    key=f"subject_{rec_id}",
                )
                if new_subject != current_subject:
                    db.update_subject(rec_id, new_subject)
                    save_and_rerun("dashboard")

                col1, col2, col3, col4, col5 = st.columns([2, 2, 2, 1, 1])
                with col1:
                    st.metric("檔案名稱", filename)
                with col2:
                    st.metric("頁數", f"{total_pages} 頁")
                with col3:
                    st.metric("上傳日期", upload_date)
                with col4:
                    if st.button("🗑️ 刪除", key=f"delete_{rec_id}", type="secondary"):
                        db.delete_pdf_record(rec_id)
                        st.success(f"已刪除 {filename}")
                        save_and_rerun("dashboard")
                with col5:
                    if st.button("📖 用此檔案回到主頁", key=f"goto_{rec_id}", type="primary"):
                        st.session_state["target_pdf_id"] = rec_id
                        save_browser_snapshot("dashboard")
                        st.switch_page("app.py")

                # 知識圖譜狀態
                km = db.get_latest_knowledge_map(rec_id)
                km_status = "✅ 已生成" if km else "❌ 未生成"
                st.write(f"**知識圖譜：** {km_status}")

                if km:
                    st.markdown("### 知識圖譜預覽")
                    # 可滾動預覽容器（顯示前 2000 字）
                    preview_html = f"""
                    <div style="max-height: 350px; overflow-y: auto; border: 1px solid #e0e0e0; 
                        padding: 12px; border-radius: 6px; background-color: #fafafa;
                        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                        line-height: 1.6; color: #333;">
                        {html.escape(km[:2000])}{'...' if len(km) > 2000 else ''}
                    </div>
                    """
                    components.html(preview_html, height=380)

                    # 查看完整內容（展開式）
                    with st.expander(f"📖 查看完整知識圖譜內容（{filename}）", expanded=False):
                        st.markdown(km)

                # 對話歷史（Chat History）
                chat_sessions = db.get_chat_sessions(rec_id)
                if chat_sessions:
                    with st.expander(f"💬 對話歷史（共 {len(chat_sessions)} 次對話）", expanded=False):
                        for cs in chat_sessions:
                            cs_id = cs["id"]
                            cs_name = cs["session_name"]
                            cs_created = cs["created_at"][:16]
                            messages = db.get_chat_messages(cs_id)
                            st.write(f"**{cs_name}** （{cs_created}）")
                            with st.container():
                                for msg in messages:
                                    role_label = "👤 你" if msg["role"] == "user" else "🤖 AI"
                                    content = msg["content"]
                                    preview = content[:100] + ("..." if len(content) > 100 else "")
                                    with st.expander(
                                        f"{role_label}: {preview}",
                                        key=f"msg_{msg['id']}",
                                        expanded=False,
                                    ):
                                        st.markdown(content)
                            st.divider()
                else:
                    st.caption("💬 尚無對話歷史紀錄")

                # 複習排程
                reviews = db.get_due_reviews()
                due_for_this = [r for r in reviews if r["pdf_record_id"] == rec_id]
                if due_for_this:
                    st.warning(f"⏰ 有 {len(due_for_this)} 個章節需要複習！")
                    for r in due_for_this:
                        st.write(f"• {r['chapter_name']}（預定複習日期：{r['next_review_date']}）")

                st.divider()

save_browser_snapshot("dashboard")