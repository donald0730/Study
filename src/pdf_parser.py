# -*- coding: utf-8 -*-
"""PDF 文字萃取與智能切塊模組 (Phase 1 MVP)"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional

try:
    from pypdf import PdfReader
    _PYPDF_AVAILABLE = True
except Exception:  # pragma: no cover
    _PYPDF_AVAILABLE = False

try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except Exception:  # pragma: no cover
    _PDFPLUMBER_AVAILABLE = False


@dataclass
class PDFChunk:
    """單一切塊，保留來源追蹤資訊（頁碼、檔名）"""
    text: str
    page: int
    chunk_index: int
    source: str = ""  # 檔案名稱


def extract_text_with_pypdf(file_path: str) -> List[PDFChunk]:
    """使用 pypdf 萃取文字，以頁為單位切塊"""
    reader = PdfReader(file_path)
    chunks: List[PDFChunk] = []
    for page_idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()
        if not text:
            continue
        chunks.append(
            PDFChunk(text=text, page=page_idx, chunk_index=len(chunks) + 1)
        )
    return chunks


def extract_text_with_pdfplumber(file_path: str) -> List[PDFChunk]:
    """使用 pdfplumber 萃取文字（備用，適合表格與複雜排版）"""
    chunks: List[PDFChunk] = []
    with pdfplumber.open(file_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            text = text.strip()
            if not text:
                continue
            chunks.append(
                PDFChunk(text=text, page=page_idx, chunk_index=len(chunks) + 1)
            )
    return chunks


def load_and_chunk_pdf(file_path: str, source_name: Optional[str] = None) -> List[PDFChunk]:
    """主入口：優先 pypdf，失敗時自動 fallback 到 pdfplumber"""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"找不到 PDF 檔案：{file_path}")

    chunks: List[PDFChunk] = []

    if _PYPDF_AVAILABLE:
        try:
            chunks = extract_text_with_pypdf(file_path)
        except Exception:
            chunks = []

    if not chunks and _PDFPLUMBER_AVAILABLE:
        try:
            chunks = extract_text_with_pdfplumber(file_path)
        except Exception:
            chunks = []

    if not chunks:
        raise RuntimeError(
            "無法從 PDF 萃取到任何文字。請確認檔案非純掃描圖片，或已加入 OCR 文字層。"
        )

    if source_name:
        for c in chunks:
            c.source = source_name
    return chunks


def merge_chunks_for_llm(chunks: List[PDFChunk], max_chars: int = 12000) -> str:
    """將切塊合併為供 LLM 閱讀的上下文，並標註頁碼（來源追蹤）。
    內容過長時會截斷，避免超出模型輸入上限。"""
    parts: List[str] = []
    total = 0
    for c in chunks:
        block = f"[第 {c.page} 頁]\n{c.text}\n"
        if total + len(block) > max_chars:
            parts.append("\n... (內容過長，已截斷) ...\n")
            break
        parts.append(block)
        total += len(block)
    return "\n".join(parts)