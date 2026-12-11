from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Bank, Client, Department, Device, DevicePhoto, DeviceType, Location

admin.site.site_header = "ServiceDesk — администрирование"
admin.site.site_title = "ServiceDesk"
admin.site.index_title = "Справочники и пользователи"
admin.site.site_url = "/"


class LocationInline(admin.TabularInline):
    model = Location
    fields = ("name", "address", "contact")
    extra = 0
    show_change_link = True


class DepartmentInline(admin.TabularInline):
    model = Department
    fields = ("name", "sort")
    extra = 1


class PhotoInline(admin.TabularInline):
    model = DevicePhoto
    fields = ("image", "caption", "uploaded_by", "uploaded_at")
    readonly_fields = ("uploaded_by", "uploaded_at")
    extra = 0


@admin.register(Client)
class ClientAdmin(SimpleHistoryAdmin):
    list_display = ("name", "contact", "location_count")
    search_fields = ("name",)
    inlines = [LocationInline]

    @admin.display(description="Локаций")
    def location_count(self, obj):
        return obj.locations.count()


@admin.register(Location)
class LocationAdmin(SimpleHistoryAdmin):
    list_display = ("name", "client", "address", "internet_provider")
    list_filter = ("client",)
    search_fields = ("name", "address", "client__name")
    inlines = [DepartmentInline]


@admin.register(Department)
class DepartmentAdmin(SimpleHistoryAdmin):
    list_display = ("name", "location", "sort")
    list_filter = ("location__client", "location")
    search_fields = ("name", "location__name")


@admin.register(DeviceType)
class DeviceTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "icon", "number_prefix", "is_cash", "is_network", "sort")
    list_editable = ("icon", "number_prefix", "is_cash", "is_network", "sort")


@admin.register(Bank)
class BankAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Device)
class DeviceAdmin(SimpleHistoryAdmin):
    list_display = ("number", "name", "device_type", "location", "department", "status", "ip_address", "updated_at")
    list_display_links = ("number", "name")
    list_filter = ("status", "device_type", "location__client", "location")
    search_fields = ("number", "name", "model", "serial_number", "ip_address", "mac_address",
                     "anydesk_id", "teamviewer_id", "fn_number", "kkt_reg_number", "frontol_license")
    raw_id_fields = ("uplink",)
    inlines = [PhotoInline]
