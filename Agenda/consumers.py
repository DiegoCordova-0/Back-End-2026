import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken


class AgendaEventsConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user_group = None
        self.auth_timeout_task = asyncio.create_task(self.close_if_unauthenticated())
        await self.accept()

    async def receive_json(self, content, **kwargs):
        if self.user_group or content.get('type') != 'authenticate':
            await self.close(code=4401)
            return

        try:
            user_id = await self.get_active_user_id(content.get('access', ''))
        except (TokenError, TypeError, ValueError):
            user_id = None

        if user_id is None:
            await self.close(code=4401)
            return

        self.user_group = f'agenda_user_{user_id}'
        self.auth_timeout_task.cancel()
        await self.channel_layer.group_add(self.user_group, self.channel_name)
        await self.send_json({'type': 'connected'})

    async def disconnect(self, close_code):
        if self.auth_timeout_task:
            self.auth_timeout_task.cancel()
        if self.user_group:
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

    async def agenda_event(self, message):
        await self.send_json({
            'type': 'event',
            'event': message['event'],
        })

    async def close_if_unauthenticated(self):
        await asyncio.sleep(5)
        if self.user_group is None:
            await self.close(code=4401)

    @database_sync_to_async
    def get_active_user_id(self, token):
        access_token = AccessToken(token)
        user_id = access_token.get('user_id')
        if user_id is None:
            return None
        return get_user_model().objects.filter(
            pk=user_id,
            is_active=True,
        ).values_list('pk', flat=True).first()
