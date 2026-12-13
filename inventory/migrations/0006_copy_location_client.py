from django.db import migrations


def forwards(apps, schema_editor):
    Device = apps.get_model("inventory", "Device")
    for d in Device.objects.select_related("location").filter(client__isnull=True):
        if d.location.client_id:
            Device.objects.filter(pk=d.pk).update(client_id=d.location.client_id)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0005_device_client")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
