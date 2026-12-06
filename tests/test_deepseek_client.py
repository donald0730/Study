import os
import unittest
from unittest.mock import patch

from src.deepseek_client import DeepSeekClient


class DeepSeekClientTests(unittest.TestCase):
    def test_requires_user_key_even_when_environment_key_exists(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "shared-key"}):
            with self.assertRaisesRegex(ValueError, "側邊欄"):
                DeepSeekClient()

    def test_uses_explicit_user_key(self):
        client = DeepSeekClient(api_key="user-key")

        self.assertEqual(client.api_key, "user-key")
