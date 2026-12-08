import csv
import io
import uuid
from datetime import timedelta
from django import forms
from django.contrib import messages
from django.db import transaction, IntegrityError
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.utils import timezone
from .models import Jugador, ImportacionPlantel
from .plantel_import import ImportForm, COLUMNS, read_rows, validate_rows, fingerprint
from .roles import role_required, ROL_ADMIN, ROL_ENTRENADOR
from .pilot_views import log

allowed = role_required(ROL_ADMIN, ROL_ENTRENADOR)


@allowed
def import_players(request):
    form = ImportForm(request.POST if request.method == 'POST' else None, request.FILES or None)
    context = {'form': form}
    expiry = timezone.now() - timedelta(minutes=30)
    # No retener planillas abandonadas indefinidamente; también existe comando de limpieza.
    ImportacionPlantel.objects.filter(creado__lt=expiry).delete()
    if request.method == 'POST' and request.POST.get('confirmar'):
        try:
            token = uuid.UUID(request.POST['confirmar'])
            with transaction.atomic():
                job = ImportacionPlantel.objects.select_for_update().filter(
                    token=token, usuario=request.user, consumida=False, creado__gte=expiry).first()
                if not job:
                    raise forms.ValidationError('La previsualización expiró o ya fue utilizada. Sube la plantilla nuevamente.')
                # Reclamación atómica: una confirmación como máximo, también en SQLite.
                if not ImportacionPlantel.objects.filter(pk=job.pk, consumida=False).update(consumida=True):
                    raise forms.ValidationError('Esta importación ya fue confirmada.')
                created = updated = 0
                for item in job.filas:
                    values = item['values']
                    player = Jugador.objects.select_for_update().filter(pk=item['pk']).first() if item['pk'] else None
                    if fingerprint(player) != item['before']:
                        raise forms.ValidationError(f'Fila {item["numero"]}: el registro cambió. Genera otra previsualización.')
                    from .forms import JugadorForm
                    validated = JugadorForm(values, instance=player)
                    if not validated.is_valid():
                        raise forms.ValidationError(f'Fila {item["numero"]}: los datos ya no son válidos. Genera otra previsualización.')
                    validated.save()
                    if item['pk']:
                        updated += 1
                    else:
                        created += 1
                log(request, f'Importó plantel: {created} creados, {updated} actualizados')
                job.filas = []
                job.consumida = True
                job.save(update_fields=['filas', 'consumida'])
            messages.success(request, f'Importación completada: {created} jugadores creados, {updated} actualizados, 0 filas con error.')
            return redirect('jugadores')
        except (forms.ValidationError, IntegrityError, ValueError) as exc:
            detail = '; '.join(exc.messages) if isinstance(exc, forms.ValidationError) else 'No se pudo confirmar: conflicto de datos o identificador inválido.'
            messages.error(request, detail + ' No se guardó ningún cambio del lote.')
            return redirect('importar_plantel')
    if request.method == 'POST' and form.is_valid():
        try:
            rows = read_rows(form.cleaned_data['archivo'])
            items, errors = validate_rows(rows, form.cleaned_data['actualizar'])
            context.update(items=items, errors=errors, preview=True,
                           created=sum(not item['pk'] for item in items), updated=sum(bool(item['pk']) for item in items))
            if not errors and items:
                job = ImportacionPlantel.objects.create(usuario=request.user, filas=items)
                context['token'] = str(job.token)
            elif not errors:
                form.add_error('archivo', 'No hay filas de datos para importar.')
        except forms.ValidationError as exc:
            form.add_error('archivo', exc)
    response = render(request, 'seguimiento/import_players.html', context)
    response['Cache-Control'] = 'private, no-store'
    return response


@allowed
def template_download(request, formato):
    sample = ['12.345.678-5', 'Jugador de ejemplo (reemplazar)', 'S15', '2012-06-15',
              '912345678', 'Apoderado de ejemplo', '11.111.111-1', 'ejemplo@example.com', '912345678', 'Datos ficticios: reemplazar antes de importar']
    if formato == 'csv':
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerows([COLUMNS, sample])
        data = '\ufeff' + output.getvalue()
        mime = 'text/csv; charset=utf-8'
    elif formato == 'xlsx':
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Plantel'
        sheet.append(COLUMNS)
        sheet.append(sample)
        sheet.freeze_panes = 'A2'
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = 24
        output = io.BytesIO()
        workbook.save(output)
        workbook.close()
        data = output.getvalue()
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        return HttpResponseBadRequest('Formato inválido.')
    response = HttpResponse(data, content_type=mime)
    response['Content-Disposition'] = f'attachment; filename="plantilla-plantel.{formato}"'
    response['Cache-Control'] = 'private, no-store'
    return response
