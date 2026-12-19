# Exclusión proyectiva condicional de un pivote axial interior

R2 offline. RES-S-PROJECTIVE-PIVOT-18. Sin cambio de criterios, proveedor,
productor, TEST, V4 ni M2. No es una prueba de T02.

## Condición necesaria

Sea un segmento material de extremos A y B con profundidades positivas
z_A y z_B en una cámara central. Para 0 <= t <= 1, su punto
(1-t)A+tB proyecta en una combinación convexa de las proyecciones de A
y B: el peso de B es t z_B / ((1-t)z_A+t z_B). El resultado se aplica
a cada coordenada afín de imagen, sin conocer la profundidad exacta.

Para cada cuadro i, sean B_i y C_i intervalos cerrados exteriores de las
proyecciones de los dos extremos del mismo eje material. Su envolvente,
dilatada por un error externo e_i >= 0, es
[min(inf B_i, inf C_i)-e_i, max(sup B_i, sup C_i)+e_i].
El margen debe cubrir el error de endpoint, distorsión y variación de
proyección respecto a una referencia común sobre todo el segmento.
La coincidencia de marcas de suelo no certifica por sí sola tal margen.

Si un punto axial interior permanece fijo en el mundo, su proyección
de referencia debe pertenecer a todas estas envolventes. Por tanto
max(inferiores) > min(superiores) excluye ese pivote bajo las premisas.
No exige que las poses sean conocidas ni determinar la posición axial.
El resultado cero incluye tangencia y es inconcluyente. Ausencia de
un extremo produce abstención. No se infiere continuidad por índices.

El núcleo usa aritmética racional sobre entradas binarias exactas,
O(n) comparaciones y un número constante de racionales retenidos.
Conserva los índices de ambos extremos testigo. No cubre un pivote
externo, una cámara no referenciada, el contacto, el cruce físico
de una frontera o la identidad del objeto. La prueba proyectiva tampoco
reemplaza el cotejo R3 de evidencia.

## Contraste DEV 18/12/2026

A101 y A171 estaban fijados por la cadena exploratoria 867. Se cotejaron
277 PTS nativos y EOF. Ocho marcas estáticas coinciden en los extremos
mediante desplazamiento entero de parche; hay correspondencias ambiguas
durante la secuencia. No constituyen una cota certificada de deriva 3D.
El contorno manual de los extremos es provisional, posterior a la
visualización, y requiere cotejo independiente de partes ocultas,
cámara, distorsión e identidad. Los valores precisos y las imágenes
quedan en el expediente privado, separados del informe del revisor
hasta que este emita su anotación independiente (#280/7837114695).
No se afirma exclusión física.

Ajuste conjunto anterior: 71 cuadros, 22 cadenas con al menos 20
observaciones, 653 observaciones de las cuales 524 ajustan y 129 se
reservan para contraste interno, dos cámaras nominales. Comparación
entre movimiento libre y pivotes axiales fijos: los residuos favorecen
la primera hipótesis en los intentos efectuados. El ajuste libre y el
de pivote axial de posición libre no convergen en el presupuesto;
los mínimos son locales y el conjunto reservado no es independiente.
No se declara cota global, identidad ni T02 acreditado.

Pruebas: 14 focales; 600 secuencias contra oráculo exhaustivo y 100
pivotes proyectivos generados, 20 poses por pivote. Ejecutar:
python -m pytest -q tests/test_offline_projective_pivot.py


## Extensión bidimensional: comparación de dos extremos

RES-S-T02-PROJECTIVE-2D18. Se usan rectángulos exteriores de las
proyecciones de base y tapa en una misma imagen de referencia, ampliados
por un margen externo en norma infinito. La envolvente convexa de sus
ocho esquinas contiene la proyección del eje material bajo las premisas
anteriores. El teorema del eje separador compara las dos envolventes
usando las normales de sus aristas y los ejes coordenados, incluidos
casos degenerados de puntos y segmentos. Una separación estricta
descarta el pivote axial interior incluso cuando ambas proyecciones
coordenadas se solapan. Contacto de las envolventes o solapamiento
no descartan el pivote. Un extremo desconocido devuelve None.

La normal tiene norma L1 igual a uno; gap_px mide separación en esa
dirección, no distancia euclídea ni desplazamiento físico. Se usan
fracciones exactas y como máximo ocho esquinas por envolvente; coste
acotado por par, sin dependencias ni cambio del núcleo 1D.
No se seleccionan pares a partir del resultado.

Ejemplo fabricado: segmentos (0,0)-(2,2) y (0,1)-(2,3), ambos con
solapamiento horizontal y vertical. Separación 1/2 px según la
dirección (-1/2,1/2); con margen 1/4 px por envolvente, tangencia.
14 pruebas focales locales, incluido un oráculo de segmentos y
triángulos sobre 240 pares generados. Ejecutar:
python -m pytest -q tests/test_offline_projective_pivot_2d.py

El método es complementario, no una nueva premisa de T02. Solo se
aplicará a extremos DEV ya fijados si el análisis independiente 1D
es inconcluyente y existen rectángulos 2D autorizados. No se han leído
referencias privadas ni se ha probado sobre los vídeos en este lote.
Sin cota externa, identidad, continuidad y cruce corroborados,
mantener abstención y el cotejo R3; TEST/V4/M2 intactos.
