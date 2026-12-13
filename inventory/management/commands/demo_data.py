"""Тестовые данные для локальной проверки: python manage.py demo_data"""
from django.core.management.base import BaseCommand

from inventory.models import Bank, Client, Department, Device, DeviceType, Location


class Command(BaseCommand):
    help = "Создаёт демо-клиента с магазином, отделами, кассами и схемой сети"

    def handle(self, *args, **opts):
        t = {x.name: x for x in DeviceType.objects.all()}
        client, _ = Client.objects.get_or_create(name="Демо-Маркет", defaults={"contact": "Иван, +7 900 000-00-00"})
        loc, _ = Location.objects.get_or_create(
            name="Магазин на Ленина",
            defaults={"address": "г. Пример, ул. Ленина, 10", "internet_provider": "Ростелеком, л/с 123456",
                      "notes": "Серверный шкаф — в подсобке за молочкой."})
        deps = {}
        for i, name in enumerate(["Кассовая зона", "Мясо", "Овощи", "Молочка", "Подсобка"]):
            deps[name], _ = Department.objects.get_or_create(location=loc, name=name, defaults={"sort": i})

        def dev(name, typ, dep, **kw):
            d, _ = Device.objects.get_or_create(location=loc, name=name,
                                                defaults={"device_type": t[typ], "department": deps.get(dep),
                                                          "client": client, **kw})
            return d

        router = dev("Роутер", "Роутер", "Подсобка", model="MikroTik hAP ax2", ip_address="192.168.1.1")
        sw = dev("Свитч основной", "Свитч", "Подсобка", model="TP-Link TL-SG1016D", uplink=router, uplink_port="2")
        sber = Bank.objects.filter(name="Сбербанк").first()
        for n in (1, 2):
            dev(f"Касса {n}", "Касса", "Кассовая зона", number=f"K-010{n}", model="АТОЛ 30Ф", ip_address=f"192.168.1.{10 + n}",
                anydesk_id=f"12345678{n}", frontol_version="6", frontol_license=f"F6-0000-000{n}",
                kkt_reg_number=f"000123456700{n}", fn_number=f"999907820000{n}",
                has_acquiring=True, acquiring_bank=sber, terminal_id=f"1001000{n}", uplink=sw, uplink_port=str(n))
        dev("Весы мясо", "Весы", "Мясо", number="SC-0031", model="CAS CL5000J", ip_address="192.168.1.31", uplink=sw, uplink_port="5")
        dev("Весы овощи", "Весы", "Овощи", number="SC-0032", model="Штрих-Принт", ip_address="192.168.1.32", uplink=sw, uplink_port="6")
        dev("ПК товароведа", "ПК", "Подсобка", number="K-0110", ip_address="192.168.1.50", anydesk_id="987654321",
            teamviewer_id="1 234 567 890", uplink=sw, uplink_port="8")
        dev("ТСД 1", "ТСД", "Молочка", model="Urovo DT40")

        loc2, _ = Location.objects.get_or_create(name="Магазин на Мира",
                                                 defaults={"address": "г. Пример, пр. Мира, 5"})
        for i, name in enumerate(["Кассовая зона", "Мясо"]):
            Department.objects.get_or_create(location=loc2, name=name, defaults={"sort": i})
        self.stdout.write(self.style.SUCCESS("Демо-данные созданы."))
