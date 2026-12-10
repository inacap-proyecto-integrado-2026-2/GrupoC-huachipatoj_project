from django.urls import path, register_converter
from .converters import PrimaryKeyConverter
from . import pilot_views as v
from . import planning_views as plan
from . import guardian_views
from . import import_views

register_converter(PrimaryKeyConverter, 'pk')

urlpatterns = [
    path('jugadores/importar/', import_views.import_players, name='importar_plantel'),
    path('jugadores/plantilla/<str:formato>/', import_views.template_download, name='plantilla_plantel'),
    path('jugadores/<pk:pk>/apoderado/', guardian_views.guardian_link, name='vincular_apoderado'),
    path('manifest.webmanifest', v.manifest_json, name='manifest'),
    path('calendario/', plan.schedule, name='calendario'),
    path('clases/nueva/', plan.session_edit, name='programar_clase'),
    path('clases/<pk:pk>/editar/', plan.session_edit, name='editar_clase'),
    path('clases/<pk:pk>/eliminar/', plan.session_delete, name='eliminar_clase'),
    path('clases/<pk:pk>/realizar/', plan.session_mark_realized, name='realizar_clase'),
    path('clases/<pk:pk>/convocar/', plan.session_add_player, name='convocar_jugador_clase'),
    path('evaluaciones/<pk:pk>/observacion/', plan.observation, name='observacion'),
    path('reportes/', plan.reports, name='reportes'),
    path('autorizaciones/', plan.authorizations, name='autorizaciones'),
    path('autorizaciones/nueva/', plan.authorization_edit, name='nueva_autorizacion'),
    path('autorizaciones/<pk:pk>/editar/', plan.authorization_edit, name='editar_autorizacion'),
    path('autorizaciones/<pk:pk>/archivo/', plan.authorization_file, name='archivo_autorizacion'),
    path('', v.home, name='panel_entrenador'),
    path('pista/', v.pista, name='pista'),
    path('evaluaciones/', v.evaluations, name='evaluaciones'),
    path('registro/', v.registration_closed, name='crear_cuenta'),
    path('sesiones/nueva/', v.new_session, name='nueva_sesion'),
    path('evaluaciones/guardar/', v.save_score, name='guardar_evaluacion'),
    path('jugadores/', v.players, name='jugadores'),
    path('jugadores/exportar/', v.export_players_csv, name='exportar_jugadores'),
    path('agregar/', v.player_edit, name='agregar_jugador'),
    path('jugadores/<pk:pk>/editar/', v.player_edit, name='editar_jugador'),
    path('jugadores/<pk:pk>/acceso/', v.player_access, name='acceso_jugador'),
    path('jugadores/<pk:pk>/', v.history, name='historial'),
    path('justificativos/', v.documents, name='justificativos'),
    path('justificativos/nuevo/', v.document_add, name='nuevo_justificativo'),
    path('justificativos/<pk:pk>/archivo/', v.document_file, name='archivo_justificativo'),
    path('justificativos/<pk:pk>/revisar/', v.document_review, name='revisar_justificativo'),
    path('mi-justificativo/', v.student_document_add, name='mi_justificativo'),
    path('inventario/', v.inventory, name='inventario'),
    path('inventario/nuevo/', v.equipment_edit, name='nuevo_equipo'),
    path('inventario/<pk:pk>/editar/', v.equipment_edit, name='editar_equipo'),
    path('inventario/<pk:pk>/prestar/', v.loan, name='prestar'),
    path('prestamos/<pk:pk>/devolver/', v.return_loan, name='devolver'),
    path('rutinas/', v.routines, name='rutinas'),
    path('rutinas/nueva/', v.routine_edit, name='nueva_rutina'),
    path('rutinas/<pk:pk>/editar/', v.routine_edit, name='editar_rutina'),
    path('rutinas/<pk:pk>/completar/', v.student_complete_routine, name='completar_rutina'),
    path('auditoria/', v.audit_log, name='auditoria'),
    path('equipo-tecnico/', v.staff_list, name='equipo_tecnico'),
    path('cuentas/<pk:pk>/eliminar/', v.account_delete, name='eliminar_cuenta'),
    path('equipo-tecnico/<pk:pk>/gestionar/', v.staff_manage, name='gestionar_equipo_tecnico'),
]
