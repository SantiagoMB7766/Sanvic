# Experimento 025 — continuidad visual sin segmentar otra vez

8 de diciembre de 2026 · Santiago · #138/#140.
Base de la revisión: 1229fc1; main actualizado a 6c73ff9266a7c64eb8e83bae67b9db7abc638bc9.

El prototipo inicial alterna contorno fresco y caja retenida entre
inferencias, por defecto hasta una inferencia por segundo. Se conserva
solo el polígono anterior en gris, con etiqueta «contorno previo» y edad.
La caducidad y los resets son los de PreviewCache. No se recalcula GrabCut
en frames omitidos ni se atribuye geometría nueva, seguimiento o identidad.
El polígono puede quedar desplazado y no debe usarse como dato del motor.

## Validación local

Se copiaron los archivos preview.py y preview_contours.py del head anterior,
cotejando sus blobs Git (dbb7d34bec33b88217c26e029f211e82a9af973d y
0d81ade363295221fb932f6e425bd3901c2db74f). Se aplicó la modificación a
preview.py (blob d510941f559a5c6b05ae11d7a61f0787f1f47f96).
Detection se reprodujo como dataclass y _finite_number como stub para
aislar la prueba, no es el checkout ni lock completo. Git ls-remote falló
por DNS. Se ejecutaron 9 pytest en 0,22 s (todas aprobadas). Se comprueba
vaciado, hueco, resolución, caducidad de ambos relojes, observación ajena,
sustitución incluso con tuple reutilizado, liberación de geometría y
frame, color/etiqueta, desactivación y fallback sin reintentos.
La prueba CLI existente se amplía para constatar una sola caché por sesión
y export/cadencia idénticos en la fuente simulada.

## Comparación medida

CPU de proceso, CPython 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, Linux
x86_64/glibc 2.41; un hilo OpenCV y OpenCL desactivado. Elipse artificial
640×480, una detección; un contorno calculado antes de medir. Se usa el
mismo buffer de dibujo preasignado y no se copia dentro del bucle.
Siete pares de 1000 llamadas alternando el orden, con calentamiento
por variante, sin descartar la primera medición. La rama sin caché
equivale al dibujo de caja retenida; se comparan operaciones de dibujo,
incluidas etiquetas, no la captura ni la inferencia.

| Variante | Mediana CPU | Intervalo min–max |
| --- | ---: | ---: |
| Caja retenida | 130,975 µs | 95,090–385,875 µs |
| Contorno retenido | 150,670 µs | 92,530–181,939 µs |

Incremento mediano 15,0%, rangos solapados; no se afirma mejora de CPU
frente a cajas. No se llama de nuevo al segmentador durante la retención.
La escena contiene 128 bytes de coordenadas retenidas; cota teórica de
payload 4×256×2×4 = 8192 bytes, excluye referencias, objetos, temporales,
RAM nativa y la imagen ya existente. No medidos RSS, energía, calidad de
segmentación, efecto en FPS reales o webcam Windows.

Reproducción desde raíz:
`PYTHONPATH=. python docs/experiments/025-preview-hold.py`.
[Datos crudos](experiments/025-preview-hold-results.json). La versión
local del script es idéntica, con las dependencias aisladas declaradas.
No se añaden puntos del MVP. Mantener el modo opt-in y validar con
medios/mascaras revisados antes de introducir segmentación neuronal.
