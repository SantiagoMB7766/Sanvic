# Calibración condicional desde anclas con incertidumbre externa

Dependencia de #245, preparación offline R2 para #48. No ejecuta escena,
no cambia el proveedor, no certifica una calibración física ni altera
criterios. Sin modificaciones de interfaces existentes.

calibrate_strip recibe cuatro intersecciones ordenadas de la franja y
dos líneas transversales, errores absolutos externos por coordenada,
anchura perpendicular y su error absoluto, dominio cerrado, y otra
cota métrica uniforme externa que cubra errores físicos del modelo no
incluidos en las coordenadas. Las hipótesis de coplanaridad, paralelismo,
cámara y distorsión necesitan evidencia independiente. No derivar las
cotas de residuos en puntos finitos sin una justificación del dominio.

Ajuste: coordenadas de imagen divididas por los máximos x1, y1 del
dominio, ancho adimensional entre -1/2 y 1/2, distancia longitudinal
auxiliar 0..1. Resolver A u=b, h33=1, con aritmética racional. La
normalización evita mezclar milímetros y píxeles en el criterio de
perturbación. Para |delta A| <= E, sea B=|A^-1| E y rho=||B||_inf.
Si rho < 1, A+delta A es invertible para toda perturbación admisible.
Si z=|A^-1| E |u|, entonces |delta u| <= z+B|delta u|, por lo que
||delta u||_inf <= max(z)/(1-rho) y cada componente queda acotada
por z_i más la suma de su fila de B multiplicada por ese radio.
No aceptar si falla esta condición suficiente, aunque pueda existir
otro certificado más ajustado.

El ancho real W solo escala la fila transversal. La incertidumbre de
W multiplica también la incertidumbre de cada coeficiente (término
cruzado). Deshacer normalización de píxeles, incluir la conversión a
binary64 y redondear cotas hacia fuera. Reutilizar coefficient_error_bound
de #245 para el dominio completo, rechazar denominador posiblemente
no positivo y sumar otra cota métrica externa con redondeo hacia fuera.
El resultado contiene coefficients, coefficient_errors, domain y
error_mm, compatibles como parámetros para PlaneProjection; no un
indicador de calibration_verified. La activación exige cotejo y evidencia
externa de todos los supuestos, incluida incertidumbre y huella física.

## Comprobaciones

16 pruebas focales en Linux/Python 3.13.5/pytest 9.0.2 (0,16 s), compileall
correcto. Se ensayan 243 rectángulos y 243 trapecios perturbados, con
oráculos analíticos independientes, seis cotas de coeficientes y nueve
posiciones por familia: 2.916 comparaciones de coeficientes y 4.374 de
proyección. Incluye ajuste exacto, redondeo, incertidumbre grande, datos
no finitos, geometría inválida, dominio y anchura inválidos. Dependencia
#245 exacta por SHA de blob. No suite completa ni lock/auditoría/Ruff
locales; CI y merge de dependencia pendientes.

La primera variante sin normalización rechazó incluso una incertidumbre
pequeña del caso rectangular; se corrigió el condicionamiento antes de
publicar. Diagnóstico exclusivamente matemático (trapecio generado
(100,100),(300,100),(320,400),(80,400), dominio 0..500, ancho 160 mm):
errores de coordenadas y ancho de 0,001 aproximadamente, 0,01, 0,1 y
1 dan cotas de 0,05072, 0,52005, 5,27075 y 61,01605 mm. No son medidas
de la escena, ni tolerancias recomendadas ni una estimación de eficacia.
No se ejecutó el preflight Aorus, vídeo, cámara, modelo o nuevo escenario.
T02–T04, I01–I02 conservan criterios; 8/25 sin incremento.
