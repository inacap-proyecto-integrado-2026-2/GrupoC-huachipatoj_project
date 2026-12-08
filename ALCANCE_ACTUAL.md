# Alcance actual — Evaluación Final / CD Huachipato

Portal web desplegable en **Vercel + Supabase** (PostgreSQL + Supabase Storage privado) con soporte PWA instalable y modo local aislado (`LOCAL_SQLITE=1` con SQLite en modo `WAL` vía `seguimiento/sqlite_config.py`).

## Funcionalidades vigentes

- **Asistencia en cancha (`/pista/`):** botones táctiles (`>= 44×44 px`) para `Presente`, `Atraso`, `Ausente` y `Justificado` (solo con justificativo aprobado), bloqueo automático de `Presente`/`Atraso` a menores sin autorización vigente, notas técnicas `1–10` (Frenado, Pase, Tiro), filtro por jugador/RUT, guardado automático asíncrono y **respaldo local en `sessionStorage`** por usuario ante caídas temporales de red en cancha.
- **Planificación y calendario (`/calendario/`):** vistas mensual, semanal y listado, con **repetición semanal (1 a 12 semanas)** al programar entrenamientos futuros, preservación histórica ante cancelaciones y eliminación segura solo de clases programadas sin evaluaciones.
- **Plantel, apoderados e importación (`/jugadores/`, `/jugadores/importar/`, `/evaluaciones/`):** validación chilena de **RUT Módulo 11**, importación masiva `.csv`/`.xlsx` (hasta 200 filas, plantilla descargable, previsualización y confirmación transaccional atómica sin crear cuentas ni autorizar menores automáticamente), búsqueda instantánea, vínculo de apoderados (`/jugadores/<pk>/apoderado/`), historial con gráfico Canvas 2D interactivo, exportación CSV segura y generación/restablecimiento de acceso al portal sin exponer contraseñas en auditoría.
- **Portal familiar / del alumno (`/`):** resumen de asistencias y promedio técnico, selector de deportistas vinculados para apoderados, gráfico evolutivo, **próximos entrenamientos**, **préstamos de equipamiento vigentes**, **estado de autorización de apoderado**, rutinas y envío de justificativos. Las `observacion_privada` nunca se muestran ni exportan al alumno o apoderado.
- **Cumplimiento documental y auditoría (Ley 19.628 / reforma Ley 21.719):**
  - RBAC mediante grupos explícitos (`Administrador`, `Entrenador`, `Asistente`; cuentas `is_staff` sin grupo quedan bloqueadas con `403`) y vista de administración `/equipo-tecnico/`.
  - Archivos privados PDF/JPG hasta **4 MB** con verificación de firma binaria, huella de integridad **SHA-256**, IP de registro y versionamiento inmutable en autorizaciones (cada actualización conserva la evidencia anterior), bloqueo de participación de menores sin autorización vigente, bitácora de auditoría con actor/IP/huella `SHA-256` exportable a CSV y panel `/admin/` en modo solo lectura para evidencias.
  - Descargas autenticadas en servidor (`FileResponse` privado), cabeceras HTTP de seguridad (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`) y cookies `HttpOnly` / `SameSite=Lax`.
- **Inventario del club (`/inventario/`) y reportes (`/reportes/`):** búsqueda rápida de equipamiento/préstamos, estado de conservación al devolver y descarga de informes mensuales PDF/CSV.

## Límites conocidos declarados al cliente

- Los controles técnicos implementados respaldan la custodia y trazabilidad documental (Ley 19.628 / reforma Ley 21.719 vigente desde el 1 de diciembre de 2026), pero no constituyen certificación legal ni sustituyen la firma electrónica avanzada o revisión jurídica institucional.
- No incluye cobros/mensualidades, ficha médica clínica ni notificaciones push/SMS externas (fuera de alcance del proyecto TIHI43).
- El restablecimiento de clave del apoderado/alumno se realiza mediante el cuerpo técnico o administrador desde el sistema.
