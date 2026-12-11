# Diagnóstico cinemático y de innovación offline

RES-S-T02-STATE-20261210 · Santiago · base 584bb59e69caa1b488ec1ecc05f0f2512ed744e4.

Referencia: [Kalman (1960)](https://doi.org/10.1115/1.3662552). Modelo lineal de velocidad constante en 2D con estado (x,y,vx,vy), ruido de aceleración discreto independiente Q = sigma_a² GG^T, G = [dt² I/2; dt I]. Innovación nu = z - H x_pred, S = H P_pred H^T + R, NIS = nu^T S^-1 nu. Se resuelve el sistema lineal sin inversa explícita; actualización Joseph P = (I-KH) P_pred (I-KH)^T + KRK^T, simetrización. Comparador fijo y adaptación opcional acotada de R para el paso siguiente: lambda_next = clip(lambda*(.9+.1*NIS/2), .5,4), solo tras innovación aceptada. No es estimación consistente de R bajo selección ni calibración formal. No adaptar usando la innovación antes de su propio gate. Razones explícitas de pérdida; candidato ausente, soporte insuficiente o innovación rechazada causan pérdida terminal de salida observada. Hasta tres predicciones diagnósticas en la configuración ensayada, nunca reanudación automática, nunca imputación de continuidad. La salida observed es el candidato visual original admitido, no observación de identidad física; estimate/predicted son inferencias. El filtro no sustituye a #218/#219/#220 ni conecta al runtime. Sin cambios de contrato, defaults, criterios o dependencias.

## Configuración previa de laboratorio

dt=1 paso de fotograma (no segundos), sigma_z=.5 px, sigma_a=.2 px/paso², sigma_v0=2 px/paso, NIS máximo 13.815510557964274 (cuantil .999 de chi² con 2 grados, solo nominal), max_gap=3. La incertidumbre de posición se compara con elipse nominal .95 (chi²2=5.99146). Umbrales de diagnóstico, no de aceptación de eventos.

## Trazas de las doce grabaciones de desarrollo

Reutilización de las 88 hipótesis multi-ancla y soportes archivados del ensayo #220 (ocho ventanas de 12 frames). No nueva decodificación ni medición end-to-end. Cuatro ventanas inadmitidas manualmente: 44 oportunidades post-inicialización omitidas, no negativos automáticos. Se conserva admisión inicial previa, no reseed. Entrada: posición proyectada robusta #220, mínimo 5 de 8 inliers originales y ancla 0 entre ellos. Las 24 referencias rectangulares anteriores se usan únicamente al puntuar, no como entradas; no hay segundo anotador ni test independiente.

| Variante | Admitidas / 88 | Dentro / 24 | Indeterminadas | Fuera | Omitidas |
| --- | ---: | ---: | ---: | ---: | ---: |
| Multi-ancla #220 histórico | 88 | 6 | 15 | 3 | 0 |
| Kalman fijo | 84 | 6 | 13 | 3 | 2 |
| Kalman adaptativo | 85 | 6 | 14 | 3 | 1 |

La puntuación de estimate solo cuando hay observed da las mismas categorías. Fijo: una innovación rechazada y tres omisiones posteriores; adaptativo: una y dos; hasta tres predicciones diagnósticas cada uno, sin emisión observada. NIS máximo 19.0846 y 18.4975. Suma de medianas de cinco ejecuciones por ventana: 9.6604 y 9.9015 ms (Linux x86_64, CPython 3.13.5, NumPy 2.3.5), no incluye decodificación, extracción, memoria ni energía. Comparación exploratoria; ninguna mejora de error demostrada en vídeo. La deriva verdadera y falsa asociación física no son identificables con estas referencias.

## Simulación

Semilla NumPy 20261210, 60 secuencias de 36 actualizaciones por escenario (360 secuencias, 12960 oportunidades por variante). Se inicia x=0 y v~N(0,2²I), semilla observada con ruido .5px. Cada paso x+=v+.5a, v+=a, a~N(0,.2²I), z=x+N(0,.5²I). Variantes de escenario: ruido de medición 1.5px, outlier de (20,-20) en índice 12, deriva falsa progresiva de (.5,-.5)*(i-7) desde índice 8, oclusión marcada i=12..15, aceleración adicional (2,-1) i=10..14. Se comparten muestras entre métodos; orden de escenarios como tabla. Se preserva todo el denominador, incluida pérdida terminal. RMSE euclídeo y cobertura de elipse condicionados a candidatos admitidos, no confundir con cobertura temporal.

| Escenario | Fijo admitidos / 2160 | Adaptativo admitidos / 2160 | Fijo elipse | Adaptativo elipse |
| --- | ---: | ---: | ---: | ---: |
| Modelo coincidente | 2115 | 2081 | 2015/2115 | 1957/2081 |
| Ruido mayor | 171 | 367 | 58/171 | 196/367 |
| Atípico aislado | 720 | 710 | 680/720 | 666/710 |
| Deriva falsa coherente | 2030 | 2018 | 521/2030 | 517/2018 |
| Oclusión conocida | 720 | 707 | 689/720 | 674/707 |
| Aceleración no modelada | 670 | 671 | 608/670 | 606/671 |

En modelo coincidente RMSE raw→estimate fijo .712253→.555967 px, adaptativo .712432→.556358 px. Mayor ruido: fijo 1.94201→1.77248 px, adaptativo 1.94447→1.59143 px, pero cobertura muy baja y conjuntos admitidos distintos. Atípico aislado 0/60 falsas correspondencias admitidas por cada método; 60 outliers programados, algunas secuencias ya perdidas. Oclusiones explícitas 0/240 observadas; no detector de oclusión automático. Deriva falsa: 1556/1680 y 1543/1680 falsas correspondencias admitidas; RMSE filtrado 10.25879 y 10.27696 px, respectivamente. Ambos fallan frente al distractor cinemáticamente plausible. No promover adaptación ni filtro como default, probabilidad de identidad o evidencia de continuidad. No declarar calibración de vídeo ni métricas de evento. T02–T04 permanecen pendientes.

17 pruebas nuevas + 12 regresiones #220, 29/29 local. Blobs 536760ae57afbcd0bba222de2f3b2f7ac39b79f8 y afe3a1f586ee0e9649ae421723e06cdf63cc48e0. DNS impide checkout/lock completo local; Ruff no instalado, CI requerida. Script y trazas privadas no publicar. Sin nuevo criterio.


## Construcción directa de matrices estructuradas — 2026-12-10

RES-S-STATE-ALLOC-20261210. F, G y R se construyen directamente
sin identidades pequeñas, productos por escala y vstack intermedios;
misma estructura, dtype float64, operaciones de predicción, solución
NIS, Joseph y pérdida terminal. No se combinan las soluciones
lineales, ni se cambian umbrales, validación o contrato.

Cotejo contra blob 536760ae57afbcd0bba222de2f3b2f7ac39b79f8:
10.100/10.100 pasos con iguales razones, observaciones, predicciones,
estimaciones, NIS, escala y estado, y bytes idénticos de media y
covarianza. NumPy RNG 20261210: 480 secuencias de 20 pasos con
dt uniforme [.01,2], ruido de posición .15, aceleración [.01,1],
ruido de medición [.1,2], adaptación alterna, gaps 0–4; cuatro
variantes (limpia, falta, atípico, soporte insuficiente); otros
500 pasos con covarianzas positivas no diagonales z @ z.T + .1 I,
dt [.001,10], ruido [.001,3]. Razones: 5059 admisiones, 119 ausencias,
4681 terminales, 121 rechazos NIS y 120 soportes insuficientes.
26/26 pytest, 9 regresiones nuevas, incluida igualdad de umbral y
covarianza cruzada; compileall correcto.

Medianas en microsegundos por llamada, nueve tandas alternas de
800 llamadas por variante y condición; estado inicial fijo en
(0,0), dt .4, ruido de medición .5, aceleración .2, gate 9.21,
adaptación activa, candidatos (.2,.3), None y (100,100).
Linux x86_64, Python3.13.5, NumPy2.3.5, OpenBLAS un hilo.

| Condición | Antes (µs) | Después (µs) |
| --- | ---: | ---: |
| Admitida | 110.086656 | 96.114898 |
| Ausente | 64.314909 | 54.208449 |
| Rechazada | 77.452196 | 65.022524 |

No se midió RSS, energía, latencia end-to-end ni precisión en vídeo.
No checkout integral, lock, Ruff o auditoría local; CI exigida.
Sin uso de anotaciones humanas para ajuste ni cierre T02–T04.
