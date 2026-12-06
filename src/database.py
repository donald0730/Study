# -*- coding: utf-8 -*-
"""SQLite 資料庫 CRUD 模組 (Phase 2)"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4


class StudyDB:
    """封裝 SQLite 資料庫操作，儲存課件紀錄、知識圖譜、Quiz 結果、錯題本、複習排程。"""

    def __init__(self, db_path: str = "data/app.db"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS pdf_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                upload_date TEXT NOT NULL,
                total_pages INTEGER DEFAULT 0,
                file_path TEXT NOT NULL,
                last_page INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS knowledge_maps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pdf_record_id INTEGER NOT NULL,
                content_md TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pdf_record_id) REFERENCES pdf_records(id)
            );
            CREATE TABLE IF NOT EXISTS quiz_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pdf_record_id INTEGER NOT NULL,
                score INTEGER DEFAULT 0,
                total_questions INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pdf_record_id) REFERENCES pdf_records(id)
            );
            CREATE TABLE IF NOT EXISTS wrong_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quiz_session_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                user_answer TEXT,
                correct_answer TEXT NOT NULL,
                explanation TEXT,
                page_ref TEXT,
                FOREIGN KEY (quiz_session_id) REFERENCES quiz_sessions(id)
            );
            CREATE TABLE IF NOT EXISTS review_schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pdf_record_id INTEGER NOT NULL,
                chapter_name TEXT NOT NULL,
                next_review_date TEXT NOT NULL,
                interval_level INTEGER DEFAULT 0,
                FOREIGN KEY (pdf_record_id) REFERENCES pdf_records(id)
            );
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pdf_record_id INTEGER NOT NULL,
                session_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pdf_record_id) REFERENCES pdf_records(id)
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
            );
            """
        )
        # 為舊資料庫添加 subject 欄位（如果不存在）
        try:
            cur.execute("ALTER TABLE pdf_records ADD COLUMN subject TEXT DEFAULT '未分類'")
        except sqlite3.OperationalError:
            # 欄位已存在，忽略錯誤
            pass
        columns = {row["name"] for row in cur.execute("PRAGMA table_info(pdf_records)")}
        if "last_page" not in columns:
            cur.execute("ALTER TABLE pdf_records ADD COLUMN last_page INTEGER DEFAULT 1")
        self.conn.commit()

    def save_pdf_record(self, filename: str, file_path: str, total_pages: int, subject: str = "未分類") -> int:
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO pdf_records (filename, upload_date, total_pages, file_path, subject) VALUES (?, ?, ?, ?, ?)",
            (filename, datetime.now().isoformat(), total_pages, file_path, subject),
        )
        self.conn.commit()
        return cur.lastrowid

    def store_pdf_file(self, filename: str, content: bytes) -> str:
        uploads_dir = Path("data/uploads")
        uploads_dir.mkdir(parents=True, exist_ok=True)
        path = uploads_dir / f"{uuid4().hex}_{Path(filename).name}"
        path.write_bytes(content)
        return str(path)

    def load_pdf_file(self, file_path: str) -> bytes:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"找不到 PDF 檔案：{file_path}")
        return path.read_bytes()

    def pdf_file_exists(self, file_path: str) -> bool:
        return Path(file_path).is_file()

    def replace_pdf_file(self, record_id: int, filename: str, content: bytes) -> None:
        rec = self.get_pdf_record(record_id)
        if not rec:
            raise ValueError(f"找不到課件記錄：{record_id}")

        old_path = rec["file_path"]
        new_path = self.store_pdf_file(filename, content)
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE pdf_records SET file_path = ? WHERE id = ?",
            (new_path, record_id),
        )
        self.conn.commit()
        if old_path != new_path:
            self.delete_stored_pdf(old_path)

    def delete_stored_pdf(self, file_path: str) -> None:
        Path(file_path).unlink(missing_ok=True)

    def update_subject(self, record_id: int, subject: str):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE pdf_records SET subject = ? WHERE id = ?",
            (subject, record_id),
        )
        self.conn.commit()

    def update_last_page(self, record_id: int, page: int):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE pdf_records SET last_page = ? WHERE id = ?",
            (page, record_id),
        )
        self.conn.commit()

    def delete_pdf_record(self, record_id: int):
        """刪除 PDF 紀錄、知識圖譜、Quiz 結果、錯題、複習排程及實體檔案"""
        # 先取得檔案路徑
        rec = self.get_pdf_record(record_id)
        if rec:
            self.delete_stored_pdf(rec["file_path"])

        # 刪除相關資料（外鍵約束會自動處理，但為保險起見手動刪除）
        cur = self.conn.cursor()
        cur.execute("DELETE FROM review_schedule WHERE pdf_record_id = ?", (record_id,))
        cur.execute("DELETE FROM wrong_questions WHERE quiz_session_id IN (SELECT id FROM quiz_sessions WHERE pdf_record_id = ?)", (record_id,))
        cur.execute("DELETE FROM quiz_sessions WHERE pdf_record_id = ?", (record_id,))
        cur.execute("DELETE FROM knowledge_maps WHERE pdf_record_id = ?", (record_id,))
        # 刪除對應的 Chat History（訊息先刪，再刪會話）
        cur.execute("DELETE FROM chat_messages WHERE session_id IN (SELECT id FROM chat_sessions WHERE pdf_record_id = ?)", (record_id,))
        cur.execute("DELETE FROM chat_sessions WHERE pdf_record_id = ?", (record_id,))
        cur.execute("DELETE FROM pdf_records WHERE id = ?", (record_id,))
        self.conn.commit()

    def get_all_pdf_records(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM pdf_records ORDER BY upload_date DESC")
        return [dict(row) for row in cur.fetchall()]

    def get_all_pdf_records_grouped_by_subject(self) -> Dict[str, List[Dict[str, Any]]]:
        """按科目分組回傳所有課件紀錄"""
        records = self.get_all_pdf_records()
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for rec in records:
            subject = rec.get("subject") or "未分類"
            grouped.setdefault(subject, []).append(rec)
        return grouped

    def save_knowledge_map(self, pdf_record_id: int, content_md: str):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO knowledge_maps (pdf_record_id, content_md, created_at) VALUES (?, ?, ?)",
            (pdf_record_id, content_md, datetime.now().isoformat()),
        )
        self.conn.commit()

    def get_latest_knowledge_map(self, pdf_record_id: int) -> Optional[str]:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT content_md FROM knowledge_maps WHERE pdf_record_id = ? ORDER BY created_at DESC LIMIT 1",
            (pdf_record_id,),
        )
        row = cur.fetchone()
        return row["content_md"] if row else None

    def save_quiz_session(self, pdf_record_id: int, score: int, total: int) -> int:
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO quiz_sessions (pdf_record_id, score, total_questions, created_at) VALUES (?, ?, ?, ?)",
            (pdf_record_id, score, total, datetime.now().isoformat()),
        )
        self.conn.commit()
        return cur.lastrowid

    def save_wrong_question(
        self,
        quiz_session_id: int,
        question: str,
        user_answer: str,
        correct_answer: str,
        explanation: str,
        page_ref: str,
    ):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO wrong_questions (quiz_session_id, question, user_answer, correct_answer, explanation, page_ref) VALUES (?, ?, ?, ?, ?, ?)",
            (quiz_session_id, question, user_answer, correct_answer, explanation, page_ref),
        )
        self.conn.commit()

    def get_all_pdf_records(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM pdf_records ORDER BY upload_date DESC")
        return [dict(row) for row in cur.fetchall()]

    def get_pdf_record(self, record_id: int) -> Optional[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM pdf_records WHERE id = ?", (record_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def get_pdf_record_by_filename(self, filename: str) -> Optional[Dict[str, Any]]:
        """查詢是否已有相同檔名的課件記錄（回傳最新一筆）"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM pdf_records WHERE filename = ? ORDER BY upload_date DESC LIMIT 1",
            (filename,),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def save_chat_session(self, pdf_record_id: int, session_name: str) -> int:
        """建立新的對話會話，回傳 session id"""
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO chat_sessions (pdf_record_id, session_name, created_at) VALUES (?, ?, ?)",
            (pdf_record_id, session_name, datetime.now().isoformat()),
        )
        self.conn.commit()
        return cur.lastrowid

    def save_chat_message(self, session_id: int, role: str, content: str) -> int:
        """儲存單條對話訊息，回傳 message id"""
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO chat_messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, datetime.now().isoformat()),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_chat_sessions(self, pdf_record_id: int) -> List[Dict[str, Any]]:
        """取得該課件所有對話會話（按建立時間降序）"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM chat_sessions WHERE pdf_record_id = ? ORDER BY created_at DESC",
            (pdf_record_id,),
        )
        return [dict(row) for row in cur.fetchall()]

    def get_chat_messages(self, session_id: int) -> List[Dict[str, Any]]:
        """取得指定會話的所有訊息（按建立時間升序）"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        return [dict(row) for row in cur.fetchall()]

    def get_wrong_questions(self, limit: int = 50) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM wrong_questions ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]

    def mark_wrong_question_mastered(self, wrong_id: int):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE wrong_questions SET question = '✅ [已掌握] ' || question WHERE id = ?",
            (wrong_id,),
        )
        self.conn.commit()

    def add_review_item(
        self,
        pdf_record_id: int,
        chapter_name: str,
        next_review_date: str,
        interval_level: int = 0,
    ):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO review_schedule (pdf_record_id, chapter_name, next_review_date, interval_level) VALUES (?, ?, ?, ?)",
            (pdf_record_id, chapter_name, next_review_date, interval_level),
        )
        self.conn.commit()

    def get_due_reviews(self) -> List[Dict[str, Any]]:
        today = datetime.now().date().isoformat()
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM review_schedule WHERE date(next_review_date) <= date(?) ORDER BY next_review_date",
            (today,),
        )
        return [dict(row) for row in cur.fetchall()]

    def update_review_level(self, review_id: int, new_level: int, next_date: str):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE review_schedule SET interval_level = ?, next_review_date = ? WHERE id = ?",
            (new_level, next_date, review_id),
        )
        self.conn.commit()

    def close(self):
        self.conn.close()