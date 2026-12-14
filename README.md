# CD Huachipato — Portal de Seguimiento Deportivo (Hockey en Patines)

**Sitio en producción (Vercel):** <https://huachipato-cdh.vercel.app/>

> 📄 **Informe Final de Cierre y Traspaso Técnico (Continuación E2):**
> - **Ver informe en línea (PDF):** [`docs/Informe_Final_CD_Huachipato.pdf`](docs/Informe_Final_CD_Huachipato.pdf)
> - **Descarga directa PDF:** [Descargar `Informe_Final_CD_Huachipato.pdf`](https://github.com/inacap-proyecto-integrado-2026-2/GrupoC-huachipatoj_project/raw/main/docs/Informe_Final_CD_Huachipato.pdf)
> - **Descarga directa Word editable (`.docx`):** [Descargar `Informe_Final_CD_Huachipato.docx`](https://github.com/inacap-proyecto-integrado-2026-2/GrupoC-huachipatoj_project/raw/main/docs/Informe_Final_CD_Huachipato.docx)

Aplicación web responsiva e instalable (PWA) desarrollada para el cuerpo técnico y deportistas de la **Rama de Hockey en Patines del Club Deportivo Huachipato** (Proyecto Integrado TIHI43 · INACAP).

Permite registrar asistencia y calificaciones técnicas en tiempo real desde la pista, programar entrenamientos semanales, controlar equipamiento en préstamo, resguardar justificativos/autorizaciones bajo criterios de protección de datos personales y generar reportes mensuales en PDF y CSV.

---

## Arquitectura y stack tecnológico

- **Backend:** Django 5.2.17 (Python 3.11+) con autenticación dual (usuario técnico o RUT chileno flexible con/sin puntos ni guión vía `RutAuthenticationBackend`) y control de acceso basado en roles explícitos (**RBAC**: `Administrador`, `Entrenador`, `Asistente`, `Alumno` y apoderados vinculados vía `VinculoApoderado`).
- **Base de datos:** PostgreSQL en **Supabase** (`DATABASE_URL`) para producción/despliegue; SQLite local aislado mediante `LOCAL_SQLITE=1` con modo `WAL` (`seguimiento/sqlite_config.py`) para desarrollo y pruebas.
- **Importación y reportes:** `openpyxl` + `defusedxml` para carga masiva de plantel (`.csv` / `.xlsx` con previsualización y confirmación atómica) y `ReportLab` para informes PDF mensuales.
- **Almacenamiento privado de archivos:** **Supabase Storage** (`seguimiento/storage.py`) para documentos PDF/JPG de hasta **4 MB** (compatibles con Vercel) con validación de firma binaria, huella de integridad **SHA-256** y descarga autenticada en servidor (sin URLs públicas).
- **Frontend:** Plantillas Django + CSS propio (`styles.css`), Vanilla JS (`theme-init.js`, `pista.js`, `history.js`, `layout.js`), gráficos Canvas 2D adaptables al tema, pantalla de inicio de sesión con emblema SVG propio (`cdh-icon.svg`), indicador visual de carga entre vistas (`page-loader`), **panel de diseño y temas** (`Claro`, `Huachipato`, `Oscuro`, `Alto contraste`, densidad, tamaño de texto y ancho de menú lateral persistidos en `localStorage`), cola offline en `sessionStorage` para asistencia en cancha y manifiesto PWA (`/manifest.webmanifest` + ícono SVG propio).
- **Despliegue:** **Vercel** con **WhiteNoise** para archivos estáticos.

---

## Módulos principales

| Módulo | Ruta principal | Descripción |
|---|---|---|
| **Dashboard operativo** | `/` | KPIs del club, próxima sesión en pista, préstamos activos y alertas de pendientes (filtrados según rol RBAC). |
| **Asistencia en cancha** | `/pista/` | Grilla táctil móvil (`>= 44×44 px`: `Presente`, `Atraso`, `Ausente`, `Justificado`), notas `1–10` en Frenado/Pase/Tiro, bloqueo automático a menores sin autorización vigente, observaciones privadas y **respaldo local en `sessionStorage`** por usuario ante pérdida de señal. |
| **Calendario** | `/calendario/` | Vistas Mensual, Semanal y Listado con botón y resaltado de **Hoy**; programación individual o **repetición semanal (1 a 12 semanas)**; filtros por estado/período/categoría; cancelación conservando historial y **eliminación segura solo de clases programadas sin evaluaciones**. |
| **Plantel, apoderados e importación** | `/jugadores/`, `/jugadores/importar/` | Registro e importación masiva (`.csv` / `.xlsx` hasta 200 filas con previsualización y confirmación atómica), validación chilena **RUT Módulo 11**, búsqueda instantánea, estado de habilitación de menores, vínculo de apoderados (`/jugadores/<pk>/apoderado/`), evaluaciones con métricas por jugador (`/evaluaciones/`), historial (`/jugadores/<pk>/`) y exportación CSV segura. |
| **Portal familiar / deportista** | `/` *(alumno / apoderado)* | Resumen personal (y **Vista apoderado** con cambio automático entre hijos vinculados), evolución técnica, próximos entrenamientos, préstamos vigentes, estado de autorización, rutinas y envío de justificativos (sin acceso a `observacion_privada`). |
| **Justificativos y Autorizaciones** | `/justificativos/`, `/autorizaciones/` | Acceso exclusivo para `Entrenador` y `Administrador`. Archivos PDF/JPG hasta **4 MB**, huella **SHA-256**, IP de registro, versionamiento inmutable de autorizaciones (conserva evidencias previas) y cierre definitivo de justificativos revisados. |
| **Inventario del club** | `/inventario/` | Búsqueda por código/equipo/deportista, filtros por conservación y disponibilidad, préstamos únicos activos y devolución con actualización de estado (`Bueno`, `Desgastado`, `En reparación`). |
| **Reportes y Auditoría** | `/reportes/`, `/auditoria/` | Descarga mensual en PDF (ReportLab) y CSV sin observaciones privadas ni ceros por ausencia, más bitácora de auditoría con actor, IP y huella `SHA-256`, filtrable y exportable a CSV, y panel `/admin/` en modo solo lectura para evidencias. |
| **Equipo técnico (RBAC)** | `/equipo-tecnico/` | Alta de cuentas técnicas, cambio de rol (`Administrador`, `Entrenador`, `Asistente`), activación/desactivación, restablecimiento de clave y **eliminación segura** tanto para cuentas técnicas como de deportistas y apoderados conservando historial deportivo. |

---

## Inicio rápido en local (Windows — Modo Seguro SQLite)

Para trabajar sin modificar la base de datos en Supabase aunque exista `.env`, usa el iniciador incluido (define `LOCAL_SQLITE=1` automáticamente):

```powershell
.\INICIAR.cmd
```

Luego abre `http://127.0.0.1:8000/`.

Si ejecutas comandos `manage.py` manualmente en PowerShell:

```powershell
$env:LOCAL_SQLITE = "1"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py cargar_demo
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

> **Precaución:** Nunca ejecutes `cargar_demo` sin `$env:LOCAL_SQLITE = "1"` si tienes un `.env` conectado a la base real en Supabase.

---

## Pruebas automatizadas y verificación H5

### 1. Ejecutor aislado de pruebas (sin `.env` ni BD local)

```powershell
.\PROBAR.cmd
```

O si ya tienes el entorno creado:

```powershell
.\.venv\Scripts\python.exe verificar_proyecto.py
```

Ejecuta `check`, `makemigrations --check --dry-run` y la suite de pruebas usando [`miproyecto/test_settings.py`](miproyecto/test_settings.py) (SQLite en memoria y almacenamiento temporal descartable), guardando un informe en `resultados_pruebas/`. Más detalles en [`PRUEBAS_AUTOMATIZADAS.md`](PRUEBAS_AUTOMATIZADAS.md).

### 2. Verificación de rendimiento (<1 s), seguridad HTTP y RBAC

```powershell
.\.venv\Scripts\python.exe scripts\verificar_h5.py
```

Para auditar cabeceras HTTP y disponibilidad GET de solo lectura sobre el sitio publicado en Vercel:

```powershell
.\.venv\Scripts\python.exe scripts\verificar_h5.py --url https://huachipato-cdh.vercel.app
```

### 3. Pruebas de estrés, volumen y borde (150 deportistas)

```powershell
.\.venv\Scripts\python.exe scripts\prueba_estres.py
```

---

## Variables de entorno (Vercel / `.env`)

Consulta la plantilla [`.env.example`](.env.example). En producción se requieren:

- `SECRET_KEY` (clave privada aleatoria propia; en Vercel/`DEBUG=False` exige al menos **50 caracteres útiles**, **5 distintos** y sin prefijo `django-insecure-` — ver [`SEGURIDAD_SECRET_KEY.md`](SEGURIDAD_SECRET_KEY.md))
- `DEBUG=False`
- `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` (por defecto `huachipato-cdh.vercel.app` y `https://huachipato-cdh.vercel.app`)
- `DATABASE_URL` (PostgreSQL de Supabase — Transaction Pooler `:6543` con SSL)
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_BUCKET`

Al desplegar cambios que incluyan nuevas migraciones de modelos, aplica `manage.py migrate` contra Supabase antes o junto con el push a `main`.

---

## Documentación adicional del repositorio

- [`LEEME.md`](LEEME.md) — Guía operativa completa de módulos y ejecución local.
- [`PRUEBAS_AUTOMATIZADAS.md`](PRUEBAS_AUTOMATIZADAS.md) — Alcance y límites del ejecutor aislado `PROBAR.cmd` (86 tests).
- [`SEGURIDAD_SECRET_KEY.md`](SEGURIDAD_SECRET_KEY.md) — Requisitos y gestión segura de `SECRET_KEY` en Vercel y desarrollo local.
- [`ALCANCE_ACTUAL.md`](ALCANCE_ACTUAL.md) — Alcance funcional vigente y límites declarados del proyecto.
- [`COMPARTIR.md`](COMPARTIR.md) — Instrucciones para compartir en local o desplegar en Vercel + Supabase.
- [`RECORRIDO_DEMO.md`](RECORRIDO_DEMO.md) — Guion paso a paso de demostración con datos `DEMO`.

### Eliminar cuentas

Solo Administrador puede eliminar cuentas desde Equipo técnico y permisos. Selecciona Eliminar cuenta y escribe el usuario exacto en la confirmación. No se permite eliminar la cuenta propia ni superusuarios. La eliminación retira el acceso y conserva la ficha deportiva, evaluaciones, rutinas y documentos; las referencias históricas al usuario eliminado quedan vacías. Se registra la acción del administrador en auditoría.

### Filtros combinados

Justificativos: categoría y fechas de carga o clase. Autorizaciones: categoría y fecha de autorización. Rutinas: fechas y pendientes vencidas. Inventario: conservación y disponibilidad actual (el historial mostrado corresponde a los equipos filtrados). Calendario: estado combinado con período y categoría. Jugadores: estado de cuenta, también aplicado al CSV. Auditoría: fechas. Los rangos incluyen ambos días, muestran errores de validación y se pueden limpiar desde cada pantalla.

### Evidencias de entrega

- [**Informe Final de Cierre y Traspaso Técnico (PDF — ver en GitHub)**](docs/Informe_Final_CD_Huachipato.pdf) · [Descargar PDF](https://github.com/inacap-proyecto-integrado-2026-2/GrupoC-huachipatoj_project/raw/main/docs/Informe_Final_CD_Huachipato.pdf) · [Descargar DOCX editable](https://github.com/inacap-proyecto-integrado-2026-2/GrupoC-huachipatoj_project/raw/main/docs/Informe_Final_CD_Huachipato.docx).
- [Plan de pruebas: 15 casos con resultados locales y evidencia](docs/plan-pruebas.md).
- [Evidencia de pruebas de control de acceso (RBAC, Anti-IDOR y CSRF)](docs/pruebas-control-acceso.md).
- [Validación de resultados, análisis de discrepancias y recomendaciones de mejora](docs/validacion-discrepancias-recomendaciones.md).
- [Guion de exposición (12 min), pruebas en vivo del docente (5 min) y defensa técnica](docs/guion-exposicion-e3.md).
- [Inventario de cuentas de demostración por perfil](docs/cuentas-prueba.md).
