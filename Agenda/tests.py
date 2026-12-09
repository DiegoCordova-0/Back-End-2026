import os

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Contacto


class AgendaAdvancedFeaturesTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="agenda_test", password="clave-segura")
        self.client.force_authenticate(self.user)
        self.contacto = Contacto.objects.create(
            nombre="Ana Prueba",
            telefono="+56 9 1111 2222",
            correo="ana@example.com",
            direccion="Santiago",
        )
        os.environ.pop("GROQ_API_KEY", None)

    def test_analisis_real_crea_resultado_vinculado(self):
        response = self.client.post(f"/api/contactos/{self.contacto.pk}/analizar/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["contacto_id"], self.contacto.pk)
        self.assertIn(response.data["categoria"], {"completo", "digital", "presencial", "basico"})
        self.assertEqual(response.data["proveedor"], "local-fallback")
        self.assertTrue(hasattr(self.contacto, "analisis"))

    def test_analisis_contacto_inexistente_devuelve_error(self):
        response = self.client.post("/api/contactos/999999/analizar/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_estadisticas_devuelven_datos_reales(self):
        response = self.client.get("/api/contactos/estadisticas/?filtro=todos")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["contactos_con_correo"], 1)
