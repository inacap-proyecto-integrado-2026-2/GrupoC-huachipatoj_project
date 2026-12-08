import csv
import io
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from .models import Jugador, ImportacionPlantel
from .roles import assign_staff_role, ROL_ENTRENADOR
from .plantel_import import COLUMNS
from .forms import calcular_dv


class ImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('importador', is_staff=True)
        assign_staff_role(self.user, ROL_ENTRENADOR)
        self.client.force_login(self.user)

    def row(self, number=12345678):
        return [str(number) + '-' + calcular_dv(str(number)), 'Jugador de prueba', 'S15',
                '2012-06-15', '912345678', 'Tutor', '11.111.111-1', 'tutor@example.com', '912345678', '']

    def upload(self, rows, update=False, excel=False):
        if excel:
            from openpyxl import Workbook
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(COLUMNS)
            for row in rows:
                sheet.append(row)
            out = io.BytesIO()
            workbook.save(out)
            workbook.close()
            upload = SimpleUploadedFile('plantel.xlsx', out.getvalue())
        else:
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerows([COLUMNS] + rows)
            upload = SimpleUploadedFile('plantel.csv', out.getvalue().encode('utf-8-sig'))
        return self.client.post('/jugadores/importar/', {'archivo': upload, 'actualizar': 'on' if update else ''})

    def confirm(self, token):
        return self.client.post('/jugadores/importar/', {'confirmar': str(token)})

    def test_70_players_preview_atomic_confirmation_and_replay(self):
        result = self.upload([self.row(12345678 + i) for i in range(70)])
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.context['errors'])
        self.assertEqual(Jugador.objects.count(), 0)
        token = result.context['token']
        self.assertEqual(self.confirm(token).status_code, 302)
        self.assertEqual(Jugador.objects.count(), 70)
        self.assertFalse(Jugador.objects.first().activo)
        self.confirm(token)
        self.assertEqual(Jugador.objects.count(), 70)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(ImportacionPlantel.objects.get().filas, [])

    def test_any_invalid_row_blocks_entire_batch(self):
        bad = self.row(12345679)
        bad[3] = '2099-01-01'
        result = self.upload([self.row(), bad, self.row()])
        self.assertEqual(len(result.context['errors']), 2)
        self.assertNotIn('token', result.context)
        self.assertFalse(Jugador.objects.exists())

    def test_xlsx_and_formula_rejection(self):
        result = self.upload([self.row()], excel=True)
        self.assertFalse(result.context['errors'])
        self.confirm(result.context['token'])
        self.assertEqual(Jugador.objects.count(), 1)
        row = self.row(12345679)
        row[1] = '=1+1'
        self.assertContains(self.upload([row], excel=True), 'no se admiten fórmulas')

    def test_conflict_after_preview_rolls_back(self):
        result = self.upload([self.row(), self.row(12345679)])
        from .forms import JugadorForm
        original_save = JugadorForm.save
        calls = []
        def save_then_fail(form, *args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise IntegrityError('conflict')
            return original_save(form, *args, **kwargs)
        with patch('seguimiento.forms.JugadorForm.save', new=save_then_fail):
            self.confirm(result.context['token'])
        self.assertEqual(Jugador.objects.count(), 0)
        self.assertFalse(ImportacionPlantel.objects.get().consumida)

    def test_update_requires_opt_in_and_detects_concurrent_edit(self):
        self.confirm(self.upload([self.row()]).context['token'])
        self.assertTrue(self.upload([self.row()]).context['errors'])
        changed = self.row()
        changed[1] = 'Nombre actualizado'
        result = self.upload([changed], update=True)
        player = Jugador.objects.get()
        player.observaciones = 'Cambio concurrente'
        player.save()
        self.confirm(result.context['token'])
        player.refresh_from_db()
        self.assertNotEqual(player.nombre_completo, 'Nombre actualizado')
        result = self.upload([changed], update=True)
        self.confirm(result.context['token'])
        player.refresh_from_db()
        self.assertEqual(player.nombre_completo, 'Nombre actualizado')

    def test_token_bound_to_actor_and_expiring(self):
        token = self.upload([self.row()]).context['token']
        another = User.objects.create_user('otro', is_staff=True)
        assign_staff_role(another, ROL_ENTRENADOR)
        self.client.force_login(another)
        self.confirm(token)
        self.assertFalse(Jugador.objects.exists())
        self.client.force_login(self.user)
        ImportacionPlantel.objects.update(creado=timezone.now() - timedelta(hours=1))
        self.confirm(token)
        self.assertFalse(Jugador.objects.exists())

    def test_roles_templates_and_malformed_files(self):
        for ext in ('csv', 'xlsx'):
            self.assertEqual(self.client.get(f'/jugadores/plantilla/{ext}/').status_code, 200)
        for name, data in [('bad.xlsx', b'not zip'), ('bad.csv', b'bad header'), ('bad.csv', b'\xff\xff')]:
            self.assertEqual(self.client.post('/jugadores/importar/', {'archivo': SimpleUploadedFile(name, data)}).status_code, 200)
        self.user.groups.clear()
        for route in ['/jugadores/importar/', '/jugadores/plantilla/csv/', '/jugadores/plantilla/xlsx/']:
            self.assertEqual(self.client.get(route).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get('/jugadores/importar/').status_code, 302)

    def test_import_post_requires_csrf(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post('/jugadores/importar/', {'confirmar': str(__import__('uuid').uuid4())}).status_code, 403)

    def test_limits_and_missing_guardian(self):
        row = self.row()
        row[5] = ''
        self.assertTrue(self.upload([row]).context['errors'])
        self.assertContains(self.upload([self.row()] * 201), 'Máximo 200 filas')
        response = self.client.post('/jugadores/importar/', {'archivo': SimpleUploadedFile('huge.csv', b'x' * (2 * 1024 * 1024 + 1))})
        self.assertContains(response, 'hasta 2 MB')
