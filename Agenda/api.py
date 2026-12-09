import json
import os
import urllib.error
import urllib.request

from django.core.cache import cache
from django.db.models import Count
from rest_framework import permissions, routers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Contacto, ContactoAnalisis
from .serializers import ContactoSerializer


def _limpiar_json(texto):
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(texto)


def _analizar_local(contacto):
    if contacto.correo and contacto.direccion:
        categoria = "completo"
        resumen = "El contacto tiene correo y dirección disponibles."
        recomendacion = "Mantener el registro actualizado y usarlo para comunicaciones programadas."
    elif contacto.correo:
        categoria = "digital"
        resumen = "El contacto tiene correo, pero no dirección registrada."
        recomendacion = "Completar la dirección para mejorar la segmentación presencial."
    elif contacto.direccion:
        categoria = "presencial"
        resumen = "El contacto tiene dirección, pero no correo registrado."
        recomendacion = "Agregar un correo para habilitar seguimiento digital."
    else:
        categoria = "basico"
        resumen = "El contacto solo dispone de datos mínimos."
        recomendacion = "Completar correo y dirección antes de organizar el seguimiento."
    return {
        "categoria": categoria,
        "resumen": resumen,
        "recomendacion": recomendacion,
    }


def _analizar_groq(contacto):
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None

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
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = json.loads(response.read().decode("utf-8"))
    content = body["choices"][0]["message"]["content"]
    result = _limpiar_json(content)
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
    queryset = Contacto.objects.all()
    serializer_class = ContactoSerializer
    permission_classes = [permissions.IsAuthenticated]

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
            if resultado is None:
                resultado = _analizar_local(contacto)
                proveedor = "local-fallback"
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
        return Response({
            "contacto_id": contacto.pk,
            "categoria": analysis.categoria,
            "resumen": analysis.resumen,
            "recomendacion": analysis.recomendacion,
            "proveedor": analysis.proveedor,
            "creado_en": analysis.creado_en,
        })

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