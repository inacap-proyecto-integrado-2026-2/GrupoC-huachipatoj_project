import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone
from .models import Jugador, Evaluacion


def document_path(instance, filename):
    return f'justificativos/{uuid.uuid4().hex}.{filename.rsplit(".", 1)[-1].lower()}'


class Justificativo(models.Model):
    evaluacion = models.ForeignKey(Evaluacion, on_delete=models.PROTECT)
    archivo = models.FileField(upload_to=document_path)
    motivo = models.CharField(max_length=250)
    estado = models.CharField(max_length=12, default='pendiente', choices=[('pendiente', 'Pendiente'), ('aprobado', 'Aprobado'), ('rechazado', 'Rechazado')])
    observacion_revision = models.CharField(max_length=250, blank=True, default='')
    revisado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='justificativos_revisados',
    )
    hash_documento = models.CharField(max_length=64, blank=True, default='')
    creado = models.DateTimeField(auto_now_add=True)


class Equipo(models.Model):
    codigo = models.CharField(max_length=40, unique=True)
    nombre = models.CharField(max_length=100)
    detalle = models.CharField(
        max_length=160,
        blank=True,
        default='',
        help_text='Talla, marca, color u observación breve (ej: Talla 25 · Rojas).',
    )
    cantidad_total = models.PositiveIntegerField(
        default=1,
        help_text='Stock total disponible en el club para este implemento.',
    )
    estado = models.CharField(
        max_length=20,
        choices=[('bueno', 'Bueno'), ('desgastado', 'Desgastado'), ('reparacion', 'En reparación')],
        default='bueno',
    )

    @property
    def cantidad_prestada(self):
        if hasattr(self, '_cantidad_prestada'):
            return self._cantidad_prestada
        return self.prestamo_set.filter(devuelto__isnull=True).aggregate(total=models.Sum('cantidad'))['total'] or 0

    @property
    def cantidad_disponible(self):
        return max(0, self.cantidad_total - self.cantidad_prestada)

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class Prestamo(models.Model):
    equipo = models.ForeignKey(Equipo, on_delete=models.PROTECT)
    jugador = models.ForeignKey(Jugador, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=1)
    fecha = models.DateTimeField(auto_now_add=True)
    fecha_limite = models.DateField(null=True, blank=True)
    devuelto = models.DateTimeField(null=True, blank=True)

    @property
    def vencido(self):
        return bool(self.devuelto is None and self.fecha_limite and self.fecha_limite < timezone.localdate())

    @property
    def dias_atraso(self):
        if not self.vencido:
            return 0
        return (timezone.localdate() - self.fecha_limite).days


class Rutina(models.Model):
    jugador = models.ForeignKey(Jugador, on_delete=models.PROTECT)
    titulo = models.CharField(max_length=120)
    ejercicios = models.TextField(help_text='Describe ejercicios, repeticiones, duración y descansos.')
    objetivo = models.CharField(max_length=250)
    fecha = models.DateField()
    completada = models.BooleanField(default=False)
    observaciones = models.TextField(blank=True)


class Auditoria(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    accion = models.CharField(max_length=250)
    fecha = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=150, blank=True, editable=False)
    ip = models.GenericIPAddressField(null=True, blank=True, editable=False)
    huella = models.CharField(max_length=64, blank=True, editable=False)


class Autorizacion(models.Model):
    jugador = models.ForeignKey(Jugador, on_delete=models.PROTECT)
    apoderado = models.CharField(max_length=150)
    fecha = models.DateField()
    responsable = models.CharField(max_length=150)
    estado = models.CharField(max_length=12, choices=[('pendiente', 'Pendiente de revisión'), ('vigente', 'Vigente'), ('revocada', 'Revocada')], default='pendiente')
    archivo = models.FileField(upload_to=document_path)
    hash_documento = models.CharField(max_length=64, blank=True, default='')
    ip_registro = models.GenericIPAddressField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False)


class VinculoApoderado(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    jugador = models.ForeignKey(Jugador, on_delete=models.CASCADE, related_name='tutores')
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['usuario', 'jugador'], name='tutor_jugador_unico')]


class ImportacionPlantel(models.Model):
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    creado = models.DateTimeField(auto_now_add=True)
    filas = models.JSONField(default=list)
    consumida = models.BooleanField(default=False)


def latest_authorization_pks():
    """Devuelve los PKs de la versión más reciente de autorización por jugador."""
    seen = set()
    pks = []
    for pk, player_id in Autorizacion.objects.order_by('-creado', '-pk').values_list('pk', 'jugador_id'):
        if player_id not in seen:
            seen.add(player_id)
            pks.append(pk)
    return pks
