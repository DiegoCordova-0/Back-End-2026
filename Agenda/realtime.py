from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def publish_agenda_event(event):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f'agenda_user_{event.user_id}',
        {
            'type': 'agenda.event',
            'event': {
                'id': event.id,
                'action': event.action,
                'contact_id': event.contact_id,
                'contact_name': event.contact_name,
                'created_at': event.created_at.isoformat(),
            },
        },
    )
