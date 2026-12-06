import unittest

from src.auth_tokens import create_remember_token, validate_remember_token


class RememberTokenTests(unittest.TestCase):
    def test_token_is_valid_until_its_30_day_expiry(self):
        token = create_remember_token("app-password", now=1_000)

        self.assertTrue(validate_remember_token(token, "app-password", now=1_001))
        self.assertFalse(
            validate_remember_token(token, "app-password", now=1_000 + 30 * 24 * 60 * 60)
        )

    def test_token_cannot_be_reused_with_another_secret_or_modified(self):
        token = create_remember_token("app-password", now=1_000)

        self.assertFalse(validate_remember_token(token, "wrong-password", now=1_001))
        self.assertFalse(
            validate_remember_token(token[:-1] + "0", "app-password", now=1_001)
        )

    def test_expired_or_missing_tokens_are_rejected(self):
        token = create_remember_token("app-password", now=1_000)

        self.assertFalse(
            validate_remember_token(token, "app-password", now=1_000 + 30 * 24 * 60 * 60)
        )
        self.assertFalse(validate_remember_token("", "app-password", now=1_001))
