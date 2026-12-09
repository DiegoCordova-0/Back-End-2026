from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('Agenda', '0002_alter_contacto_correo_alter_contacto_telefono'),
    ]

    operations = [
        migrations.CreateModel(
            name='ContactoAnalisis',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('categoria', models.CharField(max_length=32)),
                ('resumen', models.CharField(max_length=255)),
                ('recomendacion', models.CharField(max_length=255)),
                ('proveedor', models.CharField(max_length=32)),
                ('creado_en', models.DateTimeField(auto_now=True)),
                ('contacto', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='analisis', to='Agenda.contacto')),
            ],
        ),
    ]
