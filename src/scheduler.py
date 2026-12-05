# -*- coding: utf-8 -*-
"""間隔複習邏輯模組 (Phase 2) - 艾賴忘記曲線"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Tuple

# 艾賴忘記曲線間隔（天數）
REVIEW_INTERVALS = [1, 3, 7, 14, 30]


def next_review_date(level: int = 0) -> str:
    """根據掌握程度等級，回傳下一次複習日期（ISO 格式字串）。"""
    days = REVIEW_INTERVALS[min(level, len(REVIEW_INTERVALS) - 1)]
    return (datetime.now() + timedelta(days=days)).date().isoformat()


def update_interval(current_level: int, remembered: bool) -> int:
    """根據使用者是否記住，調整下一次的間隔等級。

    - 記住了：等級 + 1（間隔變長）
    - 沒記住：等級歸 0（重新從第 1 天開始）
    """
    if remembered:
        return min(current_level + 1, len(REVIEW_INTERVALS) - 1)
    return 0


def get_interval_description(level: int) -> str:
    """回傳間隔等級的中文描述。"""
    descriptions = {
        0: "第一天複習",
        1: "第 3 天複習",
        2: "第 7 天複習",
        3: "第 14 天複習",
        4: "第 30 天複習",
    }
    return descriptions.get(min(level, len(REVIEW_INTERVALS) - 1), "未知")