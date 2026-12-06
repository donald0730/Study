# -*- coding: utf-8 -*-
"""
逐頁家教頁面 (Page-by-Page Tutor)

嚴格遵守規則：
1. 逐頁進行：每次只講 1-2 頁（或 1 個核心觀念），講完必須停下來。
2. 雙語對照：中文講解 + 英文關鍵字保留英文。
3. 互動練習：每頁後出一題英文小練習，等待作答並批改後才能下一頁。
4. 章節總結：整章結束後先作答 3 題原創英文 MC，提交後才揭曉答案和解析。
"""

from __future__ import annotations

import re
from datetime import datetime
import streamlit as st
from typing import Any, List

from src.pdf_parser import load_and_chunk_pdf_bytes, PDFChunk, merge_chunks_for_llm
from src.deepseek_client import DeepSeekClient
from src.prompts import (
    SYSTEM_ROLE,
    KNOWLEDGE_MAP_PROMPT,
    SYSTEM_ROLE_TUTOR,
    PAGE_TEACH_PROMPT,
    ANSWER_CHECK_PROMPT,
    CHAPTER_REVIEW_PROMPT,
    PAGE_FOLLOWUP_PROMPT,
)
from src.app_runtime import (
    initialize_page,
    save_and_rerun,
    save_browser_snapshot,
    show_connection_warning,
)
from src.tutor_utils import (
    parse_teaching_output,
    split_page_window_by_history,
)
from src.quiz import (
    CHOICE_LABELS,
    format_quiz_questions_for_history,
    parse_chapter_review_response,
)


def tutor_chat(
    tutor_state: dict[str, Any],
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> str:
    history = tutor_state.get("api_history", [])
    response = tutor_state["deepseek_client"].chat(
        system_prompt=SYSTEM_ROLE_TUTOR,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        conversation_history=history,
    )
    tutor_state["api_history"] = [
        *history,
        {"role": "user", "content": user_prompt},
        {"role": "assistant", "content": response},
    ]
    return response


def render_tutor_markdown(content: str) -> None:
    """Render model output without collapsing single line breaks."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    st.markdown(normalized.replace("\n", "  \n"))


def render_page_followup(
    tutor_state: dict[str, Any],
    db: Any,
    page_number: int,
    end_page_number: int,
) -> None:
    st.subheader("💬 想再深入一點？")
    if tutor_state.get("followup_error"):
        st.warning(tutor_state["followup_error"])
    messages = tutor_state["page_chat"]
    for message in messages:
        with st.chat_message(message["role"]):
            render_tutor_markdown(message["content"])

    if tutor_state.get("deepseek_client") is None:
        st.info("請在側邊欄輸入自己的 DeepSeek API Key，便可繼續追問。")
        return

    user_message = st.chat_input(
        "可以叫家教換個例子、講簡單一點，或解釋相關概念",
        key=f"tutor_followup_{tutor_state.get('pdf_record_id')}_{page_number}",
    )
    if not user_message or not user_message.strip():
        return

    tutor_state["followup_error"] = ""
    messages.append({"role": "user", "content": user_message.strip()})
    with st.chat_message("user"):
        render_tutor_markdown(user_message.strip())

    page_range = (
        str(page_number)
        if end_page_number == page_number
        else f"{page_number}-{end_page_number}"
    )
    prompt = PAGE_FOLLOWUP_PROMPT.format(
        lecture_num=tutor_state["lecture_num"],
        current_page=page_range,
        latest_message=user_message.strip(),
    )

    try:
        with st.spinner("家教正在回應你的追問..."):
            response = tutor_chat(
                tutor_state,
                prompt,
                temperature=0.3,
                max_tokens=1500,
            )
    except Exception as exc:
        tutor_state["followup_error"] = (
            f"暫時無法取得家教回覆；你的問題已保留，可以稍後再試。"
            f"（{type(exc).__name__}: {exc}）"
        )
        st.error(tutor_state["followup_error"])
        return

    messages.append({"role": "assistant", "content": response})
    tutor_state["followup_error"] = ""
    session_id = tutor_state.get("chat_session_id")
    if session_id:
        for role, content in (
            ("user", user_message.strip()),
            ("assistant", response),
        ):
            try:
                db.save_chat_message(
                    session_id=session_id,
                    role=role,
                    content=content,
                )
            except Exception as exc:
                tutor_state["followup_error"] = (
                    "對話已保留在本機，但未能同步至資料庫聊天紀錄："
                    f"{type(exc).__name__}: {exc}"
                )
                st.warning(tutor_state["followup_error"])
                break

    save_and_rerun("tutor")


def advance_to_next_unit(
    tutor_state: dict[str, Any],
    db: Any,
    chunks: List[PDFChunk],
    total_pages: int,
) -> None:
    next_idx = max(
        tutor_state["current_page_idx"],
        tutor_state.get("current_unit_end_idx", tutor_state["current_page_idx"]),
    ) + 1
    next_page = chunks[next_idx].page if next_idx < len(chunks) else (
        chunks[-1].page if chunks else tutor_state["current_page_number"]
    )
    try:
        db.update_last_page(tutor_state["pdf_record_id"], next_page)
        tutor_state["progress_warning"] = ""
    except Exception as exc:
        tutor_state["progress_warning"] = (
            f"本機進度已更新，但無法同步頁碼至資料庫：{exc}"
        )

    tutor_state["current_page_idx"] = min(next_idx, total_pages)
    tutor_state["current_page_number"] = (
        chunks[next_idx].page
        if next_idx < len(chunks)
        else next_page
    )
    tutor_state["current_unit_end_page"] = tutor_state["current_page_number"]
    tutor_state["current_unit_end_idx"] = min(next_idx, total_pages)
    tutor_state["teaching_content"] = ""
    tutor_state["user_answer"] = ""
    tutor_state["feedback"] = ""
    tutor_state["page_chat"] = []
    tutor_state["followup_error"] = ""
    tutor_state["no_content"] = False
    tutor_state["coverage_warning"] = ""
    tutor_state["phase"] = "teaching"
    save_and_rerun("tutor")


st.set_page_config(page_title="逐頁家教", page_icon="👨‍🏫", layout="wide")
initialize_page("tutor")
T = st.session_state.tutor

with st.sidebar:
    st.header("📚 選擇講義")
    db = st.session_state.db

    records_load_error = None
    try:
        records = db.get_all_pdf_records()
    except Exception as exc:
        records = []
        records_load_error = exc
        show_connection_warning(
            "tutor",
            "載入課件清單",
            exc,
            key="retry_tutor_records",
        )
    selected_id = None
    if records:
        options = {f"{r['filename']} (ID {r['id']})": r["id"] for r in records}
        selected_label = st.selectbox("已上傳的課件", list(options.keys()))
        selected_id = options[selected_label]
    elif records_load_error is not None:
        st.info("目前無法載入課件清單；已還原的教學內容仍可查看。")
    else:
        st.info("尚無上傳課件，請先到主頁上傳 PDF。")

    uploaded_file = st.file_uploader("或上傳新的 PDF", type=["pdf"])
    if uploaded_file is not None:
        try:
            pdf_bytes = uploaded_file.getvalue()
            chunks_tmp = load_and_chunk_pdf_bytes(
                pdf_bytes, source_name=uploaded_file.name
            )

            # 檢查是否已有相同檔名的課件（防重複上傳）
            existing_rec = db.get_pdf_record_by_filename(uploaded_file.name)
            if existing_rec:
                if not db.pdf_file_exists(existing_rec["file_path"]):
                    db.replace_pdf_file(
                        existing_rec["id"], uploaded_file.name, pdf_bytes
                    )
                st.warning(
                    f"⚠️ 課件「{uploaded_file.name}」已經上傳過（上傳日期：{existing_rec['upload_date'][:10]}）"
                )
                selected_id = existing_rec["id"]
                st.info(f"📂 已載入現有課件：{existing_rec['filename']}")
            else:
                saved_path = db.store_pdf_file(uploaded_file.name, pdf_bytes)
                try:
                    pdf_record_id = db.save_pdf_record(
                        filename=uploaded_file.name,
                        file_path=saved_path,
                        total_pages=len(chunks_tmp),
                        subject="未分類",
                    )
                except Exception:
                    db.delete_stored_pdf(saved_path)
                    raise
                selected_id = pdf_record_id
                st.success(f"已上傳：{uploaded_file.name}（共 {len(chunks_tmp)} 頁）")
        except Exception as exc:
            st.error(f"上傳失敗：{exc}")

    resume_clicked = False
    if selected_id is not None:
        try:
            selected_record = db.get_pdf_record(selected_id)
        except Exception as exc:
            selected_record = None
            show_connection_warning(
                "tutor",
                "讀取課件進度",
                exc,
                key="retry_tutor_progress",
            )
        if selected_record:
            last_page = max(1, int(selected_record.get("last_page") or 1))
            resume_clicked = st.button(
                f"🔄 繼續上次進度：第 {last_page} 頁",
                use_container_width=True,
            )

    st.divider()
    api_key = st.text_input(
        "DeepSeek API Key",
        type="password",
        value=st.session_state.get("deepseek_api_key", ""),
        placeholder="Enter your own DeepSeek API key",
        help="每位使用者自行輸入；金鑰只保留在目前的 Streamlit session。",
    )
    st.session_state.deepseek_api_key = api_key
    if api_key:
        try:
            T["deepseek_client"] = DeepSeekClient(api_key=api_key)
            st.success("API Key 已設定")
        except Exception as exc:
            T["deepseek_client"] = None
            st.error(f"初始化失敗：{exc}")
    else:
        T["deepseek_client"] = None

    st.divider()
    st.header("🗺️ 知識圖譜")
    if records:
        km_pdf_id = st.selectbox(
            "選擇課件生成知識圖譜",
            options=[r["id"] for r in records],
            format_func=lambda x: next((r["filename"] for r in records if r["id"] == x), ""),
            key="km_pdf_select",
        )
    else:
        km_pdf_id = None

    if km_pdf_id and st.button("🧠 生成知識圖譜", key="generate_km", use_container_width=True):
        if "deepseek_client" not in T or T["deepseek_client"] is None:
            st.error("請先輸入 DeepSeek API Key")
        else:
            rec = db.get_pdf_record(km_pdf_id)
            if rec:
                try:
                    chunks_loaded = load_and_chunk_pdf_bytes(
                        db.load_pdf_file(rec["file_path"]),
                        source_name=rec["filename"],
                    )
                except Exception as exc:
                    st.error(f"無法載入課件 PDF：{exc}")
                    save_browser_snapshot("tutor")
                    st.stop()
                context = merge_chunks_for_llm(chunks_loaded)
                with st.spinner("AI 正在生成知識圖譜，請稍候..."):
                    user_prompt = KNOWLEDGE_MAP_PROMPT.format(context=context)
                    km = T["deepseek_client"].chat(
                        system_prompt=SYSTEM_ROLE,
                        user_prompt=user_prompt,
                        temperature=0.3,
                        max_tokens=4000,
                    )
                db.save_knowledge_map(pdf_record_id=km_pdf_id, content_md=km)
                st.success(f"✅ 已生成知識圖譜：{rec['filename']}")
                st.markdown(km)

    start_clicked = st.button("🚀 開始逐頁學習", type="primary", use_container_width=True)
    if start_clicked or resume_clicked:
        if selected_id is None:
            st.error("請先選擇或上傳講義")
        elif "deepseek_client" not in T or T["deepseek_client"] is None:
            st.error("請先輸入 DeepSeek API Key")
        else:
            rec = db.get_pdf_record(selected_id)
            try:
                if rec is None:
                    raise ValueError(f"找不到課件記錄：{selected_id}")
                chunks_loaded = load_and_chunk_pdf_bytes(
                    db.load_pdf_file(rec["file_path"]),
                    source_name=rec["filename"],
                )
            except Exception as exc:
                st.error(f"無法載入課件 PDF：{exc}")
                save_browser_snapshot("tutor")
                st.stop()
            if not chunks_loaded:
                st.error("這份 PDF 沒有可擷取的文字內容，無法開始逐頁教學。")
                st.stop()
            last_page = max(1, int(rec.get("last_page") or 1))
            start_idx = next(
                (
                    idx
                    for idx, chunk in enumerate(chunks_loaded)
                    if chunk.page >= last_page
                ),
                len(chunks_loaded) - 1,
            )
            m = re.search(r"Lecture\s*[-_]?\s*(\d+)", rec["filename"], re.IGNORECASE)
            lecture_num = int(m.group(1)) if m else 1

            continue_existing_session = (
                resume_clicked
                and T.get("pdf_record_id") == selected_id
                and T.get("chat_session_id") is not None
            )
            chat_session_id = (
                T["chat_session_id"]
                if continue_existing_session
                else db.save_chat_session(
                    pdf_record_id=selected_id,
                    session_name=f"{rec['filename']} - 逐頁家教 Lecture {lecture_num} {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                )
            )
            api_history = T.get("api_history", []) if continue_existing_session else []
            api_supplied_through_idx = (
                T.get("api_supplied_through_idx", start_idx - 1)
                if continue_existing_session
                else start_idx - 1
            )
            if continue_existing_session and not api_history:
                api_supplied_through_idx = start_idx - 1
                try:
                    api_history = [
                        {"role": message["role"], "content": message["content"]}
                        for message in db.get_chat_messages(chat_session_id)
                        if message.get("role") in ("user", "assistant")
                    ]
                    api_supplied_through_idx = start_idx - 1
                except Exception as exc:
                    st.warning(
                        "無法還原這段教學對話的歷史；本輪會從目前頁面開始。"
                        f"（{type(exc).__name__}: {exc}）"
                    )

            T.update(
                active=True,
                phase="teaching",
                pdf_record_id=selected_id,
                lecture_num=lecture_num,
                chunks=chunks_loaded,
                current_page_idx=start_idx,
                current_page_number=chunks_loaded[start_idx].page,
                current_unit_end_idx=start_idx,
                current_unit_end_page=chunks_loaded[start_idx].page,
                total_pages=len(chunks_loaded),
                pdf_filename=rec["filename"],
                teaching_content="",
                user_answer="",
                feedback="",
                chapter_review="",
                chapter_review_answers={},
                chapter_review_submitted=False,
                chapter_review_error="",
                chat_session_id=chat_session_id,
                page_chat=[],
                api_history=api_history,
                api_supplied_through_idx=api_supplied_through_idx,
                followup_error="",
                no_content=False,
                coverage_warning="",
                progress_warning="",
            )
            save_and_rerun("tutor")

st.title("👨‍🏫 逐頁家教")

if not T["active"]:
    st.info("👈 請從左側選擇講義，設定 API Key 後點擊「開始逐頁學習」。")
    save_browser_snapshot("tutor")
    st.stop()

if not T["chunks"] and T.get("pdf_record_id"):
    try:
        record = db.get_pdf_record(T["pdf_record_id"])
        if record is None:
            raise ValueError(f"找不到課件記錄：{T['pdf_record_id']}")
        T["chunks"] = load_and_chunk_pdf_bytes(
            db.load_pdf_file(record["file_path"]),
            source_name=record["filename"],
        )
        T["pdf_filename"] = record["filename"]
        T["total_pages"] = len(T["chunks"])
    except Exception as exc:
        T["restore_error"] = str(exc)

chunks: List[PDFChunk] = T["chunks"]
total_pages = len(chunks) or T.get("total_pages", 0)
pdf_page_count = max((chunk.page for chunk in chunks), default=total_pages)
current_idx = T["current_page_idx"]
current_page_number = (
    chunks[current_idx].page
    if current_idx < len(chunks)
    else T.get("current_page_number", current_idx + 1)
)

if total_pages and current_idx >= total_pages:
    T["phase"] = "review"

if T["phase"] == "teaching":
    lecture_num = T["lecture_num"]

    if T.get("no_content") and not chunks:
        st.error(
            "這張投影片沒有可顯示的講解，而且目前無法載入課件頁碼。"
            "請恢復網絡連線後重試。"
        )
        if st.button("🔄 重試載入課件", key="tutor_retry_no_content_pdf"):
            save_and_rerun("tutor")
        save_browser_snapshot("tutor")
        st.stop()

    if not T["teaching_content"] and not T.get("no_content"):
        if not chunks:
            st.error(
                "目前已還原本機保存的畫面，但載入下一頁需要網絡連線。"
                f"（{T.get('restore_error', '課件暫時無法載入')}）"
            )
            if st.button("🔄 重試載入課件", key="tutor_retry_pdf"):
                save_and_rerun("tutor")
            save_browser_snapshot("tutor")
            st.stop()
        if T.get("deepseek_client") is None:
            st.info("請在側邊欄輸入自己的 DeepSeek API Key，然後即可繼續。")
            save_browser_snapshot("tutor")
            st.stop()
        with st.spinner(f"家教正在整理第 {current_page_number} 頁附近的內容..."):
            page = chunks[current_idx]
            current_page_number = page.page
            supplied_through_idx = T.get(
                "api_supplied_through_idx", current_idx - 1
            )
            (
                page_window,
                previous_candidates,
                new_candidates,
            ) = split_page_window_by_history(
                chunks,
                current_idx,
                supplied_through_idx,
            )
            context_parts = []
            if previous_candidates:
                previous_pages = ", ".join(
                    str(candidate.page) for candidate in previous_candidates
                )
                context_parts.append(
                    f"第 {previous_pages} 頁原文已在本對話較早訊息提供，請直接從前文讀取，不要要求重貼。"
                )
            if new_candidates:
                context_parts.append(
                    "以下是尚未在本對話提供的頁面原文：\n"
                    + "\n\n".join(
                        f"[PDF 第 {candidate.page} 頁]\n{candidate.text}"
                        for candidate in new_candidates
                    )
                )
            context = "\n\n".join(context_parts)
            if not context:
                context = "候選頁原文已在本對話較早訊息提供，請直接使用前文，不要要求重貼。"
            user_prompt = PAGE_TEACH_PROMPT.format(
                current_page=page.page,
                total_pages=pdf_page_count,
                lecture_num=lecture_num,
                page_text=context,
                candidate_page_numbers=", ".join(
                    str(candidate.page) for candidate in page_window
                ),
            )
            response = tutor_chat(
                T,
                user_prompt,
                temperature=0.2,
                max_tokens=2500,
            )
            T["api_supplied_through_idx"] = max(
                supplied_through_idx,
                current_idx + len(page_window) - 1,
            )
            parsed = parse_teaching_output(response, page_window, current_idx)
            T["teaching_content"] = parsed.content
            T["current_unit_end_idx"] = parsed.covered_end_idx
            T["current_unit_end_page"] = chunks[parsed.covered_end_idx].page
            T["no_content"] = parsed.no_content
            T["coverage_warning"] = parsed.warning
            T["current_page_number"] = page.page

            # 儲存為 Chat History（逐頁教學）
            if T.get("chat_session_id"):
                unit_end_page = chunks[parsed.covered_end_idx].page
                page_range = (
                    str(page.page)
                    if unit_end_page == page.page
                    else f"{page.page}-{unit_end_page}"
                )
                db.save_chat_message(
                    session_id=T["chat_session_id"],
                    role="user",
                    content=f"請講解第 {page_range} 頁內容",
                )
                db.save_chat_message(
                    session_id=T["chat_session_id"],
                    role="assistant",
                    content=(
                        parsed.content
                        if not parsed.no_content
                        else f"第 {page.page} 頁沒有可擷取的實質教學內容。"
                    ),
                )

    page_title = T.get("pdf_filename") or f"Lecture {lecture_num}"
    if chunks:
        unit_end_idx = min(
            max(current_idx, T.get("current_unit_end_idx", current_idx)),
            len(chunks) - 1,
        )
        unit_end_page = chunks[unit_end_idx].page
    else:
        unit_end_idx = current_idx
        unit_end_page = T.get("current_unit_end_page", current_page_number)
    page_range = (
        str(current_page_number)
        if unit_end_page == current_page_number
        else f"{current_page_number}-{unit_end_page}"
    )
    st.markdown(
        f"### 📄 {page_title}, Page {page_range} / {pdf_page_count or '—'}"
    )
    if T.get("progress_warning"):
        st.warning(T["progress_warning"])
    if T.get("coverage_warning"):
        st.warning(T["coverage_warning"])

    if T.get("no_content"):
        st.info(
            "這張投影片沒有足夠的可讀內容可以可靠講解；我不會替它猜測或編造內容。"
        )
        if st.button("➡️ 繼續下一頁", type="primary", use_container_width=True):
            advance_to_next_unit(T, db, chunks, total_pages)
    else:
        render_tutor_markdown(T["teaching_content"])
        render_page_followup(
            T,
            db,
            current_page_number,
            unit_end_page,
        )
        st.divider()

        st.subheader("✍️ 你的答案")
        user_input = st.text_area(
            "請用英文回答上方練習題",
            value=T["user_answer"],
            key=f"tutor_answer_{current_idx}",
            height=120,
        )
        T["user_answer"] = user_input

        col1, col2 = st.columns([1, 1])
        with col1:
            if st.button("📤 提交並批改", type="primary", use_container_width=True):
                if not T["user_answer"].strip():
                    st.warning("請先輸入答案")
                else:
                    T["phase"] = "checking"
                    save_and_rerun("tutor")
        with col2:
            if st.button(
                "⏭️ 跳過此教學單位（不推薦）",
                use_container_width=True,
                disabled=not chunks,
            ):
                advance_to_next_unit(T, db, chunks, total_pages)

elif T["phase"] == "checking":
    lecture_num = T["lecture_num"]

    if not T["feedback"]:
        if T.get("deepseek_client") is None:
            st.info("請在側邊欄輸入自己的 DeepSeek API Key，然後即可繼續批改。")
            save_browser_snapshot("tutor")
            st.stop()
        with st.spinner("家教正在批改你的答案..."):
            check_prompt = ANSWER_CHECK_PROMPT.format(
                user_answer=T["user_answer"],
            )
            feedback = tutor_chat(
                T,
                check_prompt,
                temperature=0.3,
                max_tokens=1500,
            )
            T["feedback"] = feedback
            try:
                db.update_last_page(T["pdf_record_id"], current_page_number)
                T["progress_warning"] = ""
            except Exception as exc:
                T["progress_warning"] = (
                    f"本機進度已更新，但無法同步頁碼至資料庫：{exc}"
                )

            # 儲存為 Chat History（批改答案）
            if T.get("chat_session_id"):
                db.save_chat_message(
                    session_id=T["chat_session_id"],
                    role="user",
                    content=T["user_answer"],
                )
                db.save_chat_message(
                    session_id=T["chat_session_id"],
                    role="assistant",
                    content=feedback,
                )

    page_title = T.get("pdf_filename") or f"Lecture {lecture_num}"
    if chunks:
        unit_end_idx = min(
            max(current_idx, T.get("current_unit_end_idx", current_idx)),
            len(chunks) - 1,
        )
        unit_end_page = chunks[unit_end_idx].page
    else:
        unit_end_idx = current_idx
        unit_end_page = T.get("current_unit_end_page", current_page_number)
    page_range = (
        str(current_page_number)
        if unit_end_page == current_page_number
        else f"{current_page_number}-{unit_end_page}"
    )
    st.markdown(
        f"### 📄 {page_title}, Page {page_range} / {pdf_page_count or '—'}"
    )
    if T.get("progress_warning"):
        st.warning(T["progress_warning"])
    st.markdown("#### 🔍 批改結果")
    render_tutor_markdown(T["feedback"])
    render_page_followup(
        T,
        db,
        current_page_number,
        unit_end_page,
    )
    st.divider()

    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button(
            "➡️ 下一個教學單位",
            type="primary",
            use_container_width=True,
            disabled=not chunks,
        ):
            advance_to_next_unit(T, db, chunks, total_pages)
    with col2:
        if st.button("🔁 重答此題", use_container_width=True):
            T["phase"] = "teaching"
            T["user_answer"] = ""
            T["feedback"] = ""
            save_and_rerun("tutor")

elif T["phase"] == "review":
    lecture_num = T["lecture_num"]

    if not T["chapter_review"] and not T["chapter_review_error"]:
        if not chunks:
            st.error(
                "目前已還原本機保存的畫面，但生成章節複習需要網絡連線。"
                f"（{T.get('restore_error', '課件暫時無法載入')}）"
            )
            if st.button("🔄 重試載入課件", key="tutor_retry_review_pdf"):
                save_and_rerun("tutor")
            save_browser_snapshot("tutor")
            st.stop()
        if T.get("deepseek_client") is None:
            st.info("請在側邊欄輸入自己的 DeepSeek API Key，然後即可繼續。")
            save_browser_snapshot("tutor")
            st.stop()
        with st.spinner("家教正在準備章節複習題..."):
            user_prompt = CHAPTER_REVIEW_PROMPT.format(
                lecture_num=lecture_num,
            )
            review = tutor_chat(
                T,
                user_prompt,
                temperature=0.4,
                max_tokens=3000,
            )
            try:
                parsed_review = parse_chapter_review_response(review)
            except ValueError as exc:
                T["chapter_review_error"] = f"複習內容格式無效：{exc}"
            else:
                T["chapter_review"] = review

                if T.get("chat_session_id"):
                    db.save_chat_message(
                        session_id=T["chat_session_id"],
                        role="user",
                        content=f"請為 Lecture {lecture_num} 生成章節複習題",
                    )
                    db.save_chat_message(
                        session_id=T["chat_session_id"],
                        role="assistant",
                        content=(
                            parsed_review["takeaways_markdown"]
                            + "\n\n"
                            + format_quiz_questions_for_history(
                                parsed_review["questions"]
                            )
                        ),
                    )

    st.markdown(f"## 🎓 Lecture {lecture_num} 章節複習")
    review_data = None
    if T["chapter_review"] and not T["chapter_review_error"]:
        try:
            review_data = parse_chapter_review_response(T["chapter_review"])
        except ValueError as exc:
            T["chapter_review_error"] = f"已保存的複習內容格式無效：{exc}"

    if T["chapter_review_error"]:
        st.error(T["chapter_review_error"])
        if st.button("🔄 重新生成章節複習", key="tutor_retry_chapter_review"):
            T["chapter_review"] = ""
            T["chapter_review_answers"] = {}
            T["chapter_review_submitted"] = False
            T["chapter_review_error"] = ""
            save_and_rerun("tutor")
    elif review_data is not None:
        render_tutor_markdown(review_data["takeaways_markdown"])
        st.divider()
        st.subheader("📝 MC Revision")
        st.caption("先完成三題並提交；答案和解析會在提交後顯示。")

        selected_answers = T["chapter_review_answers"]
        for index, question in enumerate(review_data["questions"]):
            st.markdown(f"**Question {index + 1}. {question['question']}**")
            question_choices = ["— 請選擇答案 —"] + [
                f"{label}. {question['options'][label]}" for label in CHOICE_LABELS
            ]
            saved_answer = selected_answers.get(str(index))
            selected_index = (
                CHOICE_LABELS.index(saved_answer) + 1
                if saved_answer in CHOICE_LABELS
                else 0
            )
            selected = st.radio(
                f"Your answer for question {index + 1}",
                question_choices,
                index=selected_index,
                key=f"tutor_review_{T.get('chat_session_id')}_{index}",
                disabled=T["chapter_review_submitted"],
            )
            if not T["chapter_review_submitted"]:
                if selected.startswith("—"):
                    selected_answers.pop(str(index), None)
                else:
                    selected_answers[str(index)] = selected[0]

        if not T["chapter_review_submitted"]:
            if st.button(
                "提交答案並揭曉解析",
                type="primary",
                use_container_width=True,
                disabled=len(selected_answers) != len(review_data["questions"]),
            ):
                T["chapter_review_submitted"] = True
                answer_lines = [
                    f"Q{index + 1}: {selected_answers[str(index)]}"
                    for index in range(len(review_data["questions"]))
                ]
                feedback_lines = []
                score = 0
                for index, question in enumerate(review_data["questions"]):
                    selected_option = selected_answers[str(index)]
                    correct_option = question["correct_option"]
                    is_correct = selected_option == correct_option
                    score += int(is_correct)
                    result = "Correct" if is_correct else "Incorrect"
                    feedback_lines.append(
                        f"Q{index + 1}: {result}. Correct answer: "
                        f"{correct_option}. {question['explanation_en']} "
                        f"{question['explanation_zh']}"
                    )
                user_record = "MC Revision answers: " + ", ".join(answer_lines)
                assistant_record = (
                    f"Score: {score}/{len(review_data['questions'])}\n"
                    + "\n".join(feedback_lines)
                )
                T["api_history"] = [
                    *T.get("api_history", []),
                    {"role": "user", "content": user_record},
                    {"role": "assistant", "content": assistant_record},
                ]
                if T.get("chat_session_id"):
                    db.save_chat_message(
                        session_id=T["chat_session_id"],
                        role="user",
                        content=user_record,
                    )
                    db.save_chat_message(
                        session_id=T["chat_session_id"],
                        role="assistant",
                        content=assistant_record,
                    )
                save_and_rerun("tutor")
        else:
            score = sum(
                T["chapter_review_answers"].get(str(index))
                == question["correct_option"]
                for index, question in enumerate(review_data["questions"])
            )
            st.success(f"你的分數：{score}/{len(review_data['questions'])}")
            for index, question in enumerate(review_data["questions"]):
                selected_option = T["chapter_review_answers"].get(str(index))
                correct_option = question["correct_option"]
                if selected_option == correct_option:
                    st.success(f"Question {index + 1}: 正確")
                else:
                    st.error(
                        f"Question {index + 1}: 正確答案是 "
                        f"{correct_option}. {question['options'][correct_option]}"
                    )
                st.markdown(f"**Explanation:** {question['explanation_en']}")
                st.markdown(f"**解釋：** {question['explanation_zh']}")
                if question["source_page"]:
                    st.caption(f"Source page: {question['source_page']}")

        st.divider()
        if st.button(
            "✅ 完成本章學習",
            type="primary",
            use_container_width=True,
            disabled=not T["chapter_review_submitted"],
        ):
            T["phase"] = "completed"
            save_and_rerun("tutor")

elif T["phase"] == "completed":
    st.success(f"🎉 Lecture {T['lecture_num']} 已全部學習完畢！")
    st.balloons()
    if st.button("🔙 返回選擇講義", use_container_width=True):
        T.update(
            active=False,
            phase="selecting",
            current_page_idx=0,
            teaching_content="",
            chapter_review="",
            chapter_review_answers={},
            chapter_review_submitted=False,
            chapter_review_error="",
            page_chat=[],
            followup_error="",
        )
        save_and_rerun("tutor")

save_browser_snapshot("tutor")