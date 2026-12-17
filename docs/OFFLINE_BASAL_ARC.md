# Localización visual acotada del arco inferior

R2 offline, opt-in. `locate_basal_arc` recibe un gris uint8, centro
de etiqueta observado y anchura de etiqueta en píxeles (8..128).
No sustituye al tracker ni al proveedor de evidencia física.

Busca centros en x ±0,7w e y +0,12w..+0,85w respecto a la etiqueta,
nueve combinaciones de semiejes (0,55/0,675/0,8w y 0,18/0,26/0,34w),
once ángulos de 20 a 160 grados. Para cada muestra, diferencia de
intensidad exterior menos interior a ±3 píxeles a lo largo de la normal
de la elipse; Gauss 3×3 y contraste limitado a ±40. Exige ocho muestras
con contraste ≥8, media ≥15, separación ≥5 frente a centros a más de
12 píxeles y centro interior al dominio de búsqueda. Un recorte de
cualquier muestra invalida la hipótesis. No rellena huecos ni inventa
evidencia; tampoco resuelve ejes competidores con centros cercanos.

La optimización recorta únicamente el soporte de búsqueda con halo de un
píxel, utiliza vistas desplazadas en vez de indexación avanzada y mantiene
la acumulación, orden y guardias. El relleno solo sirve al cálculo de
matrices, nunca es evidencia. Coste O(9 × 11 × A), espacio O(9 × A)
más el recorte, donde A es el número de centros acotado por w≤128.
No se conservan cuadros. No equivale al ajuste de elipse completa.

## Evidencia DEV del 17/12/2026

Tres vídeos originales, hashes de recepción y 614 PTS exactos, EOF
comprobado; etiqueta archivada (no se vuelve a ejecutar tracker).
Perfil fijo, no usa clases de referencia. El parche de apariencia
inmutable falla al variar perspectiva y se descarta.

| Vídeo | Parche visual | Arco inferior | Exposición potencial del arco hasta último PTS |
|---|---:|---:|---:|
| A | 112/277 | 269/277 | 94,56 % |
| B | 54/97 | 97/97 | 100 % |
| C | 122/240 | 122/240 | 50,61 % |

15 de 18 cuadros dispersos con arco aceptado parecen localizar el
borde inferior tras inspección visual asistida; no es una referencia
ciega ni una medición de precisión. A conserva ocho ambigüedades;
C 118 pérdidas de tracker, sin extrapolar.

Comparación alternada en los mismos cuadros, sin preprocesado, un hilo
OpenCV, Linux local, excluidas filas sin tracker de los percentiles:

| Vídeo | p50 referencia / optimizado ms | p95 referencia / optimizado ms |
|---|---:|---:|
| A | 7,8444 / 2,0337 | 13,4199 / 3,5547 |
| B | 7,1125 / 1,8686 | 12,7745 / 3,1958 |
| C | 8,1140 / 2,0646 | 11,9633 / 3,2385 |

Igualdad exacta de hipótesis, razón, score y separación en 614/614
filas y 100 imágenes generadas (incluye vistas invertidas y bordes).
14 pruebas focales locales, compileall; sin checkout integral local ni
Ruff local instalado. El expediente privado existente conserva dos
JSON únicos con recetas, fuentes y resultados. No rendimiento Aorus.

## Ambigüedad y círculo nominal

#363 integrada en `16155d3173b5dcec2bd99e4e2b85bcca2ffdb512`, árbol exacto
al head `a74bba4f`, 12/12 CI y 4036/40 pruebas. El diagnóstico posterior
conserva todos los candidatos de la malla con score >=15, diferencia con
el máximo <=5, al menos ocho sectores y centro interior. No altera el
resultado del localizador. Las 488 filas aceptadas son multiforma;
496 conjuntos incluyendo ocho filas ambiguas de A. Las medianas de
candidatos por conjunto son 62, 29 y 65 para A, B y C. La proyección
nominal al plano y el ajuste circular no acreditan el diámetro de apoyo:
80 mm solo cae en el intervalo de 18/496 conjuntos. El círculo rectificado
nominal posterior (A275/B97/C3) también falla un control generado de
localización (3,1623 > 3 mm); no se integra. No elegir forma por el
resultado esperado.

## Observabilidad de la altura

Sea Q el punto donde el rayo visual intersecta el suelo, C la proyección
vertical del centro óptico de la cámara, h su altura sobre el suelo, y z
la altura física del punto observado, con 0 <= z < h. En cámara central:

```
X(z) = (1 - z/h) Q + (z/h) C
```

X(z) es la coordenada horizontal del punto elevado, no necesariamente
un punto de apoyo. La igualdad se comprobó contra proyección 3D directa
independiente en 1000 casos generados (máximo error numérico 2,08e-12 mm).
No es una garantía de precisión física.

Sobre las H nominales de recepción A/B/C, bajo cámara central, píxeles
cuadrados y skew cero, las restricciones de ortogonalidad y norma igual
de las dos primeras columnas extrínsecas permiten resolver el focal y
la coordenada horizontal del punto principal al fijar la vertical.
La familia con coordenada vertical a media altura da alturas aproximadas
1426, 1434 y 1430 mm. Otra completación por clip tiene h=990 mm y una
coordenada vertical del punto principal de aproximadamente 91,2%,
93,8% y 91,2% de la altura de imagen. Ambas reproducen la misma H
nominal en 117 posiciones por clip (error numérico <1e-8 px). Esto no
valida ninguna cámara ni contradice por sí solo la altura declarada:
la focal, recorte, intrínsecos y modelo real necesitan evidencia.

Con los 496 conjuntos de arcos archivados y sus 614 PTS originales,
la corrección hipotética a 20 mm produce cambios transversales máximos
5,49/5,97/5,39 mm para A/B/C entre las dos cámaras de ejemplo respecto
a la intersección con el suelo. No son cotas externas. Si todos los
puntos del arco estuvieran a una misma altura entre 0 y 20 mm, el diámetro
nominal 80 sería compatible con el rango corregido de 53/496 conjuntos
(A53/B0/C0), frente a 18/496 con z=0. No seleccionar un radio ni fijar
20 mm como altura real; la discrepancia no se resuelve con esa hipótesis.

La foto de base existente muestra anillos del vidrio y una regla,
no mide la altura del borde óptico respecto al apoyo ni acredita la
identidad del anillo durante los vídeos. Para avanzar hacen falta
medidas externas de la altura y posición del centro óptico original,
geometría/altura del borde respecto al apoyo real, incertidumbre de
calibración en el dominio y testigos observados con continuidad. La
corroboración R3 continúa separada. Los dos nuevos artefactos de cálculo
y el informe se conservan en el expediente privado; no se volvió a
decodificar vídeo ni se ejecutó TEST/V4/M2. Véase el relevo de #280.

## Confirmación del fundador y recálculo a 1000 mm (17/12)

Santiago confirma altura lente–suelo de **1000 mm** (corrige 990 mm
aproximados) y diámetro de la base que realmente apoya de **80 mm**
(radio 40 mm; toda la base). Son medidas declaradas, sin tolerancia
metrológica cuantificada ni certificación de la posición del centro óptico.
La recepción anterior y sus resultados quedan inalterados.

Para un círculo horizontal de diámetro D=80 mm a altura z, su imagen
rectificada con la homografía del suelo tiene diámetro d=D/(1-z/h).
La traslación C desaparece al restar dos puntos de igual altura; por tanto
z=h(1-D/d). Solo bajo esta hipótesis y H exacta, z=0 exige d=80 mm y
z entre 0 y 20 mm exige d entre 80 y 81,632653 mm. No se afirma que el
arco óptico sea ese círculo, que z esté acotada a 20 mm o que H sea exacta.
La relación se contrastó con 1000 cámaras/proyecciones generadas,
pares diametrales opuestos y rectificación independiente; error máximo
al recuperar z: 7,09e-12 mm (numérico, no físico).

Reutilizando el driver anterior (height_root(H,V,1000.)), la H nominal
original y los 496 conjuntos archivados, con ambos SHA-256 de entrada
idénticos y los 614 PTS originales cotejados, se obtiene:

| Clip | cy / altura imagen | Compatible z=0 | z=5 | z=10 | z=20 | Algún z en [0,20] | Máximo cambio x, z=20 (mm) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 90,440 % | 18 | 41 | 44 | 53 | 53/277 | 5,4404 |
| B | 92,973 % | 0 | 0 | 0 | 0 | 0/97 | 5,9066 |
| C | 90,481 % | 0 | 0 | 0 | 0 | 0/122 | 5,3359 |

Se comprobó la proyección en 117 posiciones por clip y cuatro alturas
(5/10/20/255 mm) por posición; máximo error numérico <1e-12 px.
Para reproducir conteos: por cada geometría archivada no nula con rango
[d0,d1], contar d0 <= 80/(1-z/1000) <= d1; para [0,20], contar
intersección con [80,80/0,98]. No seleccionar hipótesis por diámetro ni
confundir intervalo de candidatos con soporte continuo o confianza.
Los 443/496 conjuntos restantes tienen d0>80/0,98; la hipótesis de un
círculo horizontal de ese diámetro entre 0 y 20 mm no explica su rango
nominal. La H presenta residuales nominales retenidos de 3,581/3,579/3,589 mm
(A/B/C), no una cota certificada. La nueva altura restringe la familia
óptica pero no prueba el borde, el apoyo ni la continuidad observada.
Sin nueva decodificación, cambios de parámetros, TEST/V4/M2 o productor.

## Aclaración posterior y ajuste multipunto DEV (17/12)

El fundador reafirma separación nominal 200 mm, anchura de franja 135 mm
y diámetro de apoyo 80 mm. La altura de cámara se estima en 990–1000 mm,
no es un intervalo certificado: admite valores algo menores o mayores.
Altura de botella 255 mm aproximada; perpendicularidad no garantizada,
sin ángulos ni tolerancias cuantificados. La sección anterior describe
un caso de cálculo a 1000 mm, no una calibración ni una altura fijada.
No modificar dimensiones horizontales para acomodar arcos ópticos.

Se ensayó DLT multipunto con normalización isotrópica, SVD, comprobación
de rango, singularidad y denominador positivo en el dominio. La H del
suelo no exige conocer altura o inclinación si el modelo proyectivo
plano es válido. En 500 cámaras centrales generadas con rotaciones y
ruido gaussiano de 1 px, 48.000 puntos interiores ajenos al ajuste,
RMSE 0,4650→0,2897 mm y máximo 1,9293→1,2392 mm; sin ruido error
numérico máximo 6,83e-13 mm. Caso colineal rechazado. No eficacia real.

En las coordenadas de las marcas ya archivadas (sin decodificar), cada
marca no esquinera se excluye de su propio ajuste multipunto; se compara
con la H de cuatro esquinas sobre exactamente la misma marca retenida.
Las cuatro vistas de una escena son correlacionadas; 23 comparaciones
descriptivas, no 23 muestras físicas independientes.

| Vista | N | RMSE esquinas / multipunto (mm) | Máximo esquinas / multipunto (mm) |
| --- | ---: | ---: | ---: |
| Foto | 6 | 1,963 / 1,756 | 3,577 / 3,515 |
| A | 6 | 1,924 / 1,799 | 3,581 / 3,569 |
| B | 5 | 2,129 / 1,970 | 3,579 / 3,657 |
| C | 6 | 1,899 / 1,777 | 3,589 / 3,599 |
| Conjunto | 23 | 1,974 / 1,821 | 3,589 / 3,657 |

Tres comprobaciones de anchura transversal de franja en la foto, no
usadas para ajuste: 135,665/134,998/134,698 mm con cuatro esquinas;
135,758/135,025/134,667 mm con multipunto. Frente a 135 nominal, tampoco
mejora el peor residuo. El ajuste reduce RMSE pero no el máximo: no se
adopta ni se recalculan arcos como si la H estuviera validada. Tiempo
local de ajustes reales y comprobaciones 0,0073 s, no coste de vídeo ni
Aorus. Driver e informe únicos en Drive privado con SHA-256 cotejados.
No se cambia detector, contrato, productor, criterio ni TEST/V4/M2.
Siguiente: distinguir borde óptico del apoyo mediante restricciones
geométricas y observaciones existentes, incluyendo inclinación;
mantener incertidumbre y abstención cuando falten testigos.

## Altura de botella confirmada y coherencia de pose (17/12)

Nueva aclaración del fundador: altura de botella 255 mm confirmada,
diámetro de apoyo 80 mm y contacto con el suelo confirmados por él.
Marcas 200 mm y franja 135 mm conservadas. Altura de cámara ~1000 mm
(990–1000 mm orientativos, no límites); inclinación ~30° respecto al
suelo, no medida certificada. No asumir perpendicularidad exacta ni
convertir el contacto declarado en observación automática.

Bajo cámara central ideal de píxeles cuadrados y skew cero, sea G=H^-1
(normalizada con G33=1), g la norma de las dos primeras entradas de su
última fila, u el vector unitario perpendicular a esa fila en el plano
del mundo, U la norma de las dos primeras componentes de G(u,0).
Para g>0 y orientación descendente compatible, la escala de la
descomposición es lambda=f/U y la ortogonalidad implica
cos(alpha)=lambda*g. Por determinante, det(G)=f²*h/lambda³,
por lo que h=f*det(G)/U³ y:

    h / cos(alpha) = det(G)/(U²*g)

alpha es la inclinación del eje óptico respecto al plano horizontal,
no la del chasis ni un rayo particular. La rama descendente se
reconstruye sin las 60 iteraciones de bisección anteriores: fijar h,
obtener focal, cos(alpha), punto principal y rotación. Rechazar
homografías afines/degeneradas y alturas incompatibles. Es un prototipo
privado, no una calibración o sustitución del código principal.

| Clip | h/cos(alpha) (mm) | alpha a h=990 mm | alpha a h=1000 mm | h a alpha=30° (mm) |
| --- | ---: | ---: | ---: | ---: |
| A | 3535,889 | 73,741° | 73,572° | 3062,170 |
| B | 3542,266 | 73,771° | 73,602° | 3067,692 |
| C | 3552,437 | 73,818° | 73,650° | 3076,500 |

Los 30° sobre el suelo no son simultáneamente compatibles con h=1 m
y esas H bajo el modelo ideal. No afirmar que la cámara real estaba
a 3 m o a 73,6°: intrínsecos, recorte, orientación y modelo siguen
sin certificar. Si 30° fueran respecto a vertical (60° al suelo),
el caso ideal exigiría h~1768–1776 mm, tampoco una medición real.
No cambiar H ni medidas físicas para hacerlas encajar.

Con centro de tapa visible y eje de botella vertical, aplicar a su
rayo la corrección X=(1-255/h)Q+(255/h)C para estimar la proyección
horizontal de la base. No usar etiqueta arbitraria como tapa ni
forzar verticalidad cuando se inclina. Proyección hipotética de
117 posiciones por clip con h=1000 mm: confundir la tapa con un
punto del suelo desplaza ~99–260 mm en el plano, incluso si la
botella apoya. Algunas posiciones pueden quedar fuera de la vista;
no son errores observados ni cotas físicas. No rescatar la oclusión.

1000 cámaras generadas independientemente con distintos focales,
puntos principales, alturas, azimut, roll y ángulo, homografías con
escala arbitraria y signo alternable: máximo error numérico de centro
1,06e-10 mm, ángulo 1,99e-13°, base desde tapa 1,09e-10 mm, reproyección
1,65e-9 px. Dos casos degenerados rechazados. En las tres H nominales,
117 posiciones y cuatro poses por clip: error de ida/vuelta de suelo
<4e-13 mm y tapa-base <5e-13 mm. No observación de tapas reales,
nueva decodificación ni medición integral. El driver y el informe
privados se cotejaron por SHA-256. Próximo: identificar tapa/centro
superior y borde basal en observaciones reales, contrastar inclinación
y construir incertidumbre calibrada con abstención si faltan testigos.
No TEST/V4/M2, no cierre T02 ni cambio de criterios.

## Corrección de convención angular del fundador (17/12)

Santiago aclara que los ~30° corresponden al cuerpo del móvil, montado
boca abajo en trípode, respecto a una línea horizontal paralela al suelo.
No son el ángulo del eje óptico. Si el eje óptico es normal al cuerpo
y la inclinación descrita está en el plano de visión vertical, el eje
descendente forma ~60° con el suelo. No confundir la orientación del
cuerpo con metadatos de rotación de imagen; altura y ángulo siguen
siendo aproximados. No imponer valores ni asumir recorte/intrínsecos.

La tabla anterior conserva los cálculos para ángulos ópticos, no
declaraciones de pose real. Bajo el modelo ideal a h=1000 mm, la
diferencia respecto a la hipótesis óptica de 60° es 13,572/13,602/13,650°
(A/B/C). A 60° exactos exigiría h~1768–1776 mm bajo ese modelo,
no una medición de altura. La discrepancia no prueba error del usuario,
del dispositivo ni de la homografía por separado. Se corrige solo la
interpretación de la declaración; no se recalibra, ni se cambian
medidas físicas, ni se repiten los ensayos ya archivados.
Sin cambios de detector, contrato, criterios, TEST/V4/M2 o contacto
observado. Próximo: cotejar intrínsecos/orientación disponibles y
referencias superiores/basales, conservando incertidumbre y abstención.

## Nueva medición y evaluador de inclinación (17/12)

El fundador vuelve a medir desde el suelo hasta la lente del móvil ya
inclinado: 1000 mm, posible discrepancia estimada de 20–30 mm. Revisa
la inclinación del cuerpo a ~20–23°, orientativa. Diámetro 80 mm, altura
255 mm, marcas 200 mm, franja 135 mm y apoyo declarado se conservan.
No convertir ±30 mm en cota certificada ni usar el ángulo para ajustar H.

El módulo offline `sanvic/offline_camera_inclination.py` reutiliza la
invariante S=h/sin(beta)=det(G)/(U²g) de la sección de pose, con beta
el ángulo del cuerpo respecto al suelo si el eje es normal al móvil.
Calcula S una sola vez por H y beta=asin(h/S); para un H fijo el
intervalo de sensibilidad a altura es monótono. No hace afirmaciones
sobre distorsión, intrínsecos reales o error del modelo. Rechaza
homografías afines, singulares, handedness incompatible y alturas
fuera de la rama descendente estricta. No tiene consumidor runtime.

Comparación de marcas DEV archivadas, sin nueva decodificación ni
ajuste al ángulo declarado. H original de cuatro esquinas frente a
DLT de todas las marcas visibles, con eliminación individual de
cada marca (39 reajustes en las cuatro vistas correlacionadas).

| Vista | beta esquinas h1000 | beta multipunto h1000 | Sensibilidad LOO y h970–1030 |
| --- | ---: | ---: | ---: |
| A | 16,428° | 16,635° | 16,012–17,637° |
| B | 16,398° | 16,483° | 15,808–17,593° |
| C | 16,350° | 16,544° | 15,924–17,521° |
| Foto | 16,661° | 16,895° | 16,256–17,914° |

Referencia operativa DEV redondeada: beta ~16,5° (eje ~73,5°),
no pose física certificada ni valor para fijar parámetros de producción.
La amplitud descriptiva ~15,8–17,9° incluye solo variantes probadas,
no un intervalo de confianza ni incertidumbre de intrínsecos.
Las H multipunto conservan la limitación del peor residuo previo.

15 pruebas focales locales y compileall: 500 cámaras independientes,
1500 comprobaciones con escalados de H, sensibilidad monótona y
rechazos. Microbenchmark local de 10000 consultas de altura sobre H
fija: 0,26457 s recalculando el modelo frente a 0,00336 s reutilizándolo
(~79x, resultados idénticos). No rendimiento de vídeo ni Aorus,
no RSS de proceso medido. Driver/informe con SHA-256 cotejados en Drive.
Sin suite integral local; exigir CI exacta. T02 y TEST/V4/M2 intactos;
faltan cotejo físico de calibración, tapa/base, apoyo observado y
continuidad, y dependencias R3.

## Corroboración angular externa y transferencia analítica (17/12)

El fundador mide con transportador el cuerpo del móvil, 16,5–17°
(16,8° como referencia aproximada). Es una corroboración manual posterior
a la predicción DEV, no una tolerancia certificada ni prueba de la pose
histórica exacta. Conserva lente–suelo 1000 mm con ±30 mm orientativos,
dimensiones horizontales 80/135/200 mm, altura botella 255 mm y apoyo
declarado. No seleccionar H por coincidencia con el ángulo.

A partir de S=h/sin(beta), invertir el ángulo medido sin otra inversión
matricial: h=S sin(beta). Las ocho H de foto y clips (esquinas y
multipunto) tienen intersección no vacía entre el escenario [970,1030] mm
y el derivado de [16,5,17]°. A beta=16,8°, las H multipunto implican
1009,66/1018,68/1015,01 mm en A/B/C y 994,55 mm en la foto. No son
nuevas mediciones físicas; no asumir que las vistas comparten una H.

El modelo fijo de cámara ideal se puede escribir como C(h)=C0+C1*s,
s=sqrt(1-(h/S)^2). Para el rayo rectificado Q de un centro de tapa
observado, a altura z conocida y objeto vertical, la posición
horizontal es X(h)=Q+z/h*(C0-Q+C1*s). Su derivada por componente es
-z/h²*(C0-Q+C1/s). En un intervalo de alturas positivo por debajo de S,
los extremos se obtienen en los dos extremos del intervalo y, por
componente, en s=-C1/(C0-Q) si pertenece al interior. A lo sumo cuatro
evaluaciones por consulta; una inversión matricial por H. No requiere
muestreo de alturas, matriz por cuadro ni almacenar una nube de poses.
Los extremos son nominales en binary64, no redondeados hacia fuera;
el rectángulo de coordenadas no es un conjunto de factibilidad conjunta.

La nueva medición restringe la sensibilidad de altura para puntos
sintéticos de tapa visibles en las ocho H archivadas (431 combinaciones
de H/punto en cuadrícula, no detecciones reales). Máximo de la anchura
del intervalo por coordenada sobre A/B/C, H multipunto:

| Clip | Solo h970–1030 (mm) | h y ángulo conjunto (mm) |
| --- | ---: | ---: |
| A | 5,295 | 2,523 |
| B | 5,364 | 2,497 |
| C | 6,327 | 2,990 |

No es error de posición total: faltan distorsión, incertidumbre de H,
asociación/centro de tapa, verticalidad y observación efectiva. La
reducción no acredita contacto ni continuidad; la oclusión permanece
desconocida.

25/25 pruebas focales locales (0,52 s) y compileall; se conservan
las 15 anteriores. 500 cámaras generadas en la nueva prueba, 8500
evaluaciones de sensibilidad, escala y caso estacionario interior;
el prototipo privado contrasta otros 8500 valores con reconstrucción
de pose anterior (diferencia máxima 9,95e-13 mm, exceso nominal de
intervalo 6,54e-13 mm). La primera generación incluyó un punto tras la
cámara, correctamente rechazado; se restringió el oráculo a rayos
visibles. Cotejo módulo/prototipo sobre 431 combinaciones nominales,
diferencia máxima 2,85e-13 mm. No suite integral local ni medición
de RSS o Aorus. Driver/informe SHA-256 cotejados en Drive. #364
integrada en 7c8d610b, árbol idéntico 767f121d, CI12/12.
Nuevo módulo ampliado sin consumidor runtime, TEST/V4/M2 intactos;
faltan detección de tapa real, incertidumbre física y cotejo R3.
T02 pendiente.

## Límites

El arco visible puede ser un borde óptico elevado, reflejo o sombra.
No es la huella, ni acredita la conexión de su proyección, ni el apoyo,
ni una cota de error a partir de score. La declaración de apoyo de A/B y
de identidad/apoyo durante ocultación C es metadato, no permiso para
interpolar. No proyectar como contacto ni activar flags físicos. Falta
calibración corroborada, evidencia de envolvente y testigos, continuidad
observable y cotejo R3. No cambiar la ventana de maniobra, TEST, V4, M2,
criterios ni progreso. T02 sigue pendiente.
