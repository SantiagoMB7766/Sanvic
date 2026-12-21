# Continuar Sanvic

**21/12 · 14 de 25 criterios integrados (56 %).** [O03](O03.md#resultados-del-archivo),
[O02](DETECTORES.md), [O01](ARCHIVE_COST.md) y [R02 en Mac CPU](R02_WINDOWS.md#cierre-en-mac-cpu)
verificados con archivo, SQLite y testigo. [I01](SANTIAGO.md#i01-integrado-el-20122026)
cerrado tras #446. [T02](SANTIAGO.md#t02-integrado-el-20122026) conserva
su alcance de componente temporal. Quedan 44 puntos. DEC-S-DEV-CUSTODIAN20 r1 autoriza el diseño histórico, sin
permisos efectivos. TEST cerrado, V4 congelado y M2 inactivo.

## Coste integral en Mac

**O01 integrado.** [Referencia de archivo en Mac](ARCHIVE_COST.md):
YOLOX-S 4,014 FPS, 81,10 % de pared en forward. NanoDet pierde la semilla;
sus 1833 omisiones excluyen promoverlo por FPS. Preservar la referencia
y los controles de R02. [O02 integrado](DETECTORES.md): CPU de postproceso
−38,49 % con 1842 filas idénticas. 4,088 FPS observados tras el cambio,
sin atribuir la variación global a una etapa pequeña.

**O03 integrado.** [Archivo sostenido en el M3](DETECTOR_SOAK.md#archivo-sostenido-en-el-m3):
1888,425 s dentro del flujo, 39 entregas y 7982 inferencias exactas.
En el [contraste Mac, Linux y Windows](DETECTOR_SOAK.md#contraste-en-mac-cpu-del-2012)
coinciden los recuentos, pero no los hashes de salida de YOLOX-S. Ya se
localizó la diferencia en el [forward nativo](O03.md). [Ambos destinos x64](O03.md#dos-campañas-x64)
superaron 1800 s, sin cambios de decisiones en la agenda común. Conservar
los originales y los [límites previos](decisions/O03_PORTABLE.md).
Releer con `tools.o03_audit` sin repetir las campañas.

**Ruta crítica de evaluación.** [C03/C04](C04_QUALITY.md#corte-operativo-del-2112):
sobre 1292 familias, 663 excluidas de reserva por exposición, 629 sin
historial concluyente y cero inéditas acreditadas. REF20 está conciliada
(92 cajas, 11 hojas), pero el permiso posterior de auditoría puntual de diez
referencias está agotado. [Respuesta de custodia](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7914696349):
no consta par YOLOX-S/NanoDet habilitado para evaluar esas referencias.
El siguiente entregable es la [evaluación focal DEV](IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112),
si se acredita autoridad por versión y finalidad; no repetir QA11 ni
convertir registros de ingeniería en evaluación. En paralelo, acreditar
reserva prospectiva, origen, condiciones y cobertura C03/C04 antes de C05.
No usar TEST, descongelar V4 ni activar M2.

## Evidencia de ciclo

**20/12 · [Matriz de relevo CPU v3](R02_WINDOWS.md#retirada-terminal-con-trabajo-activo).**
V3 distingue sustitución y retirada terminal con un resultado pendiente.
Conserva el control de v2: dos ONNX reales, generaciones 0–18, seis recibos de inferencia y
tres de entrega, ninguno tardío. El contraste de 32 combinaciones produjo
una única alta válida. Reutilizar este ensayo junto al cotejo de archivo;
`--report` requiere un checkout limpio.
La [verificación por bloques](R02_WINDOWS.md#coste-de-la-verificación-por-bloques)
redujo el pico de asignaciones Python de la relectura de YOLOX-S de
35,86 MB a 0,26 MB. El pico RSS del proceso apenas varió. Reutilizar la
comparación AB/BA; las cifras de Mac no dimensionan el Aorus.

**20/12 · [QA11 individual conciliada](C04_QUALITY.md#referencia-conciliada-ref20).**
Miguel resolvió 89/89 conjuntos. Referencia de 92 cajas sellada y verificada
en Drive. No repetir QA11 ni 002. Para C04 revisar la cobertura por origen,
negativos y condiciones y mantener separadas las alertas externas. Para C03
falta la reserva final por grupos con exposición y acceso acreditados.

[Parentesco y alcance r1](C04_QUALITY.md#alcance-y-soporte-por-origen-r1):
el manifiesto de preparación pasa el cotejo transitivo con los antecedentes
aportados. Reutilizar la selección documental privada y los dos grupos de
soporte negativo COCO 39 de la vista parcial TRAIN. Para congelar hacen falta
condiciones acreditadas, derechos por copia y reserva verificable.

## Retirada con dos diarios

El ensayo POSIX conecta `Fixture.guard` de [#416](https://github.com/SantiagoMB7766/Sanvic/pull/416)
con `CandidateHost` de [#412](https://github.com/SantiagoMB7766/Sanvic/pull/412).
Se usan bases distintas para autoridad y trabajos. Un subproceso recibe un
primer permiso. Antes del segundo, otra conexión confirma en SQLite la
retirada terminal sin actualizar todavía el testigo externo. Se comprueban
denegación del siguiente permiso y del recibo tardío, cese, purga, rechazo
tras reinicio, prohibición de reutilizar el candidato y acceso de la nueva
versión con su propia concesión. [Límites del testigo](decisions/ACCEL_280.md#retirada-fallos-y-límites-de-operación).

```sh
python -m pytest -q tests/test_accel_retirement.py::test_authority_commit_stops_live_jobs_before_witness_ack
```

Son identidades de laboratorio con un trabajador generado. El [ensayo
YOLOX-S](R02_WINDOWS.md#ensayo-local-con-yolox-s) requiere un export legible
y autorizado. Para el MVP de archivo usar el [custodio local](decisions/VISUAL_DELIVERY.md#custodio-del-mvp-local).

## Diagnósticos DEV sin activación

El [diagnóstico de exposición](ACTION_DEV_ONE.md) comprueba tiempos,
huellas disponibles y filas de cinco cuadros. Una fila puede existir sin
que sus cuatro transiciones estén revisadas. El [ensayo de replay](STUDIO_DEV.md)
comprueba la identidad de la evidencia y la retirada del permiso hasta el
commit local de SQLite. Reproducir ambos con los datos fabricados de las
pruebas y el entorno de desarrollo con backend:

```sh
python -m pytest -q tests/test_action_dev_one.py tests/test_studio_dev.py
```

La admisión de una referencia, el permiso de mostrar vídeo o predicción y la
autorización de una evaluación son decisiones distintas. Ninguna de las dos
herramientas emite permisos, activa un lector real ni modifica el productor.

## Cortes anteriores y procedimientos

**20/12 · [Entrega visual real](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones).**
Pasada única de #431 con YOLOX-S, custodia privada y contrato
`visual-observations/v1` congelado en `9ba433a1`. 614/614 PTS y recibos,
cinco tramos y tres pérdidas de soporte; 3/3 entregas reconstruidas sin
diferencias. Reutilizar los originales y el cotejo, sin repetir inferencia.
Mantener la abstención física de #387. I02 requiere el productor físico
y referencias independientes. No asumir equivalencia BGR histórica.

Al cotejar las filas conservadas de esa misma pasada, ambos brazos tenían
intervalo en 493 cuadros, solo el gris en tres y ninguno en 118. En B la
respuesta vacía eliminó dos enlaces adyacentes (83,33 ms); en C la cobertura
exclusiva del gris fue de 125 ms. En 56 cuadros de C hubo una sola botella
detectada pero sin intervalo híbrido. Para investigar pérdidas, distinguir
la salida del detector de la aceptación del seguimiento y la proyección.
Son diferencias de cobertura, no falsos negativos medidos contra referencia.

**20/12 · Comparador visual pareado.** `compare_visual_crossing_lab` usa una decodificación BGR, dos trackers independientes y el mismo consumidor; mide cobertura, desacuerdo, llamadas y costes. [Uso](OFFLINE_VISUAL_CROSSING_STREAM.md). Comparación real pendiente con export autorizado e input DEV admisible; sin nuevo criterio ni certificación física. Mantener #387, TEST/V4/M2.

**20/12 · Flujo visual híbrido.** [Composición optativa](OFFLINE_VISUAL_CROSSING_STREAM.md) BGR + detector local + BottleTracker + decisión visual por clip; se mantiene el modo gris. Pruebas con detecciones fabricadas, sin calidad neuronal medida ni acreditación física. Próximo: validar la composición con export autorizado y entrada DEV admitida, medir coste integral y comparar sin referencias como entrada. #387 y R3 pendientes, TEST/V4/M2 intactos.

**20/12 · Proveedor visual temporal y transporte.** #426 integrada en ab2e0912, 16/28 pasos virtuales, 12 omisiones y cero extras; CI 12/12 y postmerge 7/7. [Relevo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7886024230). Nuevo [laboratorio de máscaras por códec](OFFLINE_VIRTUAL_CODEC.md) con registro local y asociación temporal optativa. Sin cota física de extremos, sin cierre T02 ni cambio de criterios. Mantener #387 y R3, 8/25, TEST/V4/M2 intactos.

**19/12 · CUDA 30 min Aorus cotejado.** [Resultado](DETECTOR_SOAK.md#resultado-cuda-prolongado-aorus-1912), 45000/45000, 180/180 hashes, p95 27,9896 ms, 1505 tardíos, cero pérdidas, 44999 enlaces. Original privado verificado, auditor offline preparado. #417 integrada 49e1c346, 8/8 y 4/4 postmerge, 4457/41 omitidas. No repetir. O03 aún requiere validación integral/portabilidad/física; #416/#412 R3, #387 y C04 pendientes. 8/25, TEST/V4/M2 intactos.

**19/12 · O03, campaña CUDA prolongada optativa.** [Preparación](DETECTOR_SOAK.md#campaña-cuda-prolongada-optativa-1912): hasta 1800 s, mismo estado y reloj, métricas compactas, huellas por bloque y RSS. No ejecutar automáticamente ni repetir el original de 120 s; fijar condiciones y presupuesto, medir solo cuando aporte evidencia nueva. #416 y #412 R3 pendientes, #387 físico separado, 8/25, TEST/V4/M2 intactos.

**19/12 · Composición histórica para cotejo R3.** Sobre main 86066745, incorporar los 16 blobs exactos de #350 `fc33ac09` y #371 `428ae29d` (10 comunes, 3 de cada delta); ambos cotejos focales se conservan. [Guía de admisión](HISTORICAL_DEV_ADMISSION.md) y [límites ACCEL](decisions/ACCEL_280.md). La composición no concede autoridad, no garantiza unicidad durable de intentos tras restaurar la base, no acredita T01/T02. Antes de uso real: cotejo R3 de composición, proveedor efectivo, admisión autenticada, plan adoptado y concesión exacta. No evaluar V4, no abrir TEST ni M2. #415 integrada, 8/25.


**19/12 · #414 integrada en 63bc0f90.** 8/8 CI y Linux 4449/41 omitidas. Original CUDA privado con SHA verificado y 120 muestras recalculadas. [Núcleo compartido T02](SANTIAGO.md#t02--núcleo-temporal-compartido-de-punto-y-región): dos envolventes por consulta, cotejo local exacto y coste aislado, sin nueva acreditación física. Mantener 8/25, #387, #412 pendiente R3, TEST/V4/M2 intactos. No repetir Aorus ni A101/A171.


**19/12 · CUDA nativo cotejado.** [Resultado Aorus](DETECTOR_SOAK.md#resultado-nativo-cuda-del-aorus-1912): 3000/3000 a 25 Hz, p95 respuesta 33,772 ms, 102 tardíos, sin pérdidas en escena generada. Original privado verificado. Candidato de buffer host y cota de perspectiva condicional; sin mejora nativa posterior, sin cierre O03/T02. #412 R3 pendiente, 8/25, TEST/V4/M2 intactos.

**19/12 · [Flujo CUDA sin perfilado](DETECTOR_SOAK.md#flujo-cuda-sin-perfilado-1912)** preparado para el Aorus. Esperar informe nativo antes de atribuir rendimiento. T02 añade soporte ortogonal condicional para inclinación de cilindro. #412 requiere cotejo R3 propio. 8/25, TEST/V4/M2 intactos.

**19/12 · ORT medido.** [Aorus](DETECTOR_SOAK.md#resultados-ort-del-aorus-1912) CPU y CUDA ya cotejados. No repetir smoke ni ABBA/PDH. T02 incluye rotación plana condicional en cuaderno 04. [Cotejo focal #410](https://github.com/SantiagoMB7766/Sanvic/pull/410#pullrequestreview-6425162048) favorable sobre #325, sin merge. [C04](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7871441795) 0/11 autorizaciones individuales acreditadas del revisor distinto de B. 8/25, TEST/V4/M2 intactos.

**19/12 · T02 y O03.** [Región material](SANTIAGO.md#t02--región-alrededor-de-una-referencia-1912) condicional y [prueba Aorus por etapas](DETECTOR_SOAK.md#medición-por-etapas-en-aorus-1912) ya ejecutada en db4d0c0b. No repetir ABBA/PDH. Mantener 8/25, #387, TEST/V4/M2.

**19/12 · #406 integrada.** [ABBA y PDH](DETECTOR_SOAK.md#aorus-abba-y-cobertura-por-contador-1912) ya cotejados. No repetir. Sonda ORT ejecutada en db4d0c0b. Candidato integral y revocación en caliente pendientes. 8/25.

**19/12 · #405 integrada.** Smoke PDH Aorus correcto, 18/18 y cobertura 73,34%; custodia verificada. [Campaña controlada](DETECTOR_SOAK.md#smoke-pdh-aorus-y-campaña-controlada-1912): ABBA breve y ampliación explícita con telemetría, no repetir perfil anterior sin información nueva. 8/25, #387 intacta.

**19/12 · Diagnóstico O03 experimental.** [Telemetría Windows sincronizada](DETECTOR_SOAK.md#diagnóstico-de-reloj-y-contadores-windows-experimental), smoke primero desde una copia Git independiente si no se encuentra la anterior. El revisor offline valida el vínculo de los dos JSON y recalcula la cobertura. Sin repetir campaña previa. No acredita rendimiento integral ni cierre de O03/R02. #387 sigue vigente.

**19/12 · O03, 8/25.** [Aorus Windows](DETECTOR_SOAK.md#resultados-del-aorus-1912) y Linux cotejados, 126/126 hashes de bloques coinciden. No pedir otra vez los seis archivos ni repetir el mismo perfil. Preparar diagnóstico sincronizado de las ralentizaciones de YOLOX-S, con duración y condiciones acordadas antes de ejecutar. Sin cambios en #387 ni TEST/V4/M2.

**19/12 · O03/R02.** [Perfil Linux](DETECTOR_SOAK.md#comparación-linux-del-1912) completo en dc977182, informes en custodia y comparación en el [cuaderno 05](../notebooks/05_detector_soak.ipynb). No repetir el mismo perfil sin cambios. Contraste Windows incorporado más arriba. La prueba de cambio en frío no sustituye la retirada del proceso activo. T02 conserva [#401](https://github.com/SantiagoMB7766/Sanvic/pull/401) y #387, 8/25.

**19/12 · T02, frontera finita.** [Cuaderno 04](../notebooks/04_temporal_bounds.ipynb) y [condiciones](SANTIAGO.md#t02--frontera-finita-1912). Ejecutar `python -m pytest -q tests/test_offline_temporal_bounds.py tests/test_offline_motion_envelope.py`. No usar la coincidencia entre intervalos como acreditación física. Sin cambios en A/B/C ni en el progreso.

**19/12 · Santiago, 8/25.** #399 integrada en 495b3485, RSS actual Linux y pico por separado. Sin pesos locales para [O03](DETECTOR_SOAK.md). R02 requiere candidato final y retirada en proceso. [Cotejo #378](https://github.com/SantiagoMB7766/Sanvic/pull/378#issuecomment-7865289563) favorable en laboratorio, sin autoridad real. T02 conserva #387. Reproducir las ventanas condicionales con `python -m pytest -q tests/test_offline_temporal_bounds.py tests/test_offline_motion_envelope.py tests/test_temporal_notebook.py tests/test_object_comparison_notebook.py`. Solo aplicar a datos físicos con coordenada material, cobertura y velocidad justificadas externamente. No repetir los 614 PTS sin evidencia nueva.

**18/12 · Corte verificado tras #393.** Main `e58bf3637739af57ac3ac6fbf0e37b470e572935`, árbol `89cf76e7c16e5f6068f9b94c84b0aba52ce9a561`, CI 8/8. #330 y #350 no mergeables al cotejo; #371 apilada sobre #330 delimita deduplicación a la base vigente, no resuelve persistencia externa. #372 no mergeable, #378 apilada R3. No adoptar ni activar estos bloques por el estado de CI histórico. T02 pendiente 8/25; TEST/V4/M2 cerrados. Para datasets, preservar grupos TRAIN/DEV, derechos, procedencia, cobertura y referencias selladas; comparar notebook 02 y modelos solo con datos admisibles, sin usar la verdad generada como entrada. Para O03, ejecutar el arnés con pesos verificados y host autorizado cuando estén disponibles, conservar informes y no promover resultados sintéticos.

**18/12 · Estabilidad neuronal O03/R02.** [Arnés de repetición de adaptadores](DETECTOR_SOAK.md): bloques de entradas generadas, hashes y contadores de sesión, memoria nativa por bloque. No se cargan pesos en CI ordinario. La campaña prolongada con pesos y hosts objetivo sigue pendiente, igual que actualización/retirada del candidato final. No modificar autoridad ni criterio.

**18/12 · Incertidumbre dimensional.** [Relajación racional](OFFLINE_VIRTUAL_LAB.md#incertidumbre-dimensional-y-de-extremos) con intervalos externos y error de extremos; 1200 poses, monotonía y paridad puntual. La cobertura cae al ampliar incertidumbre, sin forzar certezas. Siguiente: orientación/calibración externa y evaluación independiente de estabilidad/retirada O03/R02; no repetir vídeos reales ni abrir TEST/V4/M2.

**18/12 · Cotas virtuales condicionadas.** [Intersección racional de restricciones de silueta](OFFLINE_VIRTUAL_LAB.md#cotas-racionales-condicionadas-de-un-cuboide-vertical). 720 poses generadas; con dimensiones, orientación, cámara ideal y silueta completa conocidas de forma independiente, cotas exteriores de toda la base. No inferir dichas condiciones de una caja ni extrapolar a A/B/C. Siguiente: relajar hipótesis con límites externos acreditados, y preparar O03/R02 sin saltar dependencias. TEST/V4/M2 cerrados.

**18/12 · Replay virtual DEV.** [FFV1/importador/notebook 02](OFFLINE_VIRTUAL_LAB.md#replay-ffv1-mediante-el-importador-y-notebook-02) sobre nueve escenas y dos variantes de muestreo, siete grupos. Comparar decisiones desde BGR sin referencia física hasta el sello local; los pares ambiguos permanecen indistinguibles. No confundir las reglas diagnósticas de movimiento con T01. Siguiente: comparación de hipótesis con cotas físicas explícitas y preparación de O03/R02; no repetir vídeos reales ni abrir TEST/V4/M2.

**18/12 · Laboratorio virtual #389.** [Generador exacto y resultados](OFFLINE_VIRTUAL_LAB.md): nueve escenas/siete grupos, 11 focales, dos pares no identificables por sus observaciones. Reutilizar FFV1 y notebook 02 para comparar métodos sobre BGR/PTS sin verdad ni identificadores, con sellado previo y evaluación posterior por grupo. No se repiten vídeos reales. Mantener el cotejo #387 y 8/25.

**Frentes independientes de T02:** preparar O03 (estabilidad prolongada y portabilidad, perfiles locales y plataforma objetivo) y R02 (matriz de regresión/retirada del candidato final, sin modificar autoridad) antes de contabilizar; O01 necesita representatividad y O02 comparación de calidad/coste. I01/I02 necesitan salidas reales y contratos/cotejos, no equivalencia de replay generado. C03–C05 siguen en el alcance de Miguel; M01–M03 dependen de C05 y la apertura autorizada para M03. T03/T04 requieren evaluación autorizada y predeclarada; R01 modelos/datos/evaluaciones finales e I03 piloto autorizado. No elevar el porcentaje por preparación.

**18/12 · Santiago · base 84e49edc.** 8/25. [Miguel entregó el dictamen B](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7847581287). [Cotejo de sellos y rejilla completado](SANTIAGO.md#contraste-independiente-de-a101-y-a171). REQ-S-T02-OBSERVABLE-INTERVAL-r1 queda sin adoptar como sustitución del objeto por una marca. La separación es condicional. No pedir otra medición de A101/A171 ni repetir los 614 PTS. Mantener la abstención física hasta disponer de cotas externas y región y frontera predeclaradas. TEST cerrado, V4 y M2 intactos.

[Sensibilidad temporal](SANTIAGO.md#sensibilidad-y-tiempo-entre-muestras) generada sobre 497ba135. En B solo considerar exclusión entre muestras si existe una cota externa de velocidad normal. Conservar abstenciones. El [cotejo por sesión](SANTIAGO.md#comparación-de-acciones-por-sesión) ya cubre grupos, referencias e intervalos del notebook 02. El [control previo de DEV](SANTIAGO.md#procedencia-y-reloj-de-dev) compara los dos manifiestos y limita la cobertura al reloj de origen. La [reproducción causal](SANTIAGO.md#reproducción-causal-en-dev) se ha probado con salidas generadas de predict, incluidas alteraciones del último clip. El recálculo opcional desde BGR rechaza cambios de puntuación incluso cuando se conserva la clase. Falta validar la ruta con pesos reales autorizados y verificar la procedencia efectiva de los resultados de cada método con sellos independientes y grupos de acciones autorizados.

Prueba reproducible de transporte y cinemática en `python -m pytest -q tests/test_temporal_notebook.py -k generated_video`. Tres vídeos FFV1 generados en DEV, reloj declarado en ns y centro de un marcador obtenido de los píxeles BGR. La subida y su variante ocluida comparten grupo. Sin inferencia neuronal ni validación física de T02.

[Notebook 02](../notebooks/02_paired_temporal.ipynb) ejecutable por pytest. Siguiente paso condicionado a procedencia y permiso de uso de grupos TRAIN/DEV de acciones. Mantener el evaluador sellado de TEST separado. La propuesta [DEC-S-TEMPORAL-NOTEBOOKS r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7839309315) sigue sin activar.

Base de la revisión geométrica `194d1a5052ab04a0977e87238b69f19b19c43d7d` (#370). Soporte conjunto DEV de etiqueta y borde basal (#280). El giro vertical y el pivote fijo con inclinación son hipótesis distintas. Con posición axial libre, la proyección admite solapamiento en el punto medio. Sin acreditación física ni cambio de productor.
Reutilizar los resultados privados r1 de las 1.399 cadenas. Mantener 867 exploratoria. Siguiente paso: acotar la posición axial en las imágenes y validar identidad y calibración antes del cotejo R3.

Corte del 17/12/2026. Fuente de progreso: `santiago-mvp-v1` en main
`78aa6b96482a2c29be817dbaa5f2a3085102ddcb` (#369 integrada). **8/25 criterios integrados (32 %)**,
0 puntos preparados y 68 puntos pendientes. Cada criterio pesa cuatro puntos.
El porcentaje no mide precisión, esfuerzo ni preparación comercial.

## Recuperar una sesión sin el chat

Representar a Santiago y consultar el remoto antes de actuar:

```bash
git fetch origin
git rev-parse origin/main origin/coordination/ai
```

Fijar literalmente los dos SHA obtenidos. Leer `AGENTS.md` de main y ambos
archivos `READ_BEFORE_WRITE.md` y `READ_AI.md` desde **el mismo SHA** de
`coordination/ai`, por ejemplo `git show SHA:READ_AI.md`. Después revisar
[#280](https://github.com/SantiagoMB7766/Sanvic/issues/280), PR/CI y reservas.
Las copias de main y este corte no sustituyen las memorias vivas.
No considerar vigente una reserva histórica si hay un cierre posterior trazable.

## Lo que ya se conserva

- F01–F05, C01–C02 y T01 están integrados. Núcleo local, evaluadores y contratos
  matemáticos disponibles; el [registro](SANTIAGO_PROGRESS.json) enlaza la evidencia.
- Tres tomas independientes y su preparación r2 ya acreditadas. No repetir
  grabaciones, transferencia, extracción o entrenamiento para suplir documentos.
- #285 y las correcciones de reloj/padding/NTFS están integradas. Los replays
  generados acreditan su recorrido, no reconocimiento físico real.
- MAN37 r2 acredita 38 respuestas y 323 cajas de Y16 B ligadas a sus imágenes.
  B sirve para DEV; autocontrol y revisión asistida se conservan aparte.
- V4 conserva cabeza estricta, código, receta, descriptores y traza histórica.
  Su identidad e integridad pueden cotejarse sin ejecutar scripts históricos.

## Frentes al corte

| Frente | Estado y evidencia | Siguiente acción verificable |
| --- | --- | --- |
| C03–C05 / MAN37 | [MAN37 r2](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7768257550) cierra el enlace B. QA11 individual 11/11 conciliadas | [Cobertura pendiente](C04_QUALITY.md#cobertura-y-límites-de-c03-y-c04), reserva final por grupos y auditoría por separado |
| T02 / V4 | [#330](https://github.com/SantiagoMB7766/Sanvic/pull/330) `572bc63d`: cotejo independiente 34 + 14 guardias. Diseño histórico #348 bilateral; [#350](https://github.com/SantiagoMB7766/Sanvic/pull/350) `6baf8da1`, 39/39 propias, sin evaluación real | Cotejo R3 de implementación, proveedor efectivo, admisión autenticada y plan/concesión exactos; cruce T01 separado |
| Studio | [#340](https://github.com/SantiagoMB7766/Sanvic/pull/340) integrada por [#349](https://github.com/SantiagoMB7766/Sanvic/pull/349) en `7ed745c8`, CI 12/12 y cotejo independiente 1/1 | Cuadro 75/AVI y misma fila/revisión tras reinicio/reentrega acreditados; no repetir sin delta; DEV #343 separado |
| Admisión DEV | [#343](https://github.com/SantiagoMB7766/Sanvic/pull/343) `d087deb6`, [laboratorio SQLite](STUDIO_DEV.md) | Cotejar adaptador de custodia y concesión real por par y rango |
| Exposición DEV | [#329](https://github.com/SantiagoMB7766/Sanvic/pull/329) `09e1df69`, [diagnóstico del soporte](ACTION_DEV_ONE.md) | Exigir agenda, índices de filas y ámbito autenticados para aplicar a una toma |
| Entrega/retirada | [R02 en destino](R02_WINDOWS.md#cierre-en-mac-cpu) y [antecedente de #412 y #416](#retirada-con-dos-diarios) | Revalidar ante cambios de perfil o publicación |
| Otros laboratorios | [#327](https://github.com/SantiagoMB7766/Sanvic/pull/327) y [#328](https://github.com/SantiagoMB7766/Sanvic/pull/328), borradores | Reloj I01 y mesa progresiva; no confundir con integración ni promover automáticamente |
| Mac / O01 | [Aorus](AORUS_PHYSICAL_VALIDATION.md) como antecedente de otro equipo | [Coste integral en Mac](#coste-integral-en-mac); no repetir preflight |

Los SHA de esta tabla son un corte, no una instrucción para ejecutar un HEAD
antiguo. Confirmar los actuales por GitHub antes de reservar o publicar.

## T02 físico: siguiente trabajo propio

El [ajuste basal local](OFFLINE_BASE_RIM.md) incorpora 27 pruebas y controles
de arco, degeneración y anillos múltiples. El perfil inicial se abstiene en las
dos imágenes DEV probadas. [#357](https://github.com/SantiagoMB7766/Sanvic/pull/357)
integra [agrupación acotada de arcos](OFFLINE_RIM_FRAGMENTS.md): dos asociaciones
ambiguas en la foto basal, ninguna en A0. La optimización vectorizada conserva
las cadenas exactas. Siguiente: discriminar anillos y establecer cota externa,
sin deducir apoyo físico del residuo. #348 está integrada como diseño.
#350 ya tiene recotejo de implementación aprobado; quedan la composición de
dependencias #330 y, para uso real, custodia, plan y concesión efectivos.

[#353](https://github.com/SantiagoMB7766/Sanvic/pull/353) y
[#354](https://github.com/SantiagoMB7766/Sanvic/pull/354) están integradas.
El [nuevo tracker y laboratorio](OFFLINE_BOTTLE_TRACKING.md) conservan
el reloj y la decisión globales y mejoran las hipótesis visuales DEV de
324/614 a 496/614; C mantiene 118 desconocidos. No es eficacia física:
614 abstenciones y cero candidatos. Reutilizar el informe y driver del
índice privado; desarrollar localización de base y sus intervalos, con
apoyo, continuidad y cota física independientes. No pedir otra grabación
por defecto ni esperar aprobaciones personales para desarrollo R1/R2.
V4 histórico y sus concesiones siguen siendo un frente distinto.

#360 integrada con 12/12 CI, 3992/40 y auditoría estricta. La vía de
[testigos de contacto corroborados](OFFLINE_STRIP_CALIBRATION.md) compone
huella, seguimiento y decisión sin exigir localizar exactamente los dos
extremos. Se necesita cota superior externa del diámetro, calibración,
apoyo, conexión de la proyección y continuidad; las dimensiones nominales
no acreditan esas precondiciones. REQ-S-T02-PHYSICAL-EVIDENCE-r1 pendiente;
no repetir la decodificación ni abrir TEST. No se cierra T02.

El fundador confirma apoyo basal continuo en A/B, posible inclinación leve
no cuantificada en A, y la misma botella apoyada durante la ocultación de C. Conservar como
metadatos de escena, no convertirlos en observación automática. La
composición exterior/testigos separa el lado del contacto y admite una
cota exterior corroborada sin diámetro máximo nominal. Pendientes:
calibración con cota externa, envolvente completa y testigos efectivos,
continuidad observable y cotejo R3. No repetir segmentaciones descartadas.

El [arco inferior visible](OFFLINE_BASAL_ARC.md), integrado en #363 con 12/12
CI y 4036/40 pruebas aprobadas/omitidas, recupera 488/614 hipótesis
(A269/B97/C122). Las 488 admiten varias formas de puntuación cercana;
el modelo circular nominal posterior se descarta (A275/B97/C3 y fallo
3,1623>3 mm en control generado). No rescatar la oclusión de C.

La [observabilidad de altura](OFFLINE_BASAL_ARC.md#observabilidad-de-la-altura)
explica por qué una H nominal de suelo no identifica el plano de un borde
óptico. Dos completaciones centrales reproducen la misma H, una con
punto principal a media altura y otra con altura de cámara nominal de
990 mm. Son ejemplos, no cotas. Una corrección hipotética de altura
0..20 mm solo permite compatibilidad nominal con 80 mm en 53/496
conjuntos, frente a 18/496 sin corrección; no acredita el contacto.

Santiago reafirma diámetro de apoyo 80 mm, marcas 200 mm y franja 135 mm.
Altura lente–suelo aproximadamente 990–1000 mm, sin intervalo certificado;
altura de botella aproximada y perpendicularidad no garantizada.
El [recálculo](OFFLINE_BASAL_ARC.md#confirmación-del-fundador-y-recálculo-a-1000-mm-1712)
conserva 53/496 compatibilidades condicionales para z=0..20 mm; no rescata B/C.
El [ensayo multipunto](OFFLINE_BASAL_ARC.md#aclaración-posterior-y-ajuste-multipunto-dev-1712)
reduce RMSE retenido de 1,974 a 1,821 mm (23 marcas/vistas correlacionadas)
pero aumenta máximo de 3,589 a 3,657 mm. No se adopta; 500 cámaras
sintéticas y 48.000 puntos interiores de comprobación, driver/informe privados.
Aclaración posterior: altura botella 255 mm y apoyo al suelo confirmados
por fundador; cámara ~1 m y cuerpo del móvil ~30° sobre el suelo orientativos;
montado boca abajo, eje óptico ~60° al suelo si es normal al cuerpo
(corrección posterior de convención angular del fundador). El
[control de pose](OFFLINE_BASAL_ARC.md#altura-de-botella-confirmada-y-coherencia-de-pose-1712)
resuelve la familia H sin bisección y verifica 1000 cámaras generadas.
A h=1000 mm, H nominal ideal implica 73,57–73,65° de eje óptico;
la discrepancia condicional con ~60° es ~13,6°, no inferir pose física. La tapa a 255 mm ofrece otra referencia geométrica
condicional si su centro es observable y el eje vertical; no acredita apoyo.
Nueva medición fundador: lente inclinada–suelo 1000 mm, posible ±30 mm
orientativos; cuerpo ~20–23°. El [evaluador de inclinación](OFFLINE_BASAL_ARC.md#nueva-medición-y-evaluador-de-inclinación-1712)
obtiene ~16,5° de cuerpo a h1000 con H nominal ideal; sensibilidad de
39 reajustes y h970–1030 ~15,8–17,9°, descriptiva. Módulo offline sin
consumidor, 15 focales, 500 cámaras/1500 escalados; no fijar pose real.
El fundador mide después 16,5–17° de cuerpo con transportador (16,8°
orientativo). [Corroboración y transferencia analítica](OFFLINE_BASAL_ARC.md#corroboración-angular-externa-y-transferencia-analítica-1712): todas las ocho H
admiten h970–1030 y beta16,5–17 conjuntamente; máximos de anchura
nominal de altura en puntos sintéticos A/B/C multipunto 5,295/5,364/6,327
→2,523/2,497/2,990 mm. Extremos continuos en hasta cuatro evaluaciones;
25 focales, sin consumidor ni cota física. #364 integrada con CI12/12.
[#365](https://github.com/SantiagoMB7766/Sanvic/pull/365) y [#366](https://github.com/SantiagoMB7766/Sanvic/pull/366) integradas con CI 12/12: transferencia tapa-base condicionada y registro afín de marcas. La revisión manual de 21 PTS admite ocho ajustes de tapa bajo ambas H; no acredita el centro basal ni el apoyo. El registro afín reduce el máximo nominal de C de 1,336 a 0,488 mm, pero el contraste de bordes retenidos no mejora uniformemente: no adoptar como calibrador. En la evidencia monocular de 614 PTS, A ofrece un bracket nominal de ROI del eje de 1,208 s, B conserva 97/97 a izquierda y C conserva 118 pérdidas. [#367](https://github.com/SantiagoMB7766/Sanvic/pull/367) integrada con CI 12/12: 1399 cadenas, 7313 muestras, 29379 contrastes con oráculo y 43 brackets condicionados a margen adicional cero. Los 19 del eje son hipótesis correlacionadas, no eventos independientes. Los siete márgenes predeclarados son escenarios, no cotas. No se ha adoptado proveedor físico.

La [solicitud R3 REQ-S-T02-OBSERVABLE-INTERVAL-r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7817168920) distingue cruce por un punto material de cruce de huella apoyada. El acuerdo literal T01 ([taxonomía](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7560547486), [aceptación](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7568413217), [conformidad](https://github.com/SantiagoMB7766/Sanvic/issues/52#issuecomment-7568463894)) exige evidencia positiva continua del mismo objeto, no contiene una equivalencia punto/huella. Cotejar con Miguel antes de adoptar. Si se acepta una variante, predeclarar frontera, dominio de error, identidad y referencias antes de evaluar; si no, continuar proveedor de huella con cota, apoyo y continuidad corroboradas. No convertir valores nominales o correlación visual en certeza física.

MANDATO-S-T02-MONOCULAR17: no solicitar otra cámara, nuevas medidas o
capturas; reutilizar el expediente privado único, sin reextraer ni ajustar
umbrales por rutina. No hay acción pendiente del fundador. Mantener
TEST/V4/M2 cerrados y V4 histórico separado. Si falta evidencia admisible,
conservar abstención y 8/25 (32 %).

### Flujo directo de vídeo DEV — siguiente puerta

[#369](https://github.com/SantiagoMB7766/Sanvic/pull/369) integrada CI12/12,
consume intervalos y segmentos. El [flujo directo](OFFLINE_VISUAL_CROSSING_STREAM.md)
conecta originales, tracker, ROI y decisión en una pasada sin guardar trazas.
SHA-256 y 614/614 PTS/EOF coincidentes: A crossing, B no_crossing, C abstain
(118 pérdidas); los tres informes coinciden exactamente con el replay.
32 focales locales, pared acumulada 9,964 s. No es precisión poblacional
ni certificación física. El fundador reafirma el cruce positivo, referencia
DEV declarada; no pedir nuevas pruebas, medidas, grabaciones ni cámara.
Próxima puerta: cotejo de admisibilidad T01 en REQ-S-T02-OBSERVABLE-INTERVAL-r1,
no repetir experimentos sin delta. Corte anterior al acuerdo de T02. Mantener TEST/V4/M2.

## T02: vínculo y permiso son comprobaciones separadas

El expediente privado contiene el comando `verify_t02.py` y el cotejo
`T02_cotejo_20261216_r1.json`. Verifica hashes, cabeza/fuentes conservadas,
mapas del medio y correspondencia de la traza, sin inferencia ni evaluación.
El recibo de transferencia DEV declara expresamente que no concede evaluación.

El diseño [#348](https://github.com/SantiagoMB7766/Sanvic/pull/348)
`24586a97` tiene dos aceptaciones sobre la misma revisión. El intento conservado
precede al tipo Run de #325: no fabricar un Run nativo. Si aparece un recibo
auténtico posterior, cotejarlo; la vía acordada permite una admisión **actual**
de puntuaciones archivadas con procedencia reconstruida explícita.

La implementación [#350](https://github.com/SantiagoMB7766/Sanvic/pull/350)
`6baf8da15c1bc6a44c9f64713f5a99bc83c5fce8` incorpora #330 intacta como
dependencia. Solo añade adaptador, tests y guía separados. En Linux: 39/39
casos propios y 4016/17 pruebas aprobadas/omitidas de la composición, Ruff,
CLI12s y pip check correctos. No hay proveedor de autoridad real ni evaluación
del DEV real. Consultar CI y REQ-S-HISTORICAL-IMPL-r1 antes de continuar.

El cotejo independiente [6371033179](https://github.com/SantiagoMB7766/Sanvic/pull/350#pullrequestreview-6371033179)
detectó error aparente tras una publicación ya confirmada. Corregido en
`fc33ac09d738a69e1f2d06aac48196219a83ed2b`: la salida atómica confirma el acto;
una retirada posterior controla retención y acceso futuro. Se añadieron dos
regresiones; el [recotejo focal 6371204849](https://github.com/SantiagoMB7766/Sanvic/pull/350#pullrequestreview-6371204849)
aprobó 10/10 y los vectores propios de retirada/reintento. Las cifras
locales anteriores pertenecen al padre `6baf8da1`. #350 no está integrada:
la composición de dependencias #330 requiere cotejo R3 y sincronización.

Orden de reanudación:

1. Conservar el cotejo focal de #350 ya aprobado, y resolver la composición
   exacta de dependencias #330 con cotejo R3 y CI de base/head vigentes.
2. Proveedor efectivo que autentique emisor/inventario/fecha/enlace y consulte
   autoridad vigente; una copia de registro o un callback permisivo no bastan.
3. Admisión autenticada nueva y plan predeclarado con parámetros y procedencia
   de cortes adoptados. IoU1/2, hueco0 y cortes vacíos del borrador privado
   siguen siendo propuestas; no constituyen continuidad acreditada.
4. Concesión separada de la terna exacta tipo/admisión/Comparison. Solo después
   ejecutar el diagnóstico limitado, sin nueva extracción/inferencia y
   conservando los flags originales de evaluación/independencia en falso.

El expediente T02-V4 conserva r1 integridad, r2 borrador de enlace y r3
implementación/reanudación. Reutilizar esos cotejos; repetir solo ante un delta
pertinente. Las instrucciones y el código están en GitHub; localizadores,
documentos y recibos privados, en Drive común. TEST permanece cerrado.

**El evento sigue definido por T01.** Levantar/depositar V4 no equivale a cruce.
El vídeo de la botella necesita cota/calibración, huella de apoyo y continuidad
corroboradas independientemente. Las 33 abstenciones con calibración no
verificada no son negativos ni evidencia de que no hubo cruce. Buscar medidas
existentes aún no depositadas antes de proponer una escena nueva; las nuevas
grabaciones siguen sujetas al acuerdo y autorización aplicables.

## Criterios completos

La siguiente tabla resume el registro de main. Sus estados, pesos y criterios
no cambian por esta limpieza. Los cierres se acreditan contra el registro y las
condiciones de [T01](SANTIAGO.md#acuerdo-t01--dec-m-event-acceptance-r1-9-de-diciembre-de-2026).

| ID | Criterio | Estado | Siguiente evidencia |
| --- | --- | --- | --- |
| F01 | Adaptadores de los dos exports verificados | Integrado | Evidencia en el registro; conservar regresiones. |
| F02 | Lectores, exportación y evaluación matemática de cajas | Integrado | Evidencia en el registro; conservar regresiones. |
| F03 | Evaluación y comparación incremental por sesión | Integrado | Evidencia en el registro; conservar regresiones. |
| F04 | Cadencia acotada y base matemática temporal | Integrado | Evidencia en el registro; conservar regresiones. |
| F05 | Experimentos sintéticos reproducibles con costes y límites | Integrado | Evidencia en el registro; conservar regresiones. |
| C01 | Protocolo del corpus y controles estructurales probados | Integrado | Evidencia en el registro; conservar regresiones. |
| C02 | Medios autorizados y expediente de procedencia comprobado | Integrado | Evidencia en el registro; conservar regresiones. |
| C03 | Grupos, particiones reservadas y alineación con medios revisados | Pendiente | Miguel · manifiesto final, grupos reservados, exposición/acceso y referencias alineadas. |
| C04 | Anotaciones representativas y control de calidad completados | Pendiente | Miguel · representatividad, control aplicable y discrepancias o incertidumbre documentadas. |
| C05 | Auditoría final aplicada al corpus y cierre de #50 | Pendiente | Miguel · auditoría final cuando C03 y referencias definitivas estén acreditadas. |
| M01 | Comparación de objetos sobre corpus real, mismos frames/admisiones | Pendiente | Comparar candidatos compatibles con mismos frames, admisiones y referencia final. |
| M02 | Negativos y condiciones difíciles con incertidumbre agrupada | Pendiente | Negativos y condiciones difíciles con soporte y análisis por grupos. |
| M03 | Modelo y punto operativo justificados en test reservado | Pendiente | Congelar candidato/punto operativo; autorización TEST separada antes de consultar scores. |
| T01 | Evento, taxonomía y criterios medibles acordados | Integrado | Evidencia en el registro; conservar regresiones. |
| T02 | Componente temporal del evento con errores e incertidumbre | Integrado | Núcleo temporal con entradas externas. Conservar abstención y regresiones. Validación independiente en T03 y T04. |
| T03 | Validación temporal independiente con omisiones y falsos avisos | Pendiente | Referencias independientes y exposición suficiente; contar omisiones, FP y retardo. |
| T04 | Abstención o calibración evaluadas con criterios predeclarados | Pendiente | Evaluar abstención/calibración con protocolo predeclarado y sin ajuste TEST. |
| O01 | Referencia de coste sobre datos/hardware representativos | Integrado | [Archivo Mac CPU, lector y commit](ARCHIVE_COST.md). |
| O02 | Optimización neuronal comparada sin pérdida inaceptable de calidad | Integrado | [Postproceso exacto en Mac, misma cobertura](DETECTORES.md). |
| O03 | Estabilidad prolongada y portabilidad del motor IA validadas | Integrado | [Archivo CPU protegido en M3, Linux y Windows](O03.md#resultados-del-archivo). |
| I01 | Salidas IA y ejemplos conformes al contrato compartido aprobado | Integrado | [#446: entrega visual real](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones) y contraste íntegro; preservar ejemplos y abstenciones. |
| I02 | Contribución IA a integración extremo a extremo comprobada | Pendiente | Recorrido físico completo con evidencia independiente; replay generado no lo sustituye. |
| I03 | Aceptación de IA en piloto autorizado y límites documentados | Pendiente | Piloto expresamente autorizado con límites de uso y aceptación documentados. |
| R01 | Model cards y trazabilidad de modelos/datos/evaluaciones finales | Pendiente | Model cards finales ligadas a datos, versión, evaluación y límites. |
| R02 | Regresiones, actualización, retirada y degradación verificadas | Integrado | [Matriz v3 y primera entrega de archivo en destino](R02_WINDOWS.md#cierre-en-mac-cpu). |

## Custodia y cierre de un lote

Drive común es la ubicación de referencia para originales, cierres, sellos,
fixtures, resultados e instrucciones de reanudación. Accesos comprobados en este
lote: Santiago propietario y Miguel escritor. No pedir aprobación personal
cruzada para tareas autorizadas; mantener finalidad, exposición y controles R3.

Organizar por frente/versión y comprobar copia existente antes de subir.
Conservar originales, autoría y archivos sellados; enlazar las copias canónicas.
Los localizadores y hashes privados permanecen en Drive. En GitHub dejar el
identificador del expediente y una referencia al relevo permitido, no sus datos.

Antes de escribir en una rama o expediente compartido, comprobar reserva.
Al cerrar: SHA exacto, pruebas/resultados/omisiones, referencia al expediente,
bloqueo comprobable, responsable siguiente y reserva liberada. No declarar
terminado un trabajo cuyo único ejemplar útil quede en el entorno temporal.

## Mantenimiento y límites

El lote revisa estructuralmente los 710 archivos y 226 Markdown del árbol base;
no equivale a certificar semánticamente cada línea de todos los experimentos.
No se encontraron copias exactas ni dependencias generadas versionadas en ese
inventario. Tras la limpieza, 227 Markdown y 344 destinos relativos fuera de
bloques de código, sin archivos de destino ausentes. No se verifican URLs
externas ni todas las anclas. Se compactan las entradas de continuidad y se conservan los cortes
anteriores mediante enlaces permanentes de Git. No borrar contratos, pruebas o
evidencias porque tengan fecha antigua.

Las mediciones matemáticas/de recursos conservan su dominio: tiempos enteros,
soporte por grupos, omisiones y desconocidos. No afirmar mejora de CPU/RSS,
energía o calidad sin comparar la misma entrada y host con un protocolo fijo.
