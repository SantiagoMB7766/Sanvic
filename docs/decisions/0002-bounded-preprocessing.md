# ADR 0002 — Límites y validación del preprocesado

Limitar solo el ancho no acota la altura de una imagen vertical extrema. Redimensionar conservando la proporción dentro de una caja de ancho y altura configurables, 320 × 320 por defecto, sin ampliar imágenes pequeñas. Admitir dimensiones enteras entre 64 y 4096. No cambiar el tamaño de las escenas sintéticas horizontales existentes.

Validar arrays BGR uint8 no vacíos y tiempos no negativos antes de procesar. Preparar la imagen reducida y gris antes de modificar contadores, reloj o búfer; un error de entrada o de OpenCV en esa fase permite reintentar sin corromper el estado. Los errores posteriores de codificación no constituyen una transacción completa del motor.

Los límites de bytes e ítems deben ser enteros positivos; NaN/inf y booleanos no son capacidades válidas. Comprobar el tipo inmutable del payload antes de expirar datos. Una muestra válida pero demasiado grande sí avanza el reloj y expira datos antiguos, aunque no se almacene.

No se añaden dependencias. El límite de payload no representa RSS, ni la caja de preprocesado limita el trabajo del decodificador antes de recibir un fotograma. No se afirma una mejora de rendimiento o precisión; se verifican límites y contratos mediante regresiones.
