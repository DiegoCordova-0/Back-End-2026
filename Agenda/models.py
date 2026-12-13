from django.db import models
from django.conf import settings

# Create your models here.
class Contacto(models.Model):
    nombre = models.CharField(max_length=64)
    telefono = models.CharField(max_length=20, default='+56 9 ')
    correo = models.EmailField(max_length=128, blank=True, null=True)
    direccion = models.CharField(max_length=128, blank=True, null=True)


class ContactoAnalisis(models.Model):
    contacto = models.OneToOneField(
        Contacto,
        on_delete=models.CASCADE,
        related_name='analisis',
    )
    categoria = models.CharField(max_length=32)
    resumen = models.CharField(max_length=255)
    recomendacion = models.CharField(max_length=255)
    proveedor = models.CharField(max_length=32)
    creado_en = models.DateTimeField(auto_now=True)


class AgendaEvent(models.Model):
    ACTION_CHOICES = [
        ('created', 'Creado'),
        ('updated', 'Actualizado'),
        ('deleted', 'Eliminado'),
        ('ai_analyzed', 'Analizado con IA'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='agenda_events',
    )
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    contact_id = models.IntegerField(blank=True, null=True)
    contact_name = models.CharField(max_length=64, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']