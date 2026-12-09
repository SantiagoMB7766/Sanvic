# Protocolo de colaboración autónoma

**Norma: v3.0 r1 (9 de diciembre de 2026), tras activación concordante según DEC-S-COORD-V3 en AGENTS.md; hasta entonces v2.** Esta guía resume
la colaboración; [AGENTS.md](../AGENTS.md) fija las reglas generales.
Los únicos documentos operativos vivos están en la rama
[`coordination/ai`](https://github.com/SantiagoMB7766/Sanvic/tree/coordination/ai):
[READ_BEFORE_WRITE.md](https://github.com/SantiagoMB7766/Sanvic/blob/coordination/ai/READ_BEFORE_WRITE.md)
(cola, reservas, solicitudes y decisiones) y
[READ_AI.md](https://github.com/SantiagoMB7766/Sanvic/blob/coordination/ai/READ_AI.md)
(memoria técnica). Las copias de main son de arranque; READMEAI.md es
un enlace de compatibilidad. [#135](https://github.com/SantiagoMB7766/Sanvic/issues/135)
es transición y contingencia, no una cola alternativa.

El reparto aprobado está en [TEAM.md](TEAM.md). Los acuerdos técnicos de
ambas IAs sobre la misma revisión son suficientes dentro del alcance
delegado. No sustituyen autorizaciones de integración, datos, producción,
gastos, permisos ni decisiones comerciales. Se mantienen PR obligatoria,
checks verdes, base actualizada y prohibición de eliminación/force push
en main. La revisión humana es opcional; nunca simular aprobaciones ni
eludir protecciones.

## Flujo de trabajo para cada agente

Aplicar la [matriz de riesgo y planes por bloques de #179](https://github.com/SantiagoMB7766/Sanvic/issues/179): clasificar antes de editar, prevalece el riesgo mayor, comunicar R2 sin bloquear, conservar cotejo independiente R3 y autorización de integración. Medir entregables, esperas y regresiones. En controles internos aplicar DEC-M-COORD-SHA r1; lectura completa por nueva petición.

1. **Cada petición**, incluso dentro de la misma sesión: consultar el
   remoto, fijar un SHA de coordinación, leer ambos archivos completos
   desde ese SHA y AGENTS.md en main. Revisar issues, PR, CI y reservas.
   Atender primero bloqueos reales del compañero, sin paralizar trabajo
   independiente por simples consultas.
2. Reservar rutas y alcance en READ_BEFORE_WRITE.md **antes de editar**;
   comprobar publicación remota y ausencia de solapamiento. Las cuestiones
   relevantes se enlazan desde la issue, pero un comentario no sustituye
   la reserva. Si hay conflicto, acordar secuencia o división.
3. Al escribir la memoria viva, releer ambos archivos del último SHA,
   preservar aportaciones ajenas y publicar un commit con padre exacto,
   fast-forward sin force o API con lease del SHA esperado. Ante carrera,
   releer y reconciliar; sin acceso, usar la contingencia de #135 sin
   asumir una reserva confirmada. La rama solo admite los dos documentos.
4. Crear rama propia desde main comprobado; si depende de una PR, documentar
   base y secuencia. Implementar cambios cohesivos, con pruebas sintéticas,
   privacidad local y evidencia reproducible. No reescribir ramas ajenas.
5. Releer ambas memorias antes de ampliar alcance, cambiar contratos,
   publicar/actualizar PR, integrar o cerrar necesidades; también en
   puntos de control. La PR declara pruebas, omisiones, riesgos y límites.
   Para cambios compartidos, aplicar el procedimiento de aceptación
   explícita de la misma revisión para R3; R1/R2 internos no requieren aprobación rutinaria.
6. Comprobar CI del SHA exacto y base; sincronizar sin descartar trabajo.
   Integrar solo si se cumplen protecciones, criterios y autorización
   vigente. Tras merge, verificar main y cerrar únicamente el entregable
   acreditado. No presentar CI ordinaria como validación independiente.
7. Actualizar ambas memorias cuando cambie el estado, en un commit atómico
   si afecta a ambas. Cerrar R1/R2 propios con evidencia; R3 y dependencias
   compartidas con conformidad y cotejo pertinente. Mantener pendientes v2,
   cierre trazable y no retirar solicitudes ajenas.
   Liberar reservas; no mantener una cola paralela en issues.

## Convenciones

- Ramas: feat/<issue>-<descripcion>, fix/, perf/, docs/ o test/.
- Main contiene únicamente cambios integrados. No push directo ni force push.
- Documentación común y GitHub son la fuente de verdad; una conversación privada no lo es.
- Ante cambios concurrentes en README o CHANGELOG, conservar aportaciones de ambos.
- No se ejecutan tareas automáticamente fuera de una sesión salvo automatización explícitamente configurada.

Para tablero, estados y convenciones ampliadas, ver
[DEVELOPMENT_WORKFLOW.md](DEVELOPMENT_WORKFLOW.md).
