# Experimento 024 — contorno visual aproximado de webcam

8 de diciembre de 2026 · Santiago · #138. Base main 6692bfd6bceabbc6dd00f851fdfc615afab438d2.
No cambia el modelo, la selección de fotogramas ni los contratos. El modo
por defecto conserva las cajas. El refinamiento visual usa una única
iteración GrabCut, ROI con margen, tamaño máximo 96 × 96 y máximo cuatro
intentos por nueva inferencia. Cajas pequeñas, recortadas, soporte fuera
del 8–90% de la caja reducida, componentes dispersos o error OpenCV dan
respaldo al rectángulo. Son umbrales heurísticos, no confianza calibrada.
El polígono simplificado tiene 3–256 vértices. Se calcula antes de dibujar
y se descarta al terminar; los frames retenidos no recalculan siluetas.

## Prueba reproducible y coste

Se ejecutó localmente el módulo de contornos (mismo texto de producción)
con OpenCV 4.13.0, NumPy 2.3.5, Python 3.13.5, fuera del lock, Linux x86_64
Xeon Platinum 8573C. Siete pruebas pytest aprobadas: elipse artificial,
geometría, no mutación, bordes y cajas pequeñas, escena uniforme, error
nativo simulado y presupuesto. No se ejecutó el checkout completo:
git ls-remote falló por DNS. CI completa pendiente en la PR.

Escena artificial BGR 640×480, elipse coloreada sobre fondo liso, una caja
de 200×280. Una llamada de calentamiento por variante y siete repeticiones
de 30 llamadas, orden normal/inverso alterno. CPU de proceso; OpenCV
solicita y reporta un hilo, OpenCL desactivado. Se compara dibujo de caja
con refinamiento y dibujo a 96 y 192 px; la segunda resolución solo es
una variante del benchmark. No se incluyen texto, captura, copia del frame,
inferencia neuronal o render de ventana.

| Variante | Mediana CPU por llamada |
| --- | ---: |
| Rectángulo | 0,01035 ms |
| Contorno, máximo 96 px | 2,79281 ms |
| Contorno, máximo 192 px | 15,15763 ms |

Reducir de 192 a 96 baja la mediana de coste del bloque en un 81,6% en
esta escena; no demuestra igualdad de calidad entre escalas. El contorno
cuesta más que el rectángulo. La primera repetición de 96 px fue más
lenta (10,95 ms); datos completos conservados, sin descartar atípicos.
El tamaño de la región procesada y número de intentos son límites de
trabajo, no un límite duro de RAM nativa, energía o latencia. No se mide
RSS ni se generaliza a webcam física. Los polígonos son aproximaciones
de color, pueden segmentar fondo u omitir partes; no deben consumirse como
referencia, máscara del modelo, evidencia de un incidente o señal de identidad.

Reproducir desde raíz con
`PYTHONPATH=. python docs/experiments/024-preview-contours.py`.
El script fue ejecutado localmente con el módulo idéntico importado desde
su carpeta de prueba; se adaptó solo la ruta de importación al versionarlo.
Datos crudos: [024-preview-contours-results.json](experiments/024-preview-contours-results.json).

La descripción anterior de no retener polígonos corresponde al primer
commit de #140. La revisión posterior permite conservar exclusivamente
geometría histórica (gris, etiqueta y edad) durante la caducidad de
PreviewCache. Véase [Experimento 025](EXPERIMENTO_025.md); no se conserva
la máscara ni se vuelve a segmentar un frame omitido.
