# Santiago · alcance y estado

Para retomar el trabajo, consultar el [relevo actual](CONTINUAR.md) y el
[registro de los 25 criterios](SANTIAGO_PROGRESS.json). Las secciones
siguientes conservan resultados y decisiones de sus respectivas fechas.

## Sensibilidad por grupo

A partir de la salida de `compare_action_trials`, comprobar si un solo grupo
de originales explica la ventaja global de un método.

```python
from sanvic.offline_action_sensitivity import action_group_sensitivity

result = action_group_sensitivity(comparison)
print(result.overall.recall_delta, result.overall.alerts_per_negative_hour_delta)
for group, row in result.without_group.items():
    print(group, row.references, row.reviewed_negative_ns,
          row.recall_delta, row.alerts_per_negative_hour_delta)
```

Cada fila retira un grupo completo. Se restan sus recuentos de los totales
antes de dividir. Ambas diferencias son candidato menos base, como fracciones
exactas. Favorecen al candidato un recall mayor y menos alarmas por hora de
fondo revisado. Se incluyen las alarmas sin soporte en ese fondo. El resto de
FP se consulta en el informe original. Sin referencias o sin tiempo negativo,
la métrica correspondiente devuelve `None`. Con un solo grupo, al retirarlo
ambas quedan indefinidas.

Por ejemplo, ganar dos referencias en un grupo y perder una en otro da
un saldo positivo que cambia de signo si se retira el primero. Revisar la
composición de los grupos antes de generalizar. Las filas comparten sesiones
y no son intervalos de confianza. Mantener el informe original intacto y
verificar fuera de este diagnóstico la independencia y procedencia de los grupos.

## Confirmaciones por plazo

Antes de evaluar, fijar los plazos desde el inicio de la referencia. Para un
informe de `evaluate_action_trials`, este ejemplo consulta 0 y 250 ms.

```python
from sanvic.offline_action_deadlines import action_deadlines

for row in action_deadlines(report.counts, (0, 250_000_000)):
    print(row.deadline_ns, row.on_time, row.late, row.missed,
          row.recall, row.fp, row.unknown)
```

Se puede pasar también `report.by_class[label]`. Las transiciones carecen de
retardos individuales y quedan fuera. Los plazos son enteros en ns, crecientes,
sin repetición. Cada fila es acumulada. Una confirmación en el límite cuenta
a tiempo y una anticipada entra desde cero. El emparejamiento original se
mantiene. Con una confirmación anticipada, otra a 300 ms y una omisión,
a 250 ms el recall es 1/3 y a 300 ms es 2/3. Sin referencias es `None`.
Los FP y desconocidos se conservan en cada fila y no se suman entre filas.
No se mide tiempo de cómputo ni se establece un umbral de aceptación de T03.

## O03 integrado el 21/12/2026

[Dictamen para archivo local CPU](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7897046627):
14/25 (56 %), once pendientes. [Tres campañas prolongadas](O03.md#resultados-del-archivo),
144 entregas y 14 702 inferencias. Mismos resultados discretos en la
agenda común, diferencias numéricas acotadas entre arquitecturas.
La validación física sigue pendiente. Los cortes siguientes conservan
el estado de su fecha.

## O02 integrado el 20/12/2026

[Dictamen de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7895115426)
sobre el [adaptador YOLOX-S](DETECTORES.md). CPU de postproceso menor en
36 pares aislados y tres rondas de archivo sobre el Mac CPU. Pérdida
admisible y observada cero frente a O01. La validación de calidad absoluta
y la estabilidad prolongada del motor completo siguen pendientes.

## O01 integrado el 20/12/2026

[Dictamen de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894886014)
y [referencia de archivo](ARCHIVE_COST.md). M3 CPU, tres rondas YOLOX-S:
1842 inferencias, 4,014 FPS, factor 6,008. No acredita tiempo real ni
equivalencia de NanoDet. O02 y O03 requieren evidencia adicional.

## R02 integrado el 20/12/2026

[Dictamen técnico de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894274173)
bajo DEC-M-UNICA20 r1. [Matriz v3 y archivo local](R02_WINDOWS.md#cierre-en-mac-cpu)
en el Mac CPU designado. YOLOX-S retirado, primera entrega pendiente
bloqueada incluso tras reabrir, integridad de la anterior y recuperación con
NanoDet FP32. Cero publicaciones indebidas. El alcance termina en el commit
del custodio SQLite. La validación de calidad y el piloto siguen separados.

## I01 integrado el 20/12/2026

[Dictamen de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7893001148)
aplicando [la evidencia mínima acordada](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7735020443)
al [contrato compartido de observaciones](decisions/VISUAL_DELIVERY.md).
El productor de #446 procesó tres originales DEV reales con YOLOX-S,
preservó los 614 PTS y cerró cinco tramos neuronales. El consumidor registró
tres entregas y reconoció los tres reintentos sin duplicarlas. El
[contraste independiente](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones)
reconstruyó todos los campos y bytes desde los registros de origen. Se
comprobó la lectura posterior en el árbol integrado `15df7d47`.

La señal visual cambió de lado en A; en B y C el brazo neuronal perdió
soporte y se abstuvo. Ninguno certifica un cruce físico. I01 acredita la
conformidad de la salida, no la eficacia, el E2E físico ni un piloto.

## T02 integrado el 20/12/2026

[Dictamen de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7888272483) y [confirmación de Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7888664245). En santiago-mvp-v1, el [núcleo temporal](../sanvic/offline_physical_pipeline.py) recibe de un proveedor externo la calibración, el apoyo, la huella y la continuidad. Exige lado inicial, contacto acreditado y lado opuesto en orden. Con las cotas pertinentes devuelve un candidato con dirección e intervalo observado. Ante evidencia insuficiente se abstiene.

Las pruebas de lógica incluyen ambos sentidos, permanencia, incertidumbre, discontinuidad, cancelación y paso entre bloques. #387 sigue vigente. En DEV, A es positivo visual, B negativo visual sin garantía entre muestras y C abstención. Ninguno acredita un cruce físico. T03 exige validación independiente con omisiones y falsos avisos. T04 exige evaluar abstención o calibración con reglas previas. Los cortes anteriores conservan el estado de su fecha.

## Distorsión radial y filas de cuatro marcas

El 20/12 se contrastó si bastaban el redondeo de medio píxel por eje
y una distorsión radial de división de un parámetro para explicar la
desviación de cada fila nominalmente recta. **Las ocho filas lo descartan**
bajo las hipótesis siguientes. Se conserva cada centro de recepción DEV,
sin usar los vídeos ni estimar coeficientes con las mismas marcas.

Para un punto observado `p`, centro óptico `c` y `q = p − c`, el modelo
corrige a `q / (1 + k ‖q‖²)` con denominador no nulo, en coordenadas
isótropas. Una recta del plano sin distorsión exige entonces
`a·q + b (1 + k ‖q‖²) = 0`. Esto obliga a que los cuatro centros
corregidos por el error de localización, antes de deshacer la distorsión,
pertenezcan a un círculo o recta. Admitir cualquier círculo por fila
relaja incluso la exigencia de compartir cámara, centro y coeficiente.

Menor radio **en milipíxeles enteros por eje** para que las cuatro cajas
admitan un círculo o recta, sin imponer separación, orden ni cámara común.

| Vista | Superior | Inferior |
| --- | ---: | ---: |
| Foto | 1189 | 3483 |
| A | 1964 | 3839 |
| B | 1843 | 4284 |
| C | 1704 | 3868 |

### Comprobación reproducible

Usar la misma recepción y conversión exacta descritas más abajo. Agrupar
por Y nominal 0 y 400 mm y ordenar por X ascendente. Para cada valor R
de la tabla, [excludes_circle_or_line](../sanvic/offline_calibration_floor.py)
devuelve verdadero a 500 y R−1. Elevar cada centro a (x,y,x²+y²)
convierte la condición en coplanaridad. El determinante de los cuatro
puntos con una columna de unos es una combinación convexa de sus
3⁸ coeficientes de Bernstein en la caja. Un signo estricto común
excluye la coplanaridad. El cálculo usa enteros y separa los dos ejes
del último punto. Un resultado falso por sí solo deja la cuestión abierta.

Para verificar la otra dirección a R, enumerar las 256 esquinas de
la caja de ocho coordenadas, sumando o restando R en cada una. En cada
fila el mínimo y el máximo del determinante en esas esquinas encierran
cero. Por continuidad se alcanza cero dentro de la caja. Como contraste
independiente se evaluó el determinante trasladado al cuarto punto en la
rejilla de extremos y centros de cada intervalo. Para cada eje sustituir
la sección central por dos veces su valor menos la semisuma de los
extremos. Los signos de control coinciden en los 32 casos (0, 500, R−1, R).

Estos mínimos solo miden incompatibilidad con la familia ensayada.
Una desviación de colocación, la extracción del centro de la marca o
una óptica más compleja pueden contribuir. Falta una referencia externa
para separar esas causas. No se asigna a la botella el error de la fila
ni se acredita una escala, altura o trayectoria.

## Rectitud de las marcas y error en imagen

Las cuatro vistas de recepción DEV requieren más de 5 píxeles de
corrección por coordenada para que los cuatro centros de la fila inferior
puedan pertenecer a una recta. Esto descarta el redondeo de medio píxel
como explicación suficiente si las marcas nominales están alineadas y la
cámara sigue un modelo proyectivo ideal. La tabla usa píxeles de cada
imagen orientada a resolución original. Las tres primeras columnas de
errores se muestran redondeadas a 0,001 px. La última es el menor radio
en la rejilla de milésimas de píxel con una homografía plano → imagen.

| Vista | Fila superior | Fila inferior | Inferior sin la marca de 200 mm | Ajuste completo |
| --- | ---: | ---: | ---: | ---: |
| Foto | 1,582 | 5,019 | 0,396 | 5,024 |
| A | 2,137 | 5,348 | 0,243 | 5,353 |
| B | 1,998 | 5,529 | 0,357 | 5,564 |
| C | 1,852 | 5,410 | 0,257 | 5,443 |

La marca inferior de 200 mm es la que más influye en la rectitud de su
fila en las cuatro vistas. Es una observación de sensibilidad, sin excluir
esa marca del ajuste. En la cuadrícula completa ninguna de las 39 omisiones
individuales ni de las 171 omisiones por parejas admite un error de 1 px
por coordenada. Cada omisión se hizo dentro de una sola vista. No se asigna
el desacuerdo a una causa única entre colocación, extracción, distorsión o
falta de planitud. Las vistas de la misma escena no son grupos independientes.

### Reproducción en custodia y límites

Usar los mismos centros enteros de recepción descritos en el apartado
siguiente. Para cada fila de Y nominal 0 o 400 mm y columna de X nominal
0 o 600 mm con tres centros o más, aplicar [line_correction_mpx](../sanvic/offline_calibration_floor.py)
a las posiciones de imagen. Para una normal (a,b), el radio mínimo de
las cajas cuadradas que toca una recta común es el rango de ax+by dividido
por 2(|a|+|b|). Con |a|+|b|=1 el rango es afín a trozos en cada lado del
rombo. Basta comprobar los ejes y normales de pares distintos. Repetir
dejando fuera cada marca de las dos filas para medir influencia.

Usar `image_calibration_witness` con los cuatro campos originales y
`plane_max_um=(600000,400000)`. Para cada vista, exigir matriz en el
valor de la última columna multiplicado por 1000 y contradicción una
unidad por debajo. Mantener el plano nominal fijo. Eliminar de uno en
uno y de dos en dos solo en el diagnóstico de 1000 milipíxeles. HiGHS
corroboró los 15 mínimos de rectitud y los ocho extremos del ajuste completo.
[Pruebas públicas](../tests/test_offline_calibration_floor.py).

Estos radios no se convierten en tolerancias métricas invirtiendo la
homografía. En particular #420 requiere una trayectoria inicial certificada.
Los centros de la cuadrícula no acreditan el movimiento de la botella.
Para separar cámara y colocación haría falta una referencia geométrica
independiente o una calibración externa ya documentada.

## Error mínimo en las marcas de la escena

El 20/12 se cotejaron los centros registrados en la recepción DEV, sin
reabrir vídeos. Se usaron todas las marcas con centro en cada vista, sin
compartir homografía entre recortes. La tabla da el menor error máximo
admisible **en la rejilla entera de µm** respecto de las posiciones
nominales. X e Y por separado permiten denominadores distintos. La última
columna exige una sola homografía válida en todo el rectángulo de la vista.

| Vista | Centros | Solo X (µm) | Solo Y (µm) | Ambos ejes (µm) |
| --- | ---: | ---: | ---: | ---: |
| Foto | 10 | 219 | 1605 | 1633 |
| A | 10 | 242 | 1629 | 1659 |
| B | 9 | 222 | 1669 | 1719 |
| C | 10 | 266 | 1653 | 1682 |

En A, por ejemplo, 1658 µm es imposible y 1659 µm admite una solución.
La hipótesis de un ajuste conjunto de 1 mm por coordenada queda descartada
en las cuatro vistas para esos centros y esas marcas nominales. No se
puede atribuir el desacuerdo solo a la cámara. Intervienen también la
ubicación de marcas, el redondeo y la extracción de centros. Las marcas
participan en el ajuste, por lo que no constituyen una validación externa.

### Reproducción en custodia

Usar solo `nominal_geometry` de la recepción DEV del 16/12. Por vista,
conservar en orden los puntos no nulos, multiplicar `px` y `nominal_mm`
por 1000 con decimal exacto, exigir enteros y formar (x, y, X, Y).
Para cada dimensión orientada N, usar 1000·(N−1) como máximo de imagen.
Con [calibration_witness](../sanvic/offline_calibration_floor.py), ejecutar
cada columna con `axis="x"`, `axis="y"` o `axis=None`, respectivamente.
Para el valor d exigir matriz en d y contradicción en d−1. Si faltan
ambas, el resultado es indeterminado. No tratar un fallo de búsqueda como
imposibilidad. [Pruebas públicas generadas](../tests/test_offline_calibration_floor.py).

Se fija h33=1, posible porque el denominador D es positivo en el origen.
Para cada coordenada X, numerador N y tolerancia e, las desigualdades
son N−(X−e)D ≥ 0 y (X+e)D−N ≥ 0. Se emiten en orden X, Y por punto.
Un testigo negativo combina las filas con pesos no negativos, cancela
los ocho coeficientes libres y deja una constante negativa. Un testigo
positivo se comprueba directamente en las marcas, con denominador positivo
en las cuatro esquinas y determinante no nulo para la matriz conjunta.
El método usa como máximo 512 pivotes y 16 marcas. Una solución degenerada
o con polo no da un dictamen. No usar la matriz en milipíxeles como si
aceptara píxeles ni como transformación de coordenadas de frontera.

Las 24 comprobaciones de extremos se verificaron con aritmética exacta
y un segundo cálculo numérico HiGHS (SciPy 1.17.0, solo contraste local).
En Linux 3.12.16 AMD EPYC 9V45, siete tandas alternas de las ocho consultas
conjuntas dieron medianas de CPU de 327,85 ms usando fracciones por celda y
64,62 ms con enteros y denominador por fila. Es coste de ajuste aislado.

### Consecuencia para T02

Estas discrepancias son mínimos en puntos estáticos. No acotan la distorsión
entre marcas ni la deriva entre fotogramas. No introducirlos como errores de
coeficientes en #419 ni restarlos del margen de #420. En A falta un certificado
inicial de paso de la región material con identidad continua y frontera
finita predeclarada. En B falta una velocidad máxima corroborada que excluya
excursiones entre muestras. En C la oclusión exige abstención. No se ha
calculado un margen físico por cuadro ni se han repetido los 614 PTS.

## Tolerancia por observación

[observation_margins](../sanvic/offline_observation_margins.py) recibe las
mismas bandas y límites de `material_support` y un tope entero `limit_um`.
Solo si ya hay sentido certificado devuelve el primer incremento entero
que lo pierde, entre 1 y el tope incluido. `individual_loss_um[i]` amplía
ambos ejes de la fila i en ±δ y mantiene las demás filas intactas.
`joint_loss_um` amplía todas las filas a la vez. Cada valor d permite
como máximo d−1 µm adicionales en esa prueba. Con sentido certificado,
`None` indica que no se alcanzó la pérdida dentro del rango, sin extrapolar.
Sin sentido se conserva el estado inicial y no se calculan márgenes.

Ejemplo generado de dos instantes separados por un segundo. Las normales
son −5 y +5 µm, las tangentes cero, los radios (1,1) µm, el segmento
[−6,6] µm y las velocidades máximas (10,4) µm/s. El primer fallo individual
aparece a 4 µm en cada extremo. Si se amplían las dos filas bastan 3 µm,
pues a medio segundo la tangente puede alcanzar 5 µm y el borde material
tocar el extremo. No sumar los márgenes individuales.

### Cálculo y límites

La ampliación conserva todas las trayectorias inicialmente factibles.
El certificado se pierde al dejar de ser estricto un extremo normal o al
admitir contacto con un exterior tangencial cerrado mientras la normal
está en [−rx,rx]. Para cada exterior, la distancia d de una banda al objetivo
impone d ≤ δ + v |t−ti|. En cada hueco, las filas anteriores dan límites
inferiores y las posteriores superiores. Se incluyen los bordes fijos
del hueco. Con velocidad tangencial cero todas las filas deben admitir el
mismo exterior y basta comprobar qué filas lo impiden.

Para velocidades positivas se escala el tiempo en ns por vx·vy. Si un
límite inferior supera a uno superior por E, las ampliaciones simultáneas
necesitan al menos ⌈E/(s1+s2)⌉, con s = 10⁹ por la velocidad del otro eje
y s = 0 para un borde fijo. Una sola fila debe resolver todos los pares
incompatibles del hueco. Basta conservar los dos límites más restrictivos
por eje y lado, porque al relajar uno el segundo sigue fijo. El mínimo
entre huecos, exteriores y pérdida de signo da el primer fallo. Tiempo
y memoria O(n) sin recorrer la cuadrícula de ampliaciones.

[Pruebas](../tests/test_offline_observation_margins.py) por enumeración
directa, reloj irregular, intervalo de 1 ns y composición con #419.
Los incrementos son sensibilidad del certificado. No miden la cámara ni
justifican elegir errores, identidad, velocidad o frontera a posteriori.
La pérdida de certeza tampoco excluye el cruce físico. El proveedor físico sigue pendiente.

## Bandas métricas con altura incierta

[metric_bands](../sanvic/offline_metric_bands.py) devuelve dos intervalos
cerrados en µm para una misma referencia. Usar cada uno como `bounds_um`
de un `MotionSample` con el mismo índice y PTS en ambos ejes. La homografía
lleva píxeles sin distorsión al plano de la frontera en coordenadas normal
y tangencial. Acotar de forma externa el dominio, las nueve incertidumbres
absolutas en una escala común y el error de localización, incluida la
distorsión residual. La caja de píxel debe quedar dentro del dominio.

En cada esquina, para x,y no negativos, sumar y restar los errores de fila
da sus extremos exactos. El signo del numerador determina qué extremo del
denominador usar. Si este último puede anularse o ser negativo en la caja,
se rechaza la consulta. Fijados los coeficientes, el cociente en cualquier
punto es una media de los cocientes de las esquinas con pesos proporcionales
a sus denominadores y sus pesos baricéntricos. Bastan cuatro esquinas por
observación. No se combinan extremos de píxeles distintos en un cociente.

Para el corte del rayo con el suelo G, pie de cámara C, altura de cámara H
y altura de referencia z, la posición horizontal es G + (z/H)(C−G).
Con 0 ≤ z < H, usar los extremos de z/H y redondear hacia fuera solo al
final. El cálculo racional es exacto para los números de entrada. Las
cajas independientes pueden incluir combinaciones físicamente imposibles.

[Prueba reproducible](../tests/test_offline_metric_bands.py) con
`python -m pytest -q tests/test_offline_metric_bands.py`. En el ejemplo
generado, la referencia pasa de −2 a +2 µm con radio 1 µm. Una frontera
[−1,1] permite contacto en los extremos y exige abstención. Con [−2,2]
y altura cero se certifica el sentido. Permitir alturas de 0 a 5 µm para
una cámara a 10–12 µm elimina esa certeza. Son magnitudes de prueba.

La cámara y la frontera deben compartir un marco fijo. Una marca elevada
no acredita apoyo, identidad continua ni extensión material entre muestras.
Sin cotas externas, mantener la abstención. #387 sigue vigente.

## T02 · Núcleo temporal compartido de punto y región

`finite_segment_support` y `material_support` reutilizan el mismo cálculo
privado. Dos envolventes por consulta, una por eje, frente a cuatro cuando
los radios eran no nulos y la observación compatible. No se calculan
ventanas intermedias de punto que luego se descartan. Los límites exteriores
y el sentido certificado son idénticos; las entradas incompatibles o
incompletas siguen sin producir evidencia física.

Cotejo local con los tres blobs de main 63bc0f90 verificados por hash Git:
24.086 comparaciones de estado, ventanas racionales, sentido y errores
entre versiones (punto y región; muestras faltantes, huecos, relojes
>2^53, velocidades nulas, casos incompatibles y extremos). Todas iguales.
Siete tandas alternas de ocho consultas de 4.096 muestras, medianas CPU
205,061 → 108,992 ms (−46,85%); solo cálculo offline, sin inferencia,
RSS, energía ni medición integral. Los tests del repositorio mantienen
los oráculos anteriores y comprueban dos llamadas a la envolvente.
Este ensayo no aporta observación física. #387 sigue vigente.


## T02 · Perspectiva con profundidad externa

Para la proyección pinhole normalizada u=X/Z, referencia u0=X0/Z0 y
vector relativo (dx,dy,dz), u−u0=(dx−u0 dz)/(Z0+dz).
Si |dx|≤rx, |dy|≤ry, |dz|≤rz, Z0≥zmin>rz y |u0|≤cu, |v0|≤cv,
los radios exteriores son (rx+cu rz)/(zmin−rz) y (ry+cv rz)/(zmin−rz).
`perspective_radii` devuelve racionales exactos; rechaza profundidad no
positiva del volumen. Las cotas son en ejes de cámara, para todo el
intervalo, con modelo pinhole sin distorsión. No son micrómetros en la
frontera; no pasar directamente a `material_support`. La conversión a
píxeles requiere intrínsecos acotados, y a plano físico requiere hipótesis
independientes de pose/profundidad. `rotated_radii` y `cylinder_radii`
no justifican por sí solos estos datos ni la identidad. #387 permanece.

## T02 · Inclinación de un cilindro

En proyección ortogonal sobre el plano, la semiextensión de un cilindro de
radio r y semialtura h en una dirección unitaria del plano es
r√(1−s²)+hs, con s el valor absoluto de la componente axial en esa dirección.
La cota externa al seno de la inclinación respecto a la normal limita s
para cualquier azimut. [cylinder_radii](../sanvic/offline_material_support.py)
reutiliza el máximo entero exterior en ambos ejes. Referencia en el centro,
dimensiones y ángulo válidos en todo el intervalo. No trasladar a una marca
descentrada ni a píxeles en perspectiva. Sin acreditación nueva sobre DEV.

## T02 · Giro en el plano

[Cuaderno 04](../notebooks/04_temporal_bounds.ipynb). Para semiejes a,b y |sen θ|≤p/q durante todo el intervalo, el máximo normal de a√(1−s²)+bs se alcanza en s=min(p/q,b/√(a²+b²)) salvo caja nula. Intercambiar ejes para la tangente. [rotated_radii](../sanvic/offline_material_support.py) compara cuadrados y usa raíz entera redondeada hacia arriba antes de dividir con techo. La cota es constante en número de observaciones. No se asume que las dimensiones o el giro estén medidos en DEV. Tampoco cubre por sí sola inclinación fuera del plano, perspectiva, error de registro o identidad. Mantener #387.

## T02 · Región alrededor de una referencia (19/12)

[Cuaderno 04](../notebooks/04_temporal_bounds.ipynb) y [material_support](../sanvic/offline_material_support.py).
En un marco fijo, el punto de referencia tiene bandas y velocidades externas por eje.
Para todo instante y punto persistente del objeto se exige desplazamiento relativo
acotado por (rx, ry), incluidos giros y deformaciones. Si un punto toca x=0 con
a≤y≤b, la referencia debe satisfacer |x|≤rx e y en [a−ry,b+ry].
Se intersectan ambos soportes exactos en tiempo racional. Este conjunto exterior
puede incluir combinaciones de desplazamientos que la geometría no admite.

Si al inicio toda la región está estrictamente de un lado y al final del otro,
cada trayectoria material continua tiene al menos un cero. Para garantizar que
está dentro del tramo basta excluir y≤a+ry e y≥b−ry de la referencia durante
toda la ventana |x|≤rx. La igualdad retira el certificado. El cálculo es lineal
en muestras y no requiere seguir cada punto por separado. Sin simultaneidad ni
unicidad implícitas. Marcar solo el centro omite posibles pasos por los extremos.
Los radios no se pueden obtener de la concordancia de dos anotaciones.
Faltan cotas físicas conjuntas e identidad continua. Mantener #387.

## O03 · Prueba de CPU en Windows

[Preparación y reproducción](DETECTOR_SOAK.md#aorus-y-otros-equipos-con-windows). El lanzador exige la misma revisión para ambos adaptadores y conserva la prueba breve. La ejecución larga es explícita. [Aorus Windows](DETECTOR_SOAK.md#resultados-del-aorus-1912) ya medido con ambos exports. [Campaña sincronizada](DETECTOR_SOAK.md#aorus-abba-y-cobertura-por-contador-1912) completada. Los dos periodos lentos no reaparecen en las medias de bloque. Faltan causa, presupuesto de duración acordado y validación integral del candidato final.

## Estabilidad y sustitución en frío (19/12)

[Campaña Linux](DETECTOR_SOAK.md#comparación-linux-del-1912) con los dos exports exactos. 3600 inferencias por modelo sobre las mismas tres entradas generadas. Resultados deterministas, con salidas vacías de NanoDet. Verificar informes y perfiles con el [cuaderno 05](../notebooks/05_detector_soak.ipynb). Sin evidencia suficiente de portabilidad, retirada en caliente ni eficacia física.

## T02 · Frontera finita (19/12)

El [cuaderno 04](../notebooks/04_temporal_bounds.ipynb) usa `finite_segment_support` en coordenadas ortogonales fijas. Para el segmento x=0, a≤y≤b, intersecta los tiempos posibles de x=0 con los de y en [a,b]. Para una banda observada [l,h], llegar al tramo exige cubrir al menos max(0,l−b,a−h). Si las observaciones son compatibles, sus intervalos alcanzables en t ya se cortan. Que cada uno toque [a,b] basta para que todos compartan algún valor en el tramo, por intersección de intervalos en una dimensión. Los barridos y la intersección de listas ordenadas mantienen coste O(n). Los instantes son racionales, sin redondear tangencias.

Se obtiene soporte exacto para restricciones independientes por eje. Con restricciones físicas acopladas es una envolvente exterior y puede incluir tiempos inalcanzables. Con signos inicial y final estrictamente opuestos, la continuidad exige al menos un cero. Solo se indica sentido forzado si ningún cero posible coincide con y≤a o y≥b. Un extremo cuenta como contacto posible y retira esa garantía. La condición es suficiente, no necesaria. La ausencia de sentido no es evidencia negativa. No se suponen cruces simultáneos de distintos puntos, transversalidad ni unicidad.

Aplicación condicional a T01: las bandas deben cubrir los mismos puntos persistentes de toda la región acordada y las cotas de velocidad de cada componente deben proceder de evidencia externa. Un error de frontera se debe incluir en las bandas relativas antes del cálculo. Rechazar ejes desalineados, abstenerse ante cobertura incompleta y distinguir incompatibilidad de ausencia de contacto. #387 sigue vigente.

## T02 · Tiempos compatibles con cero (19/12)

[Cuaderno 04](../notebooks/04_temporal_bounds.ipynb) y [cálculo exacto](../sanvic/offline_temporal_bounds.py). Se supone una misma coordenada material continua, bandas cerradas independientes en µm y cota externa V en µm/s. El resultado solo cubre del primer al último PTS. La envolvente global existente comprueba cobertura y factibilidad antes de buscar ventanas. Una incoherencia o un hueco dejan el diagnóstico sin decidir.

Sea dᵢ la distancia de cero a la banda i. Añadir la observación (t, 0) exige dᵢ ≤ V |t − tᵢ| en segundos para cada i. Es suficiente porque las restricciones originales ya son compatibles por pares. Para las bandas ampliadas, el máximo de los conos inferiores lᵢ − V |t − tᵢ| es una trayectoria admisible. En cada observación alcanza al menos el extremo inferior y ningún cono supera el superior. El nuevo punto queda fijado a cero. La prueba no presupone interpolación lineal del objeto.

Por hueco se intersectan las restricciones anteriores (máximo prefijo) y posteriores (mínimo sufijo). Se trabaja en enteros hasta devolver extremos racionales en ns. Para V=0 solo cabe una trayectoria constante. Coste lineal en tiempo y espacio. La unión conserva tangencias aisladas. Cada instante puede requerir una trayectoria distinta. Que la unión no sea vacía no prueba contacto ni dirección. Una transición forzada de signo exige evidencia adicional, por ejemplo bandas estrictamente opuestas con continuidad. Para T01 siguen pendientes la identidad, las cotas físicas de región y frontera finita y, para excluir excursiones entre PTS, una cota externa del movimiento.

Validación generada: 125 tríos de bandas, cinco instantes por trío contrastados con enumeración discreta. En Linux Python 3.12.16, mediana de 11 ejecuciones con banda [1,1] µm cada ms y V=4000 µm/s, 512 muestras y 511 ventanas idénticas: 11,456 ms recalculando máximos y mínimos sobre todas las muestras por hueco frente a 0,824 ms con barridos. Con 4096 muestras, 6,993 ms con barridos. Es una comparación con la referencia cuadrática de este caso generado, sin inferencia.

## Incertidumbre de dimensiones (18/12)

[Ensayo racional](OFFLINE_VIRTUAL_LAB.md#incertidumbre-dimensional-y-de-extremos): 1200 cuboides, envolventes conservadoras y monotonía bajo aumento de cotas; 1177/1200 y 1200/1200 ambiguos en los dos perfiles de incertidumbre. No acreditar calibración, postura ni continuidad desde la caja; no cambia T01/T02. TEST cerrado, 8/25.

## Cotas exteriores de silueta virtual (18/12)

[Rejilla exacta](OFFLINE_VIRTUAL_LAB.md#cotas-racionales-condicionadas-de-un-cuboide-vertical): 720 poses, 679 decisiones condicionadas compatibles con referencia y 41 ambiguas. Las dimensiones independientes permiten separar una pareja de imágenes idénticas bajo modelo ideal; falta acreditar las hipótesis en escena real. No prueba continuidad ni cambia T01/T02. TEST cerrado, 8/25.

## Replay virtual desde BGR (18/12)

[Ensayo reproducible](OFFLINE_VIRTUAL_LAB.md#replay-ffv1-mediante-el-importador-y-notebook-02): 103 cuadros FFV1, 102 BGR admitidos, 11 clips y siete grupos. El reloj declarado, las firmas de imagen y la igualdad de decisiones se verifican antes de la referencia generada. Comparación ingenua de silueta muestra errores de escala, inclinación, cámara y submuestreo; no es una métrica poblacional ni T01. Sin cambios de progreso, TEST/V4/M2 o productor.

## Laboratorio cinemático virtual DEV (18/12)

[#389](https://github.com/SantiagoMB7766/Sanvic/pull/389), [método y reproducción](OFFLINE_VIRTUAL_LAB.md): nueve escenarios, siete grupos, BGR/PTS separados de posición, velocidad, aceleración, orientación y región basal exactas. Escalado perspectiva y excursión intersample producen observaciones iguales con hechos diferentes bajo las hipótesis generadas. Inclinación mantiene la región basal a la izquierda; no sustituir el objeto por un punto. No certifica no identificabilidad de A con todas sus restricciones reales, ni simula dinámica de contacto. Preparar comparación matemática/neuronal/híbrida a partir de píxeles y medir cobertura/falsas certezas; sin TEST/V4/M2 ni nuevo criterio.

## Intervalos y cruce del objeto

18/12, cotejo bilateral de REQ-S-T02-OBSERVABLE-INTERVAL-r1. Coincidimos en la implicación condicional y en rechazar un punto arbitrario como sustituto del objeto. La variante queda sin adoptar. En los acuerdos #52 el sujeto del cruce es el objeto. No se fija explícitamente qué punto representa su posición. Un cambio de signo de una marca continua acredita el paso de esa marca bajo las hipótesis de medida. Por sí solo no resuelve la ambigüedad.

Contraejemplo generado en sección vertical con frontera x=0. Para t entre 0 y 1, centro basal x=−3+t, semiancho 1, eje de longitud 10 y ángulo respecto de la vertical θ=arcsin(0,4t). La tapa tiene x=−3+5t y cruza en t=0,6. Toda la base conserva x≤−1. Incluso cada punto axial de altura material h entre 0 y 10 cambia de x con pendiente 1+0,4h positiva. Excluir un pivote axial fijo tampoco demuestra que la base cruce. Puede elevarse el centro basal en sin θ para mantener el extremo inferior sobre la mesa. Este ejemplo no ajusta ni describe DEV A.

Condición suficiente más fuerte, sin sustituir el acuerdo. Para una frontera física orientada predeclarada y una región material acordada, acotar todas las distancias firmadas admisibles en ambos extremos. Si el supremo inicial es negativo y el ínfimo final positivo, todo punto persistente de esa región cambia de lado por continuidad. Para una frontera finita se debe acotar también el lugar de paso dentro de sus límites. El argumento no demuestra contacto, instante único ni ausencia de cruces intermedios en B. No usarlo para convertir solapamiento en negativo.

En DEV faltan cotas externas conjuntas para registro de cámara, distorsión y calibración, posición de frontera y extensión de la región material, junto con identidad y cobertura sin interrupción. Los residuos de ajuste no acotan por sí solos estos errores. La cadena 867 y las envolventes de eje no delimitan la huella. Mantener abstención ante huecos y revisión independiente antes de cualquier cambio de criterio.

### Contraste independiente de A101 y A171

[Dictamen B de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7847581287), cadena 867 fijada antes de medir. Cotejados el ZIP y el JSON previo con los dos SHA publicados, su identidad byte a byte dentro del ZIP, CRC, manifiesto, huellas de imágenes y del original en Drive, 277 PTS de la recepción y los dos tiempos del informe previo. La independencia declarada se refiere a los valores manuales. Las hipótesis eran conocidas y los hashes por sí solos no demuestran el orden de lectura.

Con centros de píxel desde cero, un giro horario lleva (x,y) a (H−1−y,x). Para cada coordenada girada u se usa (u+½)·escala−½, con escala propia por eje. [clockwise_display_support](../sanvic/offline_projective_pivot.py) amplía primero las cajas en la rejilla nativa y redondea hacia fuera al final. No recorta las cajas ni presupone que una interpolación garantice la localización física.

La horizontal nativa se solapa. Tras girar, la horizontal procede de la vertical nativa. Se reprodujeron la transformación y los siete márgenes de #380. En la rejilla de Santiago, los intervalos correspondientes de base y tapa se solapan entre revisores en ambos extremos. La separación entre fotogramas persiste incluso tomando por extremo la envolvente de ambas estimaciones y la caja horizontal previa del objeto. Es una comprobación de sensibilidad sobre dos imágenes. La unión de estimaciones visuales no se convierte en una cota certificada por concordancia.

Se mantiene el resultado visual de A, el negativo visual de B sin exclusión entre muestras y la abstención de C. La recepción, las dimensiones y la declaración de apoyo no fijan tolerancias conjuntas ni una región y un paso finito inequívocos. Para reabrir el cierre físico haría falta evidencia independiente de esos límites, signos estrictos, identidad y continuidad. No repetir la anotación de los mismos extremos ni escoger otra referencia retrospectivamente.

## Laboratorio temporal generado

[Comparación 02](../notebooks/02_paired_temporal.ipynb), seis secuencias en tres grupos. TP/FP/FN de velocidad 3/0/1, cabeza con pesos de diagnóstico 2/1/2 y acuerdo 2/0/2. Tiempo cubierto 4,3/7,2 s en los dos primeros y 3,1/7,2 s al exigir acuerdo. Sin inferencia de vídeo ni estimación de rendimiento poblacional.

### Sensibilidad y tiempo entre muestras

El notebook 02 reutiliza el [núcleo agrupado](GROUP_COMPARISON_MATH.md). En los seis casos generados el p95 de aciertos es 210 ms. Con omisiones, ninguno alcanza el 95 %. En 250 ms se confirman 3/4, 2/4 y 2/4 referencias. Al excluir el grupo a desaparece la diferencia de recall. Las réplicas sin positivos dejan el intervalo sin definir. Al elevar el error supuesto de 0,005 a 0,024 unidades la cobertura de velocidad baja de 59,72 % a 29,86 % y se pierden los cuatro positivos. Son sensibilidades del ejemplo.

Para B, sean b y d los extremos superiores negativos de dos bandas de distancia firmada en µm. Con velocidad normal absoluta acotada por V en µm/s y separación Δ en ns, llegar al límite y regresar exige VΔ ≥ −(b+d)·10⁹. La desigualdad estricta contraria excluye incluso tocarlo. La igualdad no permite excluir contacto. El notebook rechaza pares localmente incompatibles y ensaya el umbral exacto con enteros. Esta prueba local no demuestra consistencia global. Para aplicarla harían falta una trayectoria admisible común, cotas externas, cobertura de todo el tiempo y continuidad de observación. No se puede deducir V de las diferencias entre PTS ni salvar una oclusión con esta fórmula. Ninguna aplicación al DEV real.

### Comparación de acciones por sesión

En el [evaluador offline](../sanvic/offline_action_evaluation.py), `evaluate_aligned_actions` coteja los métodos con el primero por identificador de sesión. Deben coincidir grupo, duración, unión de intervalos revisados y secuencia exacta de referencias con clase e intervalo. Se rechazan duplicados, sesiones ausentes o adicionales. Se conserva el orden del primer método para los retardos y se aplican los mismos límites de IoU y transición. Las observaciones y predicciones pueden diferir. El notebook 02 compara las siete variantes distintas en una llamada y reutiliza la cabeza cuando solo cambia el error cinemático.

Un intercambio de etiquetas entre dos sesiones del mismo grupo puede dejar idénticos todos los informes agregados. La regresión en [test_action_alignment.py](../tests/test_action_alignment.py) rechaza ese caso. El índice conserva el ámbito de referencia y un método a la vez. El cotejo no prueba origen, reloj compartido, partición ni independencia de grupos. Para datos externos se necesitan esas comprobaciones antes de construir los ensayos.

### Procedencia y reloj de DEV

[Evaluación de desarrollo](../tools/action_dev_alignment.py) para lotes locales autorizados de TRAIN y DEV, sin TEST. Usar solo manifiestos dedicados. No extraer partes de un lote sellado para adaptarlo. La función recibe las rutas de input.json y clips.json y sus SHA-256 externos. Cada método aporta ambos SHA declarados y sus ensayos DEV. Antes de usar datos reales, comprobar fuera del evaluador los permisos, los bytes de los medios y que cada ejecución está vinculada al par de SHA. Declararlos no autentica esa relación.

El control reutiliza el plan de importación, la validación de particiones y el cotejo de segmentos. Empareja por clip, conserva PTS enteros y exige una única secuencia por sesión DEV. Solo admite tiempo observado entre muestras consecutivas cubiertas. Un corte, una pérdida o el final del archivo no amplían la cobertura. Los intervalos revisados pueden incluir tiempo perdido para contar omisiones. Los resultados pasan después al cotejo por sesión de #383.

Pruebas reproducibles en [test_action_dev_alignment.py](../tests/test_action_dev_alignment.py). La comprobación de manifiestos solo lee metadatos. Quedan fuera sesiones multisegmento sin reloj reconciliado, inferencia, entrenamiento y acreditación física de T02.

### Reproducción causal en DEV

`replay_dev_trials` consume un lote de desarrollo dedicado y un archivo de predicciones DEV con los campos existentes `model` y `predictions`. No usar el archivo ciego de TEST. El productor habitual no emite automáticamente este archivo DEV. Se ha ejercitado con `predict` y vectores generados. El custodio debe autenticar juntos los SHA de entrada, lote preparado, cabeza y predicciones, junto con la procedencia y el permiso.

La función elimina los objetivos de entrenamiento antes del cálculo causal. Reproduce los pasos de calentamiento, decisiones, interrupciones y cierre en los PTS originales. Solo tras verificar todos los clips llama a `load_references()`, que devuelve por sesión la pareja de intervalos revisados y referencias independientes. Una salida tardía corrupta impide esa llamada. El resultado conserva la sesión original aunque el identificador de clip sea distinto y puede pasarse a `evaluate_dev_actions`.

Para recalcular, pasar juntos `head_path` y `weights` a `replay_dev_trials` en un proceso local aislado con las dependencias del laboratorio. El primero apunta a la cabeza DEV con el formato de exportación del productor, el segundo al checkpoint local de DINOv2. Situar los BGR junto a `clips.json`. Se cotejan SHA de la cabeza, perfil temporal, identidad del extractor, código del productor y manifiesto. El extractor verifica el checkpoint antes de cargarlo y configura un hilo. Con solo una ruta se rechaza la ejecución. Sin ambas se reproduce únicamente la lógica de decisión de #385.

Se comparan las filas completas de `predict` sin tolerancia numérica. Una diferencia de entorno puede impedir reproducir el resultado. Cada aparición de una imagen vuelve a comprobar sus bytes. La caché local conserva hasta 16 vectores por SHA y dimensiones (48 KiB de datos float64) y se libera antes de solicitar referencias. Con diez imágenes generadas de dos contenidos se midieron dos extracciones. El ensayo usa un extractor de diagnóstico y también comprueba el rechazo de pesos inválidos con el lector real.

Reproducir el resultado no autentica una ejecución histórica ni demuestra que el BGR corresponda al original. Siguen pendientes la custodia externa, la prueba con pesos autorizados reales y la evaluación independiente de calidad.

## Estado previo

Soporte conjunto DEV de etiqueta y borde basal (#280). El giro vertical y el pivote fijo con inclinación son hipótesis distintas. Con posición axial libre, la proyección admite solapamiento en el punto medio. Sin acreditación física ni cambio de productor. Miguel acepta el alcance de diseño condicional en [#280](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7821629434). El ensayo de giro recorre cada cadena en O(n) con memoria auxiliar constante.

Corte documental del 17/12/2026 sobre main `78aa6b96482a2c29be817dbaa5f2a3085102ddcb`.
La entrada de trabajo es [CONTINUAR.md](CONTINUAR.md); las reservas y decisiones
actuales se consultan en [coordination/ai](https://github.com/SantiagoMB7766/Sanvic/tree/coordination/ai).
El registro [SANTIAGO_PROGRESS.json](SANTIAGO_PROGRESS.json) conserva
`santiago-mvp-v1`: F01–F05, C01–C02, T01–T02, O01–O02, I01 y R02 integrados, 13/25 (52 %),
12 criterios pendientes. TEST cerrado.

El [diagnóstico de inclinación](OFFLINE_BASAL_ARC.md#nueva-medición-y-evaluador-de-inclinación-1712)
reutiliza las marcas DEV: cuerpo ~16,5° a altura nominal 1000 mm,
sensibilidad descriptiva ~15,8–17,9°. Evaluador offline sin activación;
no acredita huella, apoyo, continuidad ni cota física. Proveedor físico pendiente.
#364 integrada 12/12; el fundador corrobora 16,5–17° con transportador.
Transferencia tapa-base analítica, extrema por coordenada en hasta cuatro
consultas, solo modelo ideal. #365–#367 integradas: ocho ajustes de tapa
condicionados, registro afín sin mejora uniforme fuera de anclas y 43
brackets visuales condicionados (1399 cadenas, no eventos). Véase
[relevo físico de ese corte](https://github.com/SantiagoMB7766/Sanvic/blob/d6818a5a335aee508a8b50a2acece1a718718fb7/docs/CONTINUAR.md#t02-físico-siguiente-trabajo-propio) y
[solicitud R3](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7817168920).
No hay evidencia admisible de apoyo/continuidad/cota física; no pedir
medidas ni cámaras adicionales. Sin nuevas medidas del fundador.

El [flujo visual directo](OFFLINE_VISUAL_CROSSING_STREAM.md) obtiene las
tres decisiones DEV esperadas sobre 614 PTS originales con EOF verificado,
sin traza intermedia: A cruce, B no cruce, C abstención. #369 integrada
12/12; el nuevo adaptador conserva hipótesis de cámara y límites de T02.
No se pide al fundador demostrar de nuevo la grabación. R3 pendiente.

## Objetivo del proyecto

Sanvic busca un motor local y modular de análisis de vídeo: detectar objetos, interpretar secuencias de acciones físicas observables y proporcionar eventos con evidencia e incertidumbre a un sistema de revisión humana. Tiene una finalidad empresarial y puede sustentar el TFG de Matemáticas e Ingeniería de Software de Santiago. Su evolución general puede cubrir comercio, instalaciones, industria u otros contextos, siempre con validación específica. No es únicamente un detector de personas ni una demo de webcam.

La primera entrega comercial debe acotar contexto, evento, hardware y criterios medibles. Una observación no prueba intención ni culpabilidad. El motor debe poder abstenerse y comunicar fallos y datos insuficientes. Sin identificación biométrica, perfiles personales, seguimiento generalizado entre cámaras ni sanciones automáticas. Los datos se procesan localmente por defecto, con recursos acotados, sin descargas implícitas ni publicación de grabaciones.

## Responsabilidades

Rige [TEAM.md](TEAM.md) y DEC-M-DETECTOR-TRAINING r2. Miguel dirige datos y
entrenamiento experimental de YOLOX/DINOv2, infraestructura y Studio.
Santiago trabaja en geometría, contornos, continuidad, incertidumbre,
reconocimiento de acontecimientos físicos y evaluación independiente de
calidad y coste. Los contratos y la integración transversal conservan R3.
Ambos fundadores tienen autoridad operativa equivalente en el espacio autorizado;
no se necesita aprobación personal cruzada para una operación ya autorizada.

## Estado comprobado y límites

| Evidencia reutilizable | Límite que sigue vigente |
| --- | --- |
| Detectores, lectores y evaluadores matemáticos; matching, exposición, omisiones, censura y reloj entero | No acreditan eficacia de vigilancia ni independencia del corpus |
| Tres tomas independientes y 32 segmentos, 7632 cuadros con PTS/parentesco conservados | No volver a grabar, preparar ni entrenar para resolver un vínculo documental |
| #285, reloj r2 y transporte Windows integrados; replay generado y revisión persistente | No equivalen a recorrido físico completo o presupuesto Aorus |
| Y16 B MAN37 r2: 38 respuestas / 323 cajas enlazadas; 37 exhaustivas y una ausencia explícita | Exposición previa 34 TRAIN15 + 4 VALIDATION15; ninguna es reserva inédita; C03–C05 pendientes |
| Autocontrol de 11 del mismo anotador | 11 TRAIN15, solo dos del plan 7+4; no independencia ni cierre de C04 |
| V4 original, derivado y traza conservados; correspondencia de 10 segmentos / 2416 cuadros | Diseño #348 bilateral; #350 6baf8da1 implementa admisión nueva, delta fc33ac09 corrige confirmación de publicación, pendiente recotejo/CI/proveedor/concesión; sin evaluación real |
| #340 `2f94a883`: 1/1 independiente con Node 26.14, PyAV 19.1.0 y Chromium 159; cuadro 75/AVI y revisión exacta tras reinicio/reentrega | Integrada por #349 en 7ed745c8, CI12/12; solo fixture generado, no admisión DEV |
| Preflight Aorus, códec y comprobaciones NTFS anteriores | No repetir por rutina; faltan proveedor físico y medición integral de calidad/recursos |

## Paso virtual de extremo a extremo (20/12)

[Experimento reproducible](OFFLINE_VIRTUAL_LAB.md#paso-de-la-base-desde-vídeo).
Se conectaron decodificación FFV1, soporte de la silueta y región material con
una frontera finita. El informe separa predicciones y referencias por grupo.
La versión a 10 FPS recupera los dos pasos del movimiento de ida y vuelta.
A 1 FPS, tanto el reposo como esa excursión se quedan sin decisión.
No extrapolar esos resultados a Bottle. La siguiente comparación útil es
sustituir la máscara ideal por observaciones imperfectas con hipótesis declaradas
y comprobar cuándo deja de ser defendible la decisión, sin cambiar referencias.

## Próxima ejecución

Disponible [ajuste local de borde basal](OFFLINE_BASE_RIM.md): 27 pruebas y
diagnóstico inicial indeterminado en dos imágenes expuestas. Se conservan
el informe y el driver privados; continuar con arcos fragmentados sin repetir
el seguimiento acreditado. #348 integrada; recotejo focal de #350 aprobado,
sin confundirlo con adopción de todo #330 o permiso de uso real.

Continuar el [proveedor físico offline](OFFLINE_BOTTLE_TRACKING.md):
tracker visual con flujo bidireccional, consenso, apariencia y recuperación
explícita, comparado en los 614 cuadros existentes (324→496 hipótesis).
No convertir sus salidas de etiqueta en huellas. Faltan base, apoyo,
continuidad y cota física corroboradas; El proveedor físico sigue pendiente.

#340 está integrada y cotejada; no repetirla sin delta. C03–C05 quedan en
Miguel. #350 y la admisión V4 histórica conservan sus cotejos, custodia y
concesión exacta pendientes, sin fabricar un Run nativo ni repetir inferencia.

## Evidencia histórica

Los cortes de 7–14 de diciembre, recetas, cifras y enlaces anteriores permanecen
[íntegros en Git](https://github.com/SantiagoMB7766/Sanvic/blob/5e28e00cc57da80c3047d0ac7c96ab2e52df006a/docs/SANTIAGO.md).
No son instrucciones de trabajo actuales. Las pruebas no se repiten sin un cambio
pertinente. Los experimentos conservan sus propios documentos y limitaciones.

## Acuerdo T01 — DEC-M-EVENT-ACCEPTANCE r1 (9 de diciembre de 2026)

[Propuesta Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7560547486), [aceptación y propuesta cuantitativa Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7568413217), [conformidad Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7568463894). Dos aceptaciones explícitas; alcance experimental neutral de mesa con cámara fija y objeto inanimado Bottle (COCO 39), sin personas, audio ni identificación. Cruce observable de límite con evidencia positiva continua del objeto; permanencia y movimiento sin cruce son negativos. Hueco, oclusión, asociación ambigua, movimiento de cámara, salida sin cruce confirmado, reset o cancelación obligan a abstención. No inferir conducta, intención, delito, propiedad ni culpabilidad.

Objetivos acordados para el ensayo, no resultados:

| Métrica | Objetivo |
| --- | --- |
| Precisión y recall por evento | Cada uno ≥90% |
| Omisiones, incluidos positivos perdidos/abstenciones | ≤10% |
| Cobertura temporal evaluable | ≥95% del tiempo programado |
| Falsos avisos | ≤0,5/h negativa conocida |
| Latencia p95 | ≤2 s |
| Duplicados y emisiones en abstención obligatoria | Cero |

Separar captura/inferencia, huecos/censura, negativos/desconocidos. Emparejamiento uno a uno por sesión con ventana de referencia y tolerancia predeclaradas; duplicados cuentan FP. Reportar p99, latencia incondicional/no alcanzada, soporte, incertidumbre agrupada 95%, leave-one-group-out y bootstrap/indefinidos. Propuesta inicial de muestra final controlada: 60 positivos, 60 negativos, 30 ambiguos, ≥10 grupos independientes con soporte distribuido y ≥10 h negativas conocidas para tasa/h. No constituye cálculo de potencia ni garantía poblacional; ampliar con protocolo nuevo si la incertidumbre impide conclusión; no ajustar test. Predeclarar ventana/tolerancia y presupuesto por perfil/host antes de test; no extrapolar R3.

Este acuerdo es exclusivamente T01. No acredita T02–T04, corpus final, métricas logradas, autorización de captura, piloto ni cambios de runtime/contratos. La integración del registro de progreso requiere cotejo R3 y CI; no contabilizar antes del merge.
