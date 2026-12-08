# Experimento 021 — lectura acotada de imágenes

8 de diciembre de 2026 · Santiago · mantenimiento independiente de #50.
Base: main `266b1f1936cd0386d26bf8c99d9d62bae35ee970`.
No modifica contratos JSONL, inferencia, cadencia, almacenamiento de salida,
dependencias ni módulos de Miguel.

## Causa y corrección

`_payload` consultaba el tamaño real con fstat, pero pedía al fichero
`read(limit + 1)`. El presupuesto 2**63−1 está permitido por la API; en
CPython de 64 bits, sumarle uno provoca OverflowError incluso con un
archivo pequeño. Además, el tamaño pedido puede determinar una gran
asignación Python temporal aunque el fichero tenga pocos bytes.

Leer el tamaño observado, comprobando que es representable por Python, y
leer un byte adicional para detectar crecimiento. Rechazar también lectura
más corta que el tamaño observado. Mantener el rechazo por presupuesto y
SHA-256 antes de entregar los bytes al decodificador. Un error no produce
una referencia negativa. No garantiza detectar todas las modificaciones
concurrentes: sigue siendo una operación sobre un directorio estable y de
confianza. El tamaño real permitido aún puede consumir memoria, y el
decodificador nativo conserva sus límites y riesgos previos.

## Reproducción y coste

Se copiaron los helpers exactos anterior y candidato, sin OpenCV ni el
resto del repositorio. Ensayo local con bytes artificiales, mismo archivo
regular y hash por tamaño, presupuesto 16 MiB, 7 pares con orden alterno.
Cada par mide CPU del helper tras una llamada de calentamiento; 100, 30 y
4 llamadas por variante respectivamente. Medición separada de pico de
tracemalloc para una llamada. La comparación incluye resolución de ruta,
apertura, lectura, hash y comprobación de igualdad en el llamante. Python
3.13.5, Linux x86_64/glibc 2.41, AMD EPYC 9V74. Caché de archivos caliente,
mismo proceso, sin lock del proyecto; no es una comparación de RSS ni
una medida de inferencia, energía o rendimiento del corpus real.

| Tamaño | CPU anterior/candidato (mediana, ms/llamada) | Pico Python anterior/candidato (bytes) |
| --- | ---: | ---: |
| 1 KiB | 0.055125 / 0.021632 | 16.783.002 / 6.783 |
| 1 MiB | 1.035429 / 0.752328 | 16.783.034 / 1.054.367 |
| 16 MiB | 14.747727 / 13.312795 | 16.783.034 / 16.783.007 |

En el límite de 16 MiB apenas cambia la memoria y las mediciones de CPU
tienen rangos solapados; no extrapolar ahorros a la preparación completa.
Los bytes devueltos coinciden en todos los pares. Con presupuesto 2**63−1
y fichero de 1 KiB, anterior: OverflowError; candidato: éxito. Se
reprodujeron también siete pruebas locales del helper aislado (exactitud
con tres presupuestos, discrepancia de tamaño en ambas direcciones, hash
incorrecto y reproducción del fallo anterior). Todas pasaron. Las
regresiones del repositorio cubren además la API de preparación completa
con máximo presupuesto y los dos cambios de tamaño simulados.

[Script del ensayo](experiments/021-image-read-budget.py) y
[resultados completos](experiments/021-image-read-budget-results.json).
Ejecutar `python docs/experiments/021-image-read-budget.py` desde la raíz.
Los helpers copiados permiten repetir el ensayo sin descargar dependencias;
comparar su contenido con la base y el candidato al revisar el cambio.

## Continuidad

El checkout local no está disponible por DNS y falta el TAR privado del
corpus 001; no se ejecutaron localmente suite completa, CLI, Ruff ni
pip-audit del lock. CI del commit de la PR se comprueba por separado y
no equivale a una prueba en hardware del usuario. No hay evaluación de
modelos nueva ni etiquetas reales.

Santiago: 28% integrado (F01–F05, C01–C02), sin nuevos criterios ni puntos
preparados completos. #50 permanece abierta. #131 documental separada;
no se pisan sus archivos. Siguiente trabajo principal: recuperar el
expediente privado, anotar y revisar las 16 fotos, ampliar grupos/contextos
y reservar particiones antes de #51/#52.
