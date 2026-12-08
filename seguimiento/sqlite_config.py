"""Configuración por conexión; nunca envía PRAGMA a PostgreSQL."""
def configure_sqlite(sender, connection, **kwargs):
    if connection.vendor != 'sqlite':
        return
    name = str(connection.settings_dict['NAME'])
    if name == ':memory:' or 'mode=memory' in name:
        return
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA journal_mode=WAL')
        if cursor.fetchone()[0].lower() != 'wal':
            raise RuntimeError('No se pudo habilitar WAL en SQLite.')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.execute('PRAGMA busy_timeout=5000')
