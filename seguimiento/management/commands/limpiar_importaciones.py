from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from seguimiento.models import ImportacionPlantel


class Command(BaseCommand):
    help = 'Elimina previsualizaciones vencidas; no toca jugadores ni auditoría.'

    def handle(self, *args, **options):
        count, _ = ImportacionPlantel.objects.filter(creado__lt=timezone.now() - timedelta(minutes=30)).delete()
        self.stdout.write(f'Previsualizaciones eliminadas: {count}')
