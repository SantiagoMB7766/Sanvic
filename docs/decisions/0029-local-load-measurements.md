# 0029 · Medición de carga local sobre bases desechables

La [issue #57](https://github.com/SantiagoMB7766/Sanvic/issues/57) pide conocer el comportamiento del backend local bajo carga sintética. El `benchmark` existente mide en serie la salud y una página de alertas; no ejercita concurrencia, escrituras simultáneas, duplicados ni saturación. Se añade `loadtest` como comando separado para no alterar los valores de referencia ya publicados.

Cada ensayo crea una instancia desechable dentro del directorio privado: enlace al entorno instalado, configuración, credenciales nuevas y SQLite recién inicializada. El backend se arranca como proceso hijo aislado y se termina al final del ensayo. La base de la demo no se toca y no se reutilizan credenciales.

Las peticiones usan una conexión HTTP persistente por trabajador. Abrir una conexión por petición medía también el agotamiento de puertos efímeros del equipo, no solo el backend. Tras un error se cierra esa conexión antes de la siguiente operación; una petición cuyo resultado es incierto se contabiliza y nunca se repite. Los percentiles de cada fase describen todas las muestras, incluidas las fallidas. El orden de concurrencia se invierte en repeticiones pares para reducir efectos de calentamiento; las series son descriptivas y no intervalos de confianza.

Los límites son deliberadamente conservadores: hasta 5 cargas de 0–20.000 eventos acotadas por `max_events`, concurrencia 1–16, 1–2.000 escrituras, 1–5.000 lecturas y 1–3 repeticiones. El ensayo no desactiva los límites de la aplicación: cuando la base alcanza `max_events`, la sonda de saturación espera `HTTP 507`. Tampoco se ejecuta con los servicios de la instancia activos.

El resultado separa admisión, lectura, escritura concurrente, duplicado, conflicto, saturación y recuperación. Publica p50/p95/p99, estados HTTP, errores de transporte, CPU/RSS de `ps`, bytes y conteos de SQLite y `quick_check`. Una muestra de RSS no es memoria exclusiva ni pico, y la resolución de CPU de `ps` es de 10 ms. Los números describen un equipo y una configuración; no acreditan capacidad de despliegue ni sustituyen la evaluación con cámara, inferencia o navegador.

Comandos, límites y una referencia medida están en [Operación local](../LOCAL_OPS.md).
