from .filters import apply_filters
import csv
import hashlib
import ipaddress
import json
import secrets
from collections import defaultdict
from datetime import timedelta
from functools import wraps
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction, IntegrityError
from django.db.models import Count, Q, Prefetch, Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse, FileResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Jugador, ClaseEntrenamiento, Evaluacion, Justificativo, Equipo, Prestamo, Rutina, Auditoria, Autorizacion, VinculoApoderado
from .pilot_models import latest_authorization_pks
from .forms import JugadorForm
from .roles import (
    ROL_ADMIN,
    ROL_ENTRENADOR,
    ROL_ASISTENTE,
    STAFF_ROLES,
    VALID_STAFF_ROLE_CODES,
    assign_staff_role,
    can_manage_sensitive,
    get_user_role,
    role_required,
)

MAX_UPLOAD_BYTES = 4 * 1024 * 1024


def coach(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        role = get_user_role(request.user) if request.user.is_staff else None
        if not request.user.is_staff or role not in VALID_STAFF_ROLE_CODES:
            raise PermissionDenied
        request._user_role = role
        return view(request, *args, **kwargs)
    return wrapped


coach_titular = role_required(ROL_ADMIN, ROL_ENTRENADOR)
club_admin = role_required(ROL_ADMIN)


def log(request, text):
    actor = request.user.get_username()
    ip = _client_ip(request)
    stamp = timezone.now().isoformat()
    digest = hashlib.sha256(f'{stamp}|{actor}|{ip}|{text[:250]}'.encode()).hexdigest()
    Auditoria.objects.create(usuario=request.user, accion=text[:250], actor=actor, ip=ip, huella=digest)


def _private_file_response(request, file_field, prefix, pk, entity_label):
    """Sirve respaldos privados en descarga o vista previa inline sin caché."""
    inline = request.GET.get('ver') == '1'
    ext = file_field.name.rsplit('.', 1)[-1].lower()
    mime = 'application/pdf' if ext == 'pdf' else 'image/jpeg'
    action = 'Consultó' if inline else 'Descargó'
    log(request, f'{action} {entity_label} {pk}')
    response = FileResponse(
        file_field.open('rb'),
        as_attachment=not inline,
        filename=f'{prefix}-{pk}.{ext}',
        content_type=mime,
    )
    response['Cache-Control'] = 'private, no-store'
    return response


def _csv_safe(value):
    text = '' if value is None else str(value)
    if text and (text[0] in ('\t', '\r', '\n') or text.lstrip().startswith(('=', '+', '-', '@'))):
        return "'" + text
    return text


def _sha256_file(file_obj):
    if not file_obj:
        return ''
    hasher = hashlib.sha256()
    if hasattr(file_obj, 'seek'):
        file_obj.seek(0)
    if hasattr(file_obj, 'chunks'):
        for chunk in file_obj.chunks():
            hasher.update(chunk)
    else:
        hasher.update(file_obj.read())
    if hasattr(file_obj, 'seek'):
        file_obj.seek(0)
    return hasher.hexdigest()


def _client_ip(request):
    from django.conf import settings
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '') if settings.IS_VERCEL else ''
    candidate = forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', '').strip()
    if not candidate:
        return None
    try:
        ipaddress.ip_address(candidate)
        return candidate
    except ValueError:
        return None


def _skill_mean(rows, field):
    values = [
        getattr(e, field)
        for e in rows
        if e.clase.estado == 'realizada' and e.asistencia in ('P', 'T') and getattr(e, field) > 0
    ]
    return round(sum(values) / len(values), 1) if values else None


def _create_or_reset_player_account(player, *, reset=False):
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    raw_password = 'Cdh#' + ''.join(secrets.choice(alphabet) for _ in range(6))
    existing = User.objects.filter(username=player.rut).first()
    if existing:
        if existing.is_staff or existing.is_superuser or not reset:
            return existing, None, False
        existing.set_password(raw_password)
        if not existing.first_name and player.nombre_completo:
            existing.first_name = player.nombre_completo[:150]
        existing.save()
        return existing, raw_password, False
    user = User.objects.create_user(
        username=player.rut,
        password=raw_password,
        first_name=player.nombre_completo[:150],
        is_staff=False,
    )
    return user, raw_password, True


def _student_justificable_evaluaciones(player):
    if not player:
        return Evaluacion.objects.none()
    return (
        Evaluacion.objects.filter(jugador=player, asistencia__in=['A', 'T'])
        .exclude(justificativo__estado__in=['pendiente', 'aprobado'])
        .select_related('clase')
        .order_by('-clase__fecha', '-id')
    )


def _filtered_players(q, categoria):
    qs = Jugador.objects.prefetch_related(Prefetch('autorizacion_set', queryset=Autorizacion.objects.order_by('-creado', '-pk'), to_attr='consentimientos')).order_by('nombre_completo')
    if q:
        qs = qs.filter(Q(nombre_completo__icontains=q) | Q(rut__icontains=q) | Q(apoderado_nombre__icontains=q))
    if categoria:
        qs = qs.filter(categoria=categoria)
    return qs


def _latest_auth_map(players):
    auth_by_player = {}
    if not players:
        return auth_by_player
    for auth in Autorizacion.objects.filter(jugador__in=players).order_by('-creado', '-id'):
        if auth.jugador_id not in auth_by_player:
            auth_by_player[auth.jugador_id] = auth
    return auth_by_player


@coach
def pista(request):
    session_id = request.GET.get('sesion', '')
    if session_id and (not session_id.isascii() or not session_id.isdecimal()
                       or len(session_id) > 19 or not 0 < int(session_id) <= 9223372036854775807):
        return HttpResponse('Identificador de sesión inválido.', status=400)
    sessions = ClaseEntrenamiento.objects.exclude(estado='cancelada').order_by('-fecha', '-id')
    session = (
        get_object_or_404(ClaseEntrenamiento, pk=request.GET['sesion'])
        if request.GET.get('sesion')
        else (sessions.filter(fecha__lte=timezone.localdate()).first() or sessions.first())
    )
    players_qs = _filtered_players('', '')
    has_convocados = bool(session and session.convocados.exists())
    if session:
        if has_convocados:
            players_qs = players_qs.filter(Q(clases_convocadas=session) | Q(evaluacion__clase=session)).distinct()
        elif session.categoria:
            players_qs = players_qs.filter(Q(categoria=session.categoria) | Q(evaluacion__clase=session)).distinct()
    category = request.GET.get('categoria', '')
    if category:
        players_qs = players_qs.filter(categoria=category)
    player_list = list(players_qs)
    scores = {e.jugador_id: e for e in Evaluacion.objects.filter(clase=session)}
    auth_map = _latest_auth_map(player_list) if can_manage_sensitive(request.user) else {}
    filas = []
    for p in player_list:
        p.ultima_autorizacion = auth_map.get(p.pk)
        filas.append((p, scores.get(p.pk)))
    evaluadas = sum(1 for _, e in filas if e is not None)
    jugadores_para_sumar = (
        list(Jugador.objects.exclude(pk__in=[p.pk for p in player_list]).order_by('nombre_completo'))
        if session and session.estado != 'cancelada'
        else []
    )
    return render(
        request,
        'seguimiento/pista.html',
        {
            'sesiones': sessions,
            'sesion': session,
            'filas': filas,
            'evaluadas': evaluadas,
            'total_filas': len(filas),
            'categorias': Jugador.CATEGORIAS,
            'categoria': category,
            'has_convocados': has_convocados,
            'jugadores_para_sumar': jugadores_para_sumar,
            'bloqueada': bool(session and (session.estado != 'realizada' or session.fecha > timezone.localdate())),
            'puede_iniciar': bool(session and session.estado == 'programada' and session.fecha <= timezone.localdate()),
        },
    )


@login_required
def home(request):
    today = timezone.localdate()
    if not request.user.is_staff:
        from .guardian_views import portal_players, selected_player
        children = portal_players(request.user)
        player = selected_player(request, children)
        evals_asc = (
            list(Evaluacion.objects.filter(jugador=player).select_related('clase').order_by('clase__fecha', 'id'))
            if player
            else []
        )
        chart = [
            {
                'fecha': str(e.clase.fecha),
                'frenado': e.nota_frenado or None,
                'pase': e.nota_pase or None,
                'tiro': e.nota_tiro or None,
            }
            for e in evals_asc
            if e.asistencia in ('P', 'T') and e.clase.estado == 'realizada'
        ]
        valid_evals = [e for e in evals_asc if e.clase.estado == 'realizada']
        present_count = sum(1 for e in valid_evals if e.asistencia in ('P', 'T'))
        avg_skills = [v for v in (_skill_mean(valid_evals, 'nota_frenado'), _skill_mean(valid_evals, 'nota_pase'), _skill_mean(valid_evals, 'nota_tiro')) if v is not None]
        avg_general = round(sum(avg_skills) / len(avg_skills), 1) if avg_skills else None
        routines_list = list(Rutina.objects.filter(jugador=player).order_by('completada', '-fecha')) if player else []
        justificativos_list = (
            list(Justificativo.objects.filter(evaluacion__jugador=player).select_related('evaluacion__clase').order_by('-creado')[:10])
            if player
            else []
        )
        proximas_clases = (
            list(
                ClaseEntrenamiento.objects.filter(estado='programada', fecha__gte=today)
                .filter(
                    Q(convocados=player)
                    | (Q(convocados__isnull=True) & (Q(categoria=player.categoria) | Q(categoria='')))
                )
                .distinct()
                .order_by('fecha', 'hora', 'id')[:5]
            )
            if player
            else []
        )
        prestamos_activos = (
            list(Prestamo.objects.filter(jugador=player, devuelto__isnull=True).select_related('equipo').order_by('-fecha'))
            if player
            else []
        )
        autorizacion_actual = (
            Autorizacion.objects.filter(jugador=player).order_by('-creado', '-id').first()
            if player
            else None
        )
        return render(
            request,
            'seguimiento/student.html',
            {
                'player': player, 'portal_players': children, 'can_complete_routines': bool(player and player.rut == request.user.username),
                'evaluaciones': list(reversed(evals_asc)),
                'chart': chart,
                'rutinas': routines_list,
                'justificativos': justificativos_list,
                'proximas_clases': proximas_clases,
                'prestamos_activos': prestamos_activos,
                'autorizacion_actual': autorizacion_actual,
                'stat_presentes': present_count,
                'stat_evaluaciones': len(evals_asc),
                'stat_promedio': avg_general,
                'stat_rutinas_pendientes': sum(1 for r in routines_list if not r.completada),
                'stat_rutinas_completadas': sum(1 for r in routines_list if r.completada),
                'has_pending_evals': _student_justificable_evaluaciones(player).exists() if player else False,
            },
        )
    role = get_user_role(request.user)
    if role not in VALID_STAFF_ROLE_CODES:
        raise PermissionDenied
    request._user_role = role
    if 'sesion' in request.GET:
        return pista(request)

    month_start = today.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    sensitive = role in (ROL_ADMIN, ROL_ENTRENADOR)

    raw_cats = dict(Jugador.objects.values_list('categoria').annotate(total=Count('id')))
    total_jugadores = sum(raw_cats.values())
    cat_breakdown = []
    for code, label in Jugador.CATEGORIAS:
        count = raw_cats.get(code, 0)
        pct = round((count / total_jugadores) * 100) if total_jugadores else 0
        cat_breakdown.append({'code': code, 'label': label, 'count': count, 'pct': pct})

    month_counts = ClaseEntrenamiento.objects.filter(fecha__gte=month_start, fecha__lt=next_month).aggregate(
        realizadas=Count('id', filter=Q(estado='realizada')),
        programadas=Count('id', filter=Q(estado='programada')),
        canceladas=Count('id', filter=Q(estado='cancelada')),
    )
    clases_realizadas = month_counts['realizadas']
    clases_programadas = month_counts['programadas']
    clases_canceladas = month_counts['canceladas']

    latest_session = (
        ClaseEntrenamiento.objects.exclude(estado='cancelada').filter(fecha__lte=today).order_by('-fecha', '-id').first()
        or ClaseEntrenamiento.objects.exclude(estado='cancelada').order_by('-fecha', '-id').first()
    )
    latest_eval_count = 0
    latest_target_count = 0
    latest_pct = 0
    if latest_session:
        latest_eval_count = Evaluacion.objects.filter(clase=latest_session).count()
        if latest_session.convocados.exists():
            latest_target_count = Jugador.objects.filter(
                Q(clases_convocadas=latest_session) | Q(evaluacion__clase=latest_session)
            ).distinct().count()
        elif latest_session.categoria:
            latest_target_count = Jugador.objects.filter(
                Q(categoria=latest_session.categoria) | Q(evaluacion__clase=latest_session)
            ).distinct().count()
        else:
            latest_target_count = total_jugadores
        if latest_target_count:
            latest_pct = min(100, round((latest_eval_count / latest_target_count) * 100))

    upcoming_sessions = list(
        ClaseEntrenamiento.objects.filter(estado='programada', fecha__gte=today).order_by('fecha', 'hora', 'id')[:5]
    )

    if sensitive:
        pending_docs_qs = Justificativo.objects.filter(estado='pendiente').select_related('evaluacion__jugador', 'evaluacion__clase').order_by('-creado')
        pending_docs_count = pending_docs_qs.count()
        pending_docs = list(pending_docs_qs[:5]) if pending_docs_count else []

        latest_auth_pks = latest_authorization_pks()
        if latest_auth_pks:
            pending_auth_qs = Autorizacion.objects.filter(pk__in=latest_auth_pks, estado='pendiente').select_related('jugador').order_by('-creado')
            pending_auth_count = pending_auth_qs.count()
            pending_auths = list(pending_auth_qs[:5]) if pending_auth_count else []
        else:
            pending_auth_count = 0
            pending_auths = []
    else:
        pending_docs_count = 0
        pending_docs = []
        pending_auth_count = 0
        pending_auths = []

    active_loans_qs = Prestamo.objects.filter(devuelto__isnull=True).select_related('equipo', 'jugador').order_by('fecha_limite', '-fecha')
    loan_agg = active_loans_qs.aggregate(
        count=Count('id'),
        unidades=Coalesce(Sum('cantidad'), 0),
        vencidos=Count('id', filter=Q(fecha_limite__lt=today)),
    )
    active_loans_count = loan_agg['count']
    active_units_count = loan_agg['unidades']
    overdue_loans_count = loan_agg['vencidos']
    active_loans = list(active_loans_qs[:5]) if active_loans_count else []

    eq_counts = Equipo.objects.aggregate(
        total=Count('id'),
        total_unidades=Coalesce(Sum('cantidad_total'), 0),
        reparacion=Count('id', filter=Q(estado='reparacion')),
    )
    total_equipos = eq_counts['total']
    total_unidades = eq_counts['total_unidades']
    equipos_reparacion = eq_counts['reparacion']
    pending_routines_count = Rutina.objects.filter(completada=False).count()

    request._nav_counts = {
        'nav_pending_docs': pending_docs_count,
        'nav_pending_auth': pending_auth_count,
        'nav_active_loans': active_loans_count,
    }

    recent_session_ids = list(
        ClaseEntrenamiento.objects.filter(estado='realizada').order_by('-fecha', '-id').values_list('id', flat=True)[:10]
    )
    att_raw = dict(
        Evaluacion.objects.filter(clase_id__in=recent_session_ids).values_list('asistencia').annotate(total=Count('id'))
    ) if recent_session_ids else {}
    att_total = sum(att_raw.values())
    attendance_stats = []
    for code, label, css_class in [
        ('P', 'Presente', 'success'),
        ('T', 'Atraso', 'warning'),
        ('A', 'Ausente', 'danger'),
        ('J', 'Justificado', 'info'),
    ]:
        val = att_raw.get(code, 0)
        pct = round((val / att_total) * 100) if att_total else 0
        attendance_stats.append({'code': code, 'label': label, 'count': val, 'pct': pct, 'style': css_class})

    recent_audit = list(Auditoria.objects.select_related('usuario').order_by('-fecha')[:6]) if sensitive else []

    return render(
        request,
        'seguimiento/dashboard.html',
        {
            'today': today,
            'total_jugadores': total_jugadores,
            'cat_breakdown': cat_breakdown,
            'clases_realizadas': clases_realizadas,
            'clases_programadas': clases_programadas,
            'clases_canceladas': clases_canceladas,
            'latest_session': latest_session,
            'latest_eval_count': latest_eval_count,
            'latest_target_count': latest_target_count,
            'latest_pct': latest_pct,
            'upcoming_sessions': upcoming_sessions,
            'pending_docs': pending_docs,
            'pending_docs_count': pending_docs_count,
            'pending_auths': pending_auths,
            'pending_auth_count': pending_auth_count,
            'pending_total': pending_docs_count + pending_auth_count,
            'active_loans': active_loans,
            'active_loans_count': active_loans_count,
            'active_units_count': active_units_count,
            'overdue_loans_count': overdue_loans_count,
            'total_equipos': total_equipos,
            'total_unidades': total_unidades,
            'equipos_reparacion': equipos_reparacion,
            'pending_routines_count': pending_routines_count,
            'attendance_stats': attendance_stats,
            'att_total': att_total,
            'recent_audit': recent_audit,
        },
    )


@coach
@require_POST
def new_session(request):
    return redirect('programar_clase')


@coach
@require_POST
def save_score(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError
        attendance = data['asistencia']
        if attendance not in ('P', 'A', 'T', 'J'):
            raise ValueError
        notes = {k: data[k] for k in ('nota_frenado', 'nota_pase', 'nota_tiro')}
        if any(type(v) is not int or not 0 <= v <= 10 for v in notes.values()):
            raise ValueError
        if attendance in ('A', 'J'):
            notes = dict.fromkeys(notes, 0)
        for key in ('jugador', 'sesion'):
            if type(data[key]) is not int or not 0 < data[key] <= 9223372036854775807:
                raise ValueError
        player = get_object_or_404(Jugador, pk=data['jugador'])
        session = get_object_or_404(ClaseEntrenamiento, pk=data['sesion'])
        if session.estado != 'realizada' or session.fecha > timezone.localdate():
            return JsonResponse({'error': 'Marca la clase como realizada antes de evaluar.'}, status=409)
        if session.convocados.exists():
            if not session.convocados.filter(pk=player.pk).exists() and not Evaluacion.objects.filter(jugador=player, clase=session).exists():
                return JsonResponse({'error': 'El jugador no está convocado en esta sesión.'}, status=400)
        elif session.categoria and player.categoria != session.categoria and not Evaluacion.objects.filter(jugador=player, clase=session).exists():
            return JsonResponse({'error': 'El jugador no pertenece a esta categoría.'}, status=400)
        if attendance == 'J' and not can_manage_sensitive(request.user):
            raise PermissionDenied
        if attendance == 'J' and not Justificativo.objects.filter(evaluacion__jugador=player, evaluacion__clase=session, estado='aprobado').exists():
            return JsonResponse({'error': 'Primero registra la ausencia y aprueba su justificativo.'}, status=409)
        with transaction.atomic():
            player = Jugador.objects.select_for_update().get(pk=player.pk)
            if attendance in ('P', 'T') and not player.activo:
                return JsonResponse({'error': 'Menor pendiente de autorización vigente. No puede participar.'}, status=409)
            existing = Evaluacion.objects.filter(jugador=player, clase=session).first()
            if existing and existing.asistencia == 'J':
                return JsonResponse({'error': 'La ausencia ya está justificada.'}, status=409)
            e, _ = Evaluacion.objects.update_or_create(jugador=player, clase=session, defaults={'asistencia': attendance, **notes})
            if not e.categoria_registrada:
                e.categoria_registrada = session.categoria or player.categoria
                e.save(update_fields=['categoria_registrada'])
            log(request, f'Evaluó jugador {player.pk} en entrenamiento {session.pk}')
        return JsonResponse({'ok': True, 'evaluacion': e.pk})
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'Datos inválidos.'}, status=400)


@coach
def players(request):
    q = request.GET.get('q', '').strip()
    categoria = request.GET.get('categoria', '').strip()
    filtered, filters = apply_filters(request, _filtered_players(q, categoria), 'players')
    rows = list(filtered)
    ruts = [p.rut for p in rows]
    account_ruts = set(User.objects.filter(username__in=ruts).values_list('username', flat=True)) if ruts else set()
    sensitive = can_manage_sensitive(request.user)
    auth_by_player = _latest_auth_map(rows) if sensitive else {}
    tutor_player_ids = (
        set(VinculoApoderado.objects.filter(jugador_id__in=[p.pk for p in rows], activo=True).values_list('jugador_id', flat=True))
        if rows
        else set()
    )
    for p in rows:
        p.tiene_cuenta = p.rut in account_ruts
        p.tiene_tutor = p.pk in tutor_player_ids
        p.ultima_autorizacion = auth_by_player.get(p.pk)
    return render(
        request,
        'seguimiento/players.html',
        {
            'filters': filters, 'result_count': len(rows),
            'jugadores': rows,
            'q': q,
            'categoria': categoria,
            'categorias': Jugador.CATEGORIAS,
        },
    )


@coach_titular
def export_players_csv(request):
    q = request.GET.get('q', '').strip()
    categoria = request.GET.get('categoria', '').strip()
    filtered, filters = apply_filters(request, _filtered_players(q, categoria), 'players')
    rows = list(filtered)
    ruts = [p.rut for p in rows]
    account_ruts = set(User.objects.filter(username__in=ruts).values_list('username', flat=True)) if ruts else set()
    auth_by_player = _latest_auth_map(rows)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="Huachipato-jugadores.csv"'
    response['Cache-Control'] = 'private, no-store'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(['RUT', 'Nombre completo', 'Categoría', 'Fecha nacimiento', 'Contacto emergencia', 'Acceso portal', 'Autorización'])
    for p in rows:
        auth = auth_by_player.get(p.pk)
        writer.writerow([
            _csv_safe(p.rut),
            _csv_safe(p.nombre_completo),
            _csv_safe(p.get_categoria_display()),
            _csv_safe(p.fecha_nacimiento.isoformat()),
            _csv_safe(p.contacto_emergencia),
            'Activa' if p.rut in account_ruts else 'Sin cuenta',
            _csv_safe(auth.get_estado_display() if auth else 'Sin registro'),
        ])
    log(request, f'Exportó nómina de jugadores CSV ({len(rows)} registros)')
    return response


@coach_titular
def player_edit(request, pk=None):
    instance = get_object_or_404(Jugador, pk=pk) if pk else None
    old_rut = instance.rut if instance else None
    form = JugadorForm(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        if old_rut and old_rut != form.cleaned_data['rut']:
            form.add_error('rut', 'El RUT vincula la cuenta del jugador. No se puede cambiar en esta versión.')
        else:
            with transaction.atomic():
                obj = form.save()
                log(request, f'Guardó jugador {obj.pk}')
                if not instance and form.cleaned_data.get('crear_cuenta'):
                    _, raw_password, _ = _create_or_reset_player_account(obj, reset=False)
                    if raw_password:
                        log(request, f'Creó acceso portal para jugador {obj.pk}')
                        messages.success(
                            request,
                            f'Jugador {obj.nombre_completo} guardado. Cuenta creada — Usuario: {obj.rut} · Contraseña temporal: {raw_password}',
                        )
                    else:
                        messages.success(request, f'Jugador {obj.nombre_completo} guardado correctamente.')
                else:
                    if instance:
                        User.objects.filter(username=obj.rut, is_staff=False).update(first_name=obj.nombre_completo[:150])
                    messages.success(request, f'Jugador {obj.nombre_completo} guardado correctamente.')
            return redirect('jugadores')
    return render(
        request,
        'seguimiento/form.html',
        {
            'form': form,
            'titulo': 'Editar jugador' if pk else 'Agregar jugador',
            'cancel_url': reverse('jugadores'),
        },
    )


@coach_titular
@require_POST
def player_access(request, pk):
    player = get_object_or_404(Jugador, pk=pk)
    with transaction.atomic():
        _, raw_password, created = _create_or_reset_player_account(player, reset=True)
        if raw_password is None:
            messages.warning(request, 'No es posible restablecer la clave de una cuenta perteneciente al cuerpo técnico.')
        else:
            action_text = 'Creó acceso portal' if created else 'Restableció clave portal'
            log(request, f'{action_text} para jugador {player.pk}')
            label = 'Acceso creado' if created else 'Contraseña temporal restablecida'
            messages.success(
                request,
                f'{label} para {player.nombre_completo} — Usuario: {player.rut} · Contraseña temporal: {raw_password}',
            )
    if request.POST.get('next') == 'historial':
        return redirect('historial', pk=player.pk)
    return redirect('jugadores')


@coach
def history(request, pk):
    player = get_object_or_404(Jugador, pk=pk)
    evaluations = Evaluacion.objects.filter(jugador=player).select_related('clase').order_by('clase__fecha', 'id')
    chart = [
        {'fecha': str(e.clase.fecha), 'frenado': e.nota_frenado or None, 'pase': e.nota_pase or None, 'tiro': e.nota_tiro or None}
        for e in evaluations
        if e.asistencia in ('P', 'T') and e.clase.estado == 'realizada'
    ]
    sensitive = can_manage_sensitive(request.user)
    return render(
        request,
        'seguimiento/history.html',
        {
            'player': player,
            'evaluaciones': evaluations,
            'chart': chart,
            'rutinas': Rutina.objects.filter(jugador=player).order_by('-fecha'),
            'tiene_cuenta': User.objects.filter(username=player.rut).exists(),
            'autorizacion_actual': Autorizacion.objects.filter(jugador=player).order_by('-creado', '-id').first() if sensitive else None,
            'current_month': timezone.localdate().strftime('%Y-%m'),
        },
    )


@coach
def evaluations(request):
    rows = list(_filtered_players(request.GET.get('q', '').strip(), request.GET.get('categoria', '')))
    player_ids = [p.pk for p in rows]
    stats = {pid: {'total': 0, 'asist': 0, 'scores': [], 'last': None} for pid in player_ids}
    if player_ids:
        evals_qs = (
            Evaluacion.objects.filter(jugador_id__in=player_ids, clase__estado='realizada')
            .values_list('jugador_id', 'asistencia', 'nota_frenado', 'nota_pase', 'nota_tiro', 'clase__fecha')
        )
        for pid, asist, nf, np, nt, fecha in evals_qs:
            st = stats[pid]
            st['total'] += 1
            if asist in ('P', 'T'):
                st['asist'] += 1
                st['scores'].extend(v for v in (nf, np, nt) if v)
            if fecha and (st['last'] is None or fecha > st['last']):
                st['last'] = fecha
    for p in rows:
        st = stats[p.pk]
        p.eval_total = st['total']
        p.eval_asistencias = st['asist']
        p.eval_promedio = round(sum(st['scores']) / len(st['scores']), 1) if st['scores'] else None
        p.ultima_eval_fecha = st['last']
    return render(request, 'seguimiento/evaluations.html', {
        'jugadores': rows, 'categorias': Jugador.CATEGORIAS,
        'q': request.GET.get('q', ''), 'categoria': request.GET.get('categoria', ''),
        'current_month': timezone.localdate().strftime('%Y-%m'),
    })


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Justificativo
        fields = ['evaluacion', 'motivo', 'archivo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['evaluacion'].queryset = Evaluacion.objects.filter(asistencia__in=['A', 'T']).select_related('jugador', 'clase')
        self.fields['evaluacion'].label_from_instance = lambda e: f'{e.jugador.nombre_completo} · {e.clase.fecha} · sesión {e.clase_id}'
        self.fields['archivo'].label = 'Documento respaldo (PDF o JPG, máx. 4 MB)'

    def clean_archivo(self):
        file = self.cleaned_data['archivo']
        head = file.read(8)
        file.seek(0)
        ext = file.name.lower().rsplit('.', 1)[-1]
        if file.size > MAX_UPLOAD_BYTES or not ((ext == 'pdf' and head.startswith(b'%PDF-')) or (ext in ('jpg', 'jpeg') and head.startswith(b'\xff\xd8\xff'))):
            raise forms.ValidationError('Adjunta un PDF o JPG válido de hasta 4 MB.')
        return file


class StudentDocumentForm(forms.ModelForm):
    class Meta:
        model = Justificativo
        fields = ['evaluacion', 'motivo', 'archivo']
        labels = {
            'evaluacion': 'Entrenamiento con ausencia o atraso',
            'motivo': 'Motivo',
            'archivo': 'Respaldo PDF o JPG (máx. 4 MB)',
        }

    def __init__(self, player, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['evaluacion'].queryset = _student_justificable_evaluaciones(player)
        self.fields['evaluacion'].label_from_instance = (
            lambda e: f'{e.clase.fecha} · {e.get_asistencia_display()} · sesión #{e.clase_id}'
        )

    def clean_archivo(self):
        return DocumentForm.clean_archivo(self)


@coach_titular
def documents(request):
    q = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', '').strip()
    qs = Justificativo.objects.select_related('evaluacion__jugador', 'evaluacion__clase', 'revisado_por').order_by('-creado')
    if q:
        qs = qs.filter(
            Q(evaluacion__jugador__nombre_completo__icontains=q)
            | Q(evaluacion__jugador__rut__icontains=q)
            | Q(motivo__icontains=q)
        )
    if estado in ('pendiente', 'aprobado', 'rechazado'):
        qs = qs.filter(estado=estado)
    qs, filters = apply_filters(request, qs, 'documents')
    return render(
        request,
        'seguimiento/documents.html',
        {
            'filters': filters,
            'result_count': qs.count(),
            'documentos': qs,
            'q': q,
            'estado': estado,
            'estados': Justificativo._meta.get_field('estado').choices,
        },
    )


@coach_titular
def document_add(request):
    form = DocumentForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.hash_documento = _sha256_file(form.cleaned_data['archivo'])
        obj.save()
        log(request, f'Cargó justificativo {obj.pk}')
        messages.success(request, 'Justificativo adjuntado correctamente.')
        return redirect('justificativos')
    return render(
        request,
        'seguimiento/form.html',
        {
            'form': form,
            'titulo': 'Adjuntar justificativo',
            'ayuda': 'Selecciona una asistencia registrada como ausente o atraso (PDF o JPG, hasta 4 MB). Al aprobar se marcará Ausente justificado.',
            'cancel_url': reverse('justificativos'),
        },
    )


@login_required
def student_document_add(request):
    if request.user.is_staff:
        return redirect('nuevo_justificativo')
    from .guardian_views import portal_players, selected_player
    player = selected_player(request, portal_players(request.user))
    if not player:
        messages.warning(request, 'Tu usuario no está vinculado a un deportista registrado.')
        return redirect('panel_entrenador')
    form = StudentDocumentForm(player, request.POST or None, request.FILES or None)
    has_justificables = form.fields['evaluacion'].queryset.exists()
    if request.method == 'GET' and not has_justificables:
        messages.info(request, 'No tienes ausencias o atrasos pendientes de justificar.')
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.estado = 'pendiente'
        obj.hash_documento = _sha256_file(form.cleaned_data['archivo'])
        obj.save()
        log(request, f'Deportista cargó justificativo {obj.pk}')
        messages.success(request, 'Justificativo enviado. Quedó pendiente de revisión por el entrenador.')
        return redirect('panel_entrenador')
    return render(
        request,
        'seguimiento/form.html',
        {
            'form': form,
            'titulo': 'Enviar justificativo',
            'ayuda': 'Adjunta un certificado o respaldo en PDF o JPG (hasta 4 MB). El cuerpo técnico lo revisará antes de justificar la inasistencia.',
            'cancel_url': reverse('panel_entrenador'),
            'empty_state_message': '' if has_justificables else 'No hay ausencias o atrasos pendientes de justificar para este deportista.',
        },
    )


@coach_titular
def document_file(request, pk):
    doc = get_object_or_404(Justificativo, pk=pk)
    return _private_file_response(request, doc.archivo, 'justificativo', pk, 'justificativo')


@coach_titular
@require_POST
def document_review(request, pk):
    decision = request.POST.get('estado')
    if decision not in ('aprobado', 'rechazado'):
        raise PermissionDenied
    obs = request.POST.get('observacion_revision', '').strip()[:250]
    with transaction.atomic():
        doc = get_object_or_404(Justificativo.objects.select_for_update(), pk=pk)
        if doc.estado == 'pendiente':
            doc.estado = decision
            doc.revisado_por = request.user
            doc.observacion_revision = obs
            doc.save()
            if decision == 'aprobado':
                Evaluacion.objects.filter(pk=doc.evaluacion_id).update(asistencia='J', nota_frenado=0, nota_pase=0, nota_tiro=0)
            log(request, f'Justificativo {pk}: {decision}')
            messages.success(request, f'Justificativo #{pk} marcado como {decision}.')
    return redirect('justificativos')


class EquipmentForm(forms.ModelForm):
    cantidad_total = forms.IntegerField(
        min_value=1,
        max_value=9999,
        required=False,
        initial=1,
        label='Cantidad total (stock)',
        help_text='Unidades disponibles en el club (ej: 10 pelotas o 8 patines talla 25).',
    )

    class Meta:
        model = Equipo
        fields = ['codigo', 'nombre', 'detalle', 'cantidad_total', 'estado']
        labels = {
            'codigo': 'Código identificador',
            'nombre': 'Nombre del implemento',
            'detalle': 'Detalle (talla, marca o color)',
            'estado': 'Estado de conservación',
        }
        widgets = {
            'codigo': forms.TextInput(attrs={'placeholder': 'Ej: PEL-ROJA, PAT-25'}),
            'nombre': forms.TextInput(attrs={'placeholder': 'Ej: Pelotas de hockey, Patines Escuelita'}),
            'detalle': forms.TextInput(attrs={'placeholder': 'Ej: Talla 25 · Rojas · Marca Reno (opcional)'}),
        }

    def clean_cantidad_total(self):
        qty = self.cleaned_data.get('cantidad_total')
        if qty is None:
            qty = self.instance.cantidad_total if self.instance and self.instance.pk else 1
        if self.instance and self.instance.pk:
            prestadas = self.instance.cantidad_prestada
            if qty < prestadas:
                raise forms.ValidationError(
                    f'No puedes bajar el stock total a {qty} porque actualmente hay {prestadas} unidad(es) prestada(s).'
                )
        return qty


class LoanForm(forms.ModelForm):
    cantidad = forms.IntegerField(
        min_value=1,
        required=False,
        initial=1,
        label='Cantidad a prestar',
    )
    fecha_limite = forms.DateField(
        required=False,
        label='Fecha límite de devolución (opcional)',
        help_text='Si no se devuelve antes de esta fecha, aparecerá una alerta roja en inventario y panel.',
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
    )

    class Meta:
        model = Prestamo
        fields = ['jugador', 'cantidad', 'fecha_limite']
        labels = {'jugador': 'Deportista responsable'}

    def __init__(self, *args, max_disponible=1, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_disponible = max_disponible
        self.fields['jugador'].queryset = Jugador.objects.order_by('nombre_completo')
        self.fields['cantidad'].widget = forms.NumberInput(attrs={'min': 1, 'max': max(1, max_disponible)})
        self.fields['cantidad'].help_text = f'Unidades disponibles actualmente: {max_disponible}.'

    def clean_cantidad(self):
        qty = self.cleaned_data.get('cantidad')
        return 1 if qty is None else qty


@coach
def inventory(request):
    q = request.GET.get('q', '').strip()
    pendientes = request.GET.get('pendientes', '').strip()
    vencidos = request.GET.get('vencidos', '').strip()
    active_by_eq = defaultdict(list)
    overdue_loans = []
    for p in Prestamo.objects.filter(devuelto__isnull=True).select_related('jugador', 'equipo').order_by('fecha_limite', '-fecha'):
        active_by_eq[p.equipo_id].append(p)
        if p.vencido:
            overdue_loans.append(p)
    equipments = Equipo.objects.order_by('codigo')
    equipments, filters = apply_filters(request, equipments, 'inventory')
    rows = []
    q_low = q.lower()
    for e in equipments:
        loans_list = active_by_eq.get(e.pk, [])
        e._cantidad_prestada = sum(p.cantidad for p in loans_list)
        has_overdue = any(p.vencido for p in loans_list)
        if pendientes and not loans_list:
            continue
        if vencidos and not has_overdue:
            continue
        if q_low:
            borrowers = ' '.join(p.jugador.nombre_completo for p in loans_list)
            haystack = f'{e.codigo} {e.nombre} {e.detalle} {borrowers}'.lower()
            if q_low not in haystack:
                continue
        rows.append((e, loans_list, has_overdue))
    prestamos_qs = Prestamo.objects.filter(equipo_id__in=[e.pk for e, _, _ in rows]).select_related('jugador', 'equipo').order_by('-fecha')
    if q:
        prestamos_qs = prestamos_qs.filter(
            Q(equipo__codigo__icontains=q)
            | Q(equipo__nombre__icontains=q)
            | Q(equipo__detalle__icontains=q)
            | Q(jugador__nombre_completo__icontains=q)
        )
    return render(
        request,
        'seguimiento/inventory.html',
        {
            'filters': filters,
            'result_count': len(rows),
            'filas': rows,
            'prestamos': prestamos_qs[:100],
            'overdue_loans': overdue_loans,
            'overdue_count': len(overdue_loans),
            'q': q,
            'pendientes': pendientes,
            'vencidos': vencidos,
        },
    )


@coach_titular
def equipment_edit(request, pk=None):
    instance = get_object_or_404(Equipo, pk=pk) if pk else None
    form = EquipmentForm(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        log(request, f'Guardó equipo {obj.pk} ({obj.codigo}, stock={obj.cantidad_total})')
        messages.success(request, f'Equipo {obj.codigo} guardado correctamente (stock: {obj.cantidad_total}).')
        return redirect('inventario')
    return render(
        request,
        'seguimiento/form.html',
        {
            'form': form,
            'titulo': 'Editar equipamiento' if instance else 'Agregar equipamiento',
            'ayuda': 'Indica el código, nombre, detalle opcional (talla, marca o color) y cuántas unidades tiene el club.',
            'cancel_url': reverse('inventario'),
        },
    )


@coach
def loan(request, pk):
    equipment = get_object_or_404(Equipo, pk=pk)
    disponible = equipment.cantidad_disponible
    form = LoanForm(request.POST or None, max_disponible=disponible)
    if request.method == 'POST' and form.is_valid():
        if equipment.estado == 'reparacion':
            form.add_error(None, 'Este equipo está en reparación.')
        else:
            qty = form.cleaned_data['cantidad']
            with transaction.atomic():
                locked = Equipo.objects.select_for_update().get(pk=pk)
                prestadas = (
                    Prestamo.objects.filter(equipo=locked, devuelto__isnull=True).aggregate(total=Sum('cantidad'))['total']
                    or 0
                )
                disp_real = max(0, locked.cantidad_total - prestadas)
                if locked.estado == 'reparacion':
                    form.add_error(None, 'Este equipo está en reparación.')
                elif disp_real <= 0:
                    form.add_error(None, 'Este equipo no tiene stock disponible actualmente.')
                elif qty > disp_real:
                    form.add_error('cantidad', f'Solo quedan {disp_real} unidad(es) disponible(s) para prestar.')
                else:
                    p = form.save(commit=False)
                    p.equipo = locked
                    p.cantidad = qty
                    p.save()
                    plazo_txt = f', límite {p.fecha_limite.isoformat()}' if p.fecha_limite else ''
                    log(request, f'Prestó {qty}u equipo {pk} al jugador {p.jugador_id}{plazo_txt}')
                    messages.success(
                        request,
                        f'Préstamo de {qty} × {locked.nombre} registrado para {p.jugador.nombre_completo}.',
                    )
                    return redirect('inventario')
    detalle_txt = f' · {equipment.detalle}' if equipment.detalle else ''
    return render(
        request,
        'seguimiento/form.html',
        {
            'form': form,
            'titulo': f'Prestar {equipment}',
            'ayuda': f'Disponibles: {disponible} de {equipment.cantidad_total} unidad(es){detalle_txt}.',
            'cancel_url': reverse('inventario'),
        },
    )


@coach
@require_POST
def return_loan(request, pk):
    loan_obj = get_object_or_404(Prestamo.objects.select_related('equipo'), pk=pk)
    new_state = request.POST.get('estado_equipo', '').strip()
    with transaction.atomic():
        updated = Prestamo.objects.filter(pk=pk, devuelto__isnull=True).update(devuelto=timezone.now())
        if updated:
            if new_state in ('bueno', 'desgastado', 'reparacion') and new_state != loan_obj.equipo.estado:
                Equipo.objects.filter(pk=loan_obj.equipo_id).update(estado=new_state)
            log(request, f'Devolvió préstamo {pk}')
            messages.success(request, 'Devolución de equipamiento registrada.')
    return redirect('inventario')


@coach
def routines(request):
    jugador_id = request.GET.get('jugador', '').strip()
    categoria = request.GET.get('categoria', '').strip()
    estado = request.GET.get('estado', '').strip()
    qs = Rutina.objects.select_related('jugador').order_by('completada', '-fecha')
    if jugador_id.isascii() and jugador_id.isdecimal() and len(jugador_id) <= 18:
        qs = qs.filter(jugador_id=int(jugador_id))
    if categoria:
        qs = qs.filter(jugador__categoria=categoria)
    if estado == 'pendientes':
        qs = qs.filter(completada=False)
    elif estado == 'completadas':
        qs = qs.filter(completada=True)
    qs, filters = apply_filters(request, qs, 'routines')
    return render(
        request,
        'seguimiento/routines.html',
        {
            'filters': filters,
            'result_count': qs.count(),
            'rutinas': qs,
            'jugadores': Jugador.objects.order_by('nombre_completo'),
            'categorias': Jugador.CATEGORIAS,
            'jugador_sel': jugador_id,
            'categoria': categoria,
            'estado': estado,
        },
    )


class RoutineBulkForm(forms.ModelForm):
    jugadores = forms.ModelMultipleChoiceField(
        queryset=Jugador.objects.order_by('nombre_completo'),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Deportistas destinatarios',
    )

    class Meta:
        model = Rutina
        fields = ['titulo', 'objetivo', 'ejercicios', 'fecha', 'completada', 'observaciones']
        labels = {
            'titulo': 'Título de la rutina',
            'objetivo': 'Objetivo principal',
            'ejercicios': 'Ejercicios y series',
            'fecha': 'Fecha sugerida',
            'completada': 'Marcar como completada',
            'observaciones': 'Observaciones iniciales (opcional)',
        }
        widgets = {
            'fecha': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'titulo': forms.TextInput(attrs={'placeholder': 'Ej: Control de bocha y frenado'}),
            'objetivo': forms.TextInput(attrs={'placeholder': 'Ej: Mejorar equilibrio en giros y pase corto'}),
        }

    def clean(self):
        cleaned = super().clean()
        selected = list(cleaned.get('jugadores') or [])
        if not selected:
            single_id = (self.data.get('jugador') or '').strip()
            if single_id.isascii() and single_id.isdecimal():
                single_player = Jugador.objects.filter(pk=int(single_id)).first()
                if single_player:
                    selected = [single_player]
        if not selected:
            self.add_error('jugadores', 'Selecciona al menos un deportista para asignar esta rutina.')
        cleaned['jugadores_resueltos'] = selected
        return cleaned


@coach
def routine_edit(request, pk=None):
    if pk is not None:
        Form = forms.modelform_factory(
            Rutina,
            fields=['jugador', 'titulo', 'objetivo', 'ejercicios', 'fecha', 'completada', 'observaciones'],
            widgets={'fecha': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')},
        )
        form = Form(request.POST or None, instance=get_object_or_404(Rutina, pk=pk))
        if request.method == 'POST' and form.is_valid():
            obj = form.save()
            log(request, f'Guardó rutina {obj.pk}')
            messages.success(request, f'Rutina "{obj.titulo}" guardada correctamente.')
            return redirect('rutinas')
        return render(
            request,
            'seguimiento/form.html',
            {
                'form': form,
                'titulo': 'Editar rutina',
                'cancel_url': reverse('rutinas'),
            },
        )

    preselected = []
    pre_id = request.GET.get('jugador', '').strip()
    if pre_id.isascii() and pre_id.isdecimal():
        preselected = [int(pre_id)]
    form = RoutineBulkForm(
        request.POST or None,
        initial={'fecha': timezone.localdate(), 'jugadores': preselected},
    )
    if request.method == 'POST' and form.is_valid():
        players_target = form.cleaned_data['jugadores_resueltos']
        base_data = {
            'titulo': form.cleaned_data['titulo'],
            'objetivo': form.cleaned_data['objetivo'],
            'ejercicios': form.cleaned_data['ejercicios'],
            'fecha': form.cleaned_data['fecha'],
            'completada': form.cleaned_data['completada'],
            'observaciones': form.cleaned_data['observaciones'],
        }
        with transaction.atomic():
            created = [Rutina.objects.create(jugador=p, **base_data) for p in players_target]
            if len(created) == 1:
                log(request, f'Guardó rutina {created[0].pk}')
                messages.success(request, f'Rutina "{created[0].titulo}" guardada correctamente para {created[0].jugador.nombre_completo}.')
            else:
                log(request, f'Asignó rutina grupal "{base_data["titulo"]}" a {len(created)} deportistas')
                messages.success(request, f'Rutina "{base_data["titulo"]}" asignada correctamente a {len(created)} deportistas.')
        return redirect('rutinas')

    all_players = list(Jugador.objects.order_by('categoria', 'nombre_completo'))
    recent_sessions = list(
        ClaseEntrenamiento.objects.filter(estado='realizada').order_by('-fecha', '-id')[:12]
    )
    attendees_by_session = defaultdict(list)
    if recent_sessions:
        for ses_id, jug_id in Evaluacion.objects.filter(
            clase_id__in=[s.pk for s in recent_sessions],
            asistencia__in=['P', 'T'],
        ).values_list('clase_id', 'jugador_id'):
            attendees_by_session[str(ses_id)].append(jug_id)

    selected_ids = set()
    if request.method == 'POST':
        for raw in request.POST.getlist('jugadores'):
            if raw.isascii() and raw.isdecimal():
                selected_ids.add(int(raw))
        single_raw = (request.POST.get('jugador') or '').strip()
        if not selected_ids and single_raw.isascii() and single_raw.isdecimal():
            selected_ids.add(int(single_raw))
    else:
        selected_ids.update(preselected)

    return render(
        request,
        'seguimiento/routine_form.html',
        {
            'form': form,
            'titulo': 'Asignar rutina (individual o grupal)',
            'ayuda': 'Puedes asignar la misma rutina a varios jugadores a la vez, marcar toda una categoría o cargar automáticamente a quienes asistieron a una sesión.',
            'cancel_url': reverse('rutinas'),
            'all_players': all_players,
            'selected_ids': selected_ids,
            'categorias': Jugador.CATEGORIAS,
            'recent_sessions': recent_sessions,
            'session_attendees': dict(attendees_by_session),
        },
    )


@login_required
@require_POST
def student_complete_routine(request, pk):
    player = get_object_or_404(Jugador, rut=request.user.username)
    routine = get_object_or_404(Rutina, pk=pk, jugador=player)
    if not routine.completada:
        routine.completada = True
        routine.save(update_fields=['completada'])
        log(request, f'Deportista completó rutina {routine.pk}')
        messages.success(request, f'Rutina "{routine.titulo}" marcada como completada.')
    return redirect('panel_entrenador')


@coach_titular
def audit_log(request):
    q = request.GET.get('q', '').strip()
    usuario_id = request.GET.get('usuario', '').strip()
    qs = Auditoria.objects.select_related('usuario').order_by('-fecha', '-id')
    if q:
        qs = qs.filter(accion__icontains=q)
    if usuario_id.isascii() and usuario_id.isdecimal() and len(usuario_id) <= 18:
        qs = qs.filter(usuario_id=int(usuario_id))
    qs, filters = apply_filters(request, qs, 'audit')
    if request.GET.get('formato') == 'csv':
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="Huachipato-auditoria.csv"'
        response['Cache-Control'] = 'private, no-store'
        response.write('\ufeff')
        writer = csv.writer(response)
        writer.writerow(['Fecha', 'Actor', 'Acción', 'IP', 'Huella'])
        for row in qs[:5000]:
            writer.writerow([row.fecha.isoformat(), _csv_safe(row.actor or (row.usuario.username if row.usuario else 'Sistema')),
                             _csv_safe(row.accion), row.ip or '', row.huella])
        log(request, 'Exportó auditoría CSV (máximo 5000 registros)')
        return response
    return render(
        request,
        'seguimiento/audit.html',
        {
            'filters': filters,
            'result_count': qs.count(),
            'registros': qs[:150],
            'q': q,
            'usuario_sel': usuario_id,
            'usuarios': User.objects.filter(auditoria__isnull=False).distinct().order_by('username'),
        },
    )


class StaffMemberForm(forms.Form):
    username = forms.CharField(max_length=150, label='Usuario de acceso', help_text='Sin espacios (ej: waldo.rivas o RUT).')
    nombre = forms.CharField(max_length=150, label='Nombre visible')
    rol = forms.ChoiceField(choices=STAFF_ROLES, label='Rol en el club')

    def clean_username(self):
        uname = (self.cleaned_data.get('username') or '').strip()
        if not uname or ' ' in uname:
            raise forms.ValidationError('Ingresa un nombre de usuario válido sin espacios.')
        if User.objects.filter(username__iexact=uname).exists():
            raise forms.ValidationError('Ya existe una cuenta registrada con ese nombre de usuario.')
        return uname


@club_admin
def staff_list(request):
    form = StaffMemberForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        raw_password = 'Cdh#' + ''.join(secrets.choice(alphabet) for _ in range(7))
        with transaction.atomic():
            u = User.objects.create_user(
                username=form.cleaned_data['username'],
                password=raw_password,
                first_name=form.cleaned_data['nombre'],
                is_staff=True,
                is_active=True,
            )
            assign_staff_role(u, form.cleaned_data['rol'])
            log(request, f'Creó cuenta técnica {u.username} ({form.cleaned_data["rol"]})')
        messages.success(
            request,
            f'Cuenta creada — Usuario: {u.username} · Rol: {get_user_role(u)} · Contraseña temporal: {raw_password}',
        )
        return redirect('equipo_tecnico')

    staff_users = list(User.objects.filter(is_staff=True).prefetch_related('groups').order_by('-is_superuser', 'username'))
    for u in staff_users:
        u.rol_actual = get_user_role(u)
    student_accounts = list(User.objects.filter(is_staff=False).order_by('username'))
    player_ruts = set(Jugador.objects.values_list('rut', flat=True))
    guardian_ids = set(VinculoApoderado.objects.filter(activo=True).values_list('usuario_id', flat=True))
    for acc in student_accounts:
        if acc.username in player_ruts:
            acc.tipo_portal = 'Deportista'
        elif acc.pk in guardian_ids:
            acc.tipo_portal = 'Apoderado'
        else:
            acc.tipo_portal = 'Portal'
    return render(
        request,
        'seguimiento/staff.html',
        {
            'form': form,
            'staff_users': staff_users,
            'student_accounts': student_accounts,
            'roles': STAFF_ROLES,
        },
    )


@club_admin
@require_POST
def staff_manage(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    action = request.POST.get('action', '')
    if action == 'role':
        if not target.is_staff:
            messages.error(request, 'Solo las cuentas de cuerpo técnico tienen roles de gestión.')
            return redirect('equipo_tecnico')
        new_role = request.POST.get('rol', '')
        if new_role not in VALID_STAFF_ROLE_CODES:
            messages.error(request, 'Rol seleccionado no válido.')
            return redirect('equipo_tecnico')
        if target.is_superuser:
            messages.warning(request, 'Las cuentas superusuario siempre mantienen el rol Administrador.')
        else:
            assign_staff_role(target, new_role)
            log(request, f'Actualizó rol de {target.username} a {new_role}')
            messages.success(request, f'Rol de {target.username} actualizado a {new_role}.')
    elif action == 'toggle':
        if target.pk == request.user.pk or target.is_superuser:
            messages.warning(request, 'No puedes desactivar tu propia cuenta ni una cuenta superusuario.')
        else:
            target.is_active = not target.is_active
            target.save(update_fields=['is_active'])
            estado_txt = 'activada' if target.is_active else 'desactivada'
            tipo_txt = 'técnica' if target.is_staff else 'de portal'
            log(request, f'Cuenta {tipo_txt} {target.username} {estado_txt}')
            messages.success(request, f'Cuenta {target.username} {estado_txt}.')
    elif action == 'reset':
        if target.is_superuser and target.pk != request.user.pk:
            raise PermissionDenied
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        raw_password = 'Cdh#' + ''.join(secrets.choice(alphabet) for _ in range(7))
        target.set_password(raw_password)
        target.save(update_fields=['password'])
        tipo_txt = 'técnica' if target.is_staff else 'de portal'
        log(request, f'Restableció clave de cuenta {tipo_txt} {target.username}')
        messages.success(request, f'Nueva contraseña temporal para {target.username}: {raw_password}')
    return redirect('equipo_tecnico')


class DeleteAccountForm(forms.Form):
    confirmacion = forms.CharField(label='Escribe el usuario exacto para confirmar', max_length=150)


@club_admin
def account_delete(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk or target.is_superuser:
        raise PermissionDenied
    form = DeleteAccountForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            target = get_object_or_404(User.objects.select_for_update(), pk=pk)
            if target.pk == request.user.pk or target.is_superuser:
                raise PermissionDenied
            if form.cleaned_data['confirmacion'] != target.username:
                form.add_error('confirmacion', 'El usuario no coincide. No se eliminó la cuenta.')
            else:
                username = target.username
                log(request, f'Eliminó cuenta {target.pk} ({username}); conserva ficha deportiva e historial')
                target.delete()
                messages.success(request, f'Cuenta {username} eliminada. La ficha deportiva y su historial se conservaron.')
                return redirect('equipo_tecnico')
    return render(request, 'seguimiento/form.html', {
        'form': form, 'titulo': f'Eliminar cuenta: {target.username}',
        'submit_label': 'Eliminar cuenta definitivamente',
        'ayuda': 'Esta acción es definitiva: elimina el acceso del usuario. Conserva jugadores, evaluaciones, rutinas y documentos. Los registros históricos vinculados a esta cuenta conservarán su contenido, pero su referencia al usuario quedará vacía. Para confirmar, escribe el usuario mostrado en el título.',
        'cancel_url': reverse('equipo_tecnico'),
    })


def manifest_json(request):
    icon_url = static('seguimiento/img/cdh-icon.svg')
    payload = {
        'name': 'CD Huachipato · Seguimiento Deportivo',
        'short_name': 'CDH Hockey',
        'start_url': '/',
        'display': 'standalone',
        'background_color': '#f1f5f9',
        'theme_color': '#0c2d57',
        'icons': [
            {
                'src': icon_url,
                'sizes': 'any',
                'type': 'image/svg+xml',
                'purpose': 'any',
            }
        ],
    }
    return HttpResponse(json.dumps(payload, ensure_ascii=False), content_type='application/manifest+json; charset=utf-8')


def registration_closed(request):
    return render(request, 'seguimiento/registration_closed.html')
