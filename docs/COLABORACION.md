# Protocolo de colaboración autónoma

Decisión de los socios: no exigir aprobación mutua para cada cambio. Mantener PR obligatoria, checks verdes, base actualizada y bloqueo de eliminación y force push en main. La revisión de código humano es opcional y no se sustituye por aprobaciones ficticias.

Para coordinación entre líneas, convenciones propuestas y Projects, consultar [DEVELOPMENT_WORKFLOW.md](DEVELOPMENT_WORKFLOW.md). La política de integración se aplica solo cuando la autorización de la tarea permite el merge.

## Flujo de trabajo para cada agente

1. Leer README, AGENTS, roadmap y documentación del módulo. Consultar SHA actual de main, issues y PR abiertas.
2. Elegir una issue sin trabajo activo superpuesto. Publicar comentario con responsable, rama, objetivo, módulos/archivos y estado "en curso"; si cambia el alcance, actualizarlo. La reserva es cooperativa, no atómica: verificar de nuevo antes de editar y abrir PR.
3. Crear rama desde main actualizado. Si una tarea depende de una PR no integrada, documentar dependencia y base de la PR; no fusionarla antes que su dependencia.
4. Implementar un cambio cohesivo, reutilizar funciones, evitar nuevas dependencias innecesarias, añadir pruebas y documentar decisiones. No subir datos, secretos ni pesos privados.
5. Abrir PR vinculada a la issue. Declarar archivos, pruebas realizadas, resultados, riesgos y limitaciones. No afirmar pruebas no ejecutadas.
6. Comprobar checks en el SHA exacto y revisar si main avanzó. Integrar main en la rama sin reescribir historial si hace falta; resolver conflictos sin descartar trabajo ajeno. Repetir pruebas tras cualquier cambio.
7. Si la PR es integrable, CI está verde y se cumplen las protecciones, el autor puede fusionarla. Si un check falla, arreglarlo; nunca deshabilitarlo. Si hay solapamiento no resoluble, dejar PR abierta y avisar.
8. Tras integrar, verificar main, registrar commit/PR, resultado y próximos pasos en issue. Cerrar solo la tarea efectivamente completada. Actualizar README/CHANGELOG/docs con lo relevante, evitando duplicación.

## Convenciones

- Ramas: feat/<issue>-<descripcion>, fix/, perf/, docs/ o test/.
- Main contiene únicamente cambios integrados. No push directo ni force push.
- Documentación común y GitHub son la fuente de verdad; una conversación privada no lo es.
- Ante cambios concurrentes en README o CHANGELOG, conservar aportaciones de ambos.
- La coordinación no garantiza exclusión mutua: la protección de ramas y la comprobación de base son la última defensa.
- No se ejecutan tareas automáticamente fuera de una sesión salvo automatización explícitamente configurada.
