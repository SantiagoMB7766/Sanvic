# Replay geométrico de vídeo — preparación física #48

Candidato offline 11/12/2026, apilado exclusivamente sobre #233. No activa el productor físico, no modifica #230/#231 y no genera evento/fixture/POST. La declaración del fundador de que la botella estuvo apoyada en el suelo todo el desplazamiento se conserva como evidencia externa, no entrada de inferencia. Revisión visual directa de los 33 frames consecutivos: un objeto íntegro visible, recorrido derecha→izquierda, franja roja fija. Se observa solapamiento con la línea central; método visual separado de HSV, pero clip y resultados previos ya conocidos, sin segundo revisor ciego ni cota espacial calibrada. Falta referencia positiva independiente completa de ocupación/continuidad y acuerdo R3 para activar. El suelo no debe confundirse con la mesa del perfil previo: aclarar superficie y excepción si corresponde, sin cambiar criterios unilateralmente.

## Núcleo y límites

`replay_image_geometry` recibe un iterable local de pares (PTS relativo en ns, BGR uint8) y la secuencia de PTS preflightada, estrictamente creciente y de 1–256 muestras. Se coteja cada PTS observado con la agenda, nunca se sustituye por la agenda; no se estima el reloj a partir de FPS. Reutiliza `project_color` de #233. La comparación de hipótesis adyacentes requiere hueco <=80 ms, solapamiento horizontal positivo, paso de centro <=32 px y razón de áreas min/max >=.75 en este ensayo. Estos son filtros diagnósticos, no probabilidad ni identidad, y no reemplazan la verificación física. No hay correlación cross-session, reidentificación ni personas. Retiene metadatos de hasta 256 filas, no fotogramas. No reclama cobertura de cola posterior, ni usa un frame faltante como negativo. Cierra el iterable si ofrece close; un fallo de procesamiento/cierre propaga error, no genera candidato. Una fuente agotada no certifica por sí sola EOF de decodificador.

Candidato de imagen exclusivamente si secuencia completa sin interrupciones y un único cambio de lado con proyección observada que incluye cero y ventana <=2 s. Se conservan índice, PTS, límites, área, motivo, hipótesis adyacente y coste. `image_coverage_ns` suma exclusivamente pares adyacentes admitidos; no cobertura física. El retorno no contiene `event` ni campo de contacto o continuidad física. No se altera el contrato temporal o el núcleo sintético; no trasladar una geometría de imagen a OfflineCrossing como atestación.

## Ensayo privado reproducible

Recuperar paquete privado de demo autorizado y verificar CRC/hash del derivado frente a su expediente. Comprobar el mapeo completo de los 33 PTS, original 70–102 inclusivos, 720×700 BGR. Congelar el perfil de #233 usando el centro de la franja roja en el cuarto inferior del primer frame, escala max(x, ancho-x), hue [90,135], S>=80, V>=40, área 300..50000, padding 2, margen .08. El perfil se elaboró con el mismo clip conocido, no test reservado. No publicar la posición ni hash privado. Abrir local con CAP_FFMPEG; un generador lee frames, obtiene CAP_PROP_POS_MSEC, convierte por ratio binario exacto a ns con redondeo al par, yield (ns,frame), libera referencia antes de leer el siguiente y release en finally. Pasar expected_ns desde expediente y medir ventana de reloj monotónico/CPU/RSS del proceso. Verificar resultado contra revisión visual separada; no introducir etiquetas o contacto humano como predicciones.

Resultados de tres procesos Linux x86_64, Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, 1 hilo OpenCV efectivo, OpenCL off. 33/33 PTS y observaciones, 32/32 hipótesis adyacentes, cobertura de imagen 1,335 s, sin cola, mismo bracket de imagen en los tres: lado inicial 376,666667 ms, proyección sobre línea 501,666667 ms, lado opuesto 793,333333 ms (duración 416,666666 ms). No se declara cruce físico acreditado ni precisión; no hubo evento.

| Medida | P1 | P2 | P3 |
|---|---:|---:|---:|
| p50 paso geométrico (ms) | 5.151 | 4.906 | 4.862 |
| p95 paso geométrico (ms) | 6.165 | 7.284 | 6.044 |
| Pared captura + replay + cierre (ms) | 206.758 | 210.239 | 225.025 |
| CPU misma ventana (ms) | 471.268 | 314.934 | 496.754 |
| RSS pico proceso (MiB) | 137.492 | 137.633 | 136.836 |
| release captura (ms) | .643 | .691 | .859 |

RSS incluye preparación previa; CPU/pared excluyen verificación del expediente y congelación inicial. No se midió host objetivo, inferencia neuronal ni entrega de alerta; CPU puede exceder pared por hilos nativos. No son métricas del productor físico completo ni SLA. No guardar nuevos medios en Git.

Pruebas: 14/14 nuevas y 19/19 de #233, compileall, hashes de código/tests cotejados con fuentes ejecutadas; entorno sin checkout/lock completo por DNS. CI requerida. Dos expectativas iniciales de bracket sintético corregidas por cálculo explícito de margen/padding, no se cambió algoritmo para acomodarlas. No cierre T02–T04/I01/I02 ni criterio nuevo. Siguiente: cotejo de referencia positiva independiente, ratificar escena y perfil, integrar #230/#231/#233 autorizadas, productor físico con incertidumbre y medida en host previsto.

## Ejecución local reproducible (CLI)

Desde la rama de laboratorio, entorno instalado según README/lock, descargar **privadamente** el ZIP autorizado de Drive y ejecutar:

```bash
python -m tools.physical_replay_lab /ruta/local/paquete-demo.zip
```

No introducir el ZIP en Git. La CLI limita a 16 MiB el paquete y el total descomprimido, exige los tres miembros conocidos, CRC, perfil del clip y SHA-256 interno del vídeo; el hash interno comprueba consistencia con el expediente, no autenticidad frente a un atacante que cambie ambos. Extrae solo vídeo a un directorio temporal con limpieza al salir, sin persistir fotogramas. Usa PTS reales, perfil congelado de #233 y devuelve exclusivamente métricas agregadas y tiempos relativos; código 0 = bracket de imagen, 1 = sin bracket completo, 2 = paquete/ejecución inválidos. En plataformas sin RSS medible por la función existente devuelve null: no interpretar como cero. No es un parser para ZIP no confiables ni productor físico activado. No POST, evento, datos crudos, hashes o coordenadas en salida.

Tres ejecuciones CLI locales sobre el paquete original: 33/33 PTS, 32/32 hipótesis adyacentes, bracket idéntico. p50 por frame 5,074/5,233/5,108 ms, p95 6,050/10,617/12,122 ms; pared 211,665/230,575/250,378 ms; CPU 453,097/376,543/526,437 ms; RSS pico 144375808/144494592/144531456 B; release 0,745/0,664/0,584 ms. Mismo Linux de desarrollo, un hilo OpenCV efectivo, sin host objetivo. 7 pruebas nuevas de paquete, 40/40 focales combinadas, compileall. Las medidas excluyen preparación de paquete/perfil de CPU/pared e incluyen la preparación en RSS. No se repiten ni sustituyen pruebas E2E acreditadas.

## Optimización exacta de componentes conexos (11/12)

Se conserva la máscara HSV completa; solo se recorta el rectángulo mínimo que contiene **todos** sus píxeles no nulos antes de etiquetar componentes 8-conexos. Eliminar únicamente filas/columnas exteriores nulas preserva conectividad, áreas y extents, incluidas manchas pequeñas y distractores lejanos. Se trasladan coordenadas al frame original antes de validar bordes. Máscara vacía: abstención sin etiquetado. Máscara densa: puede ocupar todo el frame, no se afirma ahorro universal. HSV/umbral se siguen calculando sobre el frame completo. No se altera el criterio, padding, perfil, reloj, contrato ni incertidumbre.

Cotejo local: base de #233 blob 54e403f y candidato exacto, 250 máscaras pseudoaleatorias (semilla 42, prueba contra etiquetado de frame completo), prueba de distractor lejano; paridad exacta de bounds/motivo/área en los 33 frames del clip autorizado. 42/42 focales combinadas, compileall. Rectángulo mediano 28.080 de 504.000 px (5,57 %), rango 27.280–29.760; superficie de etiquetas int32 2.016.000 → 112.320 B mediana (−94,43 % del array, no RSS). Mismo clip de desarrollo, no calidad física ni independencia de test.

Comparación de procesos aislados, orden base/candidato/candidato/base/base/candidato, misma CLI/paquete/entorno, un hilo OpenCV. Medianas de tres pasadas por variante; tiempos de pared/CPU de ventana captura+replay+cierre, RSS proceso incluye preparación:

| Métrica | Base | Candidato | Reducción |
|---|---:|---:|---:|
| p50 paso ns | 5439825 | 1943522 | 64,27 % |
| p95 paso ns | 7405199 | 2478588 | 66,53 % |
| Pared ns | 230550791 | 108210934 | 53,06 % |
| CPU ns | 489492650 | 378587452 | 22,66 % |
| RSS pico B | 144347136 | 142344192 | 1,39 % |

Pasadas base p50: 5701159/4847181/5439825 ns; candidato 2158375/1943522/1812564 ns. Los seis recorridos preservan exactamente estado/motivo, 33 frames, 32 pares, recuentos de lados, cobertura 1335000000 ns y bracket 376666667/501666667/793333333 ns. No se midió energía (CPU es indicador, no julios), host objetivo ni productor físico. No afirmar FPS operativo, precisión ni ahorro universal. No se publican medios privados. Sin dependencias nuevas. CI nueva requerida.

## Cotejo de referencia visual separada

Se anotó manualmente el mosaico numerado de los 33 fotogramas privados: 12 proyecciones a un lado, 14 al opuesto, 4 que incluyen el centro de la franja, 3 desconocidas por proximidad/incertidumbre. Se fijó esa referencia antes de la comparación posterior, sin generar etiquetas con HSV, pero con conocimiento del clip y resultados anteriores: no es revisor ciego ni test reservado. Se conserva en comentario del ZIP privado ya existente, sin copiar vídeo; no publicar etiquetas individuales, posiciones o identificadores Drive. El fundador confirma apoyo continuo en suelo; la referencia es de silueta proyectada, no huella física calibrada ni continuidad instrumentada. La escena no acredita todavía el contacto físico con la frontera del suelo.

`compare_image_reference` compara DESPUÉS del replay los bounds proyectados sin margen lateral con la referencia, preserva denominador y cuenta desconocidos, discrepancias y omisiones (incluida cola no procesada). Un bracket consistente contiene la transición visual de referencia de sentido concordante; no prueba un instante físico, error calibrado ni continuidad a través de desconocidos. No restaura un candidato perdido ni altera inferencia, reloj o emisión. El estado `not_established` no es negativo. La CLI opcional acepta un JSON local de <=64 KiB, `profile=image_projection_manual_v1`, `labels` de 33 elementos (`positive`, `negative`, `straddling`, `unknown`). Puede recrearse privadamente desde el comentario del expediente; no copiarlo a Git. El JSON de resultado solo agrega recuentos y estado, sin etiquetas. Ejecutar `python -m tools.physical_replay_lab <paquete.zip> --reference <referencia.json>`; el código de salida conserva semántica del diagnóstico de imagen, no aceptación de referencia ni física.

Ensayo real de desarrollo: conocidas 30, desconocidas 3, concordantes 30, discrepancias 0, omisiones 0, bracket consistente. No extrapolar a precisión general o física. Se mantienen los 33 PTS, 32 pares, cobertura imagen 1335000000 ns y mismo bracket. 55/55 pruebas focales combinadas, compileall, 13 nuevas de referencia/entrada respecto a 42 anteriores. No ejecutar nuevas pruebas neuronales, no activar productor ni POST. Faltan geometría del plano de suelo validada, verificación positiva independiente de contacto/ocupación/continuidad física, host previsto y autorizaciones. No se cierra T02–T04/I01–I02.
