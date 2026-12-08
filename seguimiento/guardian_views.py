from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from .models import Jugador, VinculoApoderado
from .roles import ROL_ADMIN, role_required


def portal_players(user):
    return Jugador.objects.filter(
        Q(rut=user.username) | Q(tutores__usuario=user, tutores__activo=True)
    ).distinct().order_by('nombre_completo')


def selected_player(request, players):
    key = request.GET.get('jugador') or request.POST.get('jugador_portal')
    if not key:
        return players.first()
    if not key.isascii() or not key.isdecimal() or len(key) > 18:
        raise Http404
    return get_object_or_404(players, pk=int(key))


class TutorForm(forms.ModelForm):
    nuevo_usuario = forms.CharField(max_length=150, required=False, label='O crear usuario de apoderado')
    nombre = forms.CharField(max_length=150, required=False, label='Nombre del nuevo apoderado')
    class Meta:
        model = VinculoApoderado
        fields = ['usuario', 'activo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['usuario'].required = False
        self.fields['usuario'].queryset = User.objects.filter(is_staff=False, is_active=True).exclude(
            username__in=Jugador.objects.values('rut'))

    def clean(self):
        data = super().clean()
        username = data.get('nuevo_usuario', '')
        if bool(data.get('usuario')) == bool(username):
            raise forms.ValidationError('Selecciona una cuenta existente o escribe un nuevo usuario, solo una opción.')
        if username:
            if not data.get('nombre'):
                self.add_error('nombre', 'Ingresa el nombre del apoderado.')
            User._meta.get_field('username').run_validators(username)
            if User.objects.filter(username__iexact=username).exists():
                self.add_error('nuevo_usuario', 'Este usuario ya existe.')
        return data


@role_required(ROL_ADMIN)
def guardian_link(request, pk):
    from .pilot_views import log
    player = get_object_or_404(Jugador, pk=pk)
    form = TutorForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.cleaned_data['usuario']
            if not user:
                import secrets
                password = secrets.token_urlsafe(15)
                user = User.objects.create_user(form.cleaned_data['nuevo_usuario'], password=password,
                                               first_name=form.cleaned_data['nombre'])
                messages.success(request, f'Usuario: {user.username} · Contraseña temporal: {password}')
            VinculoApoderado.objects.update_or_create(
                usuario=user, jugador=player,
                defaults={'activo': form.cleaned_data['activo']})
            log(request, f'Actualizó vínculo tutor {user.pk} / jugador {pk}')
        messages.success(request, 'Vínculo actualizado. El tutor solo accede a sus jugadores vinculados.')
        return redirect('jugadores')
    return render(request, 'seguimiento/form.html', {
        'form': form, 'titulo': f'Vincular apoderado: {player.nombre_completo}',
        'ayuda': 'Selecciona una cuenta no técnica existente. Desmarca Activo para retirar su acceso a este jugador. Verifica la identidad antes de vincularla.',
        'cancel_url': reverse('jugadores'),
    })
