import os
import subprocess
import sys
from functools import reduce
from hmac import compare_digest
from operator import and_, or_
from pathlib import Path

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Case, Count, ForeignKey, IntegerField, Prefetch, Q, Value, When
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import DeviceForm, MoveForm, PhotoForm, ScrapForm
from .models import Client, Department, Device, DeviceType, Location, number_key

SEARCH_FIELDS = [
    "number", "name", "model", "serial_number", "ip_address", "mac_address", "anydesk_id", "teamviewer_id",
    "frontol_license", "kkt_reg_number", "fn_number", "terminal_id", "notes",
    "location__name", "location__address", "location__client__name", "department__name",
    "device_type__name", "acquiring_bank__name",
]
SCRAPPED = Device.Status.SCRAPPED


def _device_qs():
    return Device.objects.select_related(
        "location", "location__client", "department", "device_type", "acquiring_bank", "uplink")


def _word_q(word):
    q = reduce(or_, [Q(**{f"{fld}__icontains": word}) for fld in SEARCH_FIELDS])
    key = number_key(word)
    if key and any(ch.isdigit() for ch in key):
        q |= Q(number_key__contains=key)
    return q


# ---------- Поиск / главная ----------

@login_required
def home(request):
    q = request.GET.get("q", "").strip()
    f = {k: request.GET.get(k, "") for k in ("client", "location", "department", "type", "status")}

    devices = _device_qs()
    filtered = bool(q or any(f.values()))
    if q:
        devices = devices.filter(reduce(and_, [_word_q(w) for w in q.split()]))
        # Точное совпадение по внутреннему номеру — первым.
        key = number_key(q)
        order = ["location__client__name", "location__name", "name"]
        if key:
            devices = devices.annotate(rank=Case(
                When(number_key=key, then=Value(0)), default=Value(1), output_field=IntegerField()))
            order.insert(0, "rank")
        devices = devices.order_by(*order)
    if f["client"]:
        devices = devices.filter(location__client_id=f["client"])
    if f["location"]:
        devices = devices.filter(location_id=f["location"])
    if f["department"]:
        devices = devices.filter(department_id=f["department"])
    if f["type"]:
        devices = devices.filter(device_type_id=f["type"])

    hidden_scrapped = 0
    if f["status"]:
        devices = devices.filter(status=f["status"])
    elif filtered:
        hidden_scrapped = devices.filter(status=SCRAPPED).count()
        devices = devices.exclude(status=SCRAPPED)

    # Enter в поиске: если номер нашёлся ровно один — сразу открываем карточку.
    if q and request.GET.get("go") and not request.headers.get("X-Partial"):
        key = number_key(q)
        exact = list(devices.filter(number_key=key)[:2]) if key else []
        if len(exact) == 1:
            return redirect(exact[0])

    ctx = {
        "q": q, "f": f, "filtered": filtered, "hidden_scrapped": hidden_scrapped,
        "clients": Client.objects.all(),
        "locations": Location.objects.select_related("client").filter(
            client_id=f["client"]) if f["client"] else Location.objects.select_related("client"),
        "departments": Department.objects.filter(location_id=f["location"]) if f["location"] else [],
        "types": DeviceType.objects.all(),
        "statuses": Device.Status.choices,
    }
    if filtered:
        ctx["devices"] = devices[:300]
        ctx["total"] = devices.count()
    else:
        ctx["recent"] = _device_qs().order_by("-updated_at")[:10]
        ctx["client_cards"] = Client.objects.annotate(
            n_loc=Count("locations", distinct=True), n_dev=Count("locations__devices"))
    if request.headers.get("X-Partial"):
        return render(request, "inventory/_results.html", ctx)
    return render(request, "inventory/home.html", ctx)


# ---------- Клиенты и локации ----------

@login_required
def client_list(request):
    clients = Client.objects.prefetch_related(
        Prefetch("locations", queryset=Location.objects.annotate(
            n=Count("devices", filter=~Q(devices__status=SCRAPPED))))
    ).annotate(n_dev=Count("locations__devices", filter=~Q(locations__devices__status=SCRAPPED)))
    return render(request, "inventory/clients.html", {"clients": clients})


def _network_tree(devices):
    """Дерево подключений: роутеры наверху, под ними свитчи и устройства."""
    by_id = {d.pk: d for d in devices}
    children = {}
    for d in devices:
        if d.uplink_id in by_id:
            children.setdefault(d.uplink_id, []).append(d)
    visited = set()

    def node(d):
        visited.add(d.pk)
        kids = [k for k in children.get(d.pk, []) if k.pk not in visited]
        kids.sort(key=lambda k: (not k.device_type.is_network, k.uplink_port.zfill(4), k.name))
        return {"device": d, "children": [node(k) for k in kids]}

    roots = sorted((d for d in devices if d.device_type.is_network and d.uplink_id not in by_id),
                   key=lambda d: d.name)
    tree = [node(r) for r in roots]
    unlinked = [d for d in devices if d.pk not in visited]
    return tree, unlinked


@login_required
def location_detail(request, pk):
    location = get_object_or_404(Location.objects.select_related("client"), pk=pk)
    all_devices = list(_device_qs().filter(location=location))
    devices = [d for d in all_devices if d.status != SCRAPPED]
    groups = [(dep, [d for d in devices if d.department_id == dep.pk]) for dep in location.departments.all()]
    no_dep = [d for d in devices if d.department_id is None]
    if no_dep:
        groups.append((None, no_dep))
    tree, unlinked = _network_tree(devices)
    return render(request, "inventory/location.html", {
        "location": location, "groups": groups, "tree": tree, "unlinked": unlinked,
        "device_count": len(devices), "scrapped_count": len(all_devices) - len(devices),
    })


# ---------- История ----------

def _display(field, value):
    if value in (None, ""):
        return "—"
    if isinstance(field, ForeignKey):
        obj = field.related_model.objects.filter(pk=value).first()
        return str(obj.name if hasattr(obj, "name") else obj) if obj else f"#{value} (удалено)"
    if field.choices:
        return dict(field.flatchoices).get(value, value)
    if isinstance(value, bool):
        return "Да" if value else "Нет"
    return str(value)


def history_entries(records):
    entries = []
    for rec in records:
        entry = {"rec": rec, "changes": [], "reason": rec.history_change_reason or ""}
        if rec.history_type == "~" and rec.prev_record:
            delta = rec.diff_against(rec.prev_record)
            for ch in delta.changes:
                field = Device._meta.get_field(ch.field)
                entry["changes"].append({
                    "field": field.verbose_name, "old": _display(field, ch.old), "new": _display(field, ch.new),
                })
            if not entry["changes"] and not entry["reason"]:
                continue
        entries.append(entry)
    return entries


@login_required
def history_feed(request):
    records = Device.history.select_related("history_user").order_by("-history_date")
    kind = request.GET.get("kind")
    if kind == "moves":
        records = records.filter(history_change_reason__startswith="Перемещение")
    elif kind == "scrap":
        records = records.filter(history_change_reason__startswith="В 200")
    entries = history_entries(records[:150])
    ids = {e["rec"].id for e in entries}
    alive = set(Device.objects.filter(pk__in=ids).values_list("pk", flat=True))
    return render(request, "inventory/history.html", {"entries": entries, "alive": alive, "kind": kind})


# ---------- Устройство ----------

@login_required
def device_detail(request, pk):
    device = get_object_or_404(_device_qs(), pk=pk)
    records = device.history.select_related("history_user").all()[:60]
    return render(request, "inventory/device.html", {
        "device": device,
        "history": history_entries(records),
        "photo_form": PhotoForm(),
        "scrap_form": ScrapForm(),
        "downlinks": device.downlinks.select_related("device_type").exclude(status=SCRAPPED),
    })


COPY_SKIP = {"number", "serial_number", "ip_address", "mac_address", "anydesk_id", "teamviewer_id",
             "fn_number", "kkt_reg_number", "frontol_license", "terminal_id", "notes", "uplink_port"}


@login_required
@permission_required("inventory.add_device", raise_exception=True)
def device_create(request):
    initial = {k: request.GET[k] for k in ("location", "department", "uplink", "device_type") if request.GET.get(k)}
    src_id = request.GET.get("copy")
    if src_id:
        src = get_object_or_404(Device, pk=src_id)
        for fld in DeviceForm.Meta.fields:
            if fld in COPY_SKIP:
                continue
            initial[fld] = getattr(src, fld + "_id") if hasattr(src, fld + "_id") else getattr(src, fld)
        initial["name"] = f"{src.name} (копия)"
    form = DeviceForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        device = form.save()
        messages.success(request, f"Устройство «{device.name}» добавлено.")
        return redirect(device)
    return render(request, "inventory/device_form.html", {"form": form, "is_new": True})


@login_required
@permission_required("inventory.change_device", raise_exception=True)
def device_edit(request, pk):
    device = get_object_or_404(Device, pk=pk)
    form = DeviceForm(request.POST or None, instance=device)
    if request.method == "POST" and form.is_valid():
        if form.has_changed():
            form.save()
            messages.success(request, "Изменения сохранены.")
        else:
            messages.info(request, "Ничего не изменилось.")
        return redirect(device)
    return render(request, "inventory/device_form.html", {"form": form, "device": device, "is_new": False})


def _detach_downlinks(device, reason):
    """Устройства, подключённые к уехавшему/списанному свитчу, отвязываем — чтобы схема не врала."""
    for child in device.downlinks.all():
        child.uplink, child.uplink_port = None, ""
        child._change_reason = reason
        child.save()


@login_required
@permission_required("inventory.change_device", raise_exception=True)
def device_move(request, pk):
    device = get_object_or_404(_device_qs(), pk=pk)
    form = MoveForm(request.POST or None, device=device,
                    initial={"location": device.location_id, "department": device.department_id})
    if request.method == "POST" and form.is_valid():
        new_loc, new_dep = form.cleaned_data["location"], form.cleaned_data["department"]
        if new_dep and new_dep.location_id != new_loc.pk:
            new_dep = None
        old = f"{device.location.client.name}, {device.location.name}" + (
            f", {device.department.name}" if device.department else "")
        new = f"{new_loc.client.name}, {new_loc.name}" + (f", {new_dep.name}" if new_dep else "")
        if new_loc.pk == device.location_id and (new_dep and new_dep.pk) == device.department_id:
            messages.info(request, "Устройство уже стоит здесь.")
            return redirect(device)
        comment = form.cleaned_data["comment"].strip()
        reason = f"Перемещение: {old} → {new}" + (f". {comment}" if comment else "")
        if new_loc.pk != device.location_id:
            device.uplink, device.uplink_port = None, ""
            _detach_downlinks(device, f"Отключено: {device.name} перемещено в другую локацию")
        device.location, device.department = new_loc, new_dep
        device._change_reason = reason
        device.save()
        messages.success(request, f"Перемещено: {new}.")
        return redirect(device)
    return render(request, "inventory/device_move.html", {"form": form, "device": device})


@login_required
@permission_required("inventory.change_device", raise_exception=True)
@require_POST
def device_scrap(request, pk):
    device = get_object_or_404(Device, pk=pk)
    form = ScrapForm(request.POST)
    form.is_valid()
    comment = form.cleaned_data.get("comment", "").strip()
    device.status = SCRAPPED
    device.uplink, device.uplink_port = None, ""
    device._change_reason = "В 200" + (f": {comment}" if comment else "")
    device.save()
    _detach_downlinks(device, f"Отключено: {device.name} отправлено в 200")
    messages.success(request, f"«{device.name}» отправлено в 200. Вернуть можно через «Изменить» → статус.")
    return redirect(device)


@login_required
@permission_required("inventory.add_devicephoto", raise_exception=True)
@require_POST
def device_photo_add(request, pk):
    device = get_object_or_404(Device, pk=pk)
    form = PhotoForm(request.POST, request.FILES)
    if form.is_valid():
        photo = form.save(commit=False)
        photo.device, photo.uploaded_by = device, request.user
        photo.save()
        messages.success(request, "Фото добавлено.")
    else:
        messages.error(request, "Фото не загрузилось: " + "; ".join(
            e for errs in form.errors.values() for e in errs))
    return redirect(device)


@login_required
def device_qr(request, pk):
    device = get_object_or_404(Device, pk=pk)
    url = request.build_absolute_uri(device.get_absolute_url())
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1)
    return HttpResponse(img.to_string(), content_type="image/svg+xml")


@login_required
def device_label(request, pk):
    return render(request, "inventory/label.html", {"device": get_object_or_404(_device_qs(), pk=pk)})


# ---------- API для форм ----------

@login_required
def api_location_options(request, pk):
    uplinks = Device.objects.filter(location_id=pk, device_type__is_network=True).exclude(status=SCRAPPED)
    if request.GET.get("exclude"):
        uplinks = uplinks.exclude(pk=request.GET["exclude"])
    return JsonResponse({
        "departments": [{"id": d.pk, "name": d.name} for d in Department.objects.filter(location_id=pk)],
        "uplinks": [{"id": d.pk, "name": d.name} for d in uplinks],
    })


@login_required
def api_next_number(request, type_id):
    t = get_object_or_404(DeviceType, pk=type_id)
    return JsonResponse({"prefix": t.number_prefix, "next": Device.next_number(t.number_prefix)})


# ---------- Деплой из GitHub (как в Tiknik) ----------

@csrf_exempt
@require_POST
def deploy(request):
    secret = os.environ.get("DEPLOY_SECRET", "")
    if not secret or not compare_digest(request.headers.get("X-Deploy-Secret", ""), secret):
        raise Http404
    base = Path(settings.BASE_DIR)
    python = Path(sys.prefix) / "bin" / "python"
    python = str(python) if python.exists() else "python3"
    out = []
    for cmd in (["git", "pull", "--ff-only"],
                [python, "manage.py", "migrate", "--noinput"],
                [python, "manage.py", "collectstatic", "--noinput"]):
        r = subprocess.run(cmd, cwd=base, capture_output=True, text=True, timeout=240)
        out.append(f"$ {' '.join(cmd[-3:])}\n{r.stdout}{r.stderr}")
        if r.returncode != 0:
            return HttpResponse("\n".join(out), status=500, content_type="text/plain; charset=utf-8")
    wsgi = os.environ.get("DEPLOY_WSGI_FILE", "/var/www/ebashim_pythonanywhere_com_wsgi.py")
    if os.path.exists(wsgi):
        os.utime(wsgi)  # PythonAnywhere перезапускает приложение при изменении WSGI-файла
        out.append("Reloaded.")
    return HttpResponse("\n".join(out), content_type="text/plain; charset=utf-8")
