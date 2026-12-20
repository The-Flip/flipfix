"""System checks for the core domain."""

from __future__ import annotations

from django.conf import settings
from django.core import checks


def check_turnstile_keys(app_configs, **kwargs) -> list[checks.CheckMessage]:
    """Warn when only one Turnstile key is set, which leaves bot checks off."""
    if bool(settings.TURNSTILE_SITE_KEY) == bool(settings.TURNSTILE_SECRET_KEY):
        return []
    return [
        checks.Warning(
            "Only one Turnstile key is set, so public forms have no bot check.",
            hint="Set both TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY. See docs/Operations.md.",
            id="core.W001",
        )
    ]
