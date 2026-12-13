from django.db import migrations


LEGACY_AI_COLUMNS = (
    'ai_category',
    'ai_summary',
    'ai_recommendation',
    'ai_provider',
)


def set_legacy_ai_defaults(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'postgresql':
        return

    table_name = 'Agenda_contacto'
    with connection.cursor() as cursor:
        columns = {
            column.name
            for column in connection.introspection.get_table_description(
                cursor,
                table_name,
            )
        }

    quoted_table = schema_editor.quote_name(table_name)
    for column_name in LEGACY_AI_COLUMNS:
        if column_name not in columns:
            continue
        quoted_column = schema_editor.quote_name(column_name)
        schema_editor.execute(
            f"ALTER TABLE {quoted_table} "
            f"ALTER COLUMN {quoted_column} SET DEFAULT ''"
        )


def remove_legacy_ai_defaults(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'postgresql':
        return

    table_name = 'Agenda_contacto'
    with connection.cursor() as cursor:
        columns = {
            column.name
            for column in connection.introspection.get_table_description(
                cursor,
                table_name,
            )
        }

    quoted_table = schema_editor.quote_name(table_name)
    for column_name in LEGACY_AI_COLUMNS:
        if column_name not in columns:
            continue
        quoted_column = schema_editor.quote_name(column_name)
        schema_editor.execute(
            f"ALTER TABLE {quoted_table} "
            f"ALTER COLUMN {quoted_column} DROP DEFAULT"
        )


class Migration(migrations.Migration):

    dependencies = [
        ('Agenda', '0004_agendaevent'),
    ]

    operations = [
        migrations.RunPython(
            set_legacy_ai_defaults,
            reverse_code=remove_legacy_ai_defaults,
        ),
    ]
