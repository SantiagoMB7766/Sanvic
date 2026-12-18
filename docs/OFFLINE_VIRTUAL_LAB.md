# Laboratorio virtual cinemático DEV

R2, #280, 18/12/2026. Generador mínimo sin nuevas dependencias, sin descarga
de datos ni pesos. No es un motor de contactos ni sustituye T01/T02.
El modelo es una caja rígida en 3D con posición, velocidad y aceleración
del centro basal, dimensiones, giro e inclinación racionales, cámara
pinhole y frontera finita fija. Los instantes son racionales en [0,1] s.
La referencia separada truth_at conserva los ocho vértices y la cara basal.
observations entrega únicamente PTS enteros en ns y píxeles BGR 160x128.
El contorno es una silueta convexa sin texturas, iluminación, contacto,
distorsión ni profundidad visible; la ocultación es una máscara impuesta.
No se simulan fuerzas, apoyo, autooclusión de marcas ni ruido fotográfico.
No usar identificadores de escena/grupo como entrada al estimador.

## Contraejemplos

- Escala: dos cajas con diferentes dimensiones y profundidades tienen
  exactamente la misma proyección pinhole, incluso con una marca fija
  de frontera en la imagen. Se comprueba igualdad BGR en 101 instantes.
  Una cara basal pasa de izquierda a derecha por la franja finita de
  profundidad [7,9] m, la otra queda fuera de ella. La identidad
  proyección(lambda X)=proyección(X), lambda>0, no depende de la resolución.
  Este par no conserva tamaño conocido ni apoyo: no demuestra por sí solo
  no identificabilidad del vídeo A con sus restricciones específicas.
- Tiempo: x(t)=3/5+4t-4t² frente a x(t)=3/5. En t=0 y t=1 la caja es
  idéntica (misma dimensión, pose y cámara); en t=1/2 la primera está
  completamente a la derecha y la segunda a la izquierda. Sin límite
  independiente de movimiento, muestrear solo extremos no excluye cruce.
- Inclinación: rotación alrededor del centro basal fijo, distancias entre
  los ocho vértices invariantes. La tapa supera x=1 mientras toda la cara
  basal sigue a la izquierda. Giro axial, movimiento de cámara, reposo,
  cruce parcial, traslación y ocultación completan nueve escenas, siete
  grupos (los pares correlacionados se mantienen juntos).

Para una decisión física robusta, definir el conjunto de estados admisibles
S(y) consistente con observaciones y cotas externas predeclaradas. Emitir
positivo o negativo solo si todos los estados de S(y) coinciden en el
evento; si hay ambos o el conjunto está vacío, abstenerse/diagnosticar.
Una estimación PnP, una profundidad neuronal o un mínimo de reproyección
seleccionan hipótesis, no certifican automáticamente el conjunto completo.
El resultado bilateral #387 no aporta cotas exteriores nuevas: A visual
positivo, B visual negativo sin cota de velocidad, C abstención. No
repetir las mediciones ni los 614 PTS. No modificar T01.

## Reproducción y coste

    python -m pytest -q tests/test_offline_virtual_lab.py

11 focales aprobadas localmente con Python 3.13.5, OpenCV 4.13.0,
NumPy 2.3.5; compileall correcto. Cinco pasadas de 9 x 101 imágenes:
557.22 (primera), 186.00, 181.80, 185.27, 192.60 ms de CPU; mediana
186.00 ms por 909 imágenes, sin retenerlas (payload 61440 B por imagen,
no RSS). No es un benchmark de inferencia ni una mejora comparativa.
DNS Git directo no disponible; no checkout integral, Ruff, CLI ni auditoría
locales. CI del candidato pendiente al preparar. No hay FFV1 nuevo,
evaluación neuronal, datos privados, entrenamiento ni validación real.

## Siguiente experimento

Reutilizar FFV1 y notebook 02 (#388), procesar píxeles sin verdad física
ni identificadores, sellar predicciones y cotejar después por grupo.
Medir falsas certezas, omisiones, cobertura y riesgo selectivo en los
pares ambiguos; añadir cotas calibradas como una variante explícita.
No usar TEST, V4, M2 ni declarar nuevo criterio.

## Herramientas y datos candidatos (no incorporados)

- Blender GPL: https://www.blender.org/about/license/ ; salida artística
  no queda automáticamente bajo GPL; revisar bpy/distribución y activos.
- Kubric Apache-2.0: https://github.com/google-research/kubric/blob/main/LICENSE ;
  MOVi aporta segmentación, flujo, profundidad y cámara; licencia del
  código no concede derechos de los activos/datos.
- MuJoCo Apache-2.0: https://github.com/google-deepmind/mujoco/blob/main/LICENSE ;
  opción para contactos; no se instala todavía.
- TAP-Vid: https://tapvid.github.io/ ; anotaciones y RGB-Stacking CC BY,
  revisar derechos de los vídeos de origen antes de incorporar.
- Something-Something v2: https://www.qualcomm.com/developer/software/something-something-v-2-dataset ;
  acuerdo de investigación, no admitir comercialmente sin permiso.
- MPI Sintel: https://sintel.is.tue.mpg.de/license ; prohíbe entrenamiento
  comercial y de vigilancia, excluido del desarrollo comercial de Sanvic.

No hay admisión de corpus por esta lista. Revisar artefactos, atribuciones,
licencias, permisos, particiones y finalidad antes de descargar o entrenar.

## Replay FFV1 mediante el importador y notebook 02

Prueba `python -m pytest -q tests/test_temporal_notebook.py -k virtual_video`.
Nueve escenas a 10 FPS y dos variantes de reposo/excursión a 1 FPS (solo
extremos), siete grupos, 103 cuadros y 102 observaciones BGR admitidas.
El reloj declarado usa un origen mayor que 2^53 y pasos enteros; no se
certifican PTS nativos del contenedor. FFV1, importador y lector verifican
bytes, deduplicación, pérdida y cortes. El campo target requerido en DEV
es un marcador de transporte, no referencia ni dato de entrenamiento.

La velocidad vertical y el vector de diagnóstico se extraen solo de
píxeles; se reutilizan las tres reglas del notebook 02. No son detectores
de cruce ni inferencia DINO. Las dos parejas con observaciones iguales
conservan las mismas decisiones en los tres modos. Los dos clips de 1 FPS
no tienen soporte para decisiones. Se sella localmente el resultado antes
de abrir la referencia física generada (no es custodia independiente).

El comparador ingenuo de borde derecho de silueta frente a la marca de
frontera inicial tiene, para esta referencia de cruce basal completo,
2 positivos correctos, 3 falsos positivos, 4 negativos correctos,
1 positivo perdido por submuestreo y 1 positivo en abstención por pérdida.
No se usa para inferir T01. Las dos parejas ambiguas implican que una
regla determinista binaria que solo recibe sus observaciones debe errar
al menos una vez por pareja si no se abstiene. No son ensayos independientes
ni estimaciones poblacionales. No modificar criterio ni abrir TEST/V4/M2.
