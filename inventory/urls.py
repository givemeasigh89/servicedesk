from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("clients/", views.client_list, name="client_list"),
    path("location/<int:pk>/", views.location_detail, name="location_detail"),
    path("device/new/", views.device_create, name="device_create"),
    path("device/<int:pk>/", views.device_detail, name="device_detail"),
    path("device/<int:pk>/edit/", views.device_edit, name="device_edit"),
    path("device/<int:pk>/move/", views.device_move, name="device_move"),
    path("device/<int:pk>/scrap/", views.device_scrap, name="device_scrap"),
    path("device/<int:pk>/photo/", views.device_photo_add, name="device_photo_add"),
    path("device/<int:pk>/qr.svg", views.device_qr, name="device_qr"),
    path("device/<int:pk>/label/", views.device_label, name="device_label"),
    path("history/", views.history_feed, name="history"),
    path("help/", views.help_page, name="help"),
    path("api/location/<int:pk>/", views.api_location_options, name="api_location_options"),
    path("api/location/<int:pk>/plan/", views.api_plan_save, name="api_plan_save"),
    path("api/next-number/<int:type_id>/", views.api_next_number, name="api_next_number"),
    path("deploy", views.deploy, name="deploy"),
]
