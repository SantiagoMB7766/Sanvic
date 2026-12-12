# Certificado offline de perturbación de proyección

12/12/2026 · R2 · base `54bb539` · sin escena ni modificación del
productor. Complementa, no sustituye, `coefficient_error_bound`.

## Fundamento

Sean N y Q afines y Q estrictamente positivo. Bajo normalización fija,
errores de coeficientes independientes y dominio no negativo, los errores
de numerador y denominador satisfacen |δN| <= En, |δQ| <= Eq, con En y
Eq afines no negativas. Si Q-Eq>0 en todo el dominio, la diferencia
entre mapas racionales es (δN-(N/Q)δQ)/(Q+δQ).
Su magnitud máxima puntual es (En+|N/Q|Eq)/(Q-Eq), realizable en la
caja declarada eligiendo δQ=-Eq y el signo de δN concordante con N/Q.
Es una propiedad de la caja independiente, no una medición de cámara.

La cota uniforme por celda rectangular combina máximos de En/Eq en
su esquina superior derecha, máximo de |N/Q| en vértices (una razón
afín con denominador positivo es promedio ponderado de las razones
de vértices) y mínimo afín de Q-Eq en vértices. La cota superior global
es el máximo de cotas por celda; la inferior es el máximo puntual en
los vértices de la rejilla. Al subdividir dyádicamente, cada cota
superior local no aumenta y la colección de testigos se amplía.
El cálculo exacto con Fraction precede a la conversión de extremos
a float64 con redondeos dirigidos. Singularidades posibles y resultados
no representables se rechazan. No se garantiza convergencia a una
tolerancia dada con profundidad máxima 4.

Profundidad d: n=2^d, n² celdas, (n+1)² evaluaciones de vértice, dos
filas de almacenamiento auxiliar O(n) y O(n²) operaciones racionales
(el coste de bits depende de los coeficientes). Máximo 256 celdas y
289 vértices. Es una preparación de calibración, no trabajo por frame.

## Evidencia

29/29 pytest focales en 0,75 s y compileall (Linux x86_64, Python
3.13.5). Dependencia original recuperada y cotejada por blob
`2af90b19eed9889faa1df0a89f2d5ddcf0fd4401`, módulo
`5d73719cb946b4dcb6e886f852531ebb21acb4a8`, tests
`4982a3ad70d05687f3d1220c557d26e3ac45cac4`. 12 semillas,
5 profundidades, 25 puntos interiores y 25 testigos por semilla;
38.400 evaluaciones independientes de esquinas de coeficientes con
aritmética racional, incluida comprobación de cotas y monotonía.
Casos analíticos, cero, subnormales, singularidad, desbordamiento,
tipos inválidos y profundidad máxima. Igualdad de la cota superior
a profundidad 0 con la función anterior en las doce semillas.
No checkout/lock completo por DNS ni Ruff local disponible. CI nueva.

Caso analítico N=x, Q=1+x, En=x/8, Eq=0, dominio [0,8]x[0,4],
supremo exacto 1/9 mm. CPU mediana de siete bloques de 20 llamadas,
mismo proceso Linux; sin atribuir tiempos al Aorus.

| Profundidad | Celdas | Cota inferior (mm aprox.) | Cota superior (mm aprox.) | CPU µs |
|---:|---:|---:|---:|---:|
| 0 | 1 | 0,111111 | 1 | 73,05 |
| 1 | 4 | 0,111111 | 0,5 | 136,60 |
| 2 | 16 | 0,111111 | 0,25 | 332,28 |
| 3 | 64 | 0,111111 | 0,125 | 1.067,18 |
| 4 | 256 | 0,111111 | 0,117647 | 3.889,04 |

A profundidad 4, reducción de 88,24 % en este ejemplo, no ahorro de
CPU. En los doce perfiles aleatorios diádicos del test, reducción
mínima/mediana/máxima de cota respecto a profundidad 0:

| Profundidad | Mínima | Mediana | Máxima |
|---:|---:|---:|---:|
| 1 | 0 % | 4,313 % | 13,954 % |
| 2 | 0 % | 6,406 % | 19,903 % |
| 3 | 0 % | 7,433 % | 22,740 % |
| 4 | 0 % | 7,921 % | 24,115 % |

No mejora universal estricta. Las entradas son generadas y no prueban
las cotas físicas de calibración, distorsión, huella, apoyo, continuidad,
ni la validez de la incertidumbre de coeficientes. No usar la cota
inferior como cota segura, ni referencias reservadas como predicciones.
No activar el nuevo cálculo en el productor sin revisión de su
integración y evidencia externa. No cambios de modelo, dependencias,
contratos, presupuesto físico ni criterios T02–T04.
