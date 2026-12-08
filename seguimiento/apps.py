from django.apps import AppConfig


class SeguimientoConfig(AppConfig):
    name = 'seguimiento'

    def ready(self):
        from django.db.backends.signals import connection_created
        from .sqlite_config import configure_sqlite
        connection_created.connect(configure_sqlite, dispatch_uid='seguimiento.sqlite', weak=False)
