# Calibración condicional desde anclas con incertidumbre externa

Preparación offline R2 para #48, [#245](https://github.com/SantiagoMB7766/Sanvic/pull/245)
integrada en `691f8e8` (16/16 controles),
[#246](https://github.com/SantiagoMB7766/Sanvic/pull/246) integrada en
`5801e49` (12/12 controles del head sincronizado). Árboles validados e
integrados idénticos. No ejecuta escena, no cambia el proveedor, no
certifica una calibración física ni altera criterios. Sin modificaciones
de interfaces existentes.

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

## Conexión con el contrato existente

Una vez aportados los intervalos externos de las cuatro referencias y la
anchura, el dominio y una cota justificada de los demás errores físicos,
la construcción de parámetros es directa (esquema, no comando de demo):

```python
from sanvic.offline_strip_calibration import calibrate_strip
from sanvic.offline_plane_projection import PlaneProjection

calibration = calibrate_strip(
    corners, corner_errors, width_mm, width_error_mm, domain,
    other_error_mm=other_error_mm,
)
projection = PlaneProjection(
    calibration.coefficients, calibration.domain, calibration.error_mm,
)
```

La llamada existente a `evaluate_physical_pipeline` acepta esa proyección.
No basta el cálculo para declarar `calibration_verified=True`: debe existir
cotejo físico independiente de la validez de las incertidumbres y supuestos,
ID de calibración y escala física conforme al perfil aprobado. El proveedor
continúa siendo responsable de `PlaneEvidence` por observación: regiones de
extremos reales sobre el plano, apoyo, huella y continuidad corroborados;
desconocidos se abstienen. La referencia de evaluación no se entrega al
proveedor. No completar variables faltantes con ceros, dimensiones nominales
ni anotaciones reservadas. Conservar `calibration_verified=False` si falta
alguna precondición. El productor físico completo y la medición integral
siguen sujetos a DEC-S-PRODUCER-MEASURE r1 y al acuerdo conjunto de escena;
esta explicación no altera contratos, ni propone un nuevo modo de ejecución.

## Comprobaciones

16 pruebas focales en Linux/Python 3.13.5/pytest 9.0.2 (0,16 s), compileall
correcto. Se ensayan 243 rectángulos y 243 trapecios perturbados, con
oráculos analíticos independientes, seis cotas de coeficientes y nueve
posiciones por familia: 2.916 comparaciones de coeficientes y 4.374 de
proyección. Incluye ajuste exacto, redondeo, incertidumbre grande, datos
no finitos, geometría inválida, dominio y anchura inválidos. Dependencia
#245 exacta por SHA de blob. No suite completa ni lock/auditoría/Ruff
locales en el ensayo original; posteriormente CI completa aprobada en ambas PR.

La primera variante sin normalización rechazó incluso una incertidumbre
pequeña del caso rectangular; se corrigió el condicionamiento antes de
publicar. Diagnóstico exclusivamente matemático (trapecio generado
(100,100),(300,100),(320,400),(80,400), dominio 0..500, ancho 160 mm):
errores de coordenadas y ancho de 0,001 aproximadamente, 0,01, 0,1 y
1 dan cotas de 0,05072, 0,52005, 5,27075 y 61,01605 mm. No son medidas
de la escena, ni tolerancias recomendadas ni una estimación de eficacia.
No se ejecutó el preflight Aorus, vídeo, cámara, modelo o nuevo escenario.
T02–T04, I01–I02 conservan criterios; 8/25 sin incremento.

## Vistas reducidas sin recalibrar (T02)

`PlaneProjection.project_resized_interval` transforma regiones de una vista
ya orientada y reducida al sistema de píxeles original. Los tamaños son
(ancho, alto); se usa la convención de centros de píxel
`x=(u+1/2)*W/w-1/2` y la correspondiente para y. La transformación se
evalúa con racionales exactos sobre los valores recibidos y reutiliza el
mismo cálculo de extremos y la misma cota externa, sin redondear una nueva
homografía. Si la región sale de la vista o del dominio calibrado, se
abstiene; no recorta. La paridad de la cuadrícula identidad y la contención
por oráculo racional se comprueban con casos generados.

No acredita que el decodificador/resize real use esa convención, que la
interpolación conserve la localización, ni que una región corresponda a
huella física. El proveedor debe acotar esos efectos en la región y
corroborar apoyo, continuidad y calibración antes de usarla. No se conecta
al productor ni modifica sus límites o la admisión DEV.


La composición `footprint_from_resized_extrema` permite reutilizar la
misma cuadrícula para los dos extremos físicos localizados de forma
independiente. Valida el perfil una vez, conserva los intervalos
racionales, la cota externa y la guardia de orden existente.
No deduce apoyo ni continuidad, no convierte un bounding box en huella,
no modifica el contrato del productor y no habilita DEV.


## Composición con puntos de contacto corroborados (T02)

No es necesario localizar exactamente los dos extremos físicos si existe
un conjunto de puntos de contacto corroborados sobre el plano y una cota
superior independiente D del diámetro de la huella conectada. Para cada
testigo proyectado en [l_i,u_i], sea b=min(u_i), c=max(l_i). Entonces los
extremos reales L,H satisfacen c-D <= L <= b y c <= H <= b+D: toda pareja
de puntos de la huella tiene distancia normal <= D, y cada testigo
pertenece a la huella. Si c-b>D, las hipótesis son incompatibles. Se
conservan aritmética racional, redondeo exterior de extremos, dominio y
la guardia de contacto garantizado de FootprintEnvelope. Un testigo
incierto junto a la línea no acredita contacto. El método no presupone
que toda la base circular esté apoyada: el diámetro exterior nominal
no es una cota certificada ni prueba de contacto.

`compose_contact_tracks_lab` conecta esta vía alternativa con el tracker
existente y la decisión global de bloques. Requiere calibración externa,
diámetro máximo, regiones nativas de contacto ligadas a cada
ObservationRef, apoyo, proyección conectada y continuidad independientes.
Pérdida o cambio de segmento visual veta la continuidad; la ausencia
de calibración nunca consulta al proveedor. No activa runtime, no altera
contratos compartidos ni admite evaluación DEV. Las pruebas generadas
cubren cruce, retorno/no cruce, pérdida, referencia ajena, costura 255/256
y contención analítica. La foto basal recibida muestra distintos anillos:
80 mm es el diámetro exterior nominal, no el diámetro máximo corroborado
de la huella. No convertir un contorno, residuo de ajuste o etiqueta
seguida en evidencia de apoyo. REQ-S-T02-PHYSICAL-EVIDENCE-r1 sigue vigente.


## Envolvente exterior y contacto separados

Una región exterior corroborada que contiene **todos** los puntos de apoyo
proyectados (no una máscara parcial) da una cota [a,d] de los extremos de
la huella. Si existe apoyo no vacío, [a,d] estrictamente separado de cero
permite certificar un lado sin identificar un testigo concreto. Si incluye
cero, no prueba contacto. Los testigos se intersectan geométricamente con
la región exterior, porque el punto verdadero pertenece a ambas regiones.
Si alguna intersección es vacía o sale del dominio, no se acepta la fila.
Para los intervalos proyectados de testigos, b=min(u_i), c=max(l_i).
La huella tiene extremos en [a,b] y [c,d]. Si existe diámetro máximo externo
D, se estrechan a [max(a,c-D),b] y [c,min(d,b+D)] y se rechaza c-b>D.
Sin D, la región exterior corroborada es suficiente para acotar los
extremos; no demuestra que la proyección de apoyo sea conexa.

La composición offline acepta una región exterior explícitamente
corroborada por observación, aparte de los testigos de contacto. Reutiliza
la misma decisión temporal y veto por pérdida de segmento, sin convertir
la envolvente exterior o una declaración del operador en un predictor.
El fundador declara apoyo basal continuo en A/B, con posible inclinación
leve no cuantificada en A; confirma misma botella apoyada en el suelo
durante la ocultación de C. Son hechos declarados, no observaciones
independientes disponibles al sistema. La oclusión
sigue obligando a abstenerse. No se presume D a partir de 80 mm nominales,
ni se promueve calibración o contacto por una caja de etiqueta.
No se modifica el runtime ni los criterios, y no se cierra T02.
