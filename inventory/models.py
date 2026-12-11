import re
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import models
from django.urls import reverse
from PIL import Image, ImageOps
from simple_history.models import HistoricalRecords


# Кириллица, похожая на латиницу: техник может набрать «К-12» русской К.
_LOOKALIKE = str.maketrans("АВСЕНКМОРТХУ", "ABCEHKMOPTXY")


def number_key(value: str) -> str:
    """K-0123, к123, K 123 → K123: для поиска по внутреннему номеру."""
    s = (value or "").upper().translate(_LOOKALIKE)
    s = re.sub(r"[^A-Z0-9]", "", s)
    return re.sub(r"\d+", lambda m: str(int(m.group())), s)


ICON_CHOICES = [
    ("receipt", "Касса"), ("monitor", "Компьютер"), ("laptop", "Ноутбук"), ("scale", "Весы"),
    ("scanner", "ТСД / сканер"), ("barcode", "Штрихкод"), ("tag", "Этикетка"), ("printer", "Принтер"),
    ("card", "Терминал оплаты"), ("router", "Роутер"), ("switch", "Свитч"), ("wifi", "Wi-Fi"),
    ("camera", "Камера"), ("server", "Сервер"), ("phone", "Телефон"), ("wrench", "Прочее"),
]


# ---------- Справочники (редактируются только в админке) ----------

class Client(models.Model):
    name = models.CharField("Клиент", max_length=200, unique=True)
    contact = models.CharField("Контакт", max_length=300, blank=True,
                               help_text="ФИО, телефон ответственного")
    notes = models.TextField("Заметки", blank=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "клиент"
        verbose_name_plural = "клиенты"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Location(models.Model):
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="locations",
                               verbose_name="Клиент")
    name = models.CharField("Название", max_length=200, help_text="Например: «Магазин на Ленина»")
    address = models.CharField("Адрес", max_length=300, blank=True)
    contact = models.CharField("Контакт в магазине", max_length=300, blank=True)
    internet_provider = models.CharField("Интернет-провайдер", max_length=200, blank=True,
                                         help_text="Провайдер, договор, тех. поддержка")
    notes = models.TextField("Заметки", blank=True,
                             help_text="Как пройти, где серверная, код от двери и т.п.")
    history = HistoricalRecords()

    class Meta:
        verbose_name = "локация"
        verbose_name_plural = "локации"
        ordering = ["client__name", "name"]
        unique_together = [("client", "name")]

    def __str__(self):
        return f"{self.client} — {self.name}"

    def get_absolute_url(self):
        return reverse("location_detail", args=[self.pk])


class Department(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="departments",
                                 verbose_name="Локация")
    name = models.CharField("Отдел", max_length=100, help_text="Мясо, овощи, молочка, кассовая зона…")
    sort = models.PositiveIntegerField("Порядок", default=0)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "отдел"
        verbose_name_plural = "отделы"
        ordering = ["sort", "name"]
        unique_together = [("location", "name")]

    def __str__(self):
        return self.name


class DeviceType(models.Model):
    name = models.CharField("Вид устройства", max_length=100, unique=True)
    icon = models.CharField("Иконка", max_length=20, choices=ICON_CHOICES, default="monitor")
    number_prefix = models.CharField("Префикс номера", max_length=10, blank=True,
                                     help_text="Например K- для ПК и касс, SC- для весов. Пусто — без номера.")
    is_cash = models.BooleanField("Кассовое", default=False,
                                  help_text="Показывать поля ККТ / ФН / Frontol / эквайринг")
    is_network = models.BooleanField("Сетевое", default=False,
                                     help_text="Роутер, свитч, точка доступа — узел на схеме сети")
    sort = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        verbose_name = "вид устройства"
        verbose_name_plural = "виды устройств"
        ordering = ["sort", "name"]

    def __str__(self):
        return self.name


class Bank(models.Model):
    name = models.CharField("Банк-эквайер", max_length=100, unique=True)

    class Meta:
        verbose_name = "банк-эквайер"
        verbose_name_plural = "банки-эквайеры"
        ordering = ["name"]

    def __str__(self):
        return self.name


# ---------- Устройства (редактируют техники) ----------

class Device(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Работает"
        REPAIR = "repair", "В ремонте"
        RESERVE = "reserve", "Резерв / склад"
        SCRAPPED = "200", "200"

    class Frontol(models.TextChoices):
        NONE = "", "—"
        V5 = "5", "Frontol 5"
        V6 = "6", "Frontol 6"

    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="devices",
                                 verbose_name="Локация")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="devices", verbose_name="Отдел")
    device_type = models.ForeignKey(DeviceType, on_delete=models.PROTECT, related_name="devices",
                                    verbose_name="Вид")
    number = models.CharField("Внутр. номер", max_length=30, blank=True, db_index=True,
                              help_text="K-0123, SC-045…")
    number_key = models.CharField(max_length=30, blank=True, db_index=True, editable=False)
    name = models.CharField("Название", max_length=150, help_text="Например: «Касса 1», «ПК директора»")
    status = models.CharField("Статус", max_length=10, choices=Status.choices, default=Status.ACTIVE)

    model = models.CharField("Модель", max_length=150, blank=True)
    serial_number = models.CharField("Серийный номер", max_length=100, blank=True)

    # Сеть и удалённый доступ
    ip_address = models.GenericIPAddressField("IP-адрес", null=True, blank=True, protocol="IPv4")
    mac_address = models.CharField("MAC-адрес", max_length=17, blank=True)
    anydesk_id = models.CharField("AnyDesk ID", max_length=30, blank=True)
    teamviewer_id = models.CharField("TeamViewer ID", max_length=30, blank=True)
    uplink = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="downlinks", verbose_name="Подключено к",
                               help_text="Роутер или свитч, к которому подключено устройство")
    uplink_port = models.CharField("Порт", max_length=20, blank=True)

    # Касса
    frontol_version = models.CharField("Frontol", max_length=1, choices=Frontol.choices, blank=True)
    frontol_license = models.CharField("Лицензия Frontol", max_length=100, blank=True)
    kkt_reg_number = models.CharField("Рег. номер ККТ", max_length=30, blank=True)
    fn_number = models.CharField("Номер ФН", max_length=30, blank=True)
    fn_expiry = models.DateField("ФН действует до", null=True, blank=True)
    has_acquiring = models.BooleanField("Эквайринг", default=False)
    acquiring_bank = models.ForeignKey(Bank, on_delete=models.SET_NULL, null=True, blank=True,
                                       verbose_name="Банк-эквайер")
    terminal_id = models.CharField("ID терминала (TID)", max_length=30, blank=True)

    notes = models.TextField("Заметки", blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Изменено", auto_now=True)

    history = HistoricalRecords(excluded_fields=["updated_at", "created_at", "number_key"])

    class Meta:
        verbose_name = "устройство"
        verbose_name_plural = "устройства"
        ordering = ["location", "department__sort", "department__name", "device_type__sort", "name"]

    def __str__(self):
        return f"{self.number} {self.name}".strip() if self.number else self.name

    def save(self, *args, **kwargs):
        self.number = self.number.strip()
        self.number_key = number_key(self.number)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("device_detail", args=[self.pk])

    def clean(self):
        errors = {}
        if self.department_id and self.location_id and self.department.location_id != self.location_id:
            errors["department"] = "Отдел относится к другой локации."
        if self.uplink_id:
            if self.uplink_id == self.pk:
                errors["uplink"] = "Устройство не может быть подключено само к себе."
            elif self.location_id and self.uplink.location_id != self.location_id:
                errors["uplink"] = "Роутер/свитч должен быть в той же локации."
        if self.mac_address:
            mac = self.mac_address.upper().replace("-", ":").replace(".", "")
            if len(mac) == 12 and ":" not in mac:
                mac = ":".join(mac[i:i + 2] for i in range(0, 12, 2))
            self.mac_address = mac
        key = number_key(self.number)
        if key:
            dup = Device.objects.filter(number_key=key).exclude(pk=self.pk).first()
            if dup:
                errors["number"] = f"Номер уже занят: {dup.name} ({dup.location.name})."
        if errors:
            raise ValidationError(errors)

    @staticmethod
    def next_number(prefix: str) -> str:
        """Следующий свободный номер для префикса: K-0123 → K-0124."""
        if not prefix:
            return ""
        letters = number_key(prefix)
        best, width = 0, 4
        for num in Device.objects.filter(number_key__startswith=letters).values_list("number", flat=True):
            m = re.search(r"(\d+)\s*$", num)
            if m and number_key(num[: m.start()]) == letters:
                n = int(m.group(1))
                if n >= best:
                    best, width = n, max(len(m.group(1)), 1)
        return f"{prefix}{best + 1:0{width}d}"


class DevicePhoto(models.Model):
    MAX_SIDE = 1600

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="photos",
                               verbose_name="Устройство")
    image = models.ImageField("Фото", upload_to="devices/%Y/%m/")
    caption = models.CharField("Подпись", max_length=200, blank=True)
    uploaded_at = models.DateTimeField("Загружено", auto_now_add=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, verbose_name="Кто загрузил")
    history = HistoricalRecords()

    class Meta:
        verbose_name = "фото"
        verbose_name_plural = "фото"
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.caption or f"Фото #{self.pk}"

    def save(self, *args, **kwargs):
        # Фото с телефона весят по 5 МБ — ужимаем до 1600px JPEG, чтобы не забить диск.
        if self.image and not self.pk:
            img = ImageOps.exif_transpose(Image.open(self.image))
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.thumbnail((self.MAX_SIDE, self.MAX_SIDE))
            buf = BytesIO()
            img.save(buf, "JPEG", quality=82, optimize=True)
            base = self.image.name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            self.image.save(f"{base}.jpg", ContentFile(buf.getvalue()), save=False)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        storage, name = self.image.storage, self.image.name
        super().delete(*args, **kwargs)
        if name:
            storage.delete(name)
