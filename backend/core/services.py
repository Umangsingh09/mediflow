"""
MediFlow Queue Services
=======================
All business logic lives here, keeping views thin.
Every queue-mutation uses select_for_update() inside transaction.atomic().
"""

import logging
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Avg, Count, Max
from django.utils import timezone

from .models import CurrentQueue, Patient, QueueSettings
from .serializers import CurrentQueueSerializer, PatientSerializer, QueueSettingsSerializer

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Broadcasting helper
# ---------------------------------------------------------------------------

def _broadcast(event_name: str, extra: dict | None = None):
    """Send a WebSocket event to every connected client."""
    payload = {"event": event_name, "queue": get_queue_status()}
    if extra:
        payload.update(extra)
    try:
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            "queue_updates",
            {"type": "queue.update", "payload": payload},
        )
    except Exception:
        logger.exception("Failed to broadcast %s", event_name)


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

def _today_patients():
    """Return today's patients queryset."""
    today = timezone.now().date()
    return Patient.objects.filter(created_at__date=today)


def get_settings() -> QueueSettings:
    return QueueSettings.get_instance()


def get_queue_status() -> dict:
    today = _today_patients()
    waiting = today.filter(status="waiting")
    in_progress = today.filter(status="in_progress")
    completed = today.filter(status="completed")
    cancelled = today.filter(status="cancelled")

    current = CurrentQueue.get_instance()
    avg_time = get_settings().average_consultation_time
    waiting_count = waiting.count()

    estimated_wait = waiting_count * avg_time

    return {
        "patients": PatientSerializer(today.order_by("token_number"), many=True).data,
        "waiting": waiting_count,
        "in_progress": in_progress.count(),
        "completed": completed.count(),
        "cancelled": cancelled.count(),
        "patients_today": today.count(),
        "current_token": CurrentQueueSerializer(current).data if current.current_patient else None,
        "average_wait_time": estimated_wait,
        "average_consultation_time": avg_time,
        "next_token": (today.aggregate(Max("token_number"))["token_number__max"] or 0) + 1,
    }


def get_current_token() -> dict:
    current = CurrentQueue.get_instance()
    return {
        "current_token": CurrentQueueSerializer(current).data if current.current_patient else None,
        "queue": get_queue_status(),
    }


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------

def add_patient(name: str) -> Patient:
    """Add a new patient to today's queue, auto-generating the token number."""
    with transaction.atomic():
        today = _today_patients().select_for_update()
        next_token = (today.aggregate(Max("token_number"))["token_number__max"] or 0) + 1
        patient = Patient.objects.create(
            name=name,
            token_number=next_token,
            status="waiting",
        )
    _broadcast("PATIENT_ADDED", {"patient": PatientSerializer(patient).data})
    logger.info("Patient added: #%d %s", patient.token_number, patient.name)
    return patient


def call_next() -> dict:
    """Mark the current patient as completed, promote the next waiting patient."""
    with transaction.atomic():
        current = CurrentQueue.objects.select_for_update().get_or_create(pk=1)[0]

        # Complete the current patient
        if current.current_patient:
            current.current_patient.status = "completed"
            current.current_patient.save(update_fields=["status", "updated_at"])

        # Find next waiting patient
        next_patient = (
            _today_patients()
            .filter(status="waiting")
            .order_by("token_number")
            .select_for_update()
            .first()
        )

        if next_patient:
            next_patient.status = "in_progress"
            next_patient.save(update_fields=["status", "updated_at"])
            current.current_patient = next_patient
            current.current_token = next_patient.token_number
        else:
            current.current_patient = None
            current.current_token = None
        current.save(update_fields=["current_patient", "current_token", "updated_at"])

    result = {
        "patient": PatientSerializer(next_patient).data if next_patient else None,
        "queue": get_queue_status(),
    }
    _broadcast("TOKEN_CALLED", {"patient": result["patient"]})
    logger.info("Called next: %s", next_patient)
    return result


def cancel_patient(patient_id: int) -> Patient:
    """Cancel a waiting patient."""
    with transaction.atomic():
        patient = Patient.objects.select_for_update().get(pk=patient_id)
        if patient.status != "waiting":
            raise ValueError(f"Patient #{patient.token_number} is not in waiting status.")
        patient.status = "cancelled"
        patient.save(update_fields=["status", "updated_at"])
    _broadcast("PATIENT_CANCELLED", {"patient": PatientSerializer(patient).data})
    logger.info("Patient cancelled: #%d %s", patient.token_number, patient.name)
    return patient


def update_settings(avg_time: int) -> QueueSettings:
    """Update the average consultation time."""
    settings = get_settings()
    settings.average_consultation_time = max(1, avg_time)
    settings.save(update_fields=["average_consultation_time", "updated_at"])
    _broadcast("WAIT_TIME_UPDATED")
    logger.info("Settings updated: avg_time=%d", settings.average_consultation_time)
    return settings


def reset_queue():
    """Reset the queue for a new day (clear current patient)."""
    with transaction.atomic():
        current = CurrentQueue.objects.select_for_update().get_or_create(pk=1)[0]
        current.current_patient = None
        current.current_token = None
        current.save(update_fields=["current_patient", "current_token", "updated_at"])
    _broadcast("QUEUE_UPDATED")
    logger.info("Queue reset")


def get_stats() -> dict:
    """Return analytics data for the dashboard charts."""
    today = timezone.now().date()
    patients_today = _today_patients()

    completed_today = patients_today.filter(status="completed")
    cancelled_today = patients_today.filter(status="cancelled")
    avg_time = get_settings().average_consultation_time
    waiting_count = patients_today.filter(status="waiting").count()

    # Hourly breakdown
    hourly_data = []
    start_of_day = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    for hour in range(24):
        hour_start = start_of_day + timedelta(hours=hour)
        hour_end = hour_start + timedelta(hours=1)
        hour_patients = patients_today.filter(created_at__gte=hour_start, created_at__lt=hour_end)
        hour_completed = hour_patients.filter(status="completed").count()
        hourly_data.append({
            "hour": f"{hour:02d}:00",
            "patients": hour_patients.count(),
            "completed": hour_completed,
        })

    return {
        "total_today": patients_today.count(),
        "completed_today": completed_today.count(),
        "cancelled_today": cancelled_today.count(),
        "avg_wait_time": waiting_count * avg_time,
        "current_queue_length": waiting_count,
        "hourly_data": hourly_data,
    }


def seed_demo_data() -> dict:
    """Seed the queue with realistic demo patients to make it hackathon preview-ready."""
    with transaction.atomic():
        # Clear existing today's patients
        _today_patients().delete()

        # Reset current queue
        current = CurrentQueue.objects.select_for_update().get_or_create(pk=1)[0]
        current.current_patient = None
        current.current_token = None

        # Set default consultation time
        settings = QueueSettings.objects.select_for_update().get_or_create(pk=1)[0]
        settings.average_consultation_time = 10
        settings.save()

        # Generate staggered datetime objects for today's hours
        now = timezone.now()
        demo_patients = [
            {"name": "Sarah Connor", "status": "completed", "hours_ago": 5, "token": 1},
            {"name": "Bruce Wayne", "status": "completed", "hours_ago": 4, "token": 2},
            {"name": "Peter Parker", "status": "completed", "hours_ago": 3, "token": 3},
            {"name": "Tony Stark", "status": "cancelled", "hours_ago": 2, "token": 4},
            {"name": "Clark Kent", "status": "in_progress", "hours_ago": 1, "token": 5},
            {"name": "Diana Prince", "status": "waiting", "hours_ago": 0, "token": 6},
            {"name": "Barry Allen", "status": "waiting", "hours_ago": 0, "token": 7},
            {"name": "Wanda Maximoff", "status": "waiting", "hours_ago": 0, "token": 8},
        ]

        for p in demo_patients:
            created_at = now - timedelta(hours=p["hours_ago"])
            created_at = created_at.replace(minute=12 * (p["token"] % 5), second=0, microsecond=0)
            patient = Patient.objects.create(
                name=p["name"],
                status=p["status"],
                token_number=p["token"],
                created_at=created_at,
            )
            if p["status"] == "in_progress":
                current.current_patient = patient
                current.current_token = patient.token_number

        current.save()

    _broadcast("QUEUE_UPDATED")
    logger.info("Demo data seeded for hackathon display.")
    return get_queue_status()

