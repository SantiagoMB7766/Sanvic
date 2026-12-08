# 0030 · Vigilancia y reinicio acotado de servicios locales

La [issue #86](https://github.com/SantiagoMB7766/Sanvic/issues/86) cubre el caso en que un proceso local sigue vivo pero deja de responder. Hasta ahora el supervisor solo reaccionaba a la salida del hijo; un backend bloqueado mantenía la instancia «arrancada» sin atender peticiones.

El supervisor comprueba salud HTTP real, no la existencia del PID: `/api/v1/health` directo y a través del proxy del frontend. Un PID vivo sin respuesta no se considera recuperado. Las comprobaciones empiezan tras `health_grace_seconds` para no confundir el arranque con una caída y se repiten cada `health_interval_seconds`.

Tras `health_failures` comprobaciones consecutivas fallidas se registra un código acotado del lado no sano y se cierra el par mediante los guardianes existentes. El reinicio consume el presupuesto `restart_attempts` y espera de forma exponencial (0,5 s, 1 s, 2 s… hasta 30 s). Al agotarse el presupuesto la instancia queda en `failed`; no hay reinicios infinitos. Solo se señaliza a procesos hijos propios: nunca se leen PIDs de `status.json` para enviar señales, y un servicio ajeno en el puerto sigue provocando un rechazo de arranque.

El supervisor no sustituye SQLite ni credenciales; el backend hace su inicialización habitual y omite migraciones ya aplicadas. La vigilancia está activada por defecto y puede desactivarse con `watchdog: false` con los servicios detenidos. `diagnose` publica el estado, el intervalo y cada incremento del contador de fallos consecutivos. Si el backend está caído, se comprueba la página del frontend sin pasar por el proxy para no atribuir un único fallo a ambos procesos.

Las pruebas suspenden el backend con `SIGSTOP` y verifican la detección con PID vivo, un único reinicio, el respeto al presupuesto agotado y la desactivación, además de conservar la base. El alcance es local y sintético; no se presenta como alta disponibilidad ni como recuperación de servicios externos.
