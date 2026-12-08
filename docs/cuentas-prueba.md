# Cuentas para la evaluación del sistema

Fecha de revisión: 8 de diciembre de 2026.

URL pública: https://huachipato-cdh.vercel.app/

## Inventario confirmado

Las siguientes cuentas fueron verificadas directamente en producción (Supabase + Vercel) para las demostraciones por rol. Las contraseñas no se almacenan en el repositorio público y se entregan por canal privado.

| Perfil | Usuario | Evidencia disponible | Uso sugerido en evaluación |
|---|---|---|---|
| Administrador del club | `Diego` | Cuenta activa, rol Administrador. | Cuenta personal del integrante. |
| Superusuario / administrador | `Daniel` | Cuenta activa con distintivo Superusuario. | Reservada a administración del proyecto. |
| Administrador de prueba | `demo.admin` | Cuenta activa verificada en Supabase. | Cuenta dedicada para gestión de equipo técnico y auditoría. |
| Entrenador titular | `demo.entrenador` | Cuenta activa verificada en Supabase. | Cuenta dedicada para cancha, justificativos, autorizaciones e importación. |
| Profesor asistente | `demo.asistente` | Cuenta activa verificada en Supabase. | Cuenta dedicada para asistencia en cancha/calendario y validar bloqueo `403` en módulos sensibles. |
| Deportista demo (Sub-15) | `22.222.222-2` *(o `222222222`)* — Tomás Vera `[DEMO]` | Cuenta activa con autorización vigente, evaluaciones de diciembre y rutinas. | Demostración del portal de deportista con ingreso flexible por RUT. |
| Deportista demo (Escuelita) | `11.111.111-1` *(o `111111111`)* — Martina Lagos `[DEMO]` | Cuenta activa con autorización pendiente y justificativo pendiente en diciembre. | Demostración de alerta de autorización pendiente y envío/estado de justificativo. |
| Apoderado vinculado | `apoderado.demo` | Cuenta activa vinculada vía `VinculoApoderado` a Martina Lagos y Tomás Vera. | Demostración del portal familiar multi-deportista (selector de hijos vinculados). |

**Estado:** Todas las cuentas de prueba de los perfiles (`Administrador`, `Entrenador`, `Asistente`, `Deportista` y `Apoderado`) y los datos de diciembre 2026 están sincronizados en producción.

## Preparación final para el docente

1. Usar `demo.admin`, `demo.entrenador` y `demo.asistente` para la evaluación, conservando las cuentas personales de los integrantes.
2. Confirmar qué cuenta ficticia de deportista se entregará y comunicar su usuario por privado si corresponde a un identificador personal.
3. Cerrar sesión e ingresar con cada cuenta; comprobar una acción permitida y una denegada de la tabla siguiente, también mediante URL directa.
4. Registrar fecha y resultado del ensayo, sin marcar como aprobado lo que no se haya ejecutado.
5. Entregar las contraseñas al docente por un canal privado. No incluirlas en este archivo, commits, issues o capturas públicas.

## Recorrido por perfil

| Perfil | Acción permitida para demostrar | Acción que debe rechazarse |
|---|---|---|
| Administrador | Gestionar cuentas y roles. | Eliminar su propia cuenta o un superusuario. |
| Entrenador | Gestionar jugadores, evaluaciones y justificativos. | Entrar a la administración de equipo técnico. |
| Asistente | Evaluar en pista y consultar calendario/rutinas. | Entrar a justificativos, autorizaciones, auditoría o gestión de cuentas. |
| Deportista | Consultar su portal y completar sus rutinas. | Entrar a equipo técnico o a pantallas de gestión del entrenador. |

Probar las restricciones accediendo también a las rutas directamente; ocultar un botón no demuestra autorización en servidor. Usar registros ficticios para cualquier operación de modificación o eliminación.

## Comprobación pública y móvil

Diego confirmó el 17 de noviembre de 2026 que la URL es pública y que puede ingresar desde un celular. Es una comprobación reportada por el integrante, no una ejecución observada por el asistente. No se registraron modelo del dispositivo, navegador ni resultados de todos los flujos; esos detalles siguen pendientes.

Las contraseñas se entregan al docente por un canal privado acordado por el equipo. Este repositorio público no contiene las credenciales de acceso de producción.
