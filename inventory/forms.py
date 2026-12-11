from django import forms

from .models import Client, Department, Device, DevicePhoto, DeviceType, Location


def client_location_map():
    """{client_id: [[location_id, "Название · адрес"], ...]} — для JS-фильтра локаций по клиенту."""
    data = {}
    for loc in Location.objects.select_related("client").order_by("name"):
        label = loc.name + (f", {loc.address}" if loc.address else "")
        data.setdefault(str(loc.client_id), []).append([loc.pk, label])
    return data


class PlaceMixin:
    """Клиент → локация → отдел (+ подключение). Клиент — только для выбора, в БД не пишется."""

    def _setup_place(self, location_id):
        self.fields["client"] = forms.ModelChoiceField(
            Client.objects.all(), label="Клиент", empty_label="— выберите клиента —")
        self.order_fields(["client"] + [f for f in self.fields if f != "client"])
        self.loc_map = client_location_map()

        loc = Location.objects.filter(pk=location_id).first() if location_id else None
        client_id = self.data.get("client") or (loc.client_id if loc else None)
        if client_id and not self.is_bound:
            self.initial["client"] = client_id
        self.fields["location"].queryset = Location.objects.all()
        self.fields["location"].empty_label = "— выберите локацию —"
        if client_id:
            self.fields["location"].choices = [("", "— выберите локацию —")] + self.loc_map.get(str(client_id), [])
        else:
            self.fields["location"].choices = [("", "— сначала клиент —")]
        self.fields["department"].queryset = (
            Department.objects.filter(location_id=location_id) if location_id else Department.objects.none())
        self.fields["department"].empty_label = "— без отдела —"
        self.fields["department"].required = False

    def _clean_place(self, cleaned):
        client, loc = cleaned.get("client"), cleaned.get("location")
        if client and loc and loc.client_id != client.pk:
            self.add_error("location", "Эта локация принадлежит другому клиенту.")
        return cleaned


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
            "location", "department", "device_type", "number", "name", "status",
            "model", "serial_number",
            "ip_address", "mac_address", "anydesk_id", "teamviewer_id", "uplink", "uplink_port",
            "frontol_version", "frontol_license", "kkt_reg_number", "fn_number", "fn_expiry",
            "has_acquiring", "acquiring_bank", "terminal_id",
            "notes",
        ]
        widgets = {
            "fn_expiry": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "number": forms.TextInput(attrs={"autocomplete": "off", "class": "tag-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        loc_id = _location_id(self, self.instance.location_id if self.instance.pk else None)
        self._setup_place(loc_id)

        self.type_flags = {
            str(t.pk): {"cash": t.is_cash, "network": t.is_network, "prefix": t.number_prefix}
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

    def clean(self):
        return self._clean_place(super().clean())


class MoveForm(PlaceMixin, forms.Form):
    location = forms.ModelChoiceField(Location.objects.all(), label="Новая локация")
    department = forms.ModelChoiceField(Department.objects.none(), label="Отдел", required=False)
    comment = forms.CharField(label="Комментарий", required=False,
                              widget=forms.TextInput(attrs={"placeholder": "Например: замена сломанной кассы"}))

    def __init__(self, *args, device=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_place(_location_id(self, device.location_id if device else None))

    def clean(self):
        return self._clean_place(super().clean())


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
