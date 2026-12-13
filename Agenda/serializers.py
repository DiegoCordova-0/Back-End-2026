from rest_framework import serializers

from .models import Contacto

class ContactoSerializer(serializers.ModelSerializer):
    ai_category = serializers.SerializerMethodField()
    ai_summary = serializers.SerializerMethodField()
    ai_recommendation = serializers.SerializerMethodField()
    ai_provider = serializers.SerializerMethodField()
    ai_updated_at = serializers.SerializerMethodField()

    class Meta:
        model = Contacto
        fields = [
            'id',
            'nombre',
            'telefono',
            'correo',
            'direccion',
            'ai_category',
            'ai_summary',
            'ai_recommendation',
            'ai_provider',
            'ai_updated_at',
        ]

    def get_ai_category(self, obj):
        return getattr(getattr(obj, 'analisis', None), 'categoria', '')

    def get_ai_summary(self, obj):
        return getattr(getattr(obj, 'analisis', None), 'resumen', '')

    def get_ai_recommendation(self, obj):
        return getattr(getattr(obj, 'analisis', None), 'recomendacion', '')

    def get_ai_provider(self, obj):
        return getattr(getattr(obj, 'analisis', None), 'proveedor', '')

    def get_ai_updated_at(self, obj):
        return getattr(getattr(obj, 'analisis', None), 'creado_en', None)