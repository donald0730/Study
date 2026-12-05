# -*- coding: utf-8 -*-
"""DeepSeek API 呼叫封裝 (OpenAI SDK 相容格式)"""

from __future__ import annotations

import os
from typing import Optional

from openai import OpenAI


class DeepSeekClient:
    """封裝 DeepSeek Chat Completions，使用 OpenAI SDK。"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.deepseek.com",
    ):
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not self.api_key:
            raise ValueError(
                "未設定 DEEPSEEK_API_KEY。請在 .env 檔或 Streamlit 側邊欄輸入您的 DeepSeek API Key。"
            )
        self.client = OpenAI(api_key=self.api_key, base_url=base_url)
        self.model = "deepseek-chat"

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 4000,
    ) -> str:
        """安全呼叫 DeepSeek，回傳純文字內容。"""
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        content = response.choices[0].message.content
        return content or ""