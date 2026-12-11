from django.apps import AppConfig
from django.db.models.signals import post_migrate

TECH_GROUP = "Техники"

# Техники: смотрят всё, добавляют и меняют устройства и фото. Удалять и менять структуру — только админ.
TECH_PERMS = [
    "view_client", "view_location", "view_department", "view_devicetype", "view_bank",
    "view_device", "add_device", "change_device",
    "view_devicephoto", "add_devicephoto",
]


def ensure_tech_group(sender, **kwargs):
    from django.contrib.auth.models import Group, Permission

    group, _ = Group.objects.get_or_create(name=TECH_GROUP)
    perms = Permission.objects.filter(content_type__app_label="inventory", codename__in=TECH_PERMS)
    group.permissions.set(perms)


class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inventory"
    verbose_name = "Учёт техники"

    def ready(self):
        from django.db.backends.signals import connection_created

        from .sqlite_unicode import install

        post_migrate.connect(ensure_tech_group, sender=self)
        connection_created.connect(install)
