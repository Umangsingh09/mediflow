from django.db import models
from django.utils import timezone


class Patient(models.Model):
    STATUS_CHOICES = [
        ("waiting", "Waiting"),
        ("in_progress", "In Progress"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    name = models.CharField(max_length=120)
    token_number = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="waiting")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["token_number"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["token_number", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["token_number", "created_at__date"],
                name="unique_token_per_day",
                violation_error_message="Token number already exists for today.",
            )
            if False
            else models.UniqueConstraint(
                fields=["token_number"],
                name="unique_token_number",
                violation_error_message="Token number already exists.",
            ),
        ]

    def __str__(self):
        return f"#{self.token_number} - {self.name} ({self.get_status_display()})"


class QueueSettings(models.Model):
    average_consultation_time = models.PositiveIntegerField(
        default=8, help_text="Average consultation time in minutes."
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Queue Setting"
        verbose_name_plural = "Queue Settings"

    def __str__(self):
        return f"Avg consult: {self.average_consultation_time} min"

    @classmethod
    def get_instance(cls):
        """Return the singleton settings row, creating it if needed."""
        instance, _ = cls.objects.get_or_create(pk=1)
        return instance


class CurrentQueue(models.Model):
    current_patient = models.ForeignKey(
        Patient,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="active_queue_entry",
    )
    current_token = models.PositiveIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Current Queue"
        verbose_name_plural = "Current Queue"

    def __str__(self):
        if self.current_patient:
            return f"Now Serving: #{self.current_token} - {self.current_patient.name}"
        return "No patient being served"

    @classmethod
    def get_instance(cls):
        """Return the singleton current-queue row, creating it if needed."""
        instance, _ = cls.objects.get_or_create(pk=1)
        return instance
