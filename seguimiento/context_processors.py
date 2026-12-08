from django.utils import timezone
from .models import Justificativo, Prestamo, Autorizacion
from .pilot_models import latest_authorization_pks
from .roles import get_user_role, can_manage_sensitive, is_club_admin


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
    sensitive = can_manage_sensitive(user)
    return {
        'breadcrumb': breadcrumb,
        'nav_pending_docs': Justificativo.objects.filter(estado='pendiente').count() if sensitive else 0,
        'nav_pending_auth': Autorizacion.objects.filter(pk__in=latest_authorization_pks(), estado='pendiente').count() if sensitive else 0,
        'nav_active_loans': Prestamo.objects.filter(devuelto__isnull=True).count(),
        'nav_today': timezone.localdate(),
        'nav_user_role': get_user_role(user),
        'nav_can_sensitive': sensitive,
        'nav_is_admin': is_club_admin(user),
    }
