"""Cloudflare Turnstile: bot checks for forms open to anonymous visitors.

The widget in the browser adds a single-use token to the form; the server must
confirm that token with Cloudflare. Turnstile is off unless both keys are set.
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
RESPONSE_FIELD = "cf-turnstile-response"
MAX_TOKEN_LENGTH = 2048
VERIFY_TIMEOUT_SECONDS = 5

# Failures that are ours or Cloudflare's, never the visitor's.
_SERVICE_ERROR_CODES = frozenset({"internal-error", "missing-input-secret", "invalid-input-secret"})


def is_enabled() -> bool:
    """Whether both Turnstile keys are configured."""
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def verify_token(token: str, remote_ip: str | None) -> bool:
    """Return whether a visitor's token should be accepted.

    Missing and rejected tokens fail. If Cloudflare can't give a verdict
    (outage, bad secret), the visitor is let through and an error is logged:
    losing a report of a smoking machine is worse than admitting some spam.
    """
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return False

    payload = {"secret": settings.TURNSTILE_SECRET_KEY, "response": token}
    if remote_ip:
        payload["remoteip"] = remote_ip
    try:
        response = requests.post(VERIFY_URL, data=payload, timeout=VERIFY_TIMEOUT_SECONDS)
        result = response.json()
        success = result["success"]
        error_codes = result.get("error-codes", [])
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        logger.exception("Turnstile verification unavailable; accepting the submission")
        return True

    if success:
        return True
    if _SERVICE_ERROR_CODES.intersection(error_codes):
        logger.error("Turnstile could not verify (%s); accepting the submission", error_codes)
        return True
    logger.info("Turnstile rejected a submission: %s", error_codes)
    return False
