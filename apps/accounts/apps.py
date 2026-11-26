from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    verbose_name = "Accounts"

    def ready(self):
        # Registers the post_save receiver that keeps role and group in step.
        from . import signals  # noqa: F401
