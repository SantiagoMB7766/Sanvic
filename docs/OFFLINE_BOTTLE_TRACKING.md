# Seguimiento visual offline de la botella

R2 experimental sobre main `d763f9bc`, 16/12/2026. Esta pieza mejora las
hipótesis de imagen; **no completa el proveedor físico ni T02**. El progreso
oficial sigue en 8/25 (32 %), con TEST cerrado.

## Algoritmo y límites

`BottleTracker` recibe una ROI inicial explícita de un objeto inanimado,
grises uint8 y `ObservationRef` nativos. Nunca recibe referencias de evaluación.
Conserva hasta 16 esquinas visuales y calcula flujo LK de ida y vuelta.
Reutiliza `fit_similarity` para rechazar correspondencias inconsistentes y
estimar traslación, escala y giro a partir de puntos realmente observados.
Rectifica la nueva región y contrasta su apariencia con el parche anterior.
Una búsqueda de competidores espacialmente separados veta asociaciones ambiguas.

Perfil fijado antes de la comparación completa:

| Parámetro | Valor experimental |
| --- | --- |
| NCC mínimo entre parches consecutivos | 0,72 |
| Separación mínima del competidor | 0,08 |
| Error máximo del ciclo de flujo | 1 píxel |
| Desplazamiento máximo por punto | 48 píxeles por observación |
| Residuo máximo del ajuste | 1,5 píxeles |
| Correspondencias mínimas | 6 de hasta 16 |
| Escala entre observaciones | 0,8–1,25 |
| Hueco máximo | 80 ms |
| Recuperación | Semilla inicial inmutable a escalas 0,85 / 1 / 1,15 |

Los umbrales NCC/separación numéricos de la línea base se conservan; la
comparación con el parche consecutivo tiene un significado diferente a la
comparación con una plantilla inicial fija. La adaptación puede derivar
gradualmente. Un ciclo corto o un residuo pequeño no certifican identidad,
ausencia de oclusión ni incertidumbre física. La unicidad del parche actual
es un veto de competidores; su autocorrelación no prueba apariencia.

Tras pérdida, hueco o índice ausente, la recuperación comienza otro segmento
visual. No rellena observaciones desconocidas con predicciones. La sesión,
el índice global y los enteros temporales permanecen intactos, también al
pasar 254/255/256. Una entrada inválida cierra el tracker. `close` libera las
imágenes y permite un cierre repetido, sin reabrir el tracker.

`VisualTrack.physical_observation()` conserva cada referencia y devuelve
huella ausente y los tres indicadores físicos falsos. El laboratorio
`run_tracking_lab` usa el evaluador de bloques existente, conserva su límite
de 4096 observaciones, cierra la fuente y el tracker y nunca activa runtime.

## Diagnóstico sobre los tres vídeos DEV existentes

El NCC archivado perdía permanentemente A desde i154, B desde i49 y C desde
i122, con una pérdida adicional aislada en A i150. En muestras próximas a
esas transiciones se observan cambios de apariencia/orientación en A y B y
oclusión en C. Una sonda pequeña con plantillas rotadas recuperó parte de A,
sin resolver B ni C. No se atribuye toda la pérdida a una única causa ni se
afirma haber medido desenfoque, reflejos o deformación por separado.

La comparación posterior decodificó una vez cada original, verificó sus
bytes contra la recepción y conservó los 614 PTS nativos y EOF correcto.
Ambas variantes recibieron exactamente el mismo gris: reducción previa
bilineal a ancho 1200 y después AREA a 600. La línea base reprodujo los
614 indicadores de admisión archivados. No se rebajaron sus umbrales.

| Clip | Fotogramas | NCC fijo | Nuevo seguimiento | Desconocidos nuevos |
| --- | ---: | ---: | ---: | ---: |
| A | 277 | 153 | 277 | 0 |
| B | 97 | 49 | 97 | 0 |
| C | 240 | 122 | 122 | 118 |
| Total | 614 | 324 | 496 | 118 |

Son **hipótesis visuales**, no TP, precisión, recall ni cobertura física.
C deja de aceptar hipótesis en i122 y no recupera la etiqueta tras su
oclusión y cambio de apariencia. No se fuerza una recuperación. La
inspección de doce muestras superpuestas fue consistente con la etiqueta
en los casos admitidos; no constituye una referencia independiente ni
permite estimar falsos positivos. Los tres clips son material expuesto de
desarrollo de una misma escena, sin independencia de TEST.

Las 614 filas físicas se abstienen, sin candidatos ni cobertura física.
La etiqueta está elevada y no es una huella sobre el suelo. Siguen faltando
huella, apoyo, continuidad y calibración con una cota física corroboradas.
Las dimensiones nominales 600×400 mm, franja 135 mm, base 80 mm y altura
255 mm no suministran por sí solas tolerancias, distorsión ni una cota total.
El error numérico de transformación, el residuo del ajuste visual y la
sensibilidad nominal de la homografía deben conservarse separados de ese
error físico. Reutilizar la proyección y sus intervalos cuando existan
entradas físicas admisibles; no proyectar la etiqueta ni inventar errores cero.

## Coste observado

Linux x86_64, AMD EPYC 9V45, Python 3.12.16, NumPy 2.5.5, OpenCV 4.14.0,
un hilo OpenCV y OpenCL desactivado; FFmpeg con dos hilos de decodificación.
Una pasada descriptiva; orden alternado por índice, mismas imágenes.
El preprocesado y la construcción de las plantillas antiguas quedan fuera del
tiempo de actualización. El constructor nuevo queda fuera; su primera llamada
update sí incluye la creación del banco y de las características visuales.
La suite pytest estaba activa en el mismo entorno: no es un benchmark de
host aislado ni una validación Aorus. No generalizar la mejora.

| Tiempo de actualización agregado | NCC fijo | Nuevo |
| --- | ---: | ---: |
| p50 | 7,591 ms | 5,358 ms |
| p95 | 11,230 ms | 9,120 ms |
| p99 | 14,969 ms | 10,872 ms |
| Suma sobre 614 cuadros | 5,024 s | 3,607 s |

En C el p99 empeora de 10,447 a 10,872 ms. B no tiene p99 individual
publicado porque aporta solo 97 muestras. No son latencias de alerta ni
coste integral por variante. La memoria máxima del proceso compartido no
permite atribuir una reducción de RSS al nuevo algoritmo. CPU no es energía.

El estado retiene un gris anterior de hasta 921600 píxeles, hasta 16 puntos,
un parche y tres plantillas acotadas. Las búsquedas usan como máximo tres
mapas de respuesta temporales, sin historial de imágenes. El coste de LK y
NCC depende de resolución, pirámide, tamaño de plantilla y backend OpenCV;
el consenso enumera como máximo 120 parejas con hasta 16 residuos por
hipótesis. La memoria de imagen no crece con la duración; las trazas del
laboratorio retienen como máximo 4096 filas de metadatos.

## Reproducir

Desde un checkout con el entorno del lock de `SECURITY.md`:

```bash
python -m pytest -q tests/test_offline_bottle_tracking.py tests/test_physical_tracking_lab.py
python -m tools.physical_tracking_lab --synthetic
```

PowerShell usa los mismos argumentos con `.\.venv\Scripts\python.exe`.
La demo genera 277 cuadros, conserva la costura y una ausencia en i270;
espera 276 hipótesis visuales y 277 abstenciones físicas. No descarga medios
ni modelos. Las pruebas incluyen transformaciones de solución conocida,
oclusiones, competidores idénticos, recuperación, pérdida, reloj >2^53,
orden inválido, cancelación, truncación, fallo de fuente, cola y particiones
equivalentes. Las comprobaciones completas y el SHA final constan en la PR.

El driver de comparación exacto, las 614 trazas y sus tiempos permanecen
en la custodia privada existente, enlazados en su índice único. No subir
imágenes ni localizadores privados a GitHub. Próximo entregable: localizar
la base con evidencia independiente y justificar sus intervalos antes de
conectar una huella a `PlaneProjection` y `PhysicalObservation`.
