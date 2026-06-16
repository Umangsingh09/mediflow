from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from django.utils import timezone
from core.models import Patient, QueueSettings, CurrentQueue
from core import services


class PatientModelTests(TestCase):
    def test_patient_creation_and_str(self):
        patient = Patient.objects.create(name="John Doe", token_number=1, status="waiting")
        self.assertEqual(str(patient), "#1 - John Doe (Waiting)")
        self.assertEqual(patient.name, "John Doe")
        self.assertEqual(patient.token_number, 1)
        self.assertEqual(patient.status, "waiting")

    def test_queue_settings_singleton(self):
        settings_1 = QueueSettings.get_instance()
        settings_2 = QueueSettings.get_instance()
        self.assertEqual(settings_1.pk, 1)
        self.assertEqual(settings_1.average_consultation_time, 8)
        self.assertEqual(settings_1, settings_2)

    def test_current_queue_singleton(self):
        q_1 = CurrentQueue.get_instance()
        q_2 = CurrentQueue.get_instance()
        self.assertEqual(q_1.pk, 1)
        self.assertIsNone(q_1.current_patient)
        self.assertEqual(q_1, q_2)


class QueueServicesTests(TestCase):
    def test_add_patient(self):
        patient1 = services.add_patient("Alice")
        self.assertEqual(patient1.token_number, 1)
        self.assertEqual(patient1.name, "Alice")
        self.assertEqual(patient1.status, "waiting")

        patient2 = services.add_patient("Bob")
        self.assertEqual(patient2.token_number, 2)
        self.assertEqual(patient2.name, "Bob")

    def test_call_next(self):
        # Empty queue should return no patient
        result = services.call_next()
        self.assertIsNone(result["patient"])

        # Add some patients
        p1 = services.add_patient("Alice")
        p2 = services.add_patient("Bob")

        # Call next should serve p1
        result = services.call_next()
        self.assertIsNotNone(result["patient"])
        self.assertEqual(result["patient"]["id"], p1.id)
        self.assertEqual(result["patient"]["status"], "in_progress")

        # Check current queue
        current = CurrentQueue.get_instance()
        self.assertEqual(current.current_token, 1)
        self.assertEqual(current.current_patient.id, p1.id)

        # Call next should serve p2 and mark p1 as completed
        result = services.call_next()
        self.assertIsNotNone(result["patient"])
        self.assertEqual(result["patient"]["id"], p2.id)
        p1.refresh_from_db()
        self.assertEqual(p1.status, "completed")

        # Call next when no more patients
        result = services.call_next()
        self.assertIsNone(result["patient"])
        p2.refresh_from_db()
        self.assertEqual(p2.status, "completed")
        current = CurrentQueue.get_instance()
        self.assertIsNone(current.current_patient)

    def test_cancel_patient(self):
        patient = services.add_patient("Alice")
        services.cancel_patient(patient.id)
        patient.refresh_from_db()
        self.assertEqual(patient.status, "cancelled")

        # Trying to cancel non-waiting patient raises ValueError
        services.call_next() # patient is now in progress (or wait, let's check: call_next will find a waiting patient, but Alice was cancelled, so no one is waiting)
        
        # Let's add and serve a patient
        patient2 = services.add_patient("Bob")
        services.call_next() # Bob is in_progress
        with self.assertRaises(ValueError):
            services.cancel_patient(patient2.id)

    def test_update_settings(self):
        services.update_settings(15)
        settings = QueueSettings.get_instance()
        self.assertEqual(settings.average_consultation_time, 15)

    def test_reset_queue(self):
        p = services.add_patient("Alice")
        services.call_next()
        current = CurrentQueue.get_instance()
        self.assertIsNotNone(current.current_patient)

        services.reset_queue()
        current.refresh_from_db()
        self.assertIsNone(current.current_patient)
        self.assertIsNone(current.current_token)

    def test_get_stats(self):
        services.add_patient("Alice")
        services.add_patient("Bob")
        stats = services.get_stats()
        self.assertEqual(stats["total_today"], 2)
        self.assertEqual(stats["current_queue_length"], 2)
        self.assertEqual(stats["completed_today"], 0)


class QueueApiTests(APITestCase):
    def setUp(self):
        self.list_url = reverse("patient-list-create")
        self.call_next_url = reverse("call-next")
        self.current_url = reverse("current-token")
        self.status_url = reverse("queue-status")
        self.settings_url = reverse("settings")
        self.reset_url = reverse("queue-reset")
        self.stats_url = reverse("queue-stats")
        self.seed_url = reverse("queue-seed")

    def test_patient_list_create_api(self):
        # GET empty queue
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

        # POST add patient
        response = self.client.post(self.list_url, {"name": "Jane Doe"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Jane Doe")
        self.assertEqual(response.data["token_number"], 1)

        # GET queue status should now contain 1 patient
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_patient_detail_api(self):
        p = services.add_patient("Charlie")
        detail_url = reverse("patient-detail", args=[p.id])

        # GET detail
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Charlie")

        # PATCH cancel patient
        response = self.client.patch(detail_url, {"status": "cancelled"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "cancelled")

        # DELETE patient
        response = self.client.delete(detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Patient.objects.filter(pk=p.id).exists())

    def test_call_next_api(self):
        services.add_patient("Dave")
        response = self.client.post(self.call_next_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["patient"]["name"], "Dave")

    def test_current_token_api(self):
        response = self.client.get(self.current_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("current_token", response.data)

    def test_queue_status_api(self):
        response = self.client.get(self.status_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("patients", response.data)

    def test_settings_api(self):
        # GET settings
        response = self.client.get(self.settings_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["average_consultation_time"], 8)

        # PATCH settings
        response = self.client.patch(self.settings_url, {"average_consultation_time": 12}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["average_consultation_time"], 12)

    def test_reset_queue_api(self):
        response = self.client.post(self.reset_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["message"], "Queue has been reset.")

    def test_queue_stats_api(self):
        # GET stats
        response = self.client.get(self.stats_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("hourly_data", response.data)

    def test_seed_queue_api(self):
        # POST seed
        response = self.client.post(self.seed_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["message"], "Demo data has been seeded.")
        self.assertEqual(response.data["queue"]["patients_today"], 8)
