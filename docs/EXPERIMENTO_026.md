# Experimento 026 — liberar el XML antes del parseo

8 de diciembre de 2026 · Santiago · #50/#137.
Base de la comparación: `6f111e1b8eee22501ee76cf3d041f820490e7cad`. Main actualizado a `6c73ff9266a7c64eb8e83bae67b9db7abc638bc9`.

El bytearray original permanecía vivo durante ET.fromstring y toda la
conversión, aunque solo era necesario para la huella. Se decodifica UTF-8-sig,
calcula SHA-256 sobre bytes originales, libera raw antes del parser y text
después. El cálculo del hash se adelanta también para XML mal formado que
sí decodifica; no publica referencias si falla el parser. No se altera
el límite 4 MiB, validación de DTD/NUL, metadatos ni esquema.

## Ejecución local y método

CPython 3.13.5, Linux x86_64/glibc 2.41, Intel Xeon Platinum 8573C.
Se ejecutó el script de bloques funcionalmente equivalentes, no el checkout
completo (git ls-remote falló por DNS). Entradas artificiales CVAT con
16/512/4000 cajas y el mismo número de imágenes, más relleno ASCII.
Misma lectura acotada; comparación de ET.tostring y SHA-256 exactos.
Siete pares de 10 llamadas por tamaño, alternando el orden, calentamiento
por variante, CPU de proceso; pico tracemalloc de una llamada separada.
Payload generado antes del ensayo. 10 pytest aisladas aprobadas en
0,16 s: BOM, lecturas cortas, huellas, árboles, inválidos UTF-8/XML/DTD/NUL,
límite exacto y exceso. No se declara ejecución local de los cinco nuevos
casos de repo, ni suite completa/CLI/Ruff/auditoría; CI debe verificarse.

| Bytes / imágenes | CPU antes (ms) | CPU después (ms) | Pico Python antes (B) | Pico después (B) |
| --- | ---: | ---: | ---: | ---: |
| 65536 / 16 | 0,268933 | 0,263488 | 285750 | 220262 |
| 1048576 / 512 | 5,665353 | 5,474051 | 4761561 | 3655684 |
| 4194304 / 4000 | 22,015235 | 21,702193 | 20788337 | 16585884 |

Reducciones del pico Python 22,9%, 23,2%, 20,2%; en 4 MiB se evitan
4.202.453 B de pico trazado. Los rangos CPU se solapan en todos los tamaños.
No se afirma aceleración concluyente. No mide RSS, RAM nativa, energía,
almacenamiento, validación semántica y exportación completa ni inferencia.
No se han generado anotaciones reales ni evaluado detección. El árbol y
hash son iguales en las entradas ensayadas. No se cambia el presupuesto
de entrada ni se atribuye al resultado un límite de RAM total.

Reproducir: `python docs/experiments/026-cvat-parse.py` (Linux).
[Datos crudos](experiments/026-cvat-parse-results.json). El script versionado
reproduce el ensayo de bloques aislados. No añade criterios del MVP.
