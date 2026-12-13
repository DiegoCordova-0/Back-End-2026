import json
import os
import urllib.error
import urllib.request

from django.core.cache import cache
from django.db.models import Count
from rest_framework import permissions, routers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import AgendaEvent, Contacto, ContactoAnalisis
from .realtime import publish_agenda_event
from .serializers import ContactoSerializer


class GroqNotConfigured(Exception):
    pass


def _limpiar_json(texto):
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(texto)


def _analizar_groq(contacto):
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise GroqNotConfigured(
            "El análisis está desactivado porque falta configurar GROQ_API_KEY en el backend."
        )

    prompt = (
        "Analiza este contacto real de una agenda y responde exclusivamente JSON válido "
        'con las claves categoria, resumen y recomendacion. '
        'La categoria debe ser una de: completo, digital, presencial, basico. '
        f'Datos: nombre={contacto.nombre}; telefono={contacto.telefono or ""}; '
        f'correo={contacto.correo or ""}; direccion={contacto.direccion or ""}. '
        "resumen y recomendacion deben tener máximo 255 caracteres."
    )
    payload = json.dumps({
        "model": os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    request = urllib.request.Request(
        os.getenv("GROQ_API_URL", "https://api.groq.com/openai/v1/chat/completions"),
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "AgendaContactos/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = json.loads(response.read().decode("utf-8"))
    content = body["choices"][0]["message"]["content"]
    result = _limpiar_json(content)
    if not isinstance(result, dict):
        raise ValueError("La IA devolvió una respuesta JSON inválida.")
    categoria = result.get("categoria")
    resumen = result.get("resumen")
    recomendacion = result.get("recomendacion")
    if categoria not in {"completo", "digital", "presencial", "basico"}:
        raise ValueError("La IA devolvió una categoría inválida.")
    if not isinstance(resumen, str) or not isinstance(recomendacion, str):
        raise ValueError("La IA devolvió campos incompletos.")
    return {
        "categoria": categoria,
        "resumen": resumen[:255],
        "recomendacion": recomendacion[:255],
    }


class ContactoViewSet(viewsets.ModelViewSet):
    queryset = Contacto.objects.select_related('analisis')
    serializer_class = ContactoSerializer
    permission_classes = [permissions.IsAuthenticated]

    def record_event(self, action_name, contact):
        event = AgendaEvent.objects.create(
            user=self.request.user,
            action=action_name,
            contact_id=contact.id,
            contact_name=contact.nombre,
        )
        publish_agenda_event(event)

    def perform_create(self, serializer):
        contact = serializer.save()
        self.record_event('created', contact)

    def perform_update(self, serializer):
        contact = serializer.save()
        self.record_event('updated', contact)

    def perform_destroy(self, instance):
        contact_id = instance.id
        contact_name = instance.nombre
        instance.delete()
        event = AgendaEvent.objects.create(
            user=self.request.user,
            action='deleted',
            contact_id=contact_id,
            contact_name=contact_name,
        )
        publish_agenda_event(event)

    @action(detail=False, methods=['get'], url_path='eventos')
    def eventos(self, request):
        since_value = request.query_params.get('since', '0')
        try:
            since = int(since_value)
            if since < 0:
                raise ValueError
        except (TypeError, ValueError):
            return Response(
                {'detail': 'El parámetro since debe ser un entero no negativo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        events = list(
            AgendaEvent.objects.filter(user=request.user, id__gt=since)
            .order_by('-id')[:20]
        )
        return Response({
            'connected': True,
            'latest_id': events[0].id if events else since,
            'events': [
                {
                    'id': event.id,
                    'action': event.action,
                    'contact_id': event.contact_id,
                    'contact_name': event.contact_name,
                    'created_at': event.created_at,
                }
                for event in events
            ],
        })

    @action(detail=True, methods=['post'])
    def analizar(self, request, pk=None):
        contacto = self.get_object()
        limit_key = f"agenda-ai:{request.user.pk}:{contacto.pk}"
        if cache.get(limit_key, 0) >= 10:
            return Response(
                {"detail": "Límite de 10 análisis por hora para este contacto."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        try:
            resultado = _analizar_groq(contacto)
            proveedor = "groq"
        except GroqNotConfigured as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as error:
            return Response(
                {
                    "detail": "No fue posible procesar el contacto con la IA externa.",
                    "error": str(error),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        analysis, _ = ContactoAnalisis.objects.update_or_create(
            contacto=contacto,
            defaults={
                "categoria": resultado["categoria"],
                "resumen": resultado["resumen"],
                "recomendacion": resultado["recomendacion"],
                "proveedor": proveedor,
            },
        )
        cache.set(limit_key, cache.get(limit_key, 0) + 1, timeout=3600)
        event = AgendaEvent.objects.create(
            user=request.user,
            action='ai_analyzed',
            contact_id=contacto.id,
            contact_name=contacto.nombre,
        )
        publish_agenda_event(event)
        response_data = ContactoSerializer(contacto).data
        response_data.update({
            "contacto_id": contacto.pk,
            "categoria": analysis.categoria,
            "resumen": analysis.resumen,
            "recomendacion": analysis.recomendacion,
            "proveedor": analysis.proveedor,
            "creado_en": analysis.creado_en,
        })
        return Response(response_data)

    @action(detail=False, methods=['get'])
    def estadisticas(self, request):
        filtros = request.query_params.get("filtro", "todos")
        qs = Contacto.objects.all()
        if filtros == "con_correo":
            qs = qs.exclude(correo__isnull=True).exclude(correo="")
        elif filtros == "sin_correo":
            qs = qs.filter(correo__isnull=True) | qs.filter(correo="")

        total = qs.count()
        con_correo = qs.exclude(correo__isnull=True).exclude(correo="").count()
        sin_correo = total - con_correo
        con_direccion = qs.exclude(direccion__isnull=True).exclude(direccion="").count()
        sin_direccion = total - con_direccion
        categorias = {
            row["analisis__categoria"]: row["cantidad"]
            for row in qs.filter(analisis__isnull=False).values("analisis__categoria").annotate(
                cantidad=Count("id")
            )
        }
        return Response({
            "filtro": filtros,
            "total": total,
            "contactos_con_correo": con_correo,
            "contactos_sin_correo": sin_correo,
            "contactos_con_direccion": con_direccion,
            "contactos_sin_direccion": sin_direccion,
            "categorias": categorias,
        })


router = routers.DefaultRouter()
router.register(r'contactos', ContactoViewSet)