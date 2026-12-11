from django.db import migrations

DEVICE_TYPES = [
    # (name, icon, number_prefix, is_cash, is_network, sort)
    ("Касса", "receipt", "K-", True, False, 10),
    ("ПК", "monitor", "K-", False, False, 20),
    ("Ноутбук", "laptop", "", False, False, 25),
    ("Весы", "scale", "SC-", False, False, 30),
    ("ТСД", "scanner", "", False, False, 40),
    ("Принтер этикеток", "tag", "", False, False, 50),
    ("Принтер", "printer", "", False, False, 55),
    ("Сканер ШК", "barcode", "", False, False, 60),
    ("POS-терминал", "card", "", False, False, 65),
    ("Роутер", "router", "", False, True, 80),
    ("Свитч", "switch", "", False, True, 85),
    ("Точка доступа Wi-Fi", "wifi", "", False, True, 90),
    ("Камера", "camera", "", False, False, 95),
    ("Прочее", "wrench", "", False, False, 99),
]

BANKS = ["Сбербанк", "ВТБ", "Т-Банк", "Альфа-Банк", "Газпромбанк", "Райффайзенбанк", "ПСБ", "Совкомбанк"]


def seed(apps, schema_editor):
    DeviceType = apps.get_model("inventory", "DeviceType")
    Bank = apps.get_model("inventory", "Bank")
    for name, icon, prefix, is_cash, is_network, sort in DEVICE_TYPES:
        DeviceType.objects.get_or_create(name=name, defaults={
            "icon": icon, "number_prefix": prefix, "is_cash": is_cash, "is_network": is_network, "sort": sort})
    for name in BANKS:
        Bank.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
