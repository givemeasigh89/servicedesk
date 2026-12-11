from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name, cls=""):
    return format_html('<svg class="i {}" aria-hidden="true"><use href="#i-{}"></use></svg>', cls, name)


@register.inclusion_tag("inventory/_tag.html")
def asset_tag(device, size=""):
    """Жёлтая наклейка с внутренним номером — главный идентификатор устройства."""
    return {"number": device.number, "size": size}
