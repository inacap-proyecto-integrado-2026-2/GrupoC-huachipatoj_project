# Comprobación automatizada de Huachipato

En Windows, con Python instalado, abrir `PROBAR.cmd`. Crea un entorno exclusivo, instala requirements-dev.txt (requiere Internet) y ejecuta verificar_proyecto.py. No inicia el servidor web.

Con las dependencias ya instaladas también se puede ejecutar:

```powershell
.\.venv-pruebas\Scripts\python.exe verificar_proyecto.py
```

El ejecutor comprueba la configuración de Django, detecta cambios de modelos sin migración y descubre los tests de seguimiento. Incluye 31 métodos funcionales en tests.py/test_planning.py, 5 de validación de SECRET_KEY en test_secret_key.py, 6 de eliminación de cuentas en test_account_delete.py, 5 de filtros en test_filters.py, 7 de entradas y cierre documental en test_input_security.py, 9 de control de acceso RBAC/IDOR/CSRF en test_access_control.py, 8 de endurecimiento/apoderados/consentimiento/WAL en test_hardening.py y 9 de importación masiva CSV/XLSX en test_import.py (80 en total).

Las pruebas abarcan páginas, evaluaciones, permisos, préstamos, rutinas, documentos, RUT, cuentas, portal del jugador, calendario, reportes y roles. Supabase Storage se prueba mediante respuestas simuladas, no contra la nube real.

Cada ejecución deja un informe con el detalle, errores y resultado final en resultados_pruebas. Un fallo devuelve código 1. No se ocultan ni corrigen automáticamente los problemas.

La configuración exclusiva miproyecto/test_settings.py desactiva la carga de .env, selecciona SQLite en memoria y usa una carpeta temporal para los archivos. No usa la base local de la aplicación ni credenciales de producción. Los datos de prueba se descartan al finalizar.

Pasar esta suite no demuestra cobertura total, funcionamiento visual en navegador, rendimiento con muchos usuarios, seguridad del despliegue o cumplimiento ISO/OWASP. Estas comprobaciones necesitan pruebas y evidencias adicionales.

Las pruebas adicionales comprueban identificadores de sesión inválidos, fechas extremas, series sin creación parcial, texto largo, escape HTML, JSON malformado e inmutabilidad de un justificativo aprobado. No sustituyen el ensayo público en celular ni la matriz de 15 casos de la entrega.
