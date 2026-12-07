# 0016 - Verificación explícita de bytes separada de metadatos

Fecha: 2026-12-07. Estado: implementada en la continuación de la PR #61, sin integración.

El auditor de corpus y el preflight comparan hashes declarados. Eso permite preparar inventarios sin abrir medios, pero no detecta que un archivo local haya cambiado o no corresponda al inventario. Se añade `corpus_media.verify_media()` y una CLI independiente, sin cambiar esos contratos ni involucrar captura de Miguel.

Un índice privado versionado relaciona sesiones con rutas relativas a una raíz explícita. Se exige correspondencia exacta de sesiones y se verifican bytes en archivos regulares estables. El parser acotado y la publicación exclusiva se reutilizan. Se limita la lectura por archivo/total y se reutiliza un búfer de 1 MiB; solo se conservan huellas/identidades y contadores, no medios ni anotaciones.

La nueva salida no implica decodificación correcta, frames alineados, derechos de uso o independencia; esos campos son falsos. Los metadatos se comprueban antes/después, sin prometer protección contra todas las carreras hostiles ni cancelación de E/S. No se añade ninguna dependencia, descarga, codec, red neuronal o cambio de parámetros del producto.

El experimento 010 compara en procesos nuevos el checksum por bloques con una referencia que lee todo el archivo, manteniendo iguales los demás controles y las entradas. La referencia no es una versión anterior de Sanvic. La mejora observada en ese caso artificial no se extrapola a inferencia, vídeo ni consumo energético. Se mantienen C03 y #50 pendientes hasta completar sus evidencias reales.
