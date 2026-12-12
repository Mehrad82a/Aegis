from django.apps import AppConfig


class OutboxConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'shared_kernel.outbox'
    label = 'outbox'

