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
