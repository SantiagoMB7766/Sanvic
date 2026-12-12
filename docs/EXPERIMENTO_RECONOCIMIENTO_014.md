# Fase 14 · clasificación, rechazo y cabezas positivas de YOLOX-S

12 de diciembre de 2026 · [#51](https://github.com/SantiagoMB7766/Sanvic/issues/51).
Continuidad de [fase 13](EXPERIMENTO_RECONOCIMIENTO_013.md). Desarrollo
offline de Miguel tras la [conformidad de Santiago al reparto r2](https://github.com/SantiagoMB7766/Sanvic/commit/a70a1373fd69989a6f831dbebafc56561f97457b).
Datos, manifiestos, scripts de campaña, pesos y resultados por foto privados.
Sin cambios operativos. La evaluación espacial independiente de Santiago
queda separada de estos diagnósticos internos.

## Decisión

Conservar el lineal de 5.069 originales y la primera cabeza multiclase como
candidatos para contraste. No promocionarlos: la mejora de rechazo no se
mantiene en otras familias, y la cabeza ampliada pierde localizaciones.
Las propuestas de YOLOX-S COCO originales siguen disponibles. No se abrió
el test reservado. No se acredita detección de incidentes ni rendimiento
en cámara o comercio.

## Datos y controles

Se reutilizaron índices Open Images locales (cajas V4/V5, CC BY 4.0),
autores y referencias individuales con CC BY 2.0 declarada. Se excluyeron
IDs y autores OI ya tomados, rotaciones incompatibles, anotaciones de
persona y otras categorías sensibles conocidas al seleccionar. Esto no
garantiza ausencia de personas. Commons: obra propia declarada, sin
restricciones adicionales en el campo consultado, licencia y atribución
por fichero, comprobación de digest y revisión visual antes de aceptar.
Conservar obligaciones sobre derivados y derechos de terceros; sin
redistribución. Se mantienen los límites de fuentes de fase 13.

De 4.377 solicitudes OI, 4.319 fotos quedaron decodificadas con recorte
admisible; 58 recortes demasiado pequeños. Se conservaron 2.567 de la
primera cola, 1.040 de contexto y 517 de desafío y revisión. `Milk`,
`Juice`, `Pen` y `Cart` no establecen cartón, pluma o carro de compra.
De 230 recortes revisados en esa cola solo se aceptaron 35, incluidos
28 vasos sin pie. De 356 fotos de Commons se aceptaron 61 para
entrenamiento y 42 para contraste de minorías (91 CC BY-SA 4.0 y
12 CC BY 4.0). Cuatro y una, respectivamente, quedaron sin vector.
En total 4.227 admisiones experimentales, incluidas 629 sin inferencia.
Los ejemplos no adjudicados conservan
etiqueta de fuente o provisional. El descarte perceptual local es
heurístico. Una foto o un autor no prueban instancia independiente.

El inventario espacial parcial enlaza 8.078 fotos OI no selladas:
4.509 de entrenamiento, 523 de calibración/validación, 1.524 de desarrollo,
411 de contexto, 482 de desafío y 629 de reserva de trabajo sin inferencia.
6.269 con alguna caja positiva del catálogo. Dos vistas tipo COCO JSON
comparten 14.528 cajas de 40 categorías y 30.469 regiones no empleadas
como positivas. En la vista genérica se conserva la etiqueta semántica.
La comprobación del objetivo original contra los índices no encontró
discrepancias de coordenadas. No se acredita exhaustividad ni se autoriza
usar estos JSON con una pérdida que trate lo no anotado como fondo.
El entrenador usa solo el objetivo seleccionado, no todas las cajas.

## DINOv2-Small

Extractor congelado, mismo SHA y perfil CPU de fase 13, letterbox 224,
CLS de 384 componentes normalizado. Se verificó la identidad de caché y
se guardaron vectores por digest. Semilla 20261211, clasificación lineal
en lote completo con AdamW (0,01; decaimiento 0,02), hasta 200 épocas,
paciencia 20, pérdida balanceada en 77 conocidos de validación.

| Originales | Ponderación o método | Top-1 de 418 |
|---:|---|---:|
| 478 | Lineal histórico | 293 |
| 3.006 | Inversa, fase 13 | 374 |
| 4.000 | Inversa | 373 |
| 4.977 | Inversa / raíz inversa | 371 / 379 |
| 5.069 | Inversa / raíz inversa / prototipos | 370 / 379 / 343 |

5.069 originales en 4.964 grupos, 64 clases; 21 con menos de diez
ejemplos frente a 23. Llaves 16, cuadernos 8, vasos 61, cartones 6,
cargadores 17, cables 8, regletas 7. El lineal raíz inversa seleccionó
la época 200, pérdida de validación 0,7717; 4.860/5.069 en entrenamiento
y 66/77 en validación. Llegar al límite no prueba convergencia. La
validación no cubre todas las clases. Top-1 macro sobre clases presentes
en desarrollo: 90,43 % → 92,55 %.

Se compararon máximo, margen, coseno, combinación y soporte local.
El candidato usa el promedio de los cinco vecinos más cercanos de la
clase predicha (o todos si hay menos), coseno sobre entrenamiento.
Acepta estrictamente por encima de 0,597093 (redondeado), calibrado a
presupuesto 3 % en 293 desconocidos (8 aceptados). Presupuesto distinto
del coseno histórico al 10 %; no atribuir todo el cambio al entrenamiento.
Con coseno al 10 % recalibrado en el mismo lote, los lineales de 3.006
y 5.069 (raíz inversa) dan respectivamente 246/244 aciertos aceptados,
16/16 errores y 70/73 falsas aceptaciones en desarrollo. Se exploraron
varios cortes en desarrollo: no es una comparación ciega.

| Contraste | Fase 13 | Candidato |
|---|---:|---:|
| Conocidos: aciertos aceptados / errores / abstenciones | 240 / 15 / 163 | 237 / 13 / 168 |
| Desconocidos aceptados de 593 | 68 | 50 |
| Precisión entre aceptados, incluidos desconocidos | 74,30 % | 79,00 % |
| Cobertura sobre 1.011 | 323 | 300 |
| Otros 516 desconocidos de familias de desarrollo | 75 | 47 |
| 482 de otras ocho etiquetas de fuente | 126 | 127 |
| 411 nuevos conocidos en contexto, top-1 / aceptados correctos / errores | 352 / 211 / 6 | 361 / 213 / 8 |

En el desafío, 55 monitores aceptados como portátil, 41 tenedores como
cuchara y 26 teteras como jarra. No se consideran negativos adjudicados.
Bootstrap exploratorio pareado de 2.000 réplicas: intervalo percentil
95 % de diferencia en falsas aceptaciones por familia en desarrollo
−8,37 a +0,65 puntos; en aciertos aceptados por grupo −5,16 a +3,27.
Ambos incluyen cero. Normalizar por densidad de la clase sin el propio
grupo baja a 111/482 pero sube a 69/593: no se adopta.

En las 42 fotos de minorías de Commons revisadas antes de consultar
predicciones, el top-1 sube de 21 a 24, pero los aciertos aceptados
caen de 15 a 3 (errores 5 → 2). Una entrada sin vector sigue en el
denominador. Reducir vecinos según soporte y recalibrar globalmente
recupera hasta 8 aciertos sin errores en ese mismo lote ya explorado,
pero deja 188/418 aciertos aceptados en desarrollo. Se conserva el
resultado adverso; no se ajustan umbrales por clase con tan pocos grupos.

## Transferencia YOLOX-S

Se verificó el [ONNX de OpenCV Zoo](DETECTORES.md) Apache-2.0,
SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`.
El laboratorio propio usa OpenCV DNN CPU y PyTorch. Congela todo el grafo
COCO y extrae por escala los 128 canales de clasificación y los 128 de
regresión previos a sus convoluciones finales. Se comprobó la reconstrucción
de logits transformados, geometría y objectness. No se utilizó el entrenador
oficial ni se ajustó el backbone.

Dos cabezas lineales adicionales compartidas entre escalas: corrección
residual de centro y tamaño más calidad IoU, con o sin clasificador de
14 clases (botella, caja, lata, teléfono, taza, cuenco, plato, libro,
ratón, teclado, jarra, calculadora, bandeja y mando). Hasta cinco celdas
con IoU ≥ 0,5 por objetivo de entrenamiento; el resto no aporta pérdida.
Smooth L1 en centro relativo y log-tamaño, BCE con IoU blanda, entropía
cruzada con raíz inversa para la rama multiclase. Adam 0,004, pesos
iniciales cero. La rama genérica estima calidad de propuestas sobre
positivos: no aprende objectness contra fondo ni detección universal.

Después de un ensayo de ocho fotos se entrenaron dos variantes por
escalón durante 80 épocas. El primero aportó 1.294/1.296 imágenes y
6.458 celdas; el ampliado 2.549/2.556 y 12.708 celdas. Se registraron
pesos y momentos en NPZ y se recargaron para continuar. Selección en
152 referencias de validación por suma de localizaciones a IoU 0,5 y
0,75 y aciertos de clase a 0,5 si procede. Épocas multiclase/genérica
30/20 y 80/50. Las cuatro exportaciones ONNX mantienen salida COCO y
añaden un tensor de 8.400 × 19 o × 5. En 12 imágenes por exportación,
paridad de la salida COCO y de las celdas cotejadas de la nueva rama.
Requieren posprocesado propio; no son sustitutos del adaptador.

## Localización y combinación

Se reutilizó el export original con corte 0,4 de 620 fotos (252 conocidos,
368 desconocidos). 272 localizados; de 348 omisiones, 224 sin solape,
70 con IoU mayor que cero e inferior a 0,1 y 54 entre 0,1 y 0,5. Hubo
145 oclusiones y 18 áreas inferiores al 1 % entre las omisiones; 248
desconocidos y 39 conocidos con mapa COCO directo. No se infiere la causa
de cada fallo ni se cuentan omisiones como rechazos correctos.

El contraste nuevo usa otra política fija: unión de las primeras 96
celdas por objectness y por puntuación COCO, NMS sin separar clases
a 0,5, hasta tres propuestas, suelo técnico 10⁻⁵. Para los candidatos se
multiplica objectness por calidad y, en multiclase, por máximo softmax.
No se excluye por clase en ese ranking. Se compara contra el mismo
presupuesto, no contra las 272 del export histórico.

| Perfil (1.860 y 1.233 propuestas) | 620 IoU ≥ 0,5 / 0,75 | 411 contexto ≥ 0,5 / 0,75 | Pequeños contexto de 141 | Botella contexto de 106 |
|---|---:|---:|---:|---:|
| COCO | 343 / 284 | 205 / 168 | 41 | 47 |
| Multiclase inicial | 351 / 286 | 208 / 175 | 38 | 50 |
| Genérica inicial | 345 / 280 | 204 / 167 | 37 | 47 |
| Multiclase ampliada | 341 / 273 | 203 / 169 | 37 | 47 |
| Genérica ampliada | 344 / 278 | 205 / 166 | 36 | 46 |

La primera multiclase recupera 24 y pierde 16 en 620; recupera 22 y
pierde 19 en contexto. No se acredita ausencia de regresión COCO.
Con una y cinco propuestas COCO localiza 186 y 402 de 620, la primera
multiclase 192 y 415. NMS a 0,65 con tres propuestas da 337 y 343.
En un subconjunto fijo de 128, con 64 pequeños, entradas 416/640/800
localizan 48/52/53 y 18/18/19 pequeños (medianas de forward
105/252/365 ms). Cuatro ventanas de 60 % por eje a 640 combinadas
con la foto completa elevan de 18 a 21 pequeños pero bajan de 52 a 47
localizaciones totales y añaden unos 824 ms de mediana por foto.
No se estima AP, mAP, precisión espacial ni FP en
escenas incompletas.

| Caja en las 620 | Aciertos aceptados antes → después | Errores conocidos | Falsas aceptaciones |
|---|---:|---:|---:|
| Referencia completa | 133 → 136 | 7 → 5 | 29 → 22 |
| Export histórico, 152 conocidos y 120 desconocidos localizados | 90 → 93 | 8 → 5 | 13 → 10 |
| COCO top 3 | 91 → 94 | 7 → 5 | 16 → 12 |
| Multiclase inicial | 96 → 95 | 8 → 7 | 18 → 13 |
| Genérica inicial | 96 → 91 | 7 → 5 | 13 → 14 |
| Multiclase ampliada | 90 → 97 | 6 → 6 | 15 → 11 |
| Genérica ampliada | 89 → 92 | 6 → 6 | 15 → 12 |

Antes/después cambia el clasificador y rechazo sobre las mismas cajas.
La referencia se usa solo para evaluar y emparejar por máxima IoU,
nunca para generar propuestas. Las demás propuestas no se adjudicaron.

Apple M3, 16 GiB, Python 3.12.15, Torch 2.15.0, OpenCV 4.14.0.
Extracción CPU para la comparación; MPS en 96 recortes, lotes 4/8,
error absoluto máximo 1,39×10⁻⁶ sin cambios de top-1 ni de corte probado.
La caché de YOLOX-S costó unos 823 s de pared para 3.739 fotos. En las
mismas 24 fotos y tres repeticiones, decodificación, forward, ranking,
recortes, DINOv2 y rechazo en CPU: 292–300 ms/foto COCO, 297–303
multiclase y 301–321 genérica iniciales (medias de cada repetición;
sin carga inicial de modelos). No se midió energía.

Siguiente paso: adjudicar a ciegas negativos difíciles, objetos pequeños
y escenas completas, comprobar por separado las regresiones COCO/Bottle
y obtener el contraste espacial independiente antes de considerar promoción.
