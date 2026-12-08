# Experimento 023 — copia del búfer XML

8 de diciembre de 2026 · Santiago · #50, #137.
Base de producción: main 6692bfd6bceabbc6dd00f851fdfc615afab438d2.

La lectura limitada de convert_images acumulaba en bytearray, lo copiaba
a bytes y eliminaba el original. La copia no es necesaria: el bytearray
es propio y no se modifica después de leer; admite comprobación de bytes,
SHA-256 y decode UTF-8. Se conservan el máximo de 4 MiB, lecturas cortas,
rechazo de DTD/NUL, codificación, huella exacta y perfil XML. No cambia
la semántica de la importación ni el formato de referencias.

## Método ejecutado

Linux x86_64/glibc 2.41, Intel Xeon Platinum 8573C, CPython 3.13.5,
fuera del lock. Copia funcional del bloque de lectura, comprobación,
hash y decodificación sobre BytesIO. Los payloads son etiquetas XML
con espacio ASCII de relleno; no constituyen tareas CVAT válidas ni
se construye el árbol XML. Siete pares alternos, una llamada de
calentamiento por variante, 30 llamadas por repetición, CPU de proceso.
Pico de asignaciones Python en una llamada separada (entrada generada
antes de iniciar tracemalloc). Comprobación de igualdad exacta del
digest y del texto decodificado para cada tamaño.

| Tamaño | CPU antes (mediana) | CPU después | Pico Python antes | Pico después |
| --- | ---: | ---: | ---: | ---: |
| 1 KiB | 2,856 µs | 2,663 µs | 2563 B | 2587 B |
| 1 MiB | 1,153 ms | 1,032 ms | 2154671 B | 2155040 B |
| 4 MiB | 6,881 ms | 6,292 ms | 8396975 B | 8397344 B |

En 4 MiB, −8,6% CPU, con rangos de siete repeticiones sin solapamiento
en este equipo. En 1 KiB los rangos se solapan. El pico Python del
bloque completo no baja: la capacidad del bytearray retenido puede
superar ligeramente bytes; el coste del texto decodificado domina.
No se afirma ahorro de RAM total, RSS, energía, parser completo,
inferencia ni almacenamiento. No se realizaron inferencias sobre
el corpus real. El control de procedencia añadido en esta PR implica
una lectura adicional; no es una aceleración de esa validación.

Reproducción: `python docs/experiments/023-cvat-buffer.py`
(en Linux). [Resultados de la ejecución](experiments/023-cvat-buffer-results.json).
Es el script aislado efectivamente ejecutado, no un benchmark de la
CLI completa; la suite del repositorio comprobará la compatibilidad
de BOM, huella, lectura corta y presupuesto. Sin nuevos criterios del MVP.
