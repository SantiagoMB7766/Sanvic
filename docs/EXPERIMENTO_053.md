# Experimento 053 — referencias visuales privadas de desarrollo

Santiago · 2026-12-10. Base `2e2eb37e017dcbfdcf191ce12f3ea5da7dfa8565`. R2 de laboratorio: aplicar #209/#211/#212/#215 a ventanas reales con referencias visuales preliminares, sin acreditar T02–T04, corpus admitido, test independiente o piloto. Los vídeos originales y comprimidos, las anotaciones, el script y los resultados detallados se conservan en expediente privado de Drive del propietario, con visibilidad no compartida comprobada. No publicar identificadores, hashes, rutas, coordenadas ni píxeles privados.

## Diseño

Seis vídeos comprimidos, 720×1280, 24 FPS nominales, sin audio. 2.124 frames decodificados secuencialmente con OpenCV, concordantes en recuento con ffprobe; timestamps best_effort_timestamp_time estrictamente crecientes, comprobados en los seis, precisión textual de microsegundo (no auditoría de captura física). Revisión visual de 36 muestras distribuidas y 72 consecutivas (12 por vídeo, índice inicial común fijado antes del ensayo). Una persona/revisor IA, sin segunda revisión ni garantía de referencia exacta; las coordenadas aproximadas del punto de la etiqueta, tolerancia diagnóstica euclídea de 6 píxeles a 360×640 y clasificación de las ventanas se registraron antes de ejecutar el tracker. Se conserva un solo grupo conservador, mismo contexto. No afirmar independencia por contar archivos o frames.

Se identificó una ventana de botella visible estática a un lado de la marca, una de distractores sin botella visible y cuatro ambiguas para el evento físico (contacto humano, levantamiento/proyección, objeto distinto no certificado u oclusión de huella). No se siguieron personas. El ensayo de apariencia se limita a tres ventanas de botella y un recorte fijo visualmente revisado de la zona inferior, sin manos visibles en ese recorte; las dos ventanas en movimiento conservan la etiqueta ambigua para el evento físico. No se convierte el seguimiento de una textura en certificación de continuidad física.

## Seguimiento de apariencia

Parche inicial manual 24×24 de etiqueta, radio 12, distinct_radius 3, max_error .12, min_separation .03, min_texture .025, max_gap_ns 100 ms. Cuatro backends de #209, un hilo OpenCV y OpenCL off; no adaptación ni reinicialización tras pérdida. Se comparan puntos aceptados con anotaciones aproximadas del mismo punto, no con cajas ni detección neuronal. La semilla no cuenta como actualización. 33 oportunidades por backend. Dos pasadas exploratorias, la segunda conserva motivo de rechazo; no órdenes alternos, ni tiempos de decodificación, resize o inicialización.

| Ventana | Actualizaciones dentro de tolerancia / oportunidades (cada backend) | Máxima distancia de puntos aceptados |
| --- | ---: | ---: |
| Estática | 11/11 | 0 px |
| Movimiento A | 0/11 | No definida |
| Movimiento B | 11/11 | 5,385 px |

Los cuatro backends coinciden en centros y motivos de cada oportunidad. En movimiento A los cuatro rechazan la semilla por Insufficient initial texture; las once oportunidades se cuentan como omisiones del diagnóstico de apariencia, no FN de evento físico. Total 22/33 dentro de tolerancia y 11/33 omitidas, no tasa poblacional ni referencia subpíxel. En la otra ventana de movimiento el objeto está manipulado y cerca del borde; el resultado solo acredita asociación visual dentro del recorte observado. No se ensaya clasificación/detección de botella en la ventana sin botella ni seguimiento de la ocluida.

Medianas locales de update (ms, segunda pasada, 11 llamadas por celda):

| Ventana | Referencia | Integral | Padding | Combinación |
| --- | ---: | ---: | ---: | ---: |
| Estática | 35,530 | 12,787 | 2,701 | 2,801 |
| Movimiento B | 34,171 | 12,707 | 2,767 | 2,801 |

Muestras repetidas, orden fijo, cronómetro local; no afirmar aceleración universal, ahorro energético, RSS ni latencia extremo a extremo. No modificar defaults.

## Replay temporal con geometría de referencia, no productor real

Aplicación de #212 y #211 a una ventana negativa de botella estática (bounds conservadores de un lado de la línea a partir de anotación visual) y las cuatro ambiguas (geometría desconocida, continuidad false). La ventana sin botella no se introduce como cobertura evaluada: falta un productor detector de ausencia; se conserva como ventana identificada no evaluada. No se usa un candidato de apariencia como garantía de geometría/continuidad. Ventana de doce muestras desde PTS inicial hasta último PTS + 1 ns; margen .1, gap 100 ms, máximo cruce 1,2 s, tolerancia diagnóstica .2 s. Resultado: cinco ventanas, una negativa, cuatro ambiguas, cero positivas elegibles; ningún evento emitido por el replay de referencias. 2,5 s programados, 0,458333001 s evaluables, cobertura 18,33332%. La baja cobertura refleja la abstención predeclarada en el material ambiguo, no una medición de disponibilidad del detector. El cero de avisos de este replay no acredita una tasa operativa de FP/h. Recall, precisión conocida y retraso no definidos por ausencia de soporte. #215 recibe un único grupo, no ejecuta bootstrap; no hay intervalo estadístico. No tratar los seis vídeos como seis grupos independientes.

Entorno local Linux x86_64/CPython 3.13.5/OpenCV 4.13.0/NumPy 2.3.5; módulos offline utilizados cotejados con blobs integrados (geométrico 5a54fc5f5adfa3707c6707d9fda37564a7600696, crossing c07cb4412d868d6faecf8da42213dc86e01a9d00, evaluación 553b9d484543671546084f2143f02971b8ffd8bd, replay b84a22471ca86c25f3240083a4bfe6b72760ade7, incertidumbre c09976da10ea010965427b636ff5377d2b6a0b7a); tipos ObservationRef/Interval reconstruidos para laboratorio debido a DNS. No se ejecutó suite completa ni se cambió código en este lote; CI documental requerida. Dos ejecuciones completadas, sin excepciones no controladas.

## Prioridad siguiente

Diagnosticar selección de semilla dentro de una ROI de objeto verificada, sin bajar min_texture ni adaptar a test; comparar criterio de textura local con referencia fija y distractores. Usar material existente como desarrollo, reservar un conjunto independiente antes de ajustar criterios. Para T02–T04 sigue faltando un productor temporal validado, positivos físicos elegibles, revisión independiente, grupos independientes y protocolo predeclarado. No cierre de criterio ni cambio de contratos/runtime. No requiere nueva grabación inmediata: revisar primero las otras seis originales y las ventanas restantes de los vídeos existentes.
