# Estimación de similitud y consenso multi-ancla (offline)

RES-S-T02-MULTI-20261210 · Santiago · base ca1e001bef60942a765139445634819540ddaee9.

Referencias: [Umeyama 1991](https://doi.org/10.1109/34.88573), ajuste de similitud por mínimos cuadrados, y [Fischler y Bolles 1981](https://doi.org/10.1145/358669.358692), RANSAC. Variante propia de consenso exhaustivo determinista de pares (máximo 16 puntos, 120 hipótesis), ajuste cerrado centrado, escala acotada .25–4, soporte mínimo tres y mayoría estricta de pares disponibles, separación mínima en fuente, abstención ante empate de conjuntos máximos distintos o refit inconsistente. El comparador LS usa todos los puntos y no rechaza atípicos. Residuo RMS/máximo de los inliers es diagnóstico, no incertidumbre calibrada ni evidencia de continuidad. No rellenar pares perdidos; el llamante conserva el denominador programado y gestiona pérdida terminal. Consenso no demuestra identidad física.

## Sintéticos y coste

200 casos semilla NumPy 42, ocho puntos uniformes [-50,50]^2, rotación uniforme [-.5,.5] rad, escala [.8,1.2], traslación (5,-3), ruido normal .2px por coordenada, dos últimos puntos contaminados con desplazamiento uniforme [20,40] por coordenada. Tolerancia 2px y separación 12px. Error en proyección del origen: LS mediana 10.674278px, p95 15.001645px, consenso mediana .105905px, p95 .223185px; ambos 200/200 resultados, 0/400 y 400/400 atípicos descartados respectivamente. No acredita precisión de eventos ni representatividad.

Optimización: detener enumeración si una hipótesis contiene todos los puntos (conjunto máximo único); refit idéntico. 240 casos semilla 118, 120 limpios y 120 con dos atípicos, ocho puntos, ruido .15px: igualdad exacta de matrices, razones y conjuntos antes/después en 240/240. Siete repeticiones por bloque con orden alterno, mediana por 120 ajustes: limpios 181.351→40.896ms (4.43×); contaminados 175.182→174.238ms, diferencia marginal. Linux x86_64, Python3.13, NumPy2.3.5, OpenCV4.13; no incluye decodificación ni energía/RSS.

## Doce ventanas privadas (desarrollo)

144 frames redecodificados como #219, ocho ventanas elegibles con ROI objeto previamente verificada, cuatro inhabilitadas manualmente (44 oportunidades post-inicialización omitidas), sin segunda anotación nueva. Por ventana, ancla previa y hasta siete esquinas Shi-Tomasi (maxCorners 12, qualityLevel .01, distancia 8px, blockSize 5, máscara ROI); ocho semillas en las ocho. LK local ida-vuelta de #219 por punto, sin reseed. Umbrales de laboratorio previos al ensayo: desplazamiento 12px, ciclo 1.5px, minEig .0001, radio 48; similitud 2px y separación 12px. No referencias como entrada; estimar posición visual del ancla previa solo si ésta sigue observada, pérdida terminal del ajuste. 693/704 candidatos de ancla, 11 omisiones. LS y consenso directo desde inicio: ambos 88/88 ajustes visuales admitidos. Comparación exploratoria con 24 referencias rectangulares anteriores (tolerancia 6px):

| Método | Dentro | Indeterminado | Fuera | Omitido |
| --- | ---: | ---: | ---: | ---: |
| Correlación #218 (histórico) | 6 | 9 | 1 | 8 |
| LK #219 (histórico) | 6 | 14 | 4 | 0 |
| LS multi | 6 | 15 | 3 | 0 |
| Consenso multi | 6 | 15 | 3 | 0 |

Ajuste directo vs composición incremental robusta: 88 pares de estimaciones, desacuerdo máximo .105943px; no error acumulado verdadero, ambos usan las mismas observaciones, no independencia ni detección de toda deriva. Coste aislado una pasada 88 frames: flujo 93.213ms, LS 32.310ms, consenso optimizado 34.346ms; no comparación end-to-end con históricos. No mejora concluyente en vídeos; no reemplazar tracker, no calibrar con desarrollo. No medir falsa asociación física sin referencia. Referencias y script privado no publicados. En estas ventanas no hay estimación validada de incertidumbre espacial; no inferir ocupación, contacto ni continuidad. T02–T04 siguen pendientes.

12 pruebas nuevas + 17 previas, 29/29 local. Blobs locales 5e45e0ea55a2b4eb6561d33b3201a32b60ac7235 y dacf50e077f985187aab4378008e616dfc156ddb. Sin checkout/lock completo por DNS. Sin cambios de runtime, defaults, contratos, dependencias o criterios.
