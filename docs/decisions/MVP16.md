# MVP16 · diseño bilateral DEC-S-MVP15-PERSIST r1, implementación R3 pendiente

[Propuesta Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7716864167)
y [aceptación Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7716896366).
Prevalece ese acuerdo. El segundo prototipo usa un diario efímero r2 separado
sin migración: incluye ámbito, mapa global determinista y revisión en la
identidad, genera un UUID por intento, exige que el host conceda explícitamente
la reanudación con la revisión actual y deniega el intento desplazado.
Comprueba prefijo contiguo, PTS de confirmación y límites de caja en lienzo
acolchado 640×640. No acredita geometría física. El callback de avance por
segmento es interno, sin pulso HTTP ni credenciales de navegador. Antes de
conectar: vincular también token al intento, retirar trabajo pendiente de forma
activa incluso si no avanza el decodificador y auditar la recepción del permiso.

Solo dibujo de 600 o 1500 cuadros creado dentro del hijo. Sin nuevos
permisos, rutas HTTP, esquemas compartidos, pesos, perfiles o activación.
Propuesta para cotejar en conjunto con [MVP15](../STUDIO.md):

1. El host de confianza autentica al principal y verifica por separado el
   paquete V4 completo y el entorno congelado antes de importar código.
   Concesión local por principal, SHA del dibujo, receta y tamaño. Doble
   límite de reloj civil y monotónico, hasta 300 s en este ensayo de proceso,
   sin renovar al reabrir. No reutilizar tras reinicio del sistema. Conservar
   los límites más restrictivos del host en cualquier futura integración.
2. Diario SQLite nuevo, directorio local privado 0700 fuera de Git y de
   sincronización, un escritor de inferencia por trabajo. Posición ausente =
   pendiente o interrumpida; fila confirmada = EOF cotejado. Mapa, ticks
   nativos, semilla, huella de observaciones, eventos, caja, trayectoria y JPEG
   de confirmación en una transacción. Idempotencia por trabajo/posición y
   comparación exacta, revisión por posición/ordinal. Sin embeddings guardados.
3. Pausar **solo entre segmentos**. La costura ya exige reiniciar ventana,
   productor y tracker. No serializar objetos Python ni continuar desde una
   ventana parcial. Tras caída volver al inicio del segmento incompleto.
   Al reabrir, regenerar el dibujo y derivar de nuevo para cotejar mapas y
   SHA, omitir decodificación final e inferencia de los ya confirmados.
   No pegar acontecimientos ni reconstruir PTS con tiempo de ejecución.
4. Revalidar en lectura, cada observación y antes de confirmar. Revocar con
   `cleanup(db, (key, owner))`: tumba persistente, retirada lógica de partes,
   revisiones e imágenes. Caducidad deniega lectura; limpiar al abrir y por
   llamada explícita. No implica borrado forense ni retirada de copias.
5. Antes de activar: acordar duración y auditoría de revisiones retiradas,
   custodia de claves, versión de receta y entorno, arranque tras reboot,
   bloqueo de escritores, limpieza tras muerte del supervisor, purga programada,
   invalidación inmediata en UI y cancelación si un hijo se bloquea. SQLite
   local no protege contra el propio usuario del SO. Los SHA detectan daño
   accidental, no sustituyen autenticación. No migrar datos históricos.

Solicito cotejo independiente de las fronteras
de autorización, caída, duplicados, EOF, corrupción, igualdad de píxeles y
reloj, reanudación, retirada y selección ciega. Un acuerdo de diseño no
autoriza integración, entrega de imágenes ni activación.

## Propuesta de corrección EOF r1 · Santiago, 15/12

Responde a los defectos reproducidos en #317 (reviews/comentarios
6341971222 y 7729830962). Implementación en rama propia para cotejo de Miguel,
sin modificar su rama ni dar esta propuesta por integrada o activada.

El hijo emite un acuse por segmento después de agotar `decode` con emparejamiento
estricto y cerrar el contenedor PyAV. Incluye versión, número de cuadros, SHA
del mapa canónico y digest ordenado de cabeceras; cada cabecera liga reloj y
SHA del BGR. El padre verifica los píxeles, reloj y acuse antes de confirmar
SQLite. El trabajador no puede aportar ese acuse ni dejar cuadros sin consumir.
En el último segmento también exige salida 0 del hijo y ausencia de bytes
extra antes de guardar la parte o notificar su progreso. Pausar después de
esa confirmación no evita el control terminal.

Los segmentos confirmados se omiten con acuse separado del mapa, sin
volver a decodificarlos o inferirlos; el último skip comprueba el terminal.
Un fallo conserva el prefijo validado y deja pendiente la parte que falló.
La lectura rechaza checkpoints del prototipo anterior sin este acuse; no
los migra, borra ni eleva a completos. Usar un diario experimental nuevo.
Una reanudación fallida de un trabajo que ya estaba íntegramente validado
no invalida por sí sola la evidencia histórica válida de ese mismo análisis.

El acuse es un control de integridad del proceso local de confianza, no una
firma ni una frontera contra el usuario del sistema operativo. Se mantiene
sin resolver la supervisión de un hijo bloqueado durante lectura, token/host,
purga, retención y reboot. La espera terminal tiene límite de 5 s; no es una
cota del decodificador completo ni del presupuesto de inferencia. Sin rutas
HTTP, medios reales, nuevas autorizaciones, V4/umbrales, entrenamiento o TEST.
