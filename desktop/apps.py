from django.apps import AppConfig


class DesktopConfig(AppConfig):
    name = "desktop"

    def ready(self):
        from rules.reset import rules_reset

        from .prepare import forget_edits
        rules_reset.connect(forget_edits)
