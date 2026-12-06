import os
import unittest
from unittest.mock import MagicMock, patch

from src.deepseek_client import DeepSeekClient


class DeepSeekClientTests(unittest.TestCase):
    def test_requires_user_key_even_when_environment_key_exists(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "shared-key"}):
            with self.assertRaisesRegex(ValueError, "側邊欄"):
                DeepSeekClient()

    def test_uses_explicit_user_key(self):
        client = DeepSeekClient(api_key="user-key")

        self.assertEqual(client.api_key, "user-key")

    def test_chat_appends_new_turn_after_prior_conversation(self):
        client = DeepSeekClient(api_key="user-key")
        client.client = MagicMock()
        response = MagicMock()
        response.choices[0].message.content = "Next lesson"
        client.client.chat.completions.create.return_value = response
        history = [
            {"role": "user", "content": "Teach page 1"},
            {"role": "assistant", "content": "Page 1 lesson"},
        ]

        result = client.chat(
            system_prompt="Tutor instructions",
            user_prompt="Teach page 2",
            conversation_history=history,
        )

        self.assertEqual(result, "Next lesson")
        sent_messages = client.client.chat.completions.create.call_args.kwargs[
            "messages"
        ]
        self.assertEqual(
            sent_messages,
            [
                {"role": "system", "content": "Tutor instructions"},
                *history,
                {"role": "user", "content": "Teach page 2"},
            ],
        )
