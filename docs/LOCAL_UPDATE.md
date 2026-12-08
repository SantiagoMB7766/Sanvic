# Actualización local de la consola sintética

El actualizador activa un build estático previamente construido y revisado. Conserva el runtime y SQLite de la instalación. No descarga código ni aplica migraciones. Rechaza cambios de versión de backend, Node o Vite, de lock npm y de esquema SQLite. Si una versión requiere cambiar cualquiera de esos elementos, no puede activarse por este procedimiento.

```bash
python3.12 -m sanvic.local_ops.update --state-dir "$state" status
python3.12 -m sanvic.local_ops.update --state-dir "$state" prepare \
  --dist frontend/dist --artifact "$artefacto_nuevo" --version 0.1.1
python3.12 -m sanvic.local_ops.update --state-dir "$state" activate \
  --artifact "$artefacto_nuevo" --manifest-sha256 "$sha256_verificado"
python3.12 -m sanvic.local_ops.update --state-dir "$state" rollback
```

`prepare` usa el runtime de destino como perfil de compatibilidad; prepara solo builds creados para dicho perfil. Verifica y conserva la huella del manifiesto por un canal de confianza; calcularla sobre un artefacto desconocido no autentica su origen. Se comprueban tamaño, huellas, versiones, lock npm, dependencias Python (`pip check`) y espacio para staging y copia. El límite es 64 MiB/4.096 entradas del árbol. Las copias verificadas y el historial de hasta 20 resultados quedan en el directorio privado; los builds se guardan separados de SQLite y las credenciales, y no se podan automáticamente.

Se hace una copia previa, pero **el rollback revierte solo la selección de archivos estáticos**. El proceso de backend usa el mismo esquema, credenciales y política de retención durante toda la operación. Las escrituras confirmadas tras activar se mantienen, y los registros ya purgados no reaparecen. El gestor registra una actualización pendiente antes de parar; publica la selección y comprueba la página exacta y el proxy antes de confirmar. Si falla, reanuda el estado previo. Usa `recover` si se interrumpe el proceso y `status` indica pendiente. Tras una activación correcta, una instalación que estaba detenida vuelve a detenerse; una que estaba activa queda atendiendo en los mismos puertos. Para reinstalar el runtime original, vuelve primero al build instalado.

El chequeo HTTP no exhausta la compatibilidad de cada flujo del navegador. La activación es para instalaciones sintéticas; no define distribución ni actualizaciones de binarios o esquemas.
