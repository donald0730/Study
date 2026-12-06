from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Sequence

from src.pdf_parser import PDFChunk

_COVERAGE_RE = re.compile(r"^COVERED_PAGES:\s*(\d+)\s*-\s*(\d+)\s*$")
_STATUS_RE = re.compile(r"^STATUS:\s*(TEACH|NO_CONTENT)\s*$")
_MAX_PAGES_PER_TURN = 4


def _metadata_line(line: str) -> str:
    normalized = line.strip()
    while normalized.startswith(">"):
        normalized = normalized[1:].lstrip()
    return normalized.strip("`*_ ")


@dataclass
class TeachingOutput:
    content: str
    covered_end_idx: int
    no_content: bool
    warning: str = ""


def build_page_window(
    chunks: Sequence[PDFChunk], start_idx: int
) -> List[PDFChunk]:
    if start_idx < 0 or start_idx >= len(chunks):
        raise IndexError("The starting page index is outside the available pages.")
    return list(chunks[start_idx : start_idx + _MAX_PAGES_PER_TURN])


def split_page_window_by_history(
    chunks: Sequence[PDFChunk],
    start_idx: int,
    supplied_through_idx: int,
) -> tuple[List[PDFChunk], List[PDFChunk], List[PDFChunk]]:
    page_window = build_page_window(chunks, start_idx)
    previously_supplied = [
        chunk
        for offset, chunk in enumerate(page_window)
        if start_idx + offset <= supplied_through_idx
    ]
    new_pages = [
        chunk
        for offset, chunk in enumerate(page_window)
        if start_idx + offset > supplied_through_idx
    ]
    return page_window, previously_supplied, new_pages


def parse_teaching_output(
    response: str,
    page_window: Sequence[PDFChunk],
    start_idx: int,
) -> TeachingOutput:
    if not page_window:
        raise ValueError("At least one page is required to parse a teaching response.")

    lines = response.strip().splitlines()
    coverage_index = -1
    status_index = -1
    coverage_match = None
    status_match = None
    metadata_indexes = set()
    for index, line in enumerate(lines):
        normalized = _metadata_line(line)
        line_coverage_match = _COVERAGE_RE.fullmatch(normalized)
        line_status_match = _STATUS_RE.fullmatch(normalized)
        if line_coverage_match:
            metadata_indexes.add(index)
            if coverage_match is None:
                coverage_index = index
                coverage_match = line_coverage_match
        if line_status_match:
            metadata_indexes.add(index)
            if status_match is None:
                status_index = index
                status_match = line_status_match

    warning = ""
    covered_end_idx = start_idx

    if coverage_match and page_window[0].page == int(coverage_match.group(1)):
        end_page = int(coverage_match.group(2))
        end_offset = next(
            (
                offset
                for offset, chunk in enumerate(page_window)
                if chunk.page == end_page
            ),
            None,
        )
        if end_offset is not None:
            covered_end_idx = start_idx + end_offset
        else:
            warning = "AI 未能指出可確認的跨頁範圍；本輪只計入目前頁，避免跳過內容。"
    else:
        warning = "AI 未能指出可確認的跨頁範圍；本輪只計入目前頁，避免跳過內容。"

    if coverage_match and int(coverage_match.group(2)) < int(coverage_match.group(1)):
        covered_end_idx = start_idx
        warning = "AI 回報的頁碼範圍無效；本輪只計入目前頁，避免跳過內容。"

    no_content = bool(status_match and status_match.group(1) == "NO_CONTENT")
    if not status_match:
        covered_end_idx = start_idx
        warning = "AI 未能標示本輪內容狀態；請核對講解是否有實質內容。"

    body = "\n".join(
        line
        for index, line in enumerate(lines)
        if index not in metadata_indexes and line.strip() not in ("```", "~~~")
    ).strip()
    if no_content or not body:
        covered_end_idx = start_idx
    if not body and not no_content:
        if not warning:
            warning = "AI 未輸出可顯示的教學內容；本輪只計入目前頁。"
        no_content = True

    return TeachingOutput(
        content=body,
        covered_end_idx=covered_end_idx,
        no_content=no_content,
        warning=warning,
    )
