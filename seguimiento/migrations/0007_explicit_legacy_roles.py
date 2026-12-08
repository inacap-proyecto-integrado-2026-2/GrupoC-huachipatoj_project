from django.db import migrations


def assign_legacy_roles(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Group = apps.get_model('auth', 'Group')
    alias = schema_editor.connection.alias
    group, _ = Group.objects.using(alias).get_or_create(name='Entrenador')
    for user in User.objects.using(alias).filter(is_staff=True, is_superuser=False):
        if not user.groups.filter(name__in=['Administrador', 'Entrenador', 'Asistente']).exists():
            user.groups.add(group)


class Migration(migrations.Migration):
    dependencies = [('seguimiento', '0006_auditoria_actor_auditoria_huella_auditoria_ip_and_more')]
    operations = [migrations.RunPython(assign_legacy_roles, migrations.RunPython.noop)]
