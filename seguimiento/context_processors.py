from django.utils import timezone
from .models import Justificativo, Prestamo, Autorizacion
from .pilot_models import latest_authorization_pks
from .roles import ROL_ADMIN, ROL_ENTRENADOR, get_user_role


def sidebar_counts(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    current = request.resolver_match.url_name if request.resolver_match else ''
    labels = {
        'pista': 'Asistencia en cancha', 'jugadores': 'Plantel de jugadores',
        'importar_plantel': 'Importar plantel', 'historial': 'Evolución del jugador',
        'evaluaciones': 'Evaluaciones técnicas', 'calendario': 'Calendario',
        'inventario': 'Inventario y equipamiento', 'reportes': 'Reportes',
        'auditoria': 'Auditoría', 'autorizaciones': 'Autorizaciones',
        'justificativos': 'Justificativos', 'rutinas': 'Rutinas',
    }
    breadcrumb = labels.get(current, 'Gestión')
    if not user.is_staff:
        return {'breadcrumb': breadcrumb}
    role = getattr(request, '_user_role', None) or get_user_role(user)
    sensitive = role in (ROL_ADMIN, ROL_ENTRENADOR)
    cached = getattr(request, '_nav_counts', None)
    if cached is not None:
        nav_pending_docs = cached['nav_pending_docs']
        nav_pending_auth = cached['nav_pending_auth']
        nav_active_loans = cached['nav_active_loans']
    else:
        nav_pending_docs = Justificativo.objects.filter(estado='pendiente').count() if sensitive else 0
        if sensitive:
            auth_pks = latest_authorization_pks()
            nav_pending_auth = Autorizacion.objects.filter(pk__in=auth_pks, estado='pendiente').count() if auth_pks else 0
        else:
            nav_pending_auth = 0
        nav_active_loans = Prestamo.objects.filter(devuelto__isnull=True).count()
    return {
        'breadcrumb': breadcrumb,
        'nav_pending_docs': nav_pending_docs,
        'nav_pending_auth': nav_pending_auth,
        'nav_active_loans': nav_active_loans,
        'nav_today': timezone.localdate(),
        'nav_user_role': role,
        'nav_can_sensitive': sensitive,
        'nav_is_admin': role == ROL_ADMIN,
    }
