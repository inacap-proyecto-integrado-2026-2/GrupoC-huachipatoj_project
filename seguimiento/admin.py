from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import Jugador, ClaseEntrenamiento, Evaluacion, Justificativo, Equipo, Prestamo, Rutina, Auditoria, Autorizacion


class ReadOnlyEvidenceAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Jugador)
class JugadorAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('nombre_completo', 'rut', 'categoria', 'fecha_nacimiento', 'contacto_emergencia')
    list_filter = ('categoria',)
    search_fields = ('nombre_completo', 'rut')


@admin.register(ClaseEntrenamiento)
class ClaseEntrenamientoAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('id', 'fecha', 'hora', 'categoria', 'estado', 'profesor')
    list_filter = ('estado', 'categoria', 'fecha')
    search_fields = ('profesor', 'objetivo')


@admin.register(Evaluacion)
class EvaluacionAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('jugador', 'clase', 'asistencia', 'nota_frenado', 'nota_pase', 'nota_tiro')
    list_filter = ('asistencia', 'categoria_registrada')
    search_fields = ('jugador__nombre_completo', 'jugador__rut')


@admin.register(Justificativo)
class JustificativoAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('evaluacion', 'estado', 'revisado_por', 'creado')
    list_filter = ('estado',)
    search_fields = ('evaluacion__jugador__nombre_completo', 'motivo')
    exclude = ('archivo',)
    readonly_fields = ('respaldo_privado', 'hash_documento', 'creado')

    @admin.display(description='Respaldo privado')
    def respaldo_privado(self, obj):
        if not obj or not obj.pk or not obj.archivo:
            return 'Sin archivo'
        url = reverse('archivo_justificativo', args=[obj.pk])
        return format_html('<a href="{}">Descargar respaldo autenticado</a>', url)


@admin.register(Equipo)
class EquipoAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre', 'detalle', 'cantidad_total', 'estado')
    list_filter = ('estado',)
    search_fields = ('codigo', 'nombre', 'detalle')


@admin.register(Prestamo)
class PrestamoAdmin(admin.ModelAdmin):
    list_display = ('equipo', 'jugador', 'cantidad', 'fecha', 'fecha_limite', 'devuelto')
    search_fields = ('equipo__codigo', 'jugador__nombre_completo')


@admin.register(Rutina)
class RutinaAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'jugador', 'fecha', 'completada')
    list_filter = ('completada', 'fecha')
    search_fields = ('titulo', 'jugador__nombre_completo')


@admin.register(Autorizacion)
class AutorizacionAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('jugador', 'apoderado', 'estado', 'fecha', 'responsable')
    list_filter = ('estado',)
    search_fields = ('jugador__nombre_completo', 'apoderado')
    exclude = ('archivo',)
    readonly_fields = ('respaldo_privado', 'hash_documento', 'ip_registro', 'registrado_por', 'creado')

    @admin.display(description='Respaldo privado')
    def respaldo_privado(self, obj):
        if not obj or not obj.pk or not obj.archivo:
            return 'Sin archivo'
        url = reverse('archivo_autorizacion', args=[obj.pk])
        return format_html('<a href="{}">Descargar respaldo autenticado</a>', url)


@admin.register(Auditoria)
class AuditoriaAdmin(ReadOnlyEvidenceAdmin):
    list_display = ('fecha', 'usuario', 'accion')
    search_fields = ('accion', 'usuario__username')
