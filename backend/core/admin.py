from django.contrib import admin

from .models import CurrentQueue, Patient, QueueSettings


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("token_number", "name", "status", "created_at", "updated_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "token_number")
    ordering = ("-created_at",)
    readonly_fields = ("token_number", "created_at", "updated_at")


@admin.register(QueueSettings)
class QueueSettingsAdmin(admin.ModelAdmin):
    list_display = ("average_consultation_time", "updated_at")


@admin.register(CurrentQueue)
class CurrentQueueAdmin(admin.ModelAdmin):
    list_display = ("current_token", "current_patient", "updated_at")
    readonly_fields = ("updated_at",)
