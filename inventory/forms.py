from django import forms

from .models import Department, Device, DevicePhoto, DeviceType, Location


class PlaceMixin:
    """Локация → отдел (+ подключение). Отделы подгружаются по выбранной локации."""

    def _setup_place(self, location_id):
        self.fields["location"].queryset = Location.objects.all()
        self.fields["location"].empty_label = "— выберите магазин —"
        self.fields["department"].queryset = (
            Department.objects.filter(location_id=location_id) if location_id else Department.objects.none())
        self.fields["department"].empty_label = "— без отдела —"
        self.fields["department"].required = False


def _location_id(form, instance_loc=None):
    loc = form.data.get("location") or form.initial.get("location") or instance_loc
    if hasattr(loc, "pk"):
        loc = loc.pk
    try:
        return int(loc) if loc else None
    except (TypeError, ValueError):
        return None


class DeviceForm(PlaceMixin, forms.ModelForm):
    class Meta:
        model = Device
        fields = [
            "client", "location", "department", "device_type", "number", "name", "status",
            "model", "serial_number",
            "ip_address", "ip_mode", "gateway", "mac_address", "anydesk_id", "teamviewer_id", "uplink", "uplink_port", "is_foreign",
            "subnet", "external_address", "access_login", "access_password",
            "frontol_version", "frontol_build", "frontol_license", "kkt_reg_number", "fn_number", "fn_expiry",
            "has_acquiring", "acquiring_bank", "terminal_id",
            "notes",
        ]
        widgets = {
            "fn_expiry": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "number": forms.TextInput(attrs={"autocomplete": "off", "class": "tag-input"}),
            "name": forms.TextInput(attrs={"autocomplete": "off"}),
            "subnet": forms.TextInput(attrs={"placeholder": "192.168.1.0/24", "autocomplete": "off"}),
            "access_login": forms.TextInput(attrs={"autocomplete": "off"}),
            "external_address": forms.TextInput(attrs={"autocomplete": "off", "placeholder": "1.2.3.4 или 1.2.3.4:8080"}),
            "gateway": forms.TextInput(attrs={"autocomplete": "off", "placeholder": "авто от роутера"}),
            # render_value: при редактировании пароль не стирается
            "access_password": forms.PasswordInput(render_value=True, attrs={"autocomplete": "new-password", "data-reveal": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        loc_id = _location_id(self, self.instance.location_id if self.instance.pk else None)
        self._setup_place(loc_id)
        self.fields["client"].empty_label = "— без клиента —"
        self.fields["ip_mode"].choices = [("", "— не указан —")] + list(Device.IpMode.choices)

        self.type_flags = {
            str(t.pk): {"cash": t.is_cash, "network": t.is_network, "prefix": t.number_prefix, "name": t.name}
            for t in DeviceType.objects.all()
        }
        uplinks = Device.objects.filter(location_id=loc_id, device_type__is_network=True).select_related(
            "device_type") if loc_id else Device.objects.none()
        if self.instance.pk:
            uplinks = uplinks.exclude(pk=self.instance.pk)
        self.fields["uplink"].queryset = uplinks
        self.fields["uplink"].label_from_instance = lambda d: d.name
        self.fields["uplink"].empty_label = "— не указано —"
        self.fields["device_type"].empty_label = "— выберите вид —"


class MoveForm(PlaceMixin, forms.Form):
    location = forms.ModelChoiceField(Location.objects.all(), label="Новая локация")
    department = forms.ModelChoiceField(Department.objects.none(), label="Отдел", required=False)
    comment = forms.CharField(label="Комментарий", required=False,
                              widget=forms.TextInput(attrs={"placeholder": "Например: замена сломанной кассы"}))

    def __init__(self, *args, device=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_place(_location_id(self, device.location_id if device else None))


class ScrapForm(forms.Form):
    comment = forms.CharField(label="Причина", required=False,
                              widget=forms.TextInput(attrs={"placeholder": "Например: сгорела плата"}))


class PhotoForm(forms.ModelForm):
    class Meta:
        model = DevicePhoto
        fields = ["image", "caption"]
        widgets = {
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "caption": forms.TextInput(attrs={"placeholder": "Подпись, необязательно"}),
        }
