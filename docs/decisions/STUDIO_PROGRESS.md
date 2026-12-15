# DEC-M-STUDIO-PROGRESS r1 · propuesta R3 de Miguel, no adoptada

Reutilizar #321 (host de Studio en loopback, autenticación, turno, subproceso,
diario SQLite, control por intento, recuperación y revisión) y #322 (mesa
procedural). Habilitación exclusivamente con las dos opciones del laboratorio.
Requiere acuerdo y cotejo antes de integrar. No sustituir el modo anterior.

1. Solo 600 cuadros, un ciclo a 40 ms de contenido, BGR 180 × 320. Tres
   tramos 256/256/88. Reloj monotónico de entrega distinto del PTS global.
   Consumidor síncrono: sin cola de entrada ni recuperación en ráfagas. El
   trabajador conserva como máximo un tramo de imágenes (44 236 800 B de
   payload, no RSS) y carga DINOv2-S y V4 CPU una vez por intento. Misma
   base de la mesa de `studio_import` en cada inicio. El adaptador solo
   devuelve filas al terminar el tramo. Sin predicciones provisionales.
2. Identidad de fuente = versión, NumPy y hashes de generador, escena y
   transporte. No es el hash de un archivo. Reloj local i/25 y mapa global
   exactos. El transporte calcula SHA-256 incremental sobre BGR, ligado al
   mapa y al recuento en un recibo propio, nunca un acuse PyAV #319.
   Verificar continuidad, fronteras y EOF final estricto. Entregas parciales
   no se guardan. Reiniciar productor, ventana y plantilla en cada corte.
   No fusionar resultados entre tramos. El hash del trabajador participa en
   la receta: no reanudar trabajos de otro código.
3. Mismo bloqueo del host, diario desechable separado, permiso único con
   máximo de 300 s desde el inicio. Mantener el límite de ocho concesiones
   del diario y supervisión de #321. Un solo JPEG provisional reemplazable
   por intento, vía el mismo IPC, cada ≥250 ms o fin de tramo; el navegador
   consulta en serie. Revisar permiso, propietario, intento, caducidad y
   retirada antes de mostrar. Pausa al cierre; cancelación mata el grupo
   y deja el prefijo; reanudación explícita desde el primer tramo pendiente.
   Reproducir sin inferencia regenerando y verificando el tramo completo y
   el JPEG de confirmación. La integridad local no protege contra el propio
   custodio. Tampoco resuelve la autoridad durable de modelo de R02.
4. Aceptación: sin adelantos tras consumidor lento, ni admisión de huecos,
   mezcla de intentos, segundo ciclo o EOF falso. Cotejar continuidad tras
   reinicio, veto de retirada, geometría móvil y escritorio, revisión y purga.
   No exigir una acción para admitir el transporte. No extrapolar a cámara.

## DEC-M-OBJECT-ACTION r1 · propuesta R3 separada, sin implementación

Solo el productor científico aprobado puede declarar la relación. Referencia
auxiliar opcional fuera de v1: origen, receta/perfil y revisión, intento,
segmento, ID de evento y de pista **local**, observaciones causales compartidas
(índices, PTS originales y geometría/orientación), estado acreditado, ambiguo
o interrumpido y motivo. Rechazar mezclas de revisión, tiempo, geometría,
segmento e intento; clave idempotente por evento y referencia. Ausencia de
vínculo significa desconocido. Una pista perdida termina su alcance. No
convertir puntuación de detector en probabilidad de acción ni usar Bottle39.
Santiago debe precisar si existe emisor compatible y aprobar vectores antes
de conectar; Miguel conserva y representa únicamente la salida acordada.

## MVP22 · límite del prototipo

`studio_import.clock_guard` solo contrasta bytes inmutables ya bajo custodia
con alcance y autorización de reloj vigentes (dos relojes, identidad, tamaño,
dueño, trabajo e intento). Da un callback de la forma solicitada por el
preflight de #327; denegación terminal en esa instancia. No concede permisos
ni implementa una autoridad. Sin caller, lectura, decodificación ni transporte
HTTP. Falta custodio que autentique finalidad y origen, enlace del inspector
aislado y cotejo bilateral. No usar `DrawingGrant` para medios reales. La
fuente progresiva real necesita contrato de pérdidas y reloj propio.
Archivo real, dispositivos y red siguen deshabilitados.
