# Consistencia de flujo óptico de un ancla — diagnóstico offline

Santiago · 2026-12-10 · RES-S-T02-FB-DIAG-20261210 · base c46db9972a0c70ca40f1cbe47d50273a4e50f1af.

## Referencias y alcance

- Kalal, Mikolajczyk y Matas, [Forward-Backward Error: Automatic Detection of Tracking Failures](https://doi.org/10.1109/ICPR.2010.675), ICPR 2010. Consistencia de trayectorias directa e inversa como señal de fallo, no prueba de identidad.
- [OpenCV, Object Tracking / calcOpticalFlowPyrLK](https://docs.opencv.org/4.x/dc/d6b/group__video__track.html). Flujo disperso piramidal y menor autovalor de la matriz de gradientes.

Se ofrece un diagnóstico de dos fotogramas: LK hacia delante y opcionalmente hacia atrás, error euclídeo de retorno, eigenvalor mínimo y razones explícitas de abstención. No estima intervalo calibrado ni continuidad física. No conecta con el runtime, no adapta el tracker vigente, no modifica defaults/contratos/criterios. El llamante verifica escena, secuencia y pérdida terminal. Recorte opcional idéntico en ambos frames (radio 32–128, laboratorio 48), no paridad general con pirámide completa; el modo completo queda como comparador. No seguimiento de personas.

## Ensayo preconfigurado

Se vuelven a decodificar las doce ventanas de #218, mismos 12 frames consecutivos por ventana a 360×640 y semillas archivadas, timestamps crecientes dentro de cada ventana. Se reutilizan las 24 referencias aproximadas de #218 (mismo revisor, un grupo conservador, no test independiente). Las cuatro ventanas sin semilla por validez manual no cuentan como negativos automáticos. Parámetros fijados antes: ventana LK 21×21, 2 niveles adicionales, máximo 30 iteraciones, epsilon .01, desplazamiento máximo 12px, error de retorno máximo 1,5px, minEigThreshold .0001; mismos umbrales para todos los métodos y tolerancia de referencia 6px. No se usa la referencia como entrada del tracker. Comparador geométrico: resultados privados de #218, no ejecución nueva del comparador en esta sesión.

| Método | Candidatos / 88 | Dentro / 24 | Indeterminado | Fuera | Omitido |
| --- | ---: | ---: | ---: | ---: | ---: |
| Geométrico #218 | 63 | 6 | 9 | 1 | 8 |
| LK completo ida-vuelta | 88 | 6 | 14 | 4 | 0 |
| LK recorte ida-vuelta | 88 | 6 | 14 | 4 | 0 |
| LK recorte solo ida | 88 | 6 | 14 | 4 | 0 |

El máximo error de ciclo de recorte en las 88 actualizaciones es 0,038951px; las cuatro posiciones fuera tienen error de retorno inferior a 0,017px. Todos los candidatos pueden ser consistentes y sin embargo incorrectos respecto a la referencia. Recorte frente a completo: diferencia máxima de posición 0,010195px en estas ventanas; no identidad universal. Una conjunción post hoc con #218 a distancias 2 y 4px y pérdida terminal no cambia sus 63 candidatos ni el reparto 6/9/1/8; no mejora, no se implementa ni se ajusta con test. No se sustituye el método anterior ni se baja su umbral.

Coste aislado (CPython 3.13.5 Linux x86_64, OpenCV 4.13.0, NumPy 2.3.5, 1 hilo OpenCV, OpenCL off; cinco repeticiones por ventana, orden fijo, suma de medianas de ocho ventanas elegibles): LK completo ida-vuelta 77,432198 ms; recorte ida-vuelta 10,536260 ms (7,35×, reducción 86,39%); recorte solo ida 5,233129 ms. Excluye decodificación, conversión a gris, inicialización de semilla, anotación, RSS, energía, latencia de sistema. Comparar únicamente variantes del mismo ensayo, no con las cifras de #218 que incluyen inicialización y procesamiento diferente. Recorte útil para diagnóstico local, no mejora demostrada de calidad ni cambio operativo.

## Casos controlados y limitaciones

Textura sintética fija, traslación, rotación 10° alrededor del ancla, ausencia de textura, bordes, pérdida de ciclo simulada y oclusión total. En prueba manual sobre misma textura, rotación 15° y 30° produce rechazo por ciclo (3,384 y 7,825px); no es un umbral general de rotación. Una imagen idéntica (compatible tanto con permanencia como sustitución por distractor indistinguible) da error cero y candidato; no es prueba de identidad. Las oclusiones y distractores reales sin semilla no permiten medir rechazo automático.

17/17 focales locales, código blob 71a122529ffd2c19dcb37ad272c86a6d07ee0d60 y tests 9c8c4890e5efddcd2f7976a093300002af3b0c43. DNS impide checkout/lock y suites R3 completas, CI requerida. Sin publicación de medios ni coordenadas. No cerrar T02–T04; siguiente: segunda anotación ciega, referencias independientes por grupo y evidencia de ocupación/contacto separada, luego hipótesis de pérdida con soporte; no calibrar con estas ventanas de desarrollo.
