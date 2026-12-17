# Consistencia proyectiva de marcas nominales — T02

Utilidad R2 aislada para descartar una cuadrícula ideal incompatible con
un radio hipotético de error de localización. No recalibra, no cambia el
productor ni certifica tolerancias. El fundador confirma el 17/12 una
separación nominal de 200 mm en ambas direcciones con posible error muy
pequeño no cuantificado. Es una aclaración posterior, no una cota metrológica.

## Método

Para tres puntos de una recta, el área orientada doble debe ser cero
bajo una homografía ideal. Su determinante es multiafín respecto de las
seis coordenadas. Las 64 esquinas del producto de intervalos dan los
extremos exactos. Para cuatro marcas equiespaciadas, el invariante
proyectivo (c-a)(d-b)/((d-a)(c-b)) es 4/3 en una coordenada cartesiana
de imagen no constante. Con cajas ordenadas y disjuntas, el cociente
disminuye en a,c y aumenta en b,d; dos vértices dan los extremos.
Si el orden no está garantizado, devolver None y no afirmar consistencia.
Aritmética Fraction; sin nuevas dependencias, sin ajuste ni mediciones.

Que un intervalo excluya el valor necesario refuta la combinación
de supuestos. Que todos lo incluyan no prueba existencia de una
homografía común, tolerancia real, ausencia de distorsión ni coplanaridad
del objeto. El método trata los errores de coordenadas como cajas
independientes y no separa colocación, centroide, óptica u otros efectos.
El coste por restricción es constante en número de operaciones racionales
(64 determinantes o dos cocientes; coste de bits depende de entradas).

## Pruebas y diagnóstico existente

12 casos focales aprobados (0,13 s, Linux local, compileall correcto).
Oráculo independiente con 81 valores de razón doble y 729 valores de
determinante; transformación no afín exacta, inversión de signo, márgenes,
orden ambiguo y errores de dominio. No suite integral local.

Se conservan los centroides archivados del expediente de recepción
(10 marcas foto/A/C y 9 B: L200 no visible). No se decodifican vídeos
ni se repite el ajuste por cuatro esquinas. Se comprueban todas las
ternas disponibles de las cuatro líneas del perímetro y las dos
razones dobles horizontales sobre el eje dominante de cada línea.
Ocho radios hipotéticos 0, 0,25, 0,5, 1, 2, 4, 8 y 16 px nativos,
47 restricciones por radio. Se calcula por bisección la transición
entre al menos un rechazo y ningún rechazo individual.

| Vista | Restricciones | Excluidas ±1 px | Excluidas ±4 px | Excluidas ±8 px | Transición (px, aprox.) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Foto | 12 | 5 | 2 | 0 | 5,019 |
| A | 12 | 6 | 2 | 0 | 5,348 |
| B | 11 | 6 | 2 | 0 | 5,529 |
| C | 12 | 6 | 2 | 0 | 5,410 |

En las cuatro vistas, a ±4 px persisten las ternas BL/B200/B400
y BL/B200/BR. Es un indicio común de incompatibilidad en la línea
inferior, no cuatro experimentos independientes ni prueba de que una
marca concreta esté mal colocada. El expediente ya registraba
residuos nominales máximos de aproximadamente 3,58 mm. No convertir
el nuevo umbral de rechazo en tolerancia de cámara ni aceptar ±8 px
como incertidumbre demostrada. El informe y driver únicos quedan
en custodia privada con la declaración posterior. No publicar
centroides, ni modificar recepción, ni abrir TEST.

Siguiente: cotejo independiente de marcas/escena, y justificación
externa de tolerancias y apoyo/huella/continuidad para el proveedor T02.
