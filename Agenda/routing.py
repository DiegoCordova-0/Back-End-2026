from django.urls import path

from .consumers import AgendaEventsConsumer


websocket_urlpatterns = [
    path('ws/agenda/', AgendaEventsConsumer.as_asgi()),
]
