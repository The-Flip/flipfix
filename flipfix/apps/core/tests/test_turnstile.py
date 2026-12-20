"""Tests for Cloudflare Turnstile verification and configuration."""

from __future__ import annotations

import secrets
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase, override_settings, tag

from flipfix.apps.core import turnstile
from flipfix.apps.core.checks import check_turnstile_keys

SECRET = secrets.token_hex(16)
POST = "flipfix.apps.core.turnstile.requests.post"


@tag("views")
@override_settings(TURNSTILE_SITE_KEY="site", TURNSTILE_SECRET_KEY=SECRET)
class VerifyTokenTests(SimpleTestCase):
    """Visitors' tokens are judged by Cloudflare; its failures aren't their fault."""

    def verify_with_result(self, result) -> bool:
        with patch(POST, return_value=Mock(json=Mock(return_value=result))):
            return turnstile.verify_token("token", "192.0.2.1")

    def test_accepts_valid_token(self):
        """A token Cloudflare confirms is accepted, and is sent with our secret."""
        with patch(POST, return_value=Mock(json=Mock(return_value={"success": True}))) as post:
            self.assertTrue(turnstile.verify_token("token", "192.0.2.1"))
        self.assertEqual(
            post.call_args.kwargs["data"],
            {"secret": SECRET, "response": "token", "remoteip": "192.0.2.1"},
        )

    def test_rejects_bad_tokens(self):
        """Forged, expired, reused or malformed tokens are rejected."""
        for code in ("invalid-input-response", "timeout-or-duplicate", "bad-request"):
            with self.subTest(code=code):
                self.assertFalse(self.verify_with_result({"success": False, "error-codes": [code]}))

    def test_rejects_missing_or_oversized_token_without_calling_cloudflare(self):
        """Tokens that can't be valid never trigger a network request."""
        for token in ("", "x" * (turnstile.MAX_TOKEN_LENGTH + 1)):
            with self.subTest(length=len(token)), patch(POST) as post:
                self.assertFalse(turnstile.verify_token(token, None))
                post.assert_not_called()

    def test_accepts_when_service_cannot_give_a_verdict(self):
        """Our misconfiguration or Cloudflare's errors must not block real reports."""
        for code in ("internal-error", "missing-input-secret", "invalid-input-secret"):
            with self.subTest(code=code):
                self.assertTrue(self.verify_with_result({"success": False, "error-codes": [code]}))

    def test_accepts_when_cloudflare_is_unreachable_or_garbled(self):
        """Outages and unusable responses fail open."""
        with patch(POST, side_effect=requests.ConnectionError):
            self.assertTrue(turnstile.verify_token("token", None))
        with patch(POST, return_value=Mock(json=Mock(side_effect=ValueError))):
            self.assertTrue(turnstile.verify_token("token", None))
        for result in ({}, None, []):
            with self.subTest(result=result):
                self.assertTrue(self.verify_with_result(result))


@tag("views")
class TurnstileConfigurationTests(SimpleTestCase):
    """Bot checks need both keys; a lone key is a mistake worth flagging."""

    def test_enabled_and_warning_by_key_combination(self):
        """Only both keys enable Turnstile, and only one key warns."""
        cases = [("", "", False, 0), ("k", "", False, 1), ("", "k", False, 1), ("k", "k", True, 0)]
        for site, secret, enabled, warnings in cases:
            with (
                self.subTest(site=site, secret=secret),
                override_settings(TURNSTILE_SITE_KEY=site, TURNSTILE_SECRET_KEY=secret),
            ):
                self.assertEqual(turnstile.is_enabled(), enabled)
                self.assertEqual(len(check_turnstile_keys(None)), warnings)
