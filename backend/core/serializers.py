from rest_framework import serializers

from .models import CurrentQueue, Patient, QueueSettings


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "name", "token_number", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "token_number", "created_at", "updated_at"]


class PatientCreateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120)

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Patient name cannot be blank.")
        return value.strip()


class QueueSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = QueueSettings
        fields = ["id", "average_consultation_time", "updated_at"]
        read_only_fields = ["id", "updated_at"]


class CurrentQueueSerializer(serializers.ModelSerializer):
    current_patient = PatientSerializer(read_only=True)

    class Meta:
        model = CurrentQueue
        fields = ["id", "current_patient", "current_token", "updated_at"]
