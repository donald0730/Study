from __future__ import annotations

import os
from typing import Any, Dict, Optional

import streamlit as st
from dotenv import load_dotenv

from src.auth_tokens import create_remember_token, validate_remember_token
from src.browser_storage import read_browser_state, write_browser_state
from src.database import StudyDB
from src.supabase_db import SupabaseDB

_PAGE_PATHS = {
    "home": "app.py",
    "tutor": "pages/0_👨‍🏫_逐頁家教.py",
    "dashboard": "pages/1_📊_進度儀表板.py",
    "wrong_questions": "pages/2_📝_錯題本.py",
    "review": "pages/3_⏰_複習提醒.py",
}

_HOME_FIELDS = (
    "current_pdf_record_id",
    "target_pdf_id",
    "pdf_name",
    "knowledge_map",
    "quiz_questions",
    "quiz_answers",
    "quiz_run_id",
    "quiz_session_id",
    "current_chat_session_id",
    "deep_dive_topic",
    "deep_dive_answer",
    "home_active_tab",
)

_TUTOR_FIELDS = (
    "active",
    "phase",
    "pdf_record_id",
    "lecture_num",
    "current_page_idx",
    "current_page_number",
    "current_unit_end_idx",
    "current_unit_end_page",
    "total_pages",
    "pdf_filename",
    "teaching_content",
    "user_answer",
    "feedback",
    "chapter_review",
    "chapter_review_answers",
    "chapter_review_submitted",
    "chapter_review_error",
    "chat_session_id",
    "page_chat",
    "api_history",
    "api_supplied_through_idx",
    "followup_error",
    "no_content",
    "coverage_warning",
    "progress_warning",
)

_TUTOR_DEFAULTS = {
    "active": False,
    "phase": "selecting",
    "pdf_record_id": None,
    "lecture_num": 1,
    "chunks": [],
    "current_page_idx": 0,
    "current_page_number": 1,
    "current_unit_end_idx": 0,
    "current_unit_end_page": 1,
    "total_pages": 0,
    "pdf_filename": "",
    "teaching_content": "",
    "user_answer": "",
    "feedback": "",
    "chapter_review": "",
    "chapter_review_answers": {},
    "chapter_review_submitted": False,
    "chapter_review_error": "",
    "chat_session_id": None,
    "page_chat": [],
    "api_history": [],
    "api_supplied_through_idx": -1,
    "followup_error": "",
    "no_content": False,
    "coverage_warning": "",
    "progress_warning": "",
    "deepseek_client": None,
}


def _as_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _restore_snapshot(snapshot: Dict[str, Any]) -> None:
    home = snapshot.get("home")
    if not isinstance(home, dict):
        home = {}

    source = snapshot.get("db_source")
    if source in ("SQLite", "Supabase"):
        st.session_state.db_source = source

    for field in _HOME_FIELDS:
        if field in home:
            st.session_state[field] = home[field]

    for field in ("pdf_name", "knowledge_map", "deep_dive_topic", "deep_dive_answer"):
        if not isinstance(st.session_state.get(field), str):
            st.session_state[field] = ""
    for field in ("quiz_questions",):
        if field in st.session_state and not isinstance(
            st.session_state[field], list
        ):
            st.session_state.pop(field)
    for field in ("quiz_run_id",):
        if field in st.session_state and not isinstance(
            st.session_state[field], str
        ):
            st.session_state.pop(field)
    for field in ("quiz_session_id", "current_chat_session_id"):
        value = _as_int(st.session_state.get(field))
        if value is not None and value > 0:
            st.session_state[field] = value
        else:
            st.session_state.pop(field, None)

    record_id = _as_int(st.session_state.get("current_pdf_record_id"))
    target_pdf_id = _as_int(st.session_state.get("target_pdf_id"))
    st.session_state.current_pdf_record_id = (
        record_id if record_id is not None and record_id > 0 else None
    )
    st.session_state.target_pdf_id = (
        target_pdf_id if target_pdf_id is not None and target_pdf_id > 0 else None
    ) or st.session_state.current_pdf_record_id
    if st.session_state.get("home_active_tab") not in (
        "🗺️ 知識圖譜",
        "🔍 深度展開",
        "📝 考前自測",
    ):
        st.session_state.home_active_tab = "🗺️ 知識圖譜"

    answers = st.session_state.get("quiz_answers")
    if isinstance(answers, dict):
        st.session_state.quiz_answers = {
            index: answer
            for key, answer in answers.items()
            if (index := _as_int(key)) is not None
            and answer in ("A", "B", "C", "D")
        }
    elif "quiz_answers" in st.session_state:
        st.session_state.quiz_answers = {}

    tutor_snapshot = snapshot.get("tutor")
    tutor = dict(_TUTOR_DEFAULTS)
    if isinstance(tutor_snapshot, dict):
        for field in _TUTOR_FIELDS:
            if field in tutor_snapshot:
                tutor[field] = tutor_snapshot[field]

    tutor["pdf_record_id"] = _as_int(tutor.get("pdf_record_id"))
    tutor["chat_session_id"] = _as_int(tutor.get("chat_session_id"))
    tutor["lecture_num"] = max(1, _as_int(tutor.get("lecture_num"), 1) or 1)
    tutor["current_page_idx"] = max(
        0, _as_int(tutor.get("current_page_idx"), 0) or 0
    )
    tutor["current_page_number"] = max(
        1, _as_int(tutor.get("current_page_number"), 1) or 1
    )
    tutor["current_unit_end_page"] = max(
        1, _as_int(tutor.get("current_unit_end_page"), tutor["current_page_number"])
        or tutor["current_page_number"],
    )
    tutor["total_pages"] = max(0, _as_int(tutor.get("total_pages"), 0) or 0)
    tutor["current_unit_end_idx"] = max(
        tutor["current_page_idx"],
        _as_int(tutor.get("current_unit_end_idx"), tutor["current_page_idx"])
        or tutor["current_page_idx"],
    )
    if tutor["total_pages"] and tutor["current_page_idx"] < tutor["total_pages"]:
        tutor["current_unit_end_idx"] = min(
            tutor["current_unit_end_idx"], tutor["total_pages"] - 1
        )
    if not isinstance(tutor.get("pdf_filename"), str):
        tutor["pdf_filename"] = ""
    if not isinstance(tutor.get("active"), bool):
        tutor["active"] = False
    for field in (
        "teaching_content",
        "user_answer",
        "feedback",
        "chapter_review",
        "chapter_review_error",
        "followup_error",
        "coverage_warning",
        "progress_warning",
    ):
        if not isinstance(tutor.get(field), str):
            tutor[field] = ""
    if not isinstance(tutor.get("no_content"), bool):
        tutor["no_content"] = False
    page_chat = tutor.get("page_chat")
    if isinstance(page_chat, list):
        tutor["page_chat"] = [
            {"role": message["role"], "content": message["content"]}
            for message in page_chat
            if isinstance(message, dict)
            and message.get("role") in ("user", "assistant")
            and isinstance(message.get("content"), str)
        ]
    else:
        tutor["page_chat"] = []
    review_answers = tutor.get("chapter_review_answers")
    if isinstance(review_answers, dict):
        tutor["chapter_review_answers"] = {
            str(index): answer
            for key, answer in review_answers.items()
            if (index := _as_int(key)) is not None
            and index >= 0
            and answer in ("A", "B", "C", "D")
        }
    else:
        tutor["chapter_review_answers"] = {}
    if not isinstance(tutor.get("chapter_review_submitted"), bool):
        tutor["chapter_review_submitted"] = False
    api_history = tutor.get("api_history")
    if isinstance(api_history, list):
        tutor["api_history"] = [
            {"role": message["role"], "content": message["content"]}
            for message in api_history
            if isinstance(message, dict)
            and message.get("role") in ("user", "assistant")
            and isinstance(message.get("content"), str)
        ]
    else:
        tutor["api_history"] = []
    tutor["api_supplied_through_idx"] = _as_int(
        tutor.get("api_supplied_through_idx"), -1
    )
    if tutor["total_pages"] and tutor["api_supplied_through_idx"] >= tutor["total_pages"]:
        tutor["api_supplied_through_idx"] = tutor["total_pages"] - 1
    if tutor.get("phase") not in ("selecting", "teaching", "checking", "review", "completed"):
        tutor["phase"] = "selecting"
    if tutor["pdf_record_id"] is not None and tutor["pdf_record_id"] < 1:
        tutor["pdf_record_id"] = None
    if tutor["chat_session_id"] is not None and tutor["chat_session_id"] < 1:
        tutor["chat_session_id"] = None
    st.session_state.tutor = tutor


def _load_snapshot(page_id: str) -> Dict[str, Any]:
    if st.session_state.get("_browser_snapshot_loaded"):
        snapshot = st.session_state.get("_browser_snapshot")
        return snapshot if isinstance(snapshot, dict) else {}

    result = read_browser_state(page_id)
    if not isinstance(result, dict) or not result.get("ready"):
        st.info("正在還原這部裝置上次的畫面…")
        st.stop()

    snapshot = result.get("state")
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("version") != 1
    ):
        snapshot = {}
    if result.get("error"):
        st.warning(f"無法讀取本機保存的進度：{result['error']}")

    st.session_state["_browser_snapshot"] = snapshot
    st.session_state["_browser_snapshot_loaded"] = True
    st.session_state["_resume_route_pending"] = True
    _restore_snapshot(snapshot)
    return snapshot


def _get_app_password() -> str:
    return str(st.secrets.get("APP_PASSWORD", os.getenv("APP_PASSWORD", "")))


def _initialize_database() -> None:
    if "db" in st.session_state:
        return

    supabase_url = st.secrets.get("SUPABASE_URL", os.getenv("SUPABASE_URL", ""))
    supabase_key = st.secrets.get("SUPABASE_ANON_KEY", os.getenv("SUPABASE_ANON_KEY", ""))
    storage_key = st.secrets.get(
        "SUPABASE_SERVICE_ROLE_KEY", os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    )

    source = st.session_state.get("db_source")
    if source is None:
        source = "Supabase" if supabase_url and supabase_key else "SQLite"
        st.session_state.db_source = source

    if source == "Supabase":
        try:
            st.session_state.db = SupabaseDB(supabase_url, supabase_key, storage_key)
        except Exception as exc:
            st.session_state.db = StudyDB()
            st.session_state.db_source = "SQLite"
            st.session_state.supabase_init_error = str(exc)
    else:
        st.session_state.db = StudyDB()


def _initialize_defaults() -> None:
    defaults = {
        "deepseek_api_key": "",
        "deepseek_client": None,
        "chunks": [],
        "knowledge_map": "",
        "pdf_name": "",
        "current_pdf_record_id": None,
        "target_pdf_id": None,
        "deep_dive_topic": "",
        "deep_dive_answer": "",
        "home_active_tab": "🗺️ 知識圖譜",
        "db_source": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    if not st.session_state.get("_deepseek_key_is_user_provided", False):
        st.session_state.deepseek_api_key = ""
        st.session_state.deepseek_client = None
        st.session_state._deepseek_key_is_user_provided = True


def _show_login(page_id: str) -> None:
    app_password = _get_app_password()
    st.title("🔒 登入")
    st.write("請輸入存取密碼以進入 App")
    st.caption("成功登入後，這部瀏覽器會記住登入 30 日；不會保存密碼或 DeepSeek API Key。")
    password = st.text_input("密碼", type="password", key=f"login_password_{page_id}")

    if st.button("登入", key=f"login_button_{page_id}", type="primary"):
        if app_password and password == app_password:
            token = create_remember_token(app_password)
            st.session_state["_remember_token"] = token
            st.session_state.authenticated = True
            save_browser_snapshot(page_id)
        else:
            st.error("密碼錯誤，請再試一次")

    if not st.session_state.get("authenticated", False):
        st.stop()


def initialize_page(page_id: str) -> None:
    if page_id not in _PAGE_PATHS:
        raise ValueError(f"Unknown app page: {page_id}")

    load_dotenv()
    snapshot = _load_snapshot(page_id)
    _initialize_defaults()
    _initialize_database()

    if not st.session_state.get("_auth_initialized", False):
        app_password = _get_app_password()
        token = snapshot.get("auth_token", "")
        authenticated = validate_remember_token(token, app_password)
        st.session_state["_remember_token"] = token if authenticated else ""
        st.session_state.authenticated = authenticated
        st.session_state["_auth_initialized"] = True

    if not st.session_state.get("authenticated", False):
        _show_login(page_id)

    if st.session_state.pop("_resume_route_pending", False):
        last_page = snapshot.get("last_page")
        if (
            isinstance(last_page, str)
            and last_page in _PAGE_PATHS
            and last_page != page_id
        ):
            st.switch_page(_PAGE_PATHS[last_page])

    st.session_state["_current_page_id"] = page_id
    if st.session_state.get("supabase_init_error"):
        st.warning(
            "Supabase 初始化失敗，已暫時切換到本機 SQLite；"
            "此期間的資料不會同步至雲端。"
            f"（{st.session_state.supabase_init_error}）"
        )
        del st.session_state["supabase_init_error"]


def _snapshot_from_session(page_id: str) -> Dict[str, Any]:
    home = {
        field: st.session_state[field]
        for field in _HOME_FIELDS
        if field in st.session_state
    }
    tutor_state = st.session_state.get("tutor", {})
    tutor = {
        field: tutor_state[field]
        for field in _TUTOR_FIELDS
        if isinstance(tutor_state, dict) and field in tutor_state
    }

    return {
        "version": 1,
        "last_page": page_id,
        "auth_token": st.session_state.get("_remember_token", ""),
        "db_source": st.session_state.get("db_source"),
        "home": home,
        "tutor": tutor,
    }


def save_browser_snapshot(page_id: str) -> None:
    if not st.session_state.get("authenticated", False):
        return

    try:
        result = write_browser_state(page_id, _snapshot_from_session(page_id))
    except (TypeError, ValueError) as exc:
        st.warning(f"無法保存本機進度：{exc}")
        return

    if isinstance(result, dict) and result.get("ready") and not result.get("ok"):
        st.warning(f"無法保存本機進度：{result.get('error', '瀏覽器儲存空間不可用')}")


def save_and_rerun(page_id: str) -> None:
    save_browser_snapshot(page_id)
    st.rerun()


def stop_for_connection_error(page_id: str, action: str, error: Exception) -> None:
    st.error(f"{action}暫時無法完成，已保存的本機進度不會刪除：{error}")
    if st.button("🔄 重新連線", key=f"retry_connection_{page_id}"):
        save_and_rerun(page_id)
    save_browser_snapshot(page_id)
    st.stop()


def show_connection_warning(
    page_id: str,
    action: str,
    error: Exception,
    *,
    key: str,
) -> None:
    st.warning(f"{action}暫時無法完成；已保存的本機畫面仍可查看：{error}")
    if st.button("🔄 重試", key=key):
        save_and_rerun(page_id)
