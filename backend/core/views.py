"""
MediFlow API Views
==================
Thin views that delegate to the services layer.
"""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Patient
from .serializers import (
    PatientCreateSerializer,
    PatientSerializer,
    QueueSettingsSerializer,
)
from . import services

logger = logging.getLogger(__name__)


class PatientListCreateView(APIView):
    """GET /api/patients/ — list today's patients. POST — add a patient."""

    def get(self, request):
        data = services.get_queue_status()
        return Response(data["patients"])

    def post(self, request):
        serializer = PatientCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient = services.add_patient(serializer.validated_data["name"])
        return Response(PatientSerializer(patient).data, status=status.HTTP_201_CREATED)


class PatientDetailView(APIView):
    """GET/PATCH/DELETE /api/patients/<id>/"""

    def get_object(self, pk):
        try:
            return Patient.objects.get(pk=pk)
        except Patient.DoesNotExist:
            return None

    def get(self, request, pk):
        patient = self.get_object(pk)
        if patient is None:
            return Response({"detail": "Patient not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PatientSerializer(patient).data)

    def patch(self, request, pk):
        patient = self.get_object(pk)
        if patient is None:
            return Response({"detail": "Patient not found."}, status=status.HTTP_404_NOT_FOUND)

        new_status = request.data.get("status")
        if new_status == "cancelled":
            try:
                patient = services.cancel_patient(pk)
                return Response(PatientSerializer(patient).data)
            except ValueError as e:
                return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        serializer = PatientSerializer(patient, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        patient = self.get_object(pk)
        if patient is None:
            return Response({"detail": "Patient not found."}, status=status.HTTP_404_NOT_FOUND)
        patient.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CallNextView(APIView):
    """POST /api/queue/call-next/"""

    def post(self, request):
        result = services.call_next()
        if result["patient"] is None:
            return Response({"message": "Queue is empty.", "queue": result["queue"]})
        return Response(result)


class CurrentTokenView(APIView):
    """GET /api/queue/current/"""

    def get(self, request):
        return Response(services.get_current_token())


class QueueStatusView(APIView):
    """GET /api/queue/status/"""

    def get(self, request):
        return Response(services.get_queue_status())


class SettingsView(APIView):
    """GET/PATCH /api/settings/"""

    def get(self, request):
        settings = services.get_settings()
        return Response(QueueSettingsSerializer(settings).data)

    def patch(self, request):
        avg_time = request.data.get("average_consultation_time")
        if avg_time is None:
            return Response(
                {"detail": "average_consultation_time is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            avg_time = int(avg_time)
        except (TypeError, ValueError):
            return Response(
                {"detail": "average_consultation_time must be an integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        settings = services.update_settings(avg_time)
        return Response(QueueSettingsSerializer(settings).data)


class ResetQueueView(APIView):
    """POST /api/queue/reset/"""

    def post(self, request):
        services.reset_queue()
        return Response({"message": "Queue has been reset.", "queue": services.get_queue_status()})


class QueueStatsView(APIView):
    """GET /api/queue/stats/"""

    def get(self, request):
        return Response(services.get_stats())


class SeedQueueView(APIView):
    """POST /api/queue/seed/"""

    def post(self, request):
        data = services.seed_demo_data()
        return Response({"message": "Demo data has been seeded.", "queue": data})

