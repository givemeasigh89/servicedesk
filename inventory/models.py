import ipaddress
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
    """Физический магазин / точка. Клиентов в одном магазине может быть несколько — клиент указан у устройства."""
    name = models.CharField("Название", max_length=200, unique=True, help_text="Например: «С-24», «Вильнюсская»")
    address = models.CharField("Адрес", max_length=300, blank=True)
    contact = models.CharField("Контакт в магазине", max_length=300, blank=True)
    internet_provider = models.CharField("Интернет-провайдер", max_length=200, blank=True,
                                         help_text="Провайдер, договор, тех. поддержка")
    notes = models.TextField("Заметки", blank=True,
                             help_text="Как пройти, где серверная, код от двери и т.п.")
    # Размер плана помещения в клетках (1 клетка ≈ 1 м). Пусто — подберётся сам.
    plan_w = models.PositiveSmallIntegerField("Ширина плана", null=True, blank=True)
    plan_h = models.PositiveSmallIntegerField("Высота плана", null=True, blank=True)
    history = HistoricalRecords(excluded_fields=["plan_w", "plan_h"])

    class Meta:
        verbose_name = "локация"
        verbose_name_plural = "локации"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def full_name(self):
        return self.name

    def get_absolute_url(self):
        return reverse("location_detail", args=[self.pk])


class Department(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="departments",
                                 verbose_name="Локация")
    name = models.CharField("Отдел", max_length=100, help_text="Мясо, овощи, молочка, кассовая зона…")
    sort = models.PositiveIntegerField("Порядок", default=0)
    # Зона отдела на плане (в клетках). Пусто — расставится автоматически.
    plan_x = models.FloatField(null=True, blank=True, editable=False)
    plan_y = models.FloatField(null=True, blank=True, editable=False)
    plan_w = models.FloatField(null=True, blank=True, editable=False)
    plan_h = models.FloatField(null=True, blank=True, editable=False)
    history = HistoricalRecords(excluded_fields=["plan_x", "plan_y", "plan_w", "plan_h"])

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

    class IpMode(models.TextChoices):
        STATIC = "static", "Закреплён"
        DHCP = "dhcp", "DHCP (может меняться)"

    client = models.ForeignKey(Client, on_delete=models.PROTECT, null=True, blank=True, related_name="devices",
                               verbose_name="Клиент", help_text="Чьё устройство. В одном магазине может быть несколько клиентов.")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="devices",
                                 verbose_name="Локация")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="devices", verbose_name="Отдел")
    device_type = models.ForeignKey(DeviceType, on_delete=models.PROTECT, related_name="devices",
                                    verbose_name="Вид")
    number = models.CharField("Внутр. номер", max_length=30, blank=True, db_index=True,
                              help_text="K-0123, SC-045…")
    number_key = models.CharField(max_length=30, blank=True, db_index=True, editable=False)
    name = models.CharField("Название", max_length=150, blank=True,
                            help_text="Пусто — соберётся из вида и номера: «Касса K-0101»")
    status = models.CharField("Статус", max_length=10, choices=Status.choices, default=Status.ACTIVE)

    model = models.CharField("Модель", max_length=150, blank=True)
    serial_number = models.CharField("Серийный номер", max_length=100, blank=True)

    # Сеть и удалённый доступ
    ip_address = models.GenericIPAddressField("IP-адрес", null=True, blank=True, protocol="IPv4")
    ip_mode = models.CharField("Тип IP", max_length=10, choices=IpMode.choices, blank=True,
                               help_text="Закреплён — статика или резерв в DHCP")
    gateway = models.GenericIPAddressField("Шлюз", null=True, blank=True, protocol="IPv4",
                                           help_text="Пусто — подставится IP роутера этой сети")
    mac_address = models.CharField("MAC-адрес", max_length=17, blank=True)
    anydesk_id = models.CharField("AnyDesk ID", max_length=30, blank=True)
    teamviewer_id = models.CharField("TeamViewer ID", max_length=30, blank=True)
    uplink = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="downlinks", verbose_name="Подключено к",
                               help_text="Роутер или свитч, к которому подключено устройство")
    uplink_port = models.CharField("Порт", max_length=20, blank=True)
    subnet = models.CharField("Подсеть", max_length=18, blank=True,
                              help_text="Сеть, которую раздаёт роутер: 192.168.1.0/24. Всё, что подключено к нему, — в этой сети.")
    external_address = models.CharField("Внешний адрес", max_length=200, blank=True,
                                        help_text="Белый IP или домен для входа снаружи, можно с портом: 1.2.3.4:8080")
    access_login = models.CharField("Логин", max_length=100, blank=True, help_text="Вход в веб-интерфейс / на устройство")
    access_password = models.CharField("Пароль", max_length=200, blank=True)
    is_foreign = models.BooleanField("Чужое", default=False,
                                     help_text="Провайдера, арендодателя, соседей: на плане пунктиром, не трогаем")

    # Касса
    frontol_version = models.CharField("Frontol", max_length=1, choices=Frontol.choices, blank=True)
    frontol_build = models.CharField("Версия Frontol", max_length=20, blank=True, help_text="Например 6.28.1")
    frontol_license = models.CharField("Лицензия Frontol", max_length=100, blank=True)
    kkt_reg_number = models.CharField("Рег. номер ККТ", max_length=30, blank=True)
    fn_number = models.CharField("Номер ФН", max_length=30, blank=True)
    fn_expiry = models.DateField("ФН действует до", null=True, blank=True)
    has_acquiring = models.BooleanField("Эквайринг", default=False)
    acquiring_bank = models.ForeignKey(Bank, on_delete=models.SET_NULL, null=True, blank=True,
                                       verbose_name="Банк-эквайер")
    terminal_id = models.CharField("ID терминала (TID)", max_length=30, blank=True)

    notes = models.TextField("Заметки", blank=True)
    plan_x = models.FloatField(null=True, blank=True, editable=False)
    plan_y = models.FloatField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Изменено", auto_now=True)

    history = HistoricalRecords(excluded_fields=["updated_at", "created_at", "number_key", "plan_x", "plan_y"])

    class Meta:
        verbose_name = "устройство"
        verbose_name_plural = "устройства"
        ordering = ["location__name", "department__sort", "department__name", "device_type__sort", "name"]

    def __str__(self):
        return self.name

    @staticmethod
    def default_name(device_type, number):
        return f"{device_type.name if device_type else ''} {number or ''}".strip()

    def save(self, *args, **kwargs):
        self.number = self.number.strip()
        self.number_key = number_key(self.number)
        self.name = self.name.strip() or self.default_name(self.device_type, self.number)
        self.frontol_build = self.frontol_build.strip()
        self.external_address = self.external_address.strip()
        if self.frontol_build[:1] in ("5", "6") and not self.frontol_version:
            self.frontol_version = self.frontol_build[:1]
        old = Device.objects.filter(pk=self.pk).values("ip_address", "subnet", "uplink_id", "gateway").first() if self.pk else None
        # Шлюз: пусто — берём IP роутера; был авто и устройство переподключили — пересчитываем
        if not self.gateway or (old and old["uplink_id"] != self.uplink_id and old["gateway"] == self.gateway):
            self.gateway = self.suggested_gateway() or self.gateway
        super().save(*args, **kwargs)
        if self.subnet and self.ip_address and (not old or (old["ip_address"], old["subnet"]) != (self.ip_address, self.subnet)):
            self._push_gateway(old and old["ip_address"])

    def _push_gateway(self, old_ip):
        """Роутер получил/сменил IP — проставляем шлюз устройствам его сети (у кого пусто или был старый IP)."""
        for d in Device.objects.filter(location_id=self.location_id).exclude(pk=self.pk).exclude(status=self.Status.SCRAPPED):
            if (d.gateway is None or (old_ip and d.gateway == old_ip)) and d.gateway != self.ip_address:
                r = d.gateway_router()
                if r and r.pk == self.pk:
                    d.gateway = self.ip_address
                    d._change_reason = f"Шлюз от роутера {self.name}"
                    d.save()

    def get_absolute_url(self):
        return reverse("device_detail", args=[self.pk])

    @property
    def external_url(self):
        a = self.external_address.strip()
        if not a:
            return ""
        return a if re.match(r"^https?://", a, re.I) else "http://" + a

    def uplink_chain(self):
        """Путь по кабелю вверх: [(устройство, порт, через который оно подключено), …] до корня."""
        chain, seen, cur = [], {self.pk}, self.uplink
        port = self.uplink_port
        while cur and cur.pk not in seen and len(chain) < 20:
            chain.append((cur, port))
            seen.add(cur.pk)
            port = cur.uplink_port
            cur = cur.uplink
        return chain

    def lan(self, _seen=None):
        """Сеть, которую это устройство раздаёт вниз: своя подсеть или (у свитча) та, в которой оно стоит."""
        return self.subnet or self.network(_seen)

    def network(self, _seen=None):
        """Сеть, в которой стоит устройство: подсеть ближайшего роутера выше по кабелю."""
        seen = _seen or set()
        if not self.uplink_id or self.pk in seen:
            return ""
        seen.add(self.pk)
        return self.uplink.lan(seen)

    def gateway_router(self):
        """Роутер, через который устройство выходит в сеть: ближайший выше по кабелю с подсетью.
        Не подключено — роутер локации, в чью сеть попадает IP, или единственный свой роутер."""
        for d, _ in self.uplink_chain():
            if d.subnet:
                return d
        if self.uplink_id or not self.location_id or self.subnet:
            return None
        routers = [r for r in Device.objects.filter(location_id=self.location_id).exclude(subnet="")
                   .exclude(pk=self.pk).exclude(status=self.Status.SCRAPPED)]
        if self.ip_address:
            ip = ipaddress.ip_address(self.ip_address)
            hit = [r for r in routers if ip in ipaddress.ip_network(r.subnet)]
            if len(hit) == 1:
                return hit[0]
        own = [r for r in routers if not r.is_foreign]
        return own[0] if len(own) == 1 else None

    def suggested_gateway(self):
        r = self.gateway_router()
        return r.ip_address if r and r.ip_address else None

    def conflicts(self):
        """Предупреждения (не ошибки): повтор IP в магазине, повтор MAC, шлюз не из сети."""
        out = []
        others = Device.objects.exclude(pk=self.pk).exclude(status=self.Status.SCRAPPED).select_related("location")
        if self.ip_address:
            for d in others.filter(location_id=self.location_id, ip_address=self.ip_address):
                out.append((f"IP {self.ip_address} уже у", d))
        if self.mac_address:
            for d in others.filter(mac_address=self.mac_address):
                out.append((f"MAC {self.mac_address} уже у", d))
        net = self.network()
        if self.gateway and net and ipaddress.ip_address(self.gateway) not in ipaddress.ip_network(net):
            out.append((f"Шлюз {self.gateway} не из сети {net}", None))
        return out

    def ip_ok(self):
        """IP из своей сети? None — проверить нечем."""
        net = self.network()
        if not (net and self.ip_address):
            return None
        ip = ipaddress.ip_address(self.ip_address)
        return ip in ipaddress.ip_network(net) or bool(self.subnet and ip in ipaddress.ip_network(self.subnet))

    def clean(self):
        errors = {}
        if self.subnet:
            try:
                raw = self.subnet.strip()
                if "/" not in raw:  # 192.168.1.0 или 192.168.1 — считаем /24
                    raw = ".".join((raw.split(".") + ["0"] * 4)[:4]) + "/24"
                self.subnet = str(ipaddress.ip_network(raw, strict=False))
            except ValueError:
                errors["subnet"] = "Подсеть в виде 192.168.1.0/24."
        if self.department_id and self.location_id and self.department.location_id != self.location_id:
            errors["department"] = "Отдел относится к другой локации."
        if self.uplink_id:
            if self.uplink_id == self.pk:
                errors["uplink"] = "Устройство не может быть подключено само к себе."
            elif self.location_id and self.uplink.location_id != self.location_id:
                errors["uplink"] = "Роутер/свитч должен быть в той же локации."
            elif self.pk and any(d.pk == self.pk for d, _ in self.uplink.uplink_chain()):
                errors["uplink"] = "Получается петля: это устройство само стоит выше по цепочке."
        if self.mac_address:
            mac = self.mac_address.upper().replace("-", ":").replace(".", "")
            if len(mac) == 12 and ":" not in mac:
                mac = ":".join(mac[i:i + 2] for i in range(0, 12, 2))
            self.mac_address = mac
        self.anydesk_id = re.sub(r"\s+", "", self.anydesk_id or "")
        if self.anydesk_id:
            dup = Device.objects.filter(anydesk_id=self.anydesk_id).exclude(pk=self.pk).exclude(
                status=self.Status.SCRAPPED).first()
            if dup:
                errors["anydesk_id"] = f"Этот AnyDesk уже у {dup.name} ({dup.location.name})."
        key = number_key(self.number)
        if key and "XX" not in key:  # K-92XXX — «номер неизвестен», таких может быть много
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
