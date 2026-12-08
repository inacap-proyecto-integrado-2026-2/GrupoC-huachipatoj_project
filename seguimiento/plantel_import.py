"""Lectura acotada y validación compartida de plantillas. Sin escritura en preview."""
import csv
import hashlib
import io
import json
import zipfile
from xml.etree.ElementTree import ParseError
from defusedxml.common import DefusedXmlException
from datetime import date, datetime
from pathlib import Path
from django import forms
from .forms import JugadorForm, validar_y_formatear_rut, limpiar_rut
from .models import Jugador

COLUMNS = ['rut', 'nombre_completo', 'categoria', 'fecha_nacimiento', 'contacto_emergencia',
           'apoderado_nombre', 'apoderado_rut', 'apoderado_email', 'apoderado_telefono', 'observaciones']
MAX_ROWS = 200
MAX_BYTES = 2 * 1024 * 1024


class ImportForm(forms.Form):
    archivo = forms.FileField(label='Plantilla CSV UTF-8 o Excel XLSX (máximo 2 MB / 200 jugadores)')
    actualizar = forms.BooleanField(required=False, label='Actualizar jugadores existentes por RUT',
        help_text='Reemplaza los campos incluidos, incluso vacíos. Nunca cambia cuentas ni contraseñas.')

    def clean_archivo(self):
        file = self.cleaned_data['archivo']
        if file.size > MAX_BYTES or Path(file.name).suffix.lower() not in ('.csv', '.xlsx'):
            raise forms.ValidationError('Adjunta un archivo .csv o .xlsx de hasta 2 MB.')
        return file


def read_rows(upload):
    raw = upload.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise forms.ValidationError('El archivo supera 2 MB.')
    try:
        if upload.name.lower().endswith('.csv'):
            text = raw.decode('utf-8-sig')
            delimiter = ';' if text.partition('\n')[0].count(';') > text.partition('\n')[0].count(',') else ','
            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            rows = []
            for row in reader:
                rows.append(row)
                if len(rows) > MAX_ROWS + 1:
                    raise forms.ValidationError('Máximo 200 filas de datos por archivo.')
        else:
            from openpyxl import load_workbook
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 20 * 1024 * 1024 or len(archive.infolist()) > 200:
                    raise forms.ValidationError('Excel excede el límite de contenido descomprimido.')
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            try:
                sheet = workbook.active
                if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > len(COLUMNS):
                    raise forms.ValidationError('Máximo 200 jugadores y las 10 columnas de la plantilla.')
                rows = []
                for cells in sheet.iter_rows(max_row=MAX_ROWS + 2, max_col=len(COLUMNS) + 1):
                    row = []
                    for cell in cells:
                        if cell.data_type == 'f':
                            raise forms.ValidationError(f'Fila {cell.row}: no se admiten fórmulas; pega valores.')
                        value = cell.value
                        if isinstance(value, (date, datetime)):
                            value = value.strftime('%Y-%m-%d')
                        row.append('' if value is None else str(value))
                    if row[-1]:
                        raise forms.ValidationError('Hay columnas adicionales a la plantilla.')
                    rows.append(row[:-1])
                while rows and not any(rows[-1]):
                    rows.pop()
                if len(rows) > MAX_ROWS + 1:
                    raise forms.ValidationError('Máximo 200 filas de datos por archivo.')
            finally:
                workbook.close()
    except (UnicodeError, csv.Error, zipfile.BadZipFile, KeyError, ValueError, OSError, ParseError, DefusedXmlException) as exc:
        raise forms.ValidationError('Archivo ilegible. Usa la plantilla CSV UTF-8 o XLSX sin fórmulas.') from exc
    if not rows or [str(x).strip() for x in rows[0]] != COLUMNS:
        raise forms.ValidationError('Las columnas no coinciden. Descarga la plantilla y conserva su encabezado y orden.')
    if len(rows) < 2:
        raise forms.ValidationError('La plantilla no contiene jugadores.')
    return rows[1:]


def fingerprint(player):
    if not player:
        return None
    fields = {key: str(getattr(player, key) or '') for key in COLUMNS}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def validate_rows(rows, update=False):
    result, errors, seen = [], [], set()
    existing = {}
    for p in Jugador.objects.all():
        existing.setdefault(limpiar_rut(p.rut), []).append(p)
    for number, row in enumerate(rows, 2):
        if not any(str(x).strip() for x in row):
            continue
        try:
            if len(row) != len(COLUMNS):
                raise forms.ValidationError('Cantidad de columnas incorrecta.')
            values = dict(zip(COLUMNS, [str(x).strip() for x in row]))
            rut = validar_y_formatear_rut(values['rut'])
            key = limpiar_rut(rut)
            if key in seen:
                raise forms.ValidationError('RUT duplicado dentro de la planilla.')
            seen.add(key)
            matches = existing.get(key, [])
            if len(matches) > 1:
                raise forms.ValidationError('Hay RUT equivalentes duplicados en la base; revisa el registro manualmente.')
            player = matches[0] if matches else None
            if player and not update:
                raise forms.ValidationError('El RUT ya existe. Activa actualización si deseas reemplazar sus datos.')
            if player and player.rut != rut:
                raise forms.ValidationError('El RUT existente no está normalizado; requiere revisión para conservar su cuenta.')
            try:
                date.fromisoformat(values['fecha_nacimiento'])
            except ValueError:
                raise forms.ValidationError('Fecha de nacimiento: usa AAAA-MM-DD.')
            before = fingerprint(player)
            form = JugadorForm(values, instance=player)
            if not form.is_valid():
                raise forms.ValidationError('; '.join(f'{field}: {", ".join(msgs)}' for field, msgs in form.errors.items()))
            born = form.cleaned_data['fecha_nacimiento']
            from django.utils import timezone
            today = timezone.localdate()
            minor = today.year - born.year - ((today.month, today.day) < (born.month, born.day)) < 18
            if minor and not all(values[k] for k in ('apoderado_nombre', 'apoderado_rut', 'apoderado_telefono')):
                raise forms.ValidationError('Menor: nombre, RUT y teléfono del apoderado son obligatorios.')
            values['rut'] = rut
            values['fecha_nacimiento'] = born.isoformat()
            values['apoderado_rut'] = form.cleaned_data['apoderado_rut']
            result.append({'numero': number, 'values': values, 'pk': player.pk if player else None,
                           'before': before, 'accion': 'Actualizar' if player else 'Crear'})
        except forms.ValidationError as exc:
            errors.append({'numero': number, 'motivo': '; '.join(exc.messages)})
    return result, errors
