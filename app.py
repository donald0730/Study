# -*- coding: utf-8 -*-
"""AI 自學與 PDF 課件解構 App - Phase 1 MVP (Streamlit)"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import List
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv

from src.pdf_parser import load_and_chunk_pdf_bytes, merge_chunks_for_llm, PDFChunk
from src.deepseek_client import DeepSeekClient
from src.prompts import (
    SYSTEM_ROLE,
    KNOWLEDGE_MAP_PROMPT,
    DEEP_DIVE_PROMPT,
    QUIZ_PROMPT,
)
from src.database import StudyDB
from src.supabase_db import SupabaseDB
from src.quiz import format_quiz_questions_for_history, parse_quiz_response

# ---------------------------------------------------------------------------
# 頁面設定
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="AI 自學與 PDF 課件解構 App",
    page_icon="📚",
    layout="wide",
)

load_dotenv()

# ---------------------------------------------------------------------------
# Session State 初始化
# ---------------------------------------------------------------------------
supabase_url = st.secrets.get("SUPABASE_URL", os.getenv("SUPABASE_URL", ""))
supabase_key = st.secrets.get("SUPABASE_ANON_KEY", os.getenv("SUPABASE_ANON_KEY", ""))
supabase_storage_key = st.secrets.get(
    "SUPABASE_SERVICE_ROLE_KEY", os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
)

if "deepseek_api_key" not in st.session_state:
    st.session_state.deepseek_api_key = ""
if "db_source" not in st.session_state:
    st.session_state.db_source = (
        "Supabase" if supabase_url and supabase_key else "SQLite"
    )
if "chunks" not in st.session_state:
    st.session_state.chunks: List[PDFChunk] = []
if "knowledge_map" not in st.session_state:
    st.session_state.knowledge_map: str = ""
if "pdf_name" not in st.session_state:
    st.session_state.pdf_name: str = ""
if "deepseek_client" not in st.session_state:
    st.session_state.deepseek_client = None
if not st.session_state.get("_deepseek_key_is_user_provided", False):
    st.session_state.deepseek_api_key = ""
    st.session_state.deepseek_client = None
    st.session_state._deepseek_key_is_user_provided = True
if "db" not in st.session_state:
    if st.session_state.db_source == "Supabase":
        try:
            st.session_state.db = SupabaseDB(
                supabase_url, supabase_key, supabase_storage_key
            )
        except Exception as exc:
            st.session_state.db = StudyDB()
            st.session_state.db_source = "SQLite"
            st.session_state.supabase_init_error = str(exc)
    else:
        st.session_state.db = StudyDB()
if "current_pdf_record_id" not in st.session_state:
    st.session_state.current_pdf_record_id = None
if "target_pdf_id" not in st.session_state:
    st.session_state.target_pdf_id = None

# ---------------------------------------------------------------------------
# 密碼保護（僅允許設定密碼者存取）
# ---------------------------------------------------------------------------
APP_PASSWORD = st.secrets.get("APP_PASSWORD", os.getenv("APP_PASSWORD", ""))

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("🔒 登入")
    st.write("請輸入存取密碼以進入 App")
    password_input = st.text_input("密碼", type="password", key="login_password")
    if st.button("登入", type="primary"):
        if APP_PASSWORD and password_input == APP_PASSWORD:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("密碼錯誤，請再試一次")
    st.stop()

# ---------------------------------------------------------------------------
# 自動載入從進度儀表板選中的 PDF
# ---------------------------------------------------------------------------
if st.session_state.target_pdf_id is not None:
    target_id = st.session_state.target_pdf_id
    rec = st.session_state.db.get_pdf_record(target_id)
    if rec:
        try:
            chunks = load_and_chunk_pdf_bytes(
                st.session_state.db.load_pdf_file(rec["file_path"]),
                source_name=rec["filename"],
            )
            st.session_state.chunks = chunks
            st.session_state.pdf_name = rec["filename"]
            st.session_state.current_pdf_record_id = target_id
            st.session_state.target_pdf_id = None  # 清除，避免重複載入

            # 同時從資料庫載入已儲存的知識圖譜（不會再花 DeepSeek 錢）
            saved_km = st.session_state.db.get_latest_knowledge_map(target_id)
            if saved_km:
                st.session_state.knowledge_map = saved_km
                st.success(
                    f"✅ 已載入：{rec['filename']}（共 {len(chunks)} 個頁面切塊，知識圖譜已還原）"
                )
            else:
                st.session_state.knowledge_map = ""
                st.warning(
                    f"✅ 已載入：{rec['filename']}（共 {len(chunks)} 個頁面切塊，但尚未產生知識圖譜，請點擊「開始解構課件」生成）"
                )
        except Exception as exc:
            st.error(f"載入失敗：{exc}")
            st.session_state.target_pdf_id = None
    else:
        st.error("找不到該課件記錄")
        st.session_state.target_pdf_id = None

# ---------------------------------------------------------------------------
# 側邊欄：設定與上傳
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ 設定")
    api_key = st.text_input(
        "DeepSeek API Key",
        type="password",
        value=st.session_state.deepseek_api_key,
        placeholder="Enter your own DeepSeek API key",
        help="每位使用者自行輸入；金鑰只保留在目前的 Streamlit session。",
    )
    st.session_state.deepseek_api_key = api_key
    if api_key:
        try:
            st.session_state.deepseek_client = DeepSeekClient(api_key=api_key)
            st.success("API Key 已設定")
        except Exception as exc:
            st.session_state.deepseek_client = None
            st.error(f"初始化失敗：{exc}")
    else:
        st.session_state.deepseek_client = None

    st.divider()
    st.header("🗄️ 資料庫來源")
    db_source = st.radio(
        "選擇資料庫",
        options=["本機 SQLite", "Supabase 雲端"],
        index=0 if st.session_state.db_source == "SQLite" else 1,
        key="db_source_radio",
        help="本機 SQLite：僅此電腦可用；Supabase 雲端：手機/其他裝置瀏覽器也能同步進度。",
    )
    new_source = "SQLite" if db_source == "本機 SQLite" else "Supabase"

    if new_source != st.session_state.db_source:
        st.session_state.db_source = new_source
        if new_source == "Supabase":
            try:
                st.session_state.db = SupabaseDB(
                    supabase_url, supabase_key, supabase_storage_key
                )
            except Exception as exc:
                st.session_state.db_source = "SQLite"
                st.session_state.db = StudyDB()
                st.error(f"Supabase 連線失敗（已退回本機 SQLite）：{exc}")
        else:
            st.session_state.db = StudyDB()
            st.info("💻 已切換回本機 SQLite 資料庫")

    if st.session_state.get("supabase_init_error"):
        st.error(f"Supabase 連線失敗（已退回本機 SQLite）：{st.session_state.supabase_init_error}")
        del st.session_state["supabase_init_error"]
    if st.session_state.db_source == "Supabase":
        st.success("✅ 已連線 Supabase 雲端資料庫")

    # 目前載入的檔案顯示與切換
    if st.session_state.current_pdf_record_id:
        rec = st.session_state.db.get_pdf_record(st.session_state.current_pdf_record_id)
        if rec:
            st.info(f"📄 目前操作：{rec['filename']}")
            if st.button("🔄 切換其他檔案", key="switch_file", use_container_width=True):
                st.session_state.chunks = []
                st.session_state.pdf_name = ""
                st.session_state.current_pdf_record_id = None
                st.session_state.knowledge_map = ""
                st.rerun()

    st.divider()
    st.header("📄 上傳課件 PDF")
    uploaded_file = st.file_uploader("選擇 PDF 檔案", type=["pdf"])
    subject_input = st.text_input("科目名稱（選填，例如：經濟學、會計學）", key="subject_input")
    process_btn = st.button("開始解構課件", type="primary", use_container_width=True)

    if uploaded_file is not None and process_btn:
        if st.session_state.deepseek_client is None:
            st.error("請先在側邊欄輸入 DeepSeek API Key。")
        else:
            with st.spinner("正在萃取 PDF 文字並切塊..."):
                try:
                    pdf_bytes = uploaded_file.getvalue()
                    chunks = load_and_chunk_pdf_bytes(
                        pdf_bytes, source_name=uploaded_file.name
                    )
                    st.session_state.chunks = chunks
                    st.session_state.pdf_name = uploaded_file.name

                    # 檢查是否已有相同檔名的課件（防重複上傳）
                    existing_rec = st.session_state.db.get_pdf_record_by_filename(uploaded_file.name)
                    should_proceed = True
                    if existing_rec and st.session_state.current_pdf_record_id != existing_rec["id"]:
                        st.warning(
                            f"⚠️ 課件「{uploaded_file.name}」已經上傳過（上傳日期：{existing_rec['upload_date'][:10]}）"
                        )
                        dup_action = st.radio(
                            "請選擇處理方式：",
                            options=[
                                "📂 載入現有課件（不重複上傳）",
                                "🆕 重新處理（會產生新記錄）",
                            ],
                            key="dup_action_radio",
                        )
                        if dup_action == "📂 載入現有課件（不重複上傳）":
                            should_proceed = False
                            if not st.session_state.db.pdf_file_exists(
                                existing_rec["file_path"]
                            ):
                                st.session_state.db.replace_pdf_file(
                                    existing_rec["id"], uploaded_file.name, pdf_bytes
                                )
                            st.session_state.current_pdf_record_id = existing_rec["id"]
                            st.session_state.chunks = chunks
                            st.session_state.pdf_name = existing_rec["filename"]
                            saved_km = st.session_state.db.get_latest_knowledge_map(existing_rec["id"])
                            if saved_km:
                                st.session_state.knowledge_map = saved_km
                            st.success(f"✅ 已載入現有課件：{existing_rec['filename']}")

                    if should_proceed:
                        # 儲存 PDF 紀錄到資料庫（包含科目）
                        subject_value = subject_input.strip() if subject_input.strip() else "未分類"
                        saved_pdf_path = st.session_state.db.store_pdf_file(
                            uploaded_file.name, pdf_bytes
                        )
                        try:
                            pdf_record_id = st.session_state.db.save_pdf_record(
                                filename=uploaded_file.name,
                                file_path=saved_pdf_path,
                                total_pages=len(chunks),
                                subject=subject_value,
                            )
                        except Exception:
                            st.session_state.db.delete_stored_pdf(saved_pdf_path)
                            raise
                        st.session_state.current_pdf_record_id = pdf_record_id

                        # 合併內容供 LLM 使用（保留頁碼來源追蹤）
                        context = merge_chunks_for_llm(chunks)

                        # 呼叫 DeepSeek 生成知識圖譜
                        with st.spinner("AI 正在深度拆解課件，請稍候..."):
                            user_prompt = KNOWLEDGE_MAP_PROMPT.format(context=context)
                            km = st.session_state.deepseek_client.chat(
                                system_prompt=SYSTEM_ROLE,
                                user_prompt=user_prompt,
                                temperature=0.3,
                                max_tokens=4000,
                            )
                        st.session_state.knowledge_map = km

                        # 儲存知識圖譜到資料庫
                        st.session_state.db.save_knowledge_map(
                            pdf_record_id=pdf_record_id,
                            content_md=km,
                        )

                        # 儲存為 Chat History（知識圖譜生成）
                        session_name = f"{uploaded_file.name} - 知識圖譜 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                        chat_session_id = st.session_state.db.save_chat_session(
                            pdf_record_id=pdf_record_id,
                            session_name=session_name,
                        )
                        st.session_state.db.save_chat_message(
                            session_id=chat_session_id,
                            role="user",
                            content=f"請為課件「{uploaded_file.name}」生成知識圖譜。",
                        )
                        st.session_state.db.save_chat_message(
                            session_id=chat_session_id,
                            role="assistant",
                            content=km,
                        )
                        st.session_state["current_chat_session_id"] = chat_session_id

                    st.success(
                        f"已完成解構：{uploaded_file.name}（共 {len(chunks)} 個頁面切塊）"
                    )
                except Exception as exc:
                    st.error(f"處理失敗：{exc}")

# ---------------------------------------------------------------------------
# 主畫面
# ---------------------------------------------------------------------------
st.title("📚 AI 自學與 PDF 課件解構 App")
st.caption("Phase 1 MVP：厚重 PDF 深度解析 + 結構化知識圖譜 + 蘇格拉底深度展開")

if not st.session_state.chunks:
    st.info("👈 請從左側上傳 PDF 檔案並點擊「開始解構課件」。")
else:
    st.success(f"目前課件：{st.session_state.pdf_name}")

    tab1, tab2, tab3 = st.tabs(
        ["🗺️ 知識圖譜（深度拆解）", "🔍 深度展開（家教問答）", "📝 考前自測（Quiz）"]
    )

    # --- Tab 1: 知識圖譜 ---
    def render_knowledge_map(md_text: str):
        """將知識圖譜 Markdown 文字渲染，支援 $$...$$ 區塊級 LaTeX 公式。

        行內公式 $...$ 保留在 st.markdown() 中處理，讓段落結構完整。
        每個部分之後加入空行分隔，避免段落擠在一起。
        """
        parts = re.split(r"(\$\$.*?\$\$)", md_text, flags=re.DOTALL)
        for part in parts:
            if not part:
                continue
            if part.startswith("$$") and part.endswith("$$"):
                formula = part[2:-2].strip()
                if formula:
                    st.latex(formula)
                    st.markdown("")  # 公式後加空行
            else:
                # 行內公式 $...$ 交給 Streamlit Markdown 引擎自動渲染
                st.markdown(part, unsafe_allow_html=True)
                st.markdown("")  # 段落後加空行，避免擠在一起

    with tab1:
        st.subheader("🗺️ 全景知識圖譜")
        if st.session_state.knowledge_map:
            render_knowledge_map(st.session_state.knowledge_map)
        else:
            st.warning("尚未產生知識圖譜，請重新處理 PDF。")

    # --- Tab 2: 深度展開 ---
    with tab2:
        st.subheader("🔍 深度展開（蘇格拉底教學法）")
        st.write("選擇您想深入了解的知識點，AI 會用大白話解釋，並在最後問您一個問題。")

        deep_dive_topic = st.text_input(
            "請輸入知識點名稱（例如：傅立葉變換、邊際效用遞減）",
            placeholder="例如：什麼是邊際效用遞減？",
        )
        if st.button("開始深度展開", use_container_width=True):
            if not deep_dive_topic.strip():
                st.warning("請輸入知識點名稱。")
            else:
                # 簡單關鍵字比對，找出相關頁內容
                related = []
                for c in st.session_state.chunks:
                    if deep_dive_topic.lower() in c.text.lower():
                        related.append(c)
                        if len(related) >= 3:
                            break
                context = (
                    merge_chunks_for_llm(related)
                    if related
                    else merge_chunks_for_llm(st.session_state.chunks[:3])
                )

                with st.spinner("家教正在準備深度解釋..."):
                    user_prompt = DEEP_DIVE_PROMPT.format(
                        topic=deep_dive_topic,
                        context=context,
                    )
                    answer = st.session_state.deepseek_client.chat(
                        system_prompt=SYSTEM_ROLE,
                        user_prompt=user_prompt,
                        temperature=0.5,
                        max_tokens=2500,
                    )
                st.markdown("---")
                st.markdown(answer)

                # 儲存為 Chat History（深度展開）
                if st.session_state.current_pdf_record_id:
                    session_name = f"{st.session_state.pdf_name} - 深度展開「{deep_dive_topic}」 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                    chat_session_id = st.session_state.db.save_chat_session(
                        pdf_record_id=st.session_state.current_pdf_record_id,
                        session_name=session_name,
                    )
                    st.session_state.db.save_chat_message(
                        session_id=chat_session_id,
                        role="user",
                        content=f"深度展開知識點：「{deep_dive_topic}」",
                    )
                    st.session_state.db.save_chat_message(
                        session_id=chat_session_id,
                        role="assistant",
                        content=answer,
                    )
                    st.session_state["current_chat_session_id"] = chat_session_id

    # --- Tab 3: 考前自測 ---
    with tab3:
        st.subheader("📝 考前自測卷")
        st.write("題目與選項全英文。按 A/B/C/D 作答後，才會顯示答案及中英解析。")

        if st.button("生成自測題目", type="primary", use_container_width=True):
            st.session_state.pop("quiz_questions", None)
            st.session_state.pop("quiz_answers", None)
            with st.spinner("AI 正在出題中..."):
                context = merge_chunks_for_llm(st.session_state.chunks)
                user_prompt = QUIZ_PROMPT.format(context=context)
                quiz_response = st.session_state.deepseek_client.chat(
                    system_prompt=SYSTEM_ROLE,
                    user_prompt=user_prompt,
                    temperature=0.4,
                    max_tokens=3500,
                )
            try:
                questions = parse_quiz_response(quiz_response)
            except ValueError as exc:
                st.error(f"自測題生成失敗：{exc}")
            else:
                st.session_state["quiz_questions"] = questions
                st.session_state["quiz_answers"] = {}
                st.session_state["quiz_run_id"] = uuid4().hex

                if st.session_state.current_pdf_record_id:
                    quiz_session_id = st.session_state.db.save_quiz_session(
                        pdf_record_id=st.session_state.current_pdf_record_id,
                        score=0,
                        total=0,
                    )
                    st.session_state["quiz_session_id"] = quiz_session_id

                    session_name = f"{st.session_state.pdf_name} - 考前自測 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                    chat_session_id = st.session_state.db.save_chat_session(
                        pdf_record_id=st.session_state.current_pdf_record_id,
                        session_name=session_name,
                    )
                    st.session_state.db.save_chat_message(
                        session_id=chat_session_id,
                        role="user",
                        content="Generate an English multiple-choice practice quiz.",
                    )
                    st.session_state.db.save_chat_message(
                        session_id=chat_session_id,
                        role="assistant",
                        content=format_quiz_questions_for_history(questions),
                    )
                    st.session_state["current_chat_session_id"] = chat_session_id

        if st.session_state.get("quiz_questions"):
            questions = st.session_state["quiz_questions"]
            answers = st.session_state["quiz_answers"]
            run_id = st.session_state["quiz_run_id"]

            for index, question in enumerate(questions):
                st.markdown(f"### Question {index + 1}")
                st.markdown(question["question"])
                selected_option = answers.get(index)

                for label in ("A", "B", "C", "D"):
                    if st.button(
                        f"{label}. {question['options'][label]}",
                        key=f"quiz_{run_id}_{index}_{label}",
                        use_container_width=True,
                        disabled=selected_option is not None,
                    ):
                        updated_answers = dict(answers)
                        updated_answers[index] = label
                        st.session_state["quiz_answers"] = updated_answers
                        st.rerun()

                if selected_option is not None:
                    correct_option = question["correct_option"]
                    correct_text = question["options"][correct_option]
                    if selected_option == correct_option:
                        st.success(f"Correct — {correct_option}. {correct_text}")
                    else:
                        st.error(
                            f"Not quite. Correct answer: {correct_option}. {correct_text}"
                        )

                    st.markdown("**Explanation (English)**")
                    st.write(question["explanation_en"])
                    st.markdown("**中文解析**")
                    st.write(question["explanation_zh"])
                    if question["source_page"]:
                        st.caption(f"Source page: {question['source_page']}")

                st.divider()

            if answers:
                score = sum(
                    answers[index] == question["correct_option"]
                    for index, question in enumerate(questions)
                    if index in answers
                )
                st.metric("Score so far", f"{score}/{len(answers)}")


# ---------------------------------------------------------------------------
# 數學公式渲染區塊（LaTeX / KaTeX）
# ---------------------------------------------------------------------------
with st.expander("📐 數學公式渲染示範（支援 LaTeX / KaTeX）"):
    st.markdown("若您的課件包含數學、物理、經濟等公式，可直接以 LaTeX 語法渲染：")

    col1, col2 = st.columns(2)
    with col1:
        st.latex(r"X \cdot (1.01)^3 = 100")
        st.caption("複利公式示例")
    with col2:
        st.latex(r"X = \frac{100}{1.01^3} \approx 97.06")
        st.caption("現值計算示例")

    st.markdown("---")
    st.markdown(r"""
    **常用 LaTeX 語法範例：**

    | 用途 | 語法 | 呈現 |
    |------|------|------|
    | 分式 | `\frac{a}{b}` | $$\frac{a}{b}$$ |
    | 指數 | `x^2`, `e^{x}` | $$x^2$$, $$e^x$$ |
    | 平方根 | `\sqrt{x}` | $$\sqrt{x}$$ |
    | 求和 | `\sum_{i=1}^{n} i` | $$\sum_{i=1}^{n} i$$ |
    | 積分 | `\int_{a}^{b} f(x) dx` | $$\int_{a}^{b} f(x) dx$$ |
    | 極限 | `\lim_{x \to \infty}` | $$\lim_{x \to \infty}$$ |
    | 希臘字母 | `\alpha`, `\beta`, `\sigma`, `\mu` | $$\alpha$$, $$\beta$$, $$\sigma$$, $$\mu$$ |

    💡 **提示**：在 Phase 2 中，我可以進一步在 AI Prompt 要求「重要公式請使用 LaTeX 語法（以 `$$` 包圍）」，讓知識圖譜自動呈現漂亮的數學公式。
    """)

# ---------------------------------------------------------------------------
# 頁尾
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    "🔒 您的 PDF 與 API Key 僅在本工作階段使用，不會被上傳到除 DeepSeek 以外的第三方伺服器。"
)