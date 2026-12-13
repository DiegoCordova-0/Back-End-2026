import json
import os
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TransactionTestCase
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from asgiref.sync import sync_to_async
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .api import _analizar_groq
from .models import AgendaEvent, Contacto, ContactoAnalisis
from mi_proyecto.asgi import application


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

    def test_analisis_sin_clave_devuelve_servicio_no_disponible(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            response = self.client.post(
                f"/api/contactos/{self.contacto.pk}/analizar/"
            )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("GROQ_API_KEY", response.data["detail"])
        self.assertFalse(ContactoAnalisis.objects.filter(contacto=self.contacto).exists())

    @patch("Agenda.api.urllib.request.urlopen")
    def test_analisis_envia_user_agent_identificable_a_groq(self, urlopen):
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps({
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "categoria": "completo",
                        "resumen": "Perfil completo.",
                        "recomendacion": "Confirma una fecha de seguimiento.",
                    }),
                },
            }],
        }).encode("utf-8")

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            _analizar_groq(self.contacto)

        sent_request = urlopen.call_args.args[0]
        self.assertEqual(
            sent_request.get_header("User-agent"),
            "AgendaContactos/1.0",
        )

    @patch("Agenda.api.urllib.request.urlopen")
    def test_analisis_rechaza_json_que_no_es_un_objeto(self, urlopen):
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": "[]"}}],
        }).encode("utf-8")

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with self.assertRaisesRegex(ValueError, "JSON inválida"):
                _analizar_groq(self.contacto)

    @patch("Agenda.api._analizar_groq")
    def test_analisis_devuelve_campos_compatibles_con_el_cliente(self, analyze):
        analyze.return_value = {
            "categoria": "completo",
            "resumen": "El perfil tiene correo y dirección.",
            "recomendacion": "Confirma una fecha de seguimiento.",
        }

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            response = self.client.post(
                f"/api/contactos/{self.contacto.pk}/analizar/"
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["ai_category"], "completo")
        self.assertEqual(response.data["ai_summary"], "El perfil tiene correo y dirección.")
        self.assertEqual(
            response.data["ai_recommendation"],
            "Confirma una fecha de seguimiento.",
        )
        self.assertEqual(response.data["categoria"], "completo")
        self.assertEqual(response.data["contacto_id"], self.contacto.pk)
        self.assertTrue(
            AgendaEvent.objects.filter(
                user=self.user,
                action="ai_analyzed",
                contact_id=self.contacto.pk,
            ).exists()
        )

    def test_analisis_contacto_inexistente_devuelve_error(self):
        response = self.client.post("/api/contactos/999999/analizar/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_estadisticas_devuelven_datos_reales(self):
        response = self.client.get("/api/contactos/estadisticas/?filtro=todos")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["contactos_con_correo"], 1)

    def test_feed_de_eventos_se_actualiza_al_crear_contacto(self):
        response = self.client.post("/api/contactos/", {
            "nombre": "Nuevo contacto",
            "telefono": "+56 9 2222 3333",
        })

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        feed = self.client.get("/api/contactos/eventos/?since=0")
        self.assertEqual(feed.status_code, status.HTTP_200_OK)
        self.assertTrue(feed.data["connected"])
        self.assertEqual(feed.data["events"][0]["action"], "created")

    def test_feed_de_eventos_rechaza_since_invalido(self):
        response = self.client.get("/api/contactos/eventos/?since=abc")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("entero", response.data["detail"])

    def test_feed_de_eventos_es_privado_por_usuario(self):
        other_user = User.objects.create_user(
            username="agenda_other",
            password="otra-clave-segura",
        )
        AgendaEvent.objects.create(
            user=other_user,
            action="created",
            contact_id=987,
            contact_name="Contacto privado",
        )

        response = self.client.get("/api/contactos/eventos/?since=0")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(any(
            event["contact_name"] == "Contacto privado"
            for event in response.data["events"]
        ))


class AgendaWebsocketTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="socketuser",
            password="Socket-2026!",
        )
        self.other_user = User.objects.create_user(
            username="othersocketuser",
            password="Other-Socket-2026!",
        )

    async def test_authenticated_user_receives_only_owned_events(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        other_token = str(RefreshToken.for_user(self.other_user).access_token)
        headers = [(b"origin", b"http://localhost:5173")]
        communicator = WebsocketCommunicator(
            application,
            "/ws/agenda/",
            headers=headers,
        )
        other_communicator = WebsocketCommunicator(
            application,
            "/ws/agenda/",
            headers=headers,
        )

        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({"type": "authenticate", "access": token})
        self.assertEqual(
            await communicator.receive_json_from(),
            {"type": "connected"},
        )
        other_connected, _ = await other_communicator.connect()
        self.assertTrue(other_connected)
        await other_communicator.send_json_to({
            "type": "authenticate",
            "access": other_token,
        })
        self.assertEqual(
            await other_communicator.receive_json_from(),
            {"type": "connected"},
        )

        event = await sync_to_async(AgendaEvent.objects.create)(
            user=self.user,
            action="created",
            contact_id=12,
            contact_name="Contacto de prueba",
        )
        await get_channel_layer().group_send(
            f"agenda_user_{self.user.id}",
            {
                "type": "agenda.event",
                "event": {
                    "id": event.id,
                    "action": event.action,
                    "contact_id": event.contact_id,
                    "contact_name": event.contact_name,
                    "created_at": event.created_at.isoformat(),
                },
            },
        )

        message = await communicator.receive_json_from()
        self.assertEqual(message["type"], "event")
        self.assertEqual(message["event"]["contact_name"], "Contacto de prueba")
        self.assertTrue(await other_communicator.receive_nothing(timeout=0.1))
        await communicator.disconnect()
        await other_communicator.disconnect()

    async def test_websocket_rejects_invalid_access_token(self):
        communicator = WebsocketCommunicator(
            application,
            "/ws/agenda/",
            headers=[(b"origin", b"http://localhost:5173")],
        )

        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "type": "authenticate",
            "access": "invalid-token",
        })
        close_event = await communicator.receive_output()
        self.assertEqual(close_event["type"], "websocket.close")
        self.assertEqual(close_event["code"], 4401)
        await communicator.wait()
