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

## Límites

El arco visible puede ser un borde óptico elevado, reflejo o sombra.
No es la huella, ni acredita la conexión de su proyección, ni el apoyo,
ni una cota de error a partir de score. La declaración de apoyo de A/B y
de identidad/apoyo durante ocultación C es metadato, no permiso para
interpolar. No proyectar como contacto ni activar flags físicos. Falta
calibración corroborada, evidencia de envolvente y testigos, continuidad
observable y cotejo R3. No cambiar la ventana de maniobra, TEST, V4, M2,
criterios ni progreso. T02 sigue pendiente.
