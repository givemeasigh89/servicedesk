"""Загрузка устройств из CSV (разделитель «;», UTF-8):

    Клиент;Магазин;Отдел;Вид;Внутр. номер;Frontol;Заметки

Клиенты, магазины и отделы создаются, если их нет. Повторный запуск не плодит дубли:
устройство с тем же номером (или без номера, но с тем же магазином/отделом/заметкой) пропускается.

    python manage.py import_devices _data/import.csv            # проверка, ничего не пишет
    python manage.py import_devices _data/import.csv --apply    # записать
    python manage.py import_devices _data/import.csv --apply --wipe   # сначала удалить ВСЕ устройства,
                                                                      # магазины, отделы и клиентов
"""
import csv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import Client, Department, Device, DevicePhoto, DeviceType, Location

COLS = ["Клиент", "Магазин", "Отдел", "Вид", "Внутр. номер", "Frontol", "Заметки"]


class Command(BaseCommand):
    help = "Загрузить устройства из CSV"

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--apply", action="store_true", help="Записать в базу (без него — только проверка)")
        parser.add_argument("--wipe", action="store_true", help="Сначала удалить все устройства, магазины, клиентов")

    def handle(self, path, apply, wipe, **opts):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh, delimiter=";"))
        head, rows = [c.strip() for c in rows[0]], [r for r in rows[1:] if any(c.strip() for c in r)]
        if head[:len(COLS)] != COLS:
            raise CommandError(f"Ожидались колонки: {';'.join(COLS)}\nВ файле: {';'.join(head)}")
        types = {t.name.lower(): t for t in DeviceType.objects.all()}

        with transaction.atomic():
            if wipe:
                for photo in DevicePhoto.objects.all():
                    photo.delete()
                Device.objects.update(uplink=None)
                Device.objects.all().delete()
                Department.objects.all().delete()
                Location.objects.all().delete()
                Client.objects.all().delete()
                for model in (Device, Department, Location, Client, DevicePhoto):
                    model.history.all().delete()
                self.stdout.write("Старые данные удалены.")

            made = skipped = 0
            for n, r in enumerate(rows, start=2):
                client_name, loc_name, dep_name, type_name, number, frontol, notes = [
                    (r[i] if i < len(r) else "").strip() for i in range(len(COLS))]
                dtype = types.get(type_name.lower())
                if not dtype or not loc_name:
                    raise CommandError(f"Строка {n}: неизвестный вид «{type_name}» или пустой магазин")
                client = Client.objects.get_or_create(name=client_name)[0] if client_name else None
                loc = Location.objects.get_or_create(name=loc_name)[0]
                dep = Department.objects.get_or_create(location=loc, name=dep_name)[0] if dep_name else None

                dup = Device.objects.filter(location=loc, number=number, department=dep, notes=notes)
                if number and "XX" not in number.upper():
                    dup = Device.objects.filter(number=number)
                if dup.exists():
                    skipped += 1
                    continue
                d = Device(client=client, location=loc, department=dep, device_type=dtype, number=number,
                           frontol_version=frontol[:1] if frontol[:1] in ("5", "6") else "",
                           frontol_build=frontol if "." in frontol else "", notes=notes)
                d._change_reason = "Импорт"
                d.save()
                made += 1

            self.stdout.write(f"Строк: {len(rows)}, добавлено: {made}, уже были: {skipped}. "
                              f"Клиентов: {Client.objects.count()}, магазинов: {Location.objects.count()}.")
            if not apply:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("Это была проверка, база не изменена. Добавьте --apply."))
            else:
                self.stdout.write(self.style.SUCCESS("Готово."))
