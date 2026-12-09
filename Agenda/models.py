from django.db import models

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