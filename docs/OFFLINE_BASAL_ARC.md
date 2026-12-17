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

## Límites

El arco visible puede ser un borde óptico elevado, reflejo o sombra.
No es la huella, ni acredita la conexión de su proyección, ni el apoyo,
ni una cota de error a partir de score. La declaración de apoyo de A/B y
de identidad/apoyo durante ocultación C es metadato, no permiso para
interpolar. No proyectar como contacto ni activar flags físicos. Falta
calibración corroborada, evidencia de envolvente y testigos, continuidad
observable y cotejo R3. No cambiar la ventana de maniobra, TEST, V4, M2,
criterios ni progreso. T02 sigue pendiente.
