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

## Cotas racionales condicionadas de un cuboide vertical

Modelo ideal del generador, no modelo físico acreditado para A/B/C. Se conocen
externamente cámara fija (f=160, principal 80/90), cuboide alineado y vertical
con base y=0, dimensiones exactas, silueta completa sin recorte ni oclusión y
error de redondeo de extremos de hasta medio píxel. Todo el objeto está a
profundidad positiva y a la derecha del eje óptico. La caja visible no
certifica esas hipótesis: si no se conocen, no procede usar la función.

Con semianchos h_x, h_z, altura H y centro (X,Z), las razones de los extremos
horizontales son (X-h_x)/(Z+h_z) y (X+h_x)/(Z-h_z).
El extremo superior cumple 90-v = f H/(Z-h_z). Su intervalo de medio píxel
acota Z. Las dos restricciones horizontales producen dos rectas inferiores
y dos superiores para X. Cada inferior <= cada superior restringe Z mediante
una desigualdad lineal. Como las pendientes son positivas, los extremos de X
se calculan en los extremos factibles de Z. No hay búsqueda iterativa ni
muestreo de pose. Todas las operaciones son racionales exactas; las envolventes
de la base añaden los semianchos completos, no sustituyen el objeto por un punto.

Prueba focal: 14/14 locales (incluidas las 11 existentes). Rejilla de 720 poses
(16 x 15 x 3), todas las posiciones y vértices basales reales contenidos en
las cotas. 640 fuera de profundidad, 21 derecha, 18 izquierda, 41 ambiguos;
679/679 declaraciones condicionadas compatibles con la referencia.
Muestra construida, no intervalo poblacional ni rendimiento del producto.
En la pareja de escala con BGR idénticos, las dimensiones independientes
distinguen la traslación (izquierda, ambiguo, derecha) de la escala reducida
(fuera de profundidad en los tres instantes). Si se desconoce la dimensión
no se puede elegir entre las dos soluciones. La igualdad con la frontera
no certifica lado; una caja incompatible devuelve None. No acredita
continuidad, velocidad, identidad, orientación o calibración real.

Reproducir: `python -m pytest -q tests/test_offline_virtual_lab.py`.
Cinco pasadas locales exploratorias previas a añadir validación estructural
a UprightSupport: mediana 52,13 ms CPU por 720 consultas de caja ya extraída;
no es un benchmark de inferencia ni una mejora comparativa del motor.
Sin TEST/V4/M2, pesos, inferencia real ni nuevo criterio.

## Incertidumbre dimensional y de extremos

Extensión conservadora de #391: `upright_box_interval_support` recibe
intervalos racionales externos independientes de ancho, alto y profundidad,
y error absoluto de cada extremo en píxeles (incluida cuantización).
Se conserva cámara ideal fija, base y=0, cuboide vertical alineado y
silueta completa sin recorte. No se estiman esas hipótesis desde una caja.

Con profundidad cercana N=Z-D/2, q=90-v y error e<q, necesariamente
f H_min/(q+e) <= N <= f H_max/(q-e). Los cocientes de extremos
horizontales, a_l..a_u y b_l..b_u, acotan X entre las dos rectas
inferiores a_l(N+D_min)+W_min/2 y b_l N-W_max/2 y las superiores
a_u(N+D_max)+W_max/2 y b_u N-W_min/2. Se comparten con #391 la
intersección de las cuatro restricciones y la evaluación de extremos
de pendientes positivas. Para la base se intersectan las cotas del
centro ampliadas por W_max/2 con a_l(N_min+D_min) y b_u N_max.
Todas las operaciones son racionales. No se requiere optimizador,
muestreo de dimensiones, ni dependencias nuevas.

La relajación de dimensiones compartidas puede admitir estados espurios;
no acredita existencia de un estado conjunto, orientación, calibración
ni continuidad. Una entrada incompatible o fuera de dominio devuelve
None, no negativo físico. Dentro del dominio, ampliar los intervalos
dimensionales o de error no reduce la envolvente; al salir del dominio
se pierde soporte. Con dimensiones puntuales y error 1/2 px coincide
con #391.

17 focales locales, compileall correcto. Semilla 392: 1200 cuboides con
dimensiones independientes y extremos redondeados más desplazamiento
entero de hasta 1 px, referencia calculada sin el renderizador.
1200/1200 centros y base contenidos, monotonía de las cuatro cotas al
pasar de +/-10% y 1,5 px a +/-20% y 2 px. En el primer perfil, 23
fuera de profundidad y 1177 ambiguos; en el segundo, 1200 ambiguos.
La pareja de escala conserva lados de la traslación con dimensiones
+/-1% y 1/2 px; con intervalos que admiten ambas escalas, ambos extremos
son ambiguos. La baja cobertura es un límite del perfil, no se ajusta
para reducir abstenciones ni equivale a T01/T02.

Cotejo local separado: 1200/1200 salidas puntuales idénticas a #391
y a la variante con intervalos degenerados. Siete pasadas de CPU
alternando orden sobre las mismas 1200 cajas precalculadas: medianas
193,70 ms (#391), 175,53 ms (ruta puntual refactorizada), 231,84 ms
(intervalos); dispersión considerable, no se afirma mejora estable
ni rendimiento de inferencia. Sin TEST/V4/M2, datos privados, inferencia
real o criterios nuevos.

## Soporte exacto acoplado de dimensiones

`upright_box_coupled_support` conserva el mismo dominio ideal de #392,
sin adoptar sus hipótesis en A/B/C. Sean N,F las profundidades cercana y
lejana, L,R los extremos laterales, y a_l,a_u,b_l,b_u los límites de los
cocientes observados. Se requiere L en [a_l F,a_u F], R en [b_l N,b_u N],
F−N en [D_min,D_max] y R−L en [W_min,W_max]. La altura elimina H
mediante el mismo intervalo de N. La condición de existencia de L,R
es exactamente b_l N−a_u F <= W_max y b_u N−a_l F >= W_min.
Por tanto F queda entre max(N+D_min,(b_l N−W_max)/a_u) y
min(N+D_max,(b_u N−W_min)/a_l). Las cuatro comparaciones de rectas
restringen N; todas tienen pendiente positiva. Sus extremos de N y F
son simultáneamente alcanzables. Para el mínimo lateral, L=min factible
y R=min factible son conjuntamente alcanzables; análogamente para el
máximo. Así se obtienen extremos exactos del centro y de la base,
no una garantía de que cualquier combinación de coordenadas sea factible.
Se comparte el parser de dominio con la relajación anterior, sin dependencias.

Contraste local del núcleo racional aislado (Python, sin checkout completo):
1200 poses generadas semilla 396, error 1,5 px y dimensiones ±10 %.
1200/1200 verdades contenidas y 602 soportes estrictamente más estrechos;
22 fuera de profundidad y 1178 ambiguos con ambos métodos. Cinco pasadas
sobre cajas precalculadas: medianas CPU 62,59 ms (relajación) y 74,47 ms
(acoplado). No es inferencia ni mejora de coste. Cotejo numérico independiente
de 2000 objetivos lineales mediante SciPy/HiGHS (250 cajas, cinco variables),
tolerancia absoluta 1e-8, sin divergencias; SciPy no se incorpora al proyecto.
Rejilla exploratoria de 1152 cajas: 19 casos pasan de ambiguo a fuera de
profundidad; ejemplo (102,40,104,90), profundidad máxima 2339/330 →
9920/1419 m, estrictamente menor que 7. No seleccionar un perfil por resultado.
Pruebas de repositorio preparadas, CI pendiente; no suite local integral,
ni evidencia física nueva. T02 pendiente; no TEST/V4/M2.

## Paso de la base desde vídeo

Desde la raíz, con las dependencias del proyecto y OpenCV con FFmpeg y FFV1:

    python -m tools.virtual_passage
    python -m pytest -q tests/test_virtual_passage.py

La primera orden genera y decodifica vídeos FFV1 temporales sin descargar datos.
Imprime JSON y elimina los vídeos al salir. No admite rutas externas. La
agenda en ns procede del generador. Con FFV1 se comprueba cada BGR contra su huella
y se exige EOF incluso si el analizador ya se abstuvo. Una alteración de
transporte invalida el ensayo. La huella de las decisiones se calcula antes
de asociarlas con las referencias y sirve para comparar ejecuciones locales.
No es un sello independiente.

### Qué recibe el analizador

Una secuencia de un segundo, cámara virtual fija, una caja vertical alineada,
dimensiones de diseño externas, profundidad constante, identidad persistente
y velocidad horizontal máxima común de 4 m/s. La orientación admisible se
declara desde el diseño del escenario. No se estima de los píxeles. La
máscara de color exige un componente y la línea de referencia debe coincidir
con su proyección fija. Estos controles detectan algunos fallos, pero no
prueban identidad, integridad de la silueta ni estabilidad subpíxel.

Cada caja de imagen se convierte con upright_box_support en intervalos
del centro basal. Se trasladan al eje de la frontera y se redondean hacia
fuera a µm. material_support comprueba primero la secuencia completa.
Solo la ausencia de contacto posible permite no_contact. Un cambio entre
lados estrictos requiere que toda la región pase por el tramo finito.
Se evalúan intervalos de interiores disjuntos entre lados confirmados
para conservar los regresos. Cada salida indica sentido y extremos
exteriores en ns. No determina un instante único ni descarta más pasos
entre observaciones. Un fallo de cobertura descarta toda la decisión.
El recorrido temporal es lineal en cuadros, con memoria lineal de bandas
y huellas. No conserva el vídeo completo en RAM.

### Resultados del 20 de diciembre

Se añade el regreso lineal a la batería previa. Se agrupa con la traslación,
sin contarlo como grupo independiente. Comparación de secuencias de sentidos
en orden dentro de cada clip. La única referencia de dos pasos es (+1,−1).
Una abstención en un positivo cuenta todos sus pasos como omitidos.

| Grupo | Clips | Con decisión | Pasos previstos | Detectados | Omitidos |
| --- | ---: | ---: | ---: | ---: | ---: |
| scale_pair | 3 | 3 | 2 | 2 | 0 |
| time_pair | 4 | 2 | 4 | 2 | 2 |
| occlusion | 1 | 0 | 1 | 0 | 1 |
| tilt, yaw, camera y partial | 4 | 0 | 0 | 0 | 0 |
| Total | 12 | 5 | 7 | 4 | 3 |

114 cuadros. Ningún paso extra ni decisión incorrecta entre los cinco
clips decididos. Los dos negativos decididos son reposo a 10 FPS y
traslación a escala reducida fuera del tramo. La versión a escala tiene
los mismos píxeles que la positiva y dimensiones distintas. El ensayo
distingue ambas solo con esa información externa. Los intervalos de los
cuatro pasos incluyen el recorrido basal completo según las ecuaciones
independientes de las pruebas. Cobertura por clip 5/12, distinta de la
cobertura temporal exigida en T01. No hay estimación de rendimiento real.

[Contraste adicional predeclarado](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7884951136).
Para reproducir en memoria, combinar 10 y 25 FPS, profundidades 6, 7,
7,5, 8, 8,5, 9 y 10 m y velocidades −1,4, −1, −0,6, 0, 0,6, 1 y 1,4 m/s.
Usar racionales exactos, dimensiones (1/5, 2, 1/5) m, x inicial 1−v/2
para movimiento y 3/5 en reposo. Pasar observations en i/FPS desde
i=0 hasta FPS a decide con ambas condiciones externas verdaderas.
36 pasos en sentido correcto con intervalos que contienen 1/2 ± 0,1/|v|
segundos, 38 negativos correctos y 24 abstenciones ante solapamiento
parcial en profundidad. Son 49 configuraciones con dos cadencias, no
98 sesiones independientes. Mediana de CPU de proceso de 10,71 ms por
clip en una pasada de 98 clips precargados individualmente, excluidos
generación y códec, Linux Python 3.12.16 AMD EPYC 9V45. No es una prueba
de latencia en el dispositivo ni un criterio de aceptación.

### Vídeo con pérdidas

    python -m tools.virtual_passage --codec MJPG
    python -m tools.virtual_passage --codec mp4v
    python -m tools.virtual_passage --codec VP80

Solo para los escenarios anteriores. Requiere el codificador correspondiente
en FFmpeg de OpenCV. Si falta, el comando falla sin sustituir el códec.
FFV1 sigue siendo el predeterminado y exige igualdad BGR. Con pérdidas se
comprueba lectura y EOF, pero la igualdad de píxeles y máscaras se informa
aparte. Ninguna máscara original pasa al analizador.

En el primer contraste, buscar colores exactos produjo ocho abstenciones por
registro en ocho clips MJPG/mp4v. [Regla fijada antes de probar VP8](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7885001443).
La cámara virtual proyecta la caja vertical en y≤90 y la frontera en y>90.
La variante aplica COLOR_BGR2GRAY y separa cada zona del fondo negro en el
punto medio de su luminancia nominal. Para la caja Y>64 y para la línea Y>50.
Solo funciona bajo ese diseño de escena. No demuestra continuidad o identidad
en imágenes reales ni detecta por sí sola el incumplimiento del diseño.

Linux con OpenCV 4.14.0 y FFmpeg. Conteos por cuadro respecto al original
antes del códec. La última columna compara decisiones, motivos e intervalos
por clip respecto a FFV1.

| Códec | BGR idéntico | Línea idéntica | Objeto idéntico | Salidas idénticas |
| --- | ---: | ---: | ---: | ---: |
| FFV1 | 114 | 114 | 114 | 12/12 |
| MJPG | 0 | 106 | 106 | 12/12 |
| mp4v | 0 | 106 | 106 | 12/12 |
| VP80 | 0 | 106 | 106 | 12/12 |

Las ocho discrepancias de máscaras de cada variante corresponden a inclinación,
ya excluida por diseño antes de interpretar el vídeo. Se conservan las tres
omisiones de la referencia. Huella de las predicciones en los cuatro casos
`6f572804900ac0882df7ce81d9404bffa197ce75f650b187d7c7dd914360c126`.
Tiempos de pared de una ejecución instrumentada de los 12 clips por variante
en el mismo equipo, 111 ms MJPG, 90 ms mp4v y 116 ms VP80. Incluyen generación
y archivos temporales. No comparar velocidades entre códecs con una sola pasada.
El codificador VP8 emitió un aviso de etiqueta WebM, con lectura completa
verificada. No se presupone que otras compilaciones incluyan estos códecs.
