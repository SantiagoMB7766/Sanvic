# DEC-M-STUDIO-JOBS r2 · propuesta R3 para #280

Extensión de [DEC-S-MVP15-PERSIST r1](MVP16.md). El laboratorio integrado en
#320 no autorizaba conectar el diario. Este candidato requiere acuerdo y
cotejo de implementación, independientes de la revisión de #320.

- Un host local, bloqueo POSIX de directorio y un turno de inferencia
  compartido. `POST /studio/jobs` privado de Studio, JSON ≤512 bytes,
  sesión revisor. Se coteja digest y vencimiento contra la instantánea de
  credenciales del arranque; editar el fichero no revoca sesiones en caliente.
  Reiniciar sustituye las sesiones. `list`, `start` (nonce UUID y 600/1500), `pause`/`cancel`
  (intento), `resume`/`play`/`review`/`revoke`/`delete` (trabajo e intento).
  `play` y `review` identifican la acción por ordinal global del prefijo
  inmutable. Revisión primera escritura, repetición idéntica admisible.
  Sin rutas de medios, URLs, tokens en SQLite ni API pública nueva.
- El nonce limita reenvíos; máximo ocho concesiones en cinco minutos,
  incluidos intentos fallidos. Permiso separado de la sesión, revisión nueva
  por concesión. `jobs-r1` separado sin migración. Un cambio de boot retira
  las concesiones. Tras reinicio del host solo el mismo principal con nueva
  sesión puede volver al prefijo dentro del plazo. Se confía en un único
  custodio de la cuenta local: `reviewer` no acredita personas distintas.
- El supervisor revalida la sesión por IPC en cada observación y antes de
  confirmar, comprueba los plazos y recoge el grupo de procesos si falla,
  se cancela o se queda sin respuesta (45 s, salida 5 s; reproducción 15 s).
  La desconexión del navegador no es revocación. Tras muerte del padre hay
  vigilancia en el hijo; los temporales del intento están en el workspace
  privado recuperable. No garantiza limpieza instantánea tras caída total.
- Revocación o eliminación retira lógicamente partes, evidencia y revisiones.
  r2: una marca positiva vacía y privada por concesión se crea antes del
  commit inicial. Si el hijo posee la escritura y espera permiso IPC, el host
  deniega nuevos accesos, retira la marca y sincroniza el directorio, recoge
  el grupo y purga tras rollback antes de confirmar. Sin marca al arrancar,
  incluso tras fallo SQLite, se retira el trabajo; no se migran permisos r1.
  La marca no sustituye al diario ni da acceso por sí sola. Un fallo de disco
  no se acusa como éxito: denegación en memoria y reintento mientras viva el
  host. Si tampoco se pudo persistir la retirada de la marca, una caída
  antes del acuse no demuestra retirada durable; verificar al reabrir.
  La reproducción comprueba el permiso durante la lectura y antes de
  responder; cancelación y cierre esperan al hilo dueño del turno y al
  decodificador. No se sirve una respuesta tardía tras caducar.
  El barrido se ejecuta al abrir, cada segundo mientras vive el host y al
  cerrar. Con el host apagado la limpieza física espera a la siguiente apertura.
  El recibo temporal del permiso no es un registro de auditoría permanente.
  No se promete borrado forense, retirada de copias ni protección ante el
  dueño del SO. La UI consulta cada 1/3 s (activo/reposo), oculta al vencer,
  perder visibilidad o fallar la consulta. Otra pestaña puede tardar un sondeo
  en retirar contenido ya entregado.
- PyAV prepara/decodifica en hijo; OpenCV presenta el JPEG del dibujo
  180×320 con 70 columnas por lado y coordenadas escaladas a 640². Se cotejan
  el JPEG original de confirmación y el acuse completo antes de servir.
  Se persisten decisiones y trazas acotadas por segmento, sin embeddings;
  no se unen ventanas ni trayectorias tras el corte. Un extractor por intento.
  No se modifica V4, su productor ni la cadencia sintética.

Pendiente: cotejar alcance de custodia, sesión única, duración, semántica al
cerrar, barrido, fallo de almacenamiento y límites de aislamiento. Sin
activación general, cámaras, grabaciones reales, evaluación ni TEST.
