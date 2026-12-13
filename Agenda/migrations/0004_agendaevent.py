import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('Agenda', '0003_contactoanalisis'),
    ]

    operations = [
        migrations.CreateModel(
            name='AgendaEvent',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                (
                    'action',
                    models.CharField(
                        choices=[
                            ('created', 'Creado'),
                            ('updated', 'Actualizado'),
                            ('deleted', 'Eliminado'),
                            ('ai_analyzed', 'Analizado con IA'),
                        ],
                        max_length=16,
                    ),
                ),
                ('contact_id', models.IntegerField(blank=True, null=True)),
                ('contact_name', models.CharField(blank=True, default='', max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                (
                    'user',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='agenda_events',
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                'ordering': ['-created_at', '-id'],
            },
        ),
    ]
