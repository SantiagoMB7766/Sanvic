# Experimento 052 — comparación de backends geométricos

2026-12-10, Santiago. Base `07d1c4890324f7d4e6f4aac0a27759a5a5b5184e`. Integración experimental opt-in de #208 dentro del banco #207. `use_padded_correlation=False` por defecto; bool estricto. Independiente de `use_integral_moments`. Se conserva referencia por defecto, radio, guardas temporales, rival espacial y pérdida terminal. Sin conexión al runtime, contratos, calibración o criterios. No autoelección. Memoria adicional del padding e integrales según #206/#208; sin medición RSS ni energía.

## Validación local

Tres módulos base reconstruidos y cotejados con sus blobs Git (geométrico `24d5cb1534b0d461ea44acf6393771186d9856ec`, momentos `dbd3c79a4f8ec686cf4c0955cdabd2d3efe79357`, padding `b0eb13a01a670af8751e5ff8641b3e3e6e986d75`). Candidato geométrico exacto `5a54fc5f5adfa3707c6707d9fda37564a7600696`. 17/17 pruebas nuevas locales, extraídas con los helpers frame/start de las pruebas existentes; ObservationRef reconstruido, no checkout completo ni lock oficial debido a DNS. CI completa requerida. Linux x86_64, CPython 3.13.5, OpenCV 4.13.0, NumPy 2.3.5. No medios privados utilizados en este experimento.

## Comparación de update completo

Un hilo OpenCV y OpenCL off. rng = np.random.default_rng(20261210). Para cada (h,w) en (20,20),(32,40),(48,48), generar parche uint8 rng.integers(30,220,(h,w),dtype=np.uint8), seguido de ruido rng.integers(0,256,(220,220),dtype=np.uint8). Frame gris 220x220, fondo 35, semilla centrada en (110,110), conversión BGR. Cuatro condiciones de actualización: parche desplazado (+2,-2) sin cambios; desplazado con rint(p.astype(float)*.8+15).astype(np.uint8); frame uniforme 128; frame de ruido fijo. Radio 8,16,24,32; distinct_radius 3, max_error .12, min_separation .03, min_texture .025, max_gap_ns 100, refs lab (0,0) y (10,1), scene_valid=True. Reiniciar antes de cada llamada. Orden referencia/integral/padding/combinación y orden inverso; tiempo perf_counter_ns exclusivamente de update, sin inicialización ni construcción de frame. 48 condiciones, 96 llamadas por backend (8 por fila), repeticiones no independientes. Comparar decisiones del último orden por condición. 24 visual_candidate, 24 appearance_mismatch en referencia; cero discrepancias centro/motivo en las 48 condiciones por cada alternativa. Máximo delta error o separación entre candidatos 4,470348e-7 en cada alternativa. Las pruebas nuevas cubren también rival, borde, pérdida, hueco y escena desconocida; no afirmar cobertura de todas las condiciones.

| Parche | Radio | Referencia ms | Integral ms | Padding ms | Combinación ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20×20 | 8 | 23,6095 | 9,5096 | 2,5770 | 2,0912 |
| 20×20 | 16 | 30,3425 | 11,8880 | 2,4922 | 2,5730 |
| 20×20 | 24 | 2,0832 | 2,7427 | 2,6162 | 3,0406 |
| 20×20 | 32 | 2,0661 | 3,4411 | 2,5329 | 3,4483 |
| 32×40 | 8 | 34,4066 | 13,5635 | 2,6101 | 2,9657 |
| 32×40 | 16 | 40,7311 | 16,5908 | 2,8035 | 3,9254 |
| 32×40 | 24 | 50,5275 | 21,3893 | 2,7496 | 4,7518 |
| 32×40 | 32 | 2,3618 | 5,4517 | 2,7836 | 5,5264 |
| 48×48 | 8 | 43,4202 | 17,2289 | 66,1100 | 25,3861 |
| 48×48 | 16 | 52,2521 | 20,9290 | 66,2001 | 26,9460 |
| 48×48 | 24 | 58,4477 | 23,8489 | 66,4340 | 26,7147 |
| 48×48 | 32 | 63,9786 | 27,7408 | 65,2220 | 27,7175 |

Medianas locales, no punto operativo, no selección basada en esta tabla: tamaños/CPU/build distintos pueden alterar ganadores y repetición escasa. Mayor mejora respecto de referencia 18,38× (32×40, radio 24, padding); padding empeora en 48×48 con radios 8,16,24, y combinar tampoco garantiza ventaja. No comparación de rendimiento extremo a extremo ni precisión real.

## Contraejemplo de paridad cerca de un umbral

En la misma receta, parche 20×20, radio 8, condición de ganancia/offset, error referencia 9,864568710327148e-6 e integral 9,775161743164062e-6. Al reinicializar ambos con max_error igual al punto medio 9,819865226745605e-6 y todos los demás parámetros intactos, referencia produce appearance_mismatch e integral visual_candidate. Umbral construido a posteriori para demostrar sensibilidad de comparación, no calibración ni recomendación. Las diferencias no son idénticas entre equipos; no convertir este ejemplo en test que exija una divergencia concreta. No usar la coincidencia observada de 48 condiciones como prueba universal de paridad. Cualquier futuro cambio de backend operativo necesita perfil representativo, análisis numérico con márgenes y regresiones independientes. No cerrar T02/O01/O02.
