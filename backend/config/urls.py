"""
MediFlow URL Configuration
"""
from django.contrib import admin
from django.urls import path

from core.views import (
    CallNextView,
    CurrentTokenView,
    PatientDetailView,
    PatientListCreateView,
    QueueStatusView,
    QueueStatsView,
    ResetQueueView,
    SeedQueueView,
    SettingsView,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    # Patients
    path("api/patients/", PatientListCreateView.as_view(), name="patient-list-create"),
    path("api/patients/<int:pk>/", PatientDetailView.as_view(), name="patient-detail"),

    # Queue operations
    path("api/queue/call-next/", CallNextView.as_view(), name="call-next"),
    path("api/queue/current/", CurrentTokenView.as_view(), name="current-token"),
    path("api/queue/status/", QueueStatusView.as_view(), name="queue-status"),
    path("api/queue/reset/", ResetQueueView.as_view(), name="queue-reset"),
    path("api/queue/stats/", QueueStatsView.as_view(), name="queue-stats"),
    path("api/queue/seed/", SeedQueueView.as_view(), name="queue-seed"),

    # Settings
    path("api/settings/", SettingsView.as_view(), name="settings"),
]
