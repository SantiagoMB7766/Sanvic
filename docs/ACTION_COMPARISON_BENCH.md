# Banco reproducible de comparación offline (22/12/2026)

Herramienta de ingeniería exclusivamente generada. No acepta archivos, modelos,
vídeos, referencias reales, exportaciones ni parámetros del MVP. No realiza
inferencias, acceso de red o escritura de archivos. No es una evaluación DEV
ni TEST. No sustituye a los controles de los
[informes emparejados](OFFLINE_ACTION_COMPARISON.md).

```sh
python -m tools.action_comparison_bench --sessions 1000 --seed 1722 --profile uncut --clock small --repeats 5
python -m tools.action_comparison_bench --sessions 1000 --seed 8722 --profile mixed --clock large --repeats 5
```

Sesiones 1–5000, semillas 0–2^32−1, repeticiones 1–10. Siete grupos
intercalados, tres referencias por original, cobertura desigual, omisiones,
alertas en fondo y fuera de revisión. En el perfil mixto la mitad de
originales lleva dos cortes, uno entre referencias adyacentes; por tanto
el corte puede cambiar la evaluación de transiciones. El reloj grande
utiliza enteros superiores a 2^53: no representa duración típica real.
Los parámetros internos de ejemplo (IoU 1/2 y gap 0) no son selección de
criterio ni autorización de uso real.

## Medición

- Un calentamiento no medido, seguido de N ejecuciones de pared y CPU
  sin trazado, y N ejecuciones separadas con tracemalloc.
- Construcción de entradas, serialización, hashes y validación de
  igualdad quedan fuera de los intervalos cronometrados y trazados.
- JSON por stdout con versión del formato, parámetros, Python, sistema,
  arquitectura, observaciones individuales y medianas. No usa nombre
  del host. El pico es de asignaciones Python durante la evaluación,
  no de RSS ni memoria total del proceso.
- SHA-256 de las entradas y del informe completo (dataclasses en JSON
  ordenado, sin NaN), con todos los retardos y grupos. Rechaza cambios
  entre ejecuciones y no interrumpe un trazado preexistente.

Para comparar revisiones, conservar una copia idéntica del script fuera de
los dos checkouts limpios y ejecutar con el mismo intérprete, mismo host y
PYTHONPATH apuntando a cada checkout. Registrar sus SHA Git por separado.
En POSIX, desde cada checkout, por ejemplo:

```sh
git rev-parse HEAD
PYTHONPATH="$PWD" python /ruta/externa/action_comparison_bench.py --sessions 1000 --seed 1722 --profile mixed --clock small --repeats 5
```

Comparar solo si coinciden configuración, versión del arnés y ambos hashes.
Alternar orden AB/BA en procesos separados; conservar muestras, no solo
medianas. No hay umbral de velocidad en CI. Las medianas de pocas
repeticiones son orientativas y no acreditan una mejora estable.

## Cotejo inicial del arnés

Linux/Python 3.13.5, 17 pruebas focales aprobadas (0,26 s), compileall
correcto. Comparación de módulos exactos de #494 (comparador dd488564,
evaluador 9f09662c) y #496 (a497dcd9, b78ede08); negativos 86bcd55b
común, extracto del temporal Interval/uint63. Cuatro perfiles de 300
originales por método, tres repeticiones de cada medida por revisión.
Hashes completos de entrada e informe coincidentes en 4/4 perfiles.
Picos medianos de asignaciones y pared, respectivamente:

| Perfil / semilla | Pico antes (B) | Pico después (B) | Pared antes (ms) | Pared después (ms) |
| --- | ---: | ---: | ---: | ---: |
| uncut / small / 1722 | 675040 | 108892 | 34,63 | 31,71 |
| mixed / small / 1722 | 867336 | 110188 | 49,51 | 75,68 |
| uncut / large / 8722 | 1073988 | 107660 | 47,31 | 29,90 |
| mixed / large / 8722 | 1136480 | 108188 | 50,31 | 59,39 |

El ahorro de asignaciones es claro en esta tanda; el perfil mixto es más
lento en ambas semillas. No atribuir una mejora global de velocidad,
FPS, memoria del motor, energía ni precisión. No se dispone de checkout
integral local por DNS; CI completa requerida. TEST/V4/M2 intactos.
