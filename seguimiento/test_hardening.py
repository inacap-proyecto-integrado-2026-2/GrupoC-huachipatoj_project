import json
import tempfile
from datetime import date
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, SimpleTestCase
from django.utils import timezone
from .models import Jugador, Autorizacion, Auditoria, ClaseEntrenamiento, VinculoApoderado
from .roles import assign_staff_role, ROL_ENTRENADOR
from .sqlite_config import configure_sqlite


class HardeningTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user('coach', is_staff=True)
        assign_staff_role(self.coach, ROL_ENTRENADOR)
        self.player = Jugador.objects.create(rut='12.345.678-5', nombre_completo='Menor',
            fecha_nacimiento=date(timezone.localdate().year - 10, 1, 1), contacto_emergencia='123')
        self.session = ClaseEntrenamiento.objects.create()
        self.client.force_login(self.coach)

    def test_minor_blocked_until_latest_consent_valid_and_revocation_blocks(self):
        payload = dict(jugador=self.player.pk, sesion=self.session.pk, asistencia='P',
                       nota_frenado=5, nota_pase=5, nota_tiro=5)
        def post():
            return self.client.post('/evaluaciones/guardar/', json.dumps(payload), content_type='application/json')
        self.assertFalse(self.player.activo)
        self.assertEqual(post().status_code, 409)
        values = dict(jugador=self.player, apoderado='Tutor', responsable='Coach',
                      fecha=timezone.localdate(), archivo='consentimiento.pdf')
        Autorizacion.objects.create(**values, estado='vigente')
        self.assertTrue(self.player.activo)
        self.assertEqual(post().status_code, 200)
        Autorizacion.objects.create(**values, estado='revocada')
        self.assertFalse(self.player.activo)
        self.assertEqual(post().status_code, 409)

    def test_staff_without_explicit_role_denied(self):
        self.coach.groups.clear()
        for url in ['/', '/pista/', '/jugadores/', '/inventario/']:
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_guardian_scoped_portal(self):
        tutor = User.objects.create_user('tutor')
        VinculoApoderado.objects.create(usuario=tutor, jugador=self.player)
        self.client.force_login(tutor)
        self.assertContains(self.client.get('/'), 'Menor')
        self.assertEqual(self.client.get('/?jugador=999').status_code, 404)
        self.assertEqual(self.client.get('/jugadores/').status_code, 403)
        VinculoApoderado.objects.update(activo=False)
        self.assertEqual(self.client.get(f'/?jugador={self.player.pk}').status_code, 404)

    def test_evidence_admin_read_only_even_superuser(self):
        self.coach.is_superuser = True
        request = RequestFactory().get('/admin/')
        request.user = self.coach
        for model in (Auditoria, Autorizacion):
            obj = admin.site._registry[model]
            self.assertFalse(obj.has_change_permission(request))
            self.assertFalse(obj.has_delete_permission(request))
            self.assertFalse(obj.has_add_permission(request))

    def test_admin_creates_guardian_without_changing_other_accounts(self):
        from .roles import ROL_ADMIN
        assign_staff_role(self.coach, ROL_ADMIN)
        response = self.client.post(f'/jugadores/{self.player.pk}/apoderado/', {
            'nuevo_usuario': 'tutor.nuevo', 'nombre': 'Tutor de prueba', 'activo': 'on'})
        self.assertEqual(response.status_code, 302)
        tutor = User.objects.get(username='tutor.nuevo')
        self.assertFalse(tutor.is_staff)
        self.assertTrue(VinculoApoderado.objects.filter(usuario=tutor, jugador=self.player, activo=True).exists())
        self.assertContains(self.client.get('/jugadores/'), 'Apoderado vinculado')
        self.client.post(f'/jugadores/{self.player.pk}/apoderado/', {'usuario': tutor.pk})
        self.assertFalse(VinculoApoderado.objects.get(usuario=tutor).activo)

    def test_extreme_path_ids_are_404_not_500(self):
        for route in ('jugadores', 'clases', 'autorizaciones'):
            self.assertEqual(self.client.get(f'/{route}/{"9" * 100}/editar/').status_code, 404)

    def test_new_read_routes_and_guardian_link_role(self):
        self.assertContains(self.client.get('/evaluaciones/'), 'Menor')
        self.assertEqual(self.client.get(f'/jugadores/{self.player.pk}/apoderado/').status_code, 403)

    def test_private_storage_edit_and_admin_never_call_public_url(self):
        from unittest.mock import patch
        from .models import Evaluacion, Justificativo
        from .storage import SupabaseStorage
        aut = Autorizacion.objects.create(
            jugador=self.player, apoderado='Tutor', responsable='Coach',
            fecha=timezone.localdate(), estado='pendiente', archivo='justificativos/aut-privada.jpg',
        )
        ev = Evaluacion.objects.create(jugador=self.player, clase=self.session, asistencia='A')
        doc = Justificativo.objects.create(evaluacion=ev, motivo='Control', archivo='justificativos/doc-privado.jpg')
        su = User.objects.create_superuser('su_audit', 'su@example.com', 'ClaveSegura123!')
        private_storage = SupabaseStorage('https://example.invalid', 'test-key', 'test-bucket')

        with patch.object(Autorizacion._meta.get_field('archivo'), 'storage', private_storage), \
             patch.object(Justificativo._meta.get_field('archivo'), 'storage', private_storage):
            res_get = self.client.get(f'/autorizaciones/{aut.pk}/editar/')
            self.assertEqual(res_get.status_code, 200)
            res_post = self.client.post(f'/autorizaciones/{aut.pk}/editar/', {
                'jugador': self.player.pk, 'apoderado': 'Tutor', 'responsable': 'Coach',
                'fecha': timezone.localdate().isoformat(), 'estado': 'vigente',
            })
            self.assertEqual(res_post.status_code, 302)
            latest = Autorizacion.objects.filter(jugador=self.player).order_by('-pk').first()
            self.assertEqual(latest.estado, 'vigente')
            self.assertEqual(latest.archivo.name, 'justificativos/aut-privada.jpg')

            self.client.force_login(su)
            self.assertEqual(self.client.get(f'/admin/seguimiento/autorizacion/{aut.pk}/change/').status_code, 200)
            self.assertEqual(self.client.get(f'/admin/seguimiento/justificativo/{doc.pk}/change/').status_code, 200)

    def test_audit_log_renders_when_entry_user_deleted(self):
        temp_user = User.objects.create_user('demo.eliminado', is_staff=True)
        Auditoria.objects.create(usuario=temp_user, actor='demo.eliminado', accion='Acción previa a eliminación')
        Auditoria.objects.create(usuario=None, actor='', accion='Acción de sistema sin usuario')
        temp_user.delete()
        resp = self.client.get('/auditoria/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'demo.eliminado')
        self.assertContains(resp, 'Sistema')

    def test_inventory_stock_detail_concurrent_loans_and_overdue_alert(self):
        from datetime import timedelta
        from .models import Equipo, Prestamo
        p2 = Jugador.objects.create(
            rut='11.111.112-K', nombre_completo='Segundo Jugador', categoria='ESC',
            fecha_nacimiento=date(2000, 5, 1), contacto_emergencia='999',
        )
        res = self.client.post('/inventario/nuevo/', {
            'codigo': 'PEL-10', 'nombre': 'Pelotas oficiales',
            'detalle': 'Color rojo · Marca Reno', 'cantidad_total': 10, 'estado': 'bueno',
        })
        self.assertEqual(res.status_code, 302)
        eq = Equipo.objects.get(codigo='PEL-10')
        self.assertEqual(eq.cantidad_total, 10)
        self.assertEqual(eq.detalle, 'Color rojo · Marca Reno')

        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        url_loan = f'/inventario/{eq.pk}/prestar/'
        self.assertEqual(self.client.post(url_loan, {'jugador': self.player.pk, 'cantidad': 4, 'fecha_limite': yesterday}).status_code, 302)
        self.assertEqual(self.client.post(url_loan, {'jugador': p2.pk, 'cantidad': 6, 'fecha_limite': tomorrow}).status_code, 302)
        self.assertEqual(eq.cantidad_disponible, 0)
        # Stock agotado rechaza préstamo adicional
        self.assertEqual(self.client.post(url_loan, {'jugador': p2.pk, 'cantidad': 1}).status_code, 200)
        self.assertEqual(Prestamo.objects.filter(equipo=eq, devuelto__isnull=True).count(), 2)
        # No permite bajar stock total debajo de las unidades prestadas
        self.assertEqual(self.client.post(f'/inventario/{eq.pk}/editar/', {
            'codigo': 'PEL-10', 'nombre': 'Pelotas oficiales',
            'detalle': 'Color rojo', 'cantidad_total': 5, 'estado': 'bueno',
        }).status_code, 200)

        inv_resp = self.client.get('/inventario/')
        self.assertContains(inv_resp, 'Devoluciones vencidas (1)')
        self.assertContains(inv_resp, 'Color rojo · Marca Reno')
        self.assertContains(inv_resp, '0 / 10 disponibles')
        self.assertEqual(self.client.get('/inventario/?vencidos=1').context['result_count'], 1)
        dash_resp = self.client.get('/')
        self.assertContains(dash_resp, 'kpi-card-danger')
        self.assertContains(dash_resp, '1 vencido')

        # Devolver solo el préstamo vencido libera sus 4 unidades
        overdue_loan = Prestamo.objects.get(equipo=eq, jugador=self.player)
        self.assertEqual(self.client.post(f'/prestamos/{overdue_loan.pk}/devolver/').status_code, 302)
        self.assertEqual(eq.cantidad_disponible, 4)
        self.assertEqual(self.client.get('/inventario/?vencidos=1').context['result_count'], 0)

    def test_group_routine_assignment_multiple_players_and_session_attendees(self):
        from .models import Evaluacion, Rutina
        p2 = Jugador.objects.create(
            rut='11.111.112-K', nombre_completo='Jugadora Escuelita', categoria='ESC',
            fecha_nacimiento=date(2016, 4, 10), contacto_emergencia='999',
        )
        Evaluacion.objects.create(jugador=self.player, clase=self.session, asistencia='P')
        Evaluacion.objects.create(jugador=p2, clase=self.session, asistencia='T')
        get_resp = self.client.get('/rutinas/nueva/')
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'routine-sessions-data')

        # Sin deportistas seleccionados muestra error
        bad = self.client.post('/rutinas/nueva/', {
            'titulo': 'Sin destinatario', 'objetivo': 'Test', 'ejercicios': '3x10', 'fecha': '2026-12-10',
        })
        self.assertEqual(bad.status_code, 200)
        self.assertEqual(Rutina.objects.count(), 0)

        # Asignación grupal simultánea a 2 jugadores
        ok = self.client.post('/rutinas/nueva/', {
            'jugadores': [self.player.pk, p2.pk],
            'titulo': 'Circuito grupal de frenado',
            'objetivo': 'Mejorar frenado lateral',
            'ejercicios': '3 series x 6 frenados por lado',
            'fecha': '2026-12-10',
        })
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(Rutina.objects.filter(titulo='Circuito grupal de frenado').count(), 2)

    def test_authenticated_html_sets_no_store_cache_headers(self):
        for url in ['/', '/inventario/', '/rutinas/']:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            cc = resp.get('Cache-Control', '')
            self.assertIn('no-store', cc)
            self.assertIn('no-cache', cc)


class SQLiteWALTests(SimpleTestCase):
    def test_file_connection_wal_and_normal(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            raw = sqlite3.connect(folder + '/test.sqlite3')
            class Connection:
                vendor = 'sqlite'
                settings_dict = {'NAME': folder + '/test.sqlite3'}
                def cursor(self):
                    from contextlib import closing
                    return closing(raw.cursor())
            try:
                configure_sqlite(None, Connection())
                self.assertEqual(raw.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
                self.assertEqual(raw.execute('PRAGMA synchronous').fetchone()[0], 1)
            finally:
                raw.close()
