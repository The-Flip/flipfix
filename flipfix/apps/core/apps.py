from django.apps import AppConfig
from django.core import checks

from .checks import check_turnstile_keys


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "flipfix.apps.core"
    verbose_name = "Core"

    def ready(self) -> None:
        checks.register(check_turnstile_keys)
