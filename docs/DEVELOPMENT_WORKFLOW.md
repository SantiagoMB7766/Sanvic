# Flujo de desarrollo paralelo

Esta guía amplía el [protocolo vigente](COLABORACION.md). Las protecciones existentes y el flujo de PR/CI siguen vigentes. El [reparto de responsabilidades](TEAM.md) está aprobado; las variantes de nombres de ramas y los contratos propuestos son decisiones separadas. Un acuerdo de equipo no levanta por sí mismo las dependencias registradas en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48). El merge requiere la autorización correspondiente.

## Antes y después de programar

1. Leer `AGENTS.md`, README, roadmap y documentación del módulo. Comprobar el árbol, ejecutar `git fetch origin` y revisar `origin/main`, ramas, issues y PR. Actualizar `main` por fast-forward solo si es seguro, y crear rama independiente desde la base comprobada.
2. Elegir una issue autorizada. Reservarla con un comentario: persona, rama, objetivo, archivos, contratos compartidos, dependencias y estado. Volver a comprobar solapamientos antes de editar. Para tocar un módulo de la otra línea o una interfaz compartida, justificar y acordar alcance y compatibilidad en la issue antes de editar.
3. Trabajar con cambios cohesivos y datos de prueba sintéticos; acordar cualquier acceso a datos autorizados. No escribir en `main`, sobrescribir trabajo, reescribir ramas publicadas con force push, borrar ramas ajenas, publicar secretos ni grabaciones personales, contratar servicios de pago sin autorización o eludir protecciones.
4. Probar con el entorno fijado, según `AGENTS.md` y [SECURITY.md](../SECURITY.md). Declarar pruebas ejecutadas, omisiones, resultados y límites. Revisar el diff contra `origin/main`, usar commits descriptivos (`feat:`, `fix:`, `docs:`, `perf:`, `test:`) y abrir PR vinculada. Si cambia un contrato, incluir impacto, migración/versionado y prueba cruzada.
5. Verificar CI en el SHA publicado y confirmar que la base no avanzó. Coordinar conflictos preservando ambos cambios; si hacen falta actualizaciones de base en la rama publicada, no reescribir historial. Actualizar la issue con PR, resultados y pendientes. Tras un merge autorizado, comprobar `main` e informar del estado antes de cerrar tareas.

**Ramas:** se conservan `feat/<issue>-<descripcion>`, `fix/`, `perf/`, `docs/` y `test/`. Para tareas con responsable confirmado se propone admitir `feature/miguel-<descripcion>` y `feature/santi-<descripcion>` como alias de `feat/`, y usar `fix/miguel-<descripcion>` o `fix/santi-<descripcion>`; documentación sigue `docs/<descripcion>`. Incluir el número de issue en la descripción o el primer commit. No renombrar ramas existentes para aplicar la propuesta.

## Tablero y estados

Tablero propuesto: **Sanvic — Development Board**. Usar las issues como fuente de alcance y el tablero para visualizar estado. Prioridades: **P0** desbloquea el trabajo inmediato, **P1** necesario para el MVP, **P2** posterior o condicionado. Solo pasar a *Ready* con dependencias satisfechas, responsable confirmado y fase autorizada.

| Estado | Señal |
|---|---|
| Backlog | Trabajo registrado, todavía no listo o autorizado. |
| Ready | Alcance, permisos, dependencias y responsable confirmados. |
| In Progress | Reserva publicada con rama, alcance y persona. |
| In Review | PR abierta y revisión de código/contrato en curso. |
| Testing | Validación de integración o plataforma pendiente; mantener el resultado en la PR. |
| Blocked | Motivo y dependencia documentados en la issue (etiqueta `Blocked`). |
| Done | Cambios integrados o entregable aprobado, con verificación registrada. |

Campos: **Estado** (`Status`) y **Responsable** (`Assignees`) nativos; **Responsable propuesto** es un campo auxiliar y no prevalece sobre la asignación efectiva. **Prioridad** (P0/P1/P2), **Fase** (`Milestone`), **Área técnica**, **Dependencias** (relaciones nativas; texto como respaldo), **Complejidad** (baja/media/alta) y **Riesgo** (bajo/medio/alto). No copiar información sensible al tablero.

### Habilitar GitHub Projects

El [tablero existente](https://github.com/users/SantiagoMB7766/projects/1/views/1) es privado y está enlazado al repositorio. Santiago es el propietario y Miguel puede editarlo. Los permisos del repositorio no dan acceso automático al Project personal. Si se pierde acceso, comprobar permisos del tablero y scope `project` antes de intentar crear otro. El propietario puede verificar el enlace desde CLI:

```bash
gh auth refresh --hostname github.com --scopes project
gh project view 1 --owner SantiagoMB7766
```

En el Project: **Settings → Manage access → Invite collaborators**, añadir `MiguelMorenoMur` con **Write** para editar elementos (el propietario conserva la administración). Configurar `Status`, campos y agrupación por estado desde el Project, y añadir las issues del roadmap. Miguel necesitará autorizar `project` en su GitHub CLI si va a editar el tablero desde CLI; para solo listar, basta `read:project` y acceso al tablero. Este procedimiento no cambia permisos ni visibilidad del repositorio.
