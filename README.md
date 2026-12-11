# Sanvic

Prototipo de visión artificial local para investigar acontecimientos observables en vídeo. Proyecto empresarial y base de investigación del TFG de Matemáticas e Ingeniería de Software.

## Estado actual — 11 de diciembre de 2026

Sanvic procesa vídeo local, identifica cambios visuales, los agrupa en episodios temporales y puede ejecutar un detector neuronal de objetos. La red es opcional: requiere un modelo local aprobado y no se descarga nada durante la ejecución.

Corte comprobado sobre `c208987` (11 de diciembre). [#222](https://github.com/SantiagoMB7766/Sanvic/pull/222), [#229](https://github.com/SantiagoMB7766/Sanvic/pull/229) y [#228](https://github.com/SantiagoMB7766/Sanvic/pull/228) integradas: restauración de copia, demo local vacía y exclusión de medios privados con extensiones de cualquier caja.

**Prioridad: primera demostración de un cruce físico ([#48](https://github.com/SantiagoMB7766/Sanvic/issues/48)).** [#230](https://github.com/SantiagoMB7766/Sanvic/pull/230) aporta un productor experimental exclusivamente sintético; [revisión independiente de Miguel](https://github.com/SantiagoMB7766/Sanvic/pull/230#issuecomment-7617934791): 134 pruebas focales y 10 sondas propias aprobadas sobre `f2be722`. Integrada en `c208987` con los tres blobs revisados intactos.  [#231](https://github.com/SantiagoMB7766/Sanvic/pull/231) demuestra geometría generada → adaptador v1 → API local → SQLite → consola: A 201 y revisión, B/C sin alta y D 200 tras reinicio con identidad y revisión conservadas (resultados de Miguel, rerun solicitado por Santiago 10/10 E2E y aceptación posterior de Miguel; árbol de `10f553e` idéntico y 12/12 controles, autorización de merge pendiente). #230 está integrada; #231 sigue candidata, sin validación física.

La [enmienda experimental r2](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7617914905) acepta un tramo autorizado de 33 observaciones consecutivas, con resolución conservadora 43.333.334 ns, hueco máximo 80 ms, ventana de cruce 2 s y margen .08, sin extrapolación. Pendientes: completar referencia independiente de ocupación/contacto y continuidad, ratificar geometría/escala física y medir el productor completo en el host previsto (RSS pico ≤512 MiB y cierre ≤2 s tras retorno nativo). No activar vídeo ni POST físico hasta satisfacer condiciones y cotejo R3. No solicitar repetir las grabaciones existentes por defecto.

**Actualización de integración y eficiencia:** `c208987` incorpora #230; #231 sincronizada a `10f553e`, árbol idéntico al candidato cotejado, 12/12 y aceptación previa de equivalencia de Miguel; autorización de merge pendiente. #233 y #235 continúan candidatas. [#235](https://github.com/SantiagoMB7766/Sanvic/pull/235) (`73f0acf`) optimiza componentes conexos sobre el rectángulo de todos los píxeles de máscara, con paridad exacta en 250 casos y los 33 fotogramas; medianas base→candidato p50 5,440→1,944 ms (−64,27 %), CPU −22,66 %, pared −53,06 %, RSS −1,39 %. 55 focales locales y compileall; cotejo manual separado del algoritmo 30/30 determinadas, 3 desconocidas, cero omisiones/discrepancias, bracket de imagen consistente. No prueba ciega, física ni host previsto; no activar eventos. Se conserva referencia en expediente privado sin duplicar medios. Ver PR y memorias vivas; no nuevos criterios.

**Actualización del bloque físico:** el fundador confirma que la botella permaneció apoyada en el suelo durante todo el desplazamiento. Revisión visual directa de los 33 fotogramas y [#233](https://github.com/SantiagoMB7766/Sanvic/pull/233) (12/12) respaldan la preparación geométrica; [#235](https://github.com/SantiagoMB7766/Sanvic/pull/235) añade replay offline acotado, 14 nuevas pruebas focales y 19 previas, tres pasadas de 33/33 PTS, 32/32 hipótesis adyacentes, bracket de imagen de 416,666666 ms, mediana 4,906 ms por frame entre pasadas, RSS máximo 137,633 MiB y release máximo 0,859 ms en Linux de desarrollo. No evento, POST, referencia física independiente completa ni presupuesto de host objetivo acreditado. Superficie real suelo: ratificar adecuación al perfil previo antes de activar. El apoyo declarado no es una predicción. #235 apilada en #233, pendiente cotejo R3 y controles; no cambiar criterios. Reparto DEC-S-AI-OWNERSHIP r1 aceptado bilateralmente; [#234](https://github.com/SantiagoMB7766/Sanvic/pull/234) laboratorio semántico Miguel independiente, no runtime, actualización normativa futura conjunta.

**Antecedentes de mantenimiento (9 de diciembre):** El mantenimiento de [#161](https://github.com/SantiagoMB7766/Sanvic/pull/161), [#162](https://github.com/SantiagoMB7766/Sanvic/pull/162) y [#163](https://github.com/SantiagoMB7766/Sanvic/pull/163) está integrado: evaluación espacial/temporal, ranking estable, reducción de intermediarios en preprocesado, mediana de iluminación y validación numérica de detectores. Cada PR superó sus 12 controles antes de integrarse; los [experimentos 040](docs/EXPERIMENTO_040.md) y [041](docs/EXPERIMENTO_041.md) documentan ensayos aislados, no latencia física ni eficacia real. La evaluación representativa sigue pendiente.

La PR [#165](https://github.com/SantiagoMB7766/Sanvic/pull/165) integra el [perfil de latencia 042](docs/EXPERIMENTO_042.md). El [experimento 043](docs/EXPERIMENTO_043.md) compara 1/2/4 hilos en nueve procesos YOLOX sobre STOP sintético: dos hilos reducen p50 inferidos 46,17 % con CPU +8,05 %, cuatro reducen 58,34 % con CPU +71,39 %. El cotejo adicional de dos escenas sintéticas conserva exactamente cajas, clases, scores e índices de inferencia; falta validación representativa y física. Se mantiene un hilo por defecto.

**Continuidad del equipo:** consultar el [estado de Santiago](docs/SANTIAGO.md), el [roadmap](docs/ROADMAP.md) y las dos [memorias vivas de coordinación](READMEAI.md). La rama `coordination/ai` es independiente de `main`; no se fusiona ni se elimina por el aviso «Compare & pull request».

Detectar un objeto no permite concluir que se ha producido un hurto, una agresión o un accidente. Todavía no hay clasificador de incidentes ni validación para vigilancia operativa.

| Área | Implementado |
| --- | --- |
| Vídeo | Escenas sintéticas, webcam y archivos locales con liberación de captura, timestamps del backend cuando son utilizables y diagnóstico de fin de lectura. |
| Motor ligero | Cambios entre fotogramas, muestreo adaptativo y preprocesado dentro de 320 × 320 por defecto. Compensación global de luz y reset por hueco opcionales. |
| Datos retenidos | Búfer JPEG con límites de edad, bytes e ítems; colas acotadas de metadatos de episodios y objetos. |
| Objetos | Adaptadores CPU OpenCV DNN para exports concretos YOLOX-S y NanoDet FP32 opt-in; tamaño y SHA-256 verificados antes del parser. Cajas, clase y score, sin identidades. |
| Inferencia selectiva | Por defecto sobre frames seleccionados, con máximo independiente de 1 inferencia/s. Ráfaga opcional con créditos compartidos, pico y enfriamiento; se solicita un hilo a OpenCV por defecto. |
| Episodios | Quietud, corte por huecos de captura y cierre en el último fotograma observado. |
| Alertas sintéticas | Cola Python acotada con deduplicación, confirmación o descarte manual y auditoría en memoria. [Ejemplo, límites y contrato](docs/decisions/0019-synthetic-alerts.md). |
| Backend sintético | API local v1 con revisión autorizada, SQLite, auditoría persistente y retención verificable. [Arranque, OpenAPI y ejemplos](docs/BACKEND.md). |
| Consola sintética | Interfaz local para consulta, revisión manual y auditoría con datos exclusivamente sintéticos. [Demostración y capturas](docs/FRONTEND.md). |
| Operación local | [Demostración unificada](docs/UNIFIED_DEMO.md) de la consola sintética, con arranque de una copia SQLite restaurada y cotejo HTTP; [manual de instalación, servicios y diagnóstico](docs/LOCAL_OPS.md). |
| Presencia anotada | Evaluador temporal incremental con cobertura, primera observación y censura; barrido de fase/duración/fondo y contraste neuronal acotado. |
| Matemáticas | IoU temporal y espacial; emparejamiento de cardinalidad máxima; métricas por evento y evaluación incremental de objetos por clase y sesión (precisión, recall y F1 micro). |
| Calidad | Benchmark aislado y medición de carga concurrente sobre bases desechables; instalación con versiones y hashes fijados; pytest, Ruff y pip-audit estricto. CI en Linux 3.11/3.12 y configuración de comprobación macOS 3.12. |

**Avance de Santiago: 32 % (8/25 criterios), 0 puntos preparados y 68 pendientes.** El registro [santiago-mvp-v1](docs/SANTIAGO_PROGRESS.json) incorpora el acuerdo T01 ([#197](https://github.com/SantiagoMB7766/Sanvic/pull/197)). Este indicador mide entregables de IA del MVP acotado, no precisión ni avance global. El [primer corpus público](docs/PUBLIC_CORPUS_001.md) acredita C02. Los experimentos de asociación y cruce offline no completan T02. Siguen pendientes referencias revisadas, particiones reservadas, amplitud de contextos y validación temporal e integración con un productor (#48, #50–#52).

El backend y la consola operan con eventos sintéticos. La línea de infraestructura incluye [artefactos locales](docs/LOCAL_ARTIFACT.md), [inventario de distribución](docs/DISTRIBUTION_INVENTORY.md), [estabilidad prolongada](docs/LOCAL_STABILITY_3600.md) y el [perfil de contrato congelable](docs/MVP_CONTRACT_FREEZE.md); no equivalen a un piloto real ni a aprobación de todos los contratos. El [laboratorio de copias cifradas](docs/AGE_BACKUP_LAB.md) es opt-in y no cifra la base activa.

El [ensayo sintético de 24 h](docs/LOCAL_SOAK.md#ensayo-de-24-horas--10-de-diciembre-de-2026) terminó con SQLite íntegra y errores de autenticación; la caducidad y la diferencia entre relojes se reproducen con pruebas aceleradas. La siguiente integración se prepara con fixtures sintéticos y los contratos vigentes; las mediciones de reloj, huecos y presupuesto de historial por perfil siguen pendientes.

## Instalación y prueba básica

Para instalar el backend y la consola sintética juntos en macOS o Linux, consulta la [guía de operación local](docs/LOCAL_OPS.md). Los comandos siguientes siguen disponibles para probar el motor por separado.

Windows PowerShell, Python 3.12:

```powershell
git clone https://github.com/SantiagoMB7766/Sanvic.git
cd Sanvic
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e ".[test,quality,backend]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m sanvic.cli --seconds 12
```

Linux/macOS (Python 3.12):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q
.venv/bin/python -m sanvic.cli --seconds 12
```

La instalación y la auditoría necesitan red; el procesamiento funciona localmente sin pesos para la prueba básica. El lock de desarrollo incluye el motor, las herramientas de pruebas/seguridad y el extra `backend` para probar la API local. Para regenerarlo desde `pyproject.toml` con uv 0.13.13:

```bash
uv pip compile pyproject.toml --python-version 3.10 --extra test --extra quality --extra backend \
  --universal --generate-hashes --no-emit-index-url -o requirements-dev.lock
```

Actualizar versiones de forma deliberada, revisar cambios de marcadores y repetir instalación/auditoría en la matriz. uv solo se necesita para regenerar el lock. La instalación requiere wheels compatibles con la plataforma.

[Demo webcam con contornos en Windows y Ubuntu/WSL](docs/WEBCAM_DEMO.md): lanzadores CMD, PowerShell y Bash para el checkout actual; `Prepare-Webcam.cmd` prepara Windows y `Run-Webcam.cmd` abre la cámara. Perfil visual equilibrado por defecto (hasta dos contornos, personas prioritarias a 96 px y otros objetos a 64 px); `--fast` recupera el rápido, `--detail` el estándar y `--boxes` solo cajas. Modelo local explícito y sin descargas al ejecutar. En WSL sin cámara Linux se puede invocar el Python de un checkout Windows.

Webcam, solo en un espacio autorizado:

```powershell
.\.venv\Scripts\python.exe -m sanvic.cli --source webcam --preview --seconds 60
```

[Cajas de vista previa](docs/PREVIEW.md): última inferencia visible hasta 1,5 s con edad y borrado ante resultado vacío; no aumenta inferencias ni modifica exports. `--preview-hold-seconds 0` desactiva la retención gráfica. Modo visual experimental opt-in `--preview-contours` (aproximación de primer plano, no máscara neuronal), con límites y fallback a cajas. Los contornos retenidos se identifican como previos, en gris, sin nueva segmentación.

Q cierra la vista previa. Las escenas sintéticas y los archivos se procesan offline; sus FPS de throughput no representan reproducción en tiempo real ni capacidad multicámara.

La CLI informa de tiempo de lectura, procesamiento por frame, RSS de proceso donde está disponible y señales de posible truncamiento. Consultar [captura y recursos](docs/decisions/0014-core-stabilization.md) para interpretar `capture.termination`, timestamps estimados y métricas.

La [captura supervisada experimental](docs/decisions/0017-supervised-capture.md) se activa desde Python con `open_source(..., supervision=CaptureOptions())` para fuentes sintéticas y archivos locales. La CLI mantiene su comportamiento predeterminado.

Para preparar la evaluación con corpus autorizado, consultar el [protocolo](docs/CORPUS_PROTOCOL.md) y el [recuento de soporte por grupo](docs/CORPUS_GROUP_SUPPORT.md), que no trata referencias ausentes como negativos.

## Activar objetos

YOLOX-S ocupa 35.858.002 bytes y sigue siendo el contrato por defecto al proporcionar un modelo. NanoDet FP32 ocupa 3.800.954 bytes y se selecciona con `--detector nanodet --model models/public/nanodet_m.onnx`; exige OpenCV >=4.10. La descarga es explícita y opcional; el programa nunca la inicia. Instrucciones, hashes, licencias y contratos en [DETECTORES.md](docs/DETECTORES.md) y [NANODET.md](docs/NANODET.md). [Experimento 030](docs/EXPERIMENTO_030.md): selección NanoDet por nivel sin concatenar matrices completas, con equivalencia aislada y reducción del pico trazado.

Una vez proporcionado el archivo:

```powershell
.\.venv\Scripts\python.exe -m sanvic.cli --source synthetic_stop_sign --model models/public/yolox_s.onnx --seconds 12 --preview
```

La demo dibuja una señal STOP sin fotografías de personas. El modelo real ha reconocido esa señal en la comprobación local. Esto verifica la integración, no la precisión en un comercio.

`--detection-fps` regula la frecuencia neuronal independientemente de los FPS del búfer. `--max-detections` limita los objetos por fotograma y `--max-object-frames` los fotogramas inferidos retenidos en el informe. Los scores no están calibrados como probabilidades de incidentes. La vista previa puede conservar temporalmente las últimas cajas, con su edad visible; los informes y exports siguen recogiendo solo inferencias efectivas.

`--detection-burst` habilita experimentalmente una ventana de 0.4 s al inicio de cambio visual: base 1 FPS, pico 5 FPS, dos créditos compartidos repuestos a la frecuencia base y enfriamiento de 2 s. Requiere modelo y base <=5 FPS. Puede inferir en un frame no elegido para JPEG; no garantiza imagen almacenada de cada detección extra. `inference_policy` registra parámetros/contadores. Se mantiene desactivada por defecto; detalles en [DETECTORES.md](docs/DETECTORES.md).

`--compensate-lighting` resta un desplazamiento global de brillo al calcular cambio visual, con mediana de hasta 1024 puntos; no modifica la imagen que recibe la red. `--motion-max-gap 1` reinicia comparación/actividad y corta episodios/ráfaga ante saltos de más de 1 s. Son opciones explícitas: la compensación puede cancelar cambios dominantes de primer plano y añade CPU ligera. Contratos y mediciones en [ILUMINACION_VALIDACION.md](docs/ILUMINACION_VALIDACION.md).

El JSON conserva las métricas del motor y añade `object_detection`, configuración, versiones, tiempos y contadores de truncamiento. No incluye imágenes, rutas de la fuente ni identidades. Detectar la misma señal en dos fotogramas cuenta como dos detecciones, no como dos objetos distintos.

`--report reports/metrics-01.json` guarda métricas en una ruta nueva; crear antes `reports/`. La CLI y el benchmark rechazan archivos existentes antes de procesar, y publican resultados completos sin reemplazarlos. Si ya hay un perfil `tracemalloc` activo, se conserva y el campo `python_trace_scope=caller_trace` indica que el pico corresponde a ese perfil, no a una medición aislada de esta llamada. La memoria nativa sigue fuera de esa medida.

## Evaluación con anotaciones

Antes de inferir sobre un corpus externo local, usar `python -m sanvic.corpus_audit` para validar manifiesto, grupos, huellas declaradas y cobertura por clase/partición. El [formato y procedimiento](docs/CORPUS.md) indican cómo reproducir un ejemplo solo con datos sintéticos.

El [formato JSONL](docs/ANOTACIONES.md) alinea sesión/fotograma, valida archivos completos y cuenta anotaciones sin inferencia como omisiones. Ejemplo sin pesos:

```powershell
.\.venv\Scripts\python.exe -m sanvic.evaluate_objects --annotations examples/objects/reference.jsonl --predictions examples/objects/predictions.jsonl
```

`--objects-jsonl reports/inferences.jsonl --session-id scene01` permite exportar todas las inferencias al ejecutar con `--model`, incluso si la cola de presentación se trunca. Estas salidas requieren rutas nuevas. Los resultados son por fotograma anotado, no recall de acontecimientos.

Para obtener también un JSONL por sesión, añadir `--sessions-report reports/sessions.jsonl --partition test` al comando de evaluación. Crear previamente `reports/`. La partición (`train`, `validation` o `test`) es una declaración del responsable del corpus; no comprueba por sí sola que las sesiones de ajuste y test sean distintas. El informe conserva cobertura y omisiones, no acumula sesiones en memoria y solo se publica tras validar las entradas completas.

Dos informes completos se comparan con `python -m sanvic.compare_objects --baseline reports/base.jsonl --candidate reports/candidate.jsonl`. Exige las mismas anotaciones, partición, umbrales y sesiones; valida conteos, cobertura y cierre antes de devolver diferencias candidato−base. `--sessions-report reports/deltas.jsonl` añade diferencias por sesión sin acumularlas en memoria. Comandos y límites en [COMPARACION_OBJETOS.md](docs/COMPARACION_OBJETOS.md). La [revisión 022](docs/EXPERIMENTO_022.md) corrige IoU en geometría de escala extrema y evita construir deltas por sesión cuando solo se solicita el resumen global, con validación completa conservada.

El barrido se ejecuta con `python -m sanvic.presence_experiment --output-dir reports/presence-run`; crear antes `reports/` y elegir un directorio nuevo. No carga una red salvo que se indique `--model`. Separa oportunidades por admisión y detecciones emparejadas, conserva todos los omitidos y limita el contraste neuronal a un subconjunto fijado previamente. Comandos, salidas y métricas en [PRESENCIA.md](docs/PRESENCIA.md).

## Qué se ha comprobado y qué falta

- Evaluador por clase, alineación JSONL, exportación, informes por sesión y comparador verificados con datos matemáticos, archivos corruptos/incompletos y errores de cobertura. Probados 10.000 frames, 10.000 sesiones y dos informes de 10.000 sesiones sin historial retenido; el límite de `tracemalloc` comprueba asignaciones Python, no RSS. La integración con modelos reales conserva las omisiones por muestreo; sus dos pruebas opt-in se omiten si no se proporcionan los archivos.
- Carga e inferencia real CPU de ambos modelos; YOLOX-S con demo STOP positiva y rectángulo sin detecciones al umbral utilizado. CI omite expresamente las dos pruebas neuronales cuando no se han proporcionado sus archivos.
- [Estabilización del núcleo](docs/decisions/0014-core-stabilization.md): 745 pruebas locales con ambos ONNX, repetidas en Python 3.11 y 3.12 en Apple Silicon. Se comprobaron un MKV VFR sintético, un MP4 completo y variantes truncadas.
- Comparación del presupuesto neuronal sobre la misma escena sintética; condiciones, resultados y límites en [Experimento 002](docs/EXPERIMENTO_002.md).
- Ensayo de 1 frente a 5 FPS máximos sobre cuatro variantes de un dibujo anotadas por geometría, tres repeticiones: 4 frente a 14 TP por frame; CPU mediana 3.9562 frente a 10.7760 s para los mismos 200 frames. La aparición de 0.2 s se omitió a 1 FPS y se detectó en un frame a 5 FPS. Son resultados de esas escenas correlacionadas, sin estimar precisión real ni energía; [Experimento 003](docs/EXPERIMENTO_003.md) conserva método y datos.
- Checks obligatorios de Python 3.11 y 3.12 con pytest, CLI, Ruff y auditoría. [SECURITY.md](SECURITY.md) distingue controles verificados y pendientes.
- [Revisión transversal 001](docs/REVISION_001.md): corregidas sobrescrituras de informes, publicación prematura, interferencia con el perfil de memoria externo, desbordamientos de métricas temporales y redondeo de clips cortos. El evaluador de cajas filtra antes de ordenar: CPU mediana aproximadamente 11–13 % menor en los dos casos dispersos artificiales medidos; el caso denso no mejoró. No es una medida de inferencia neuronal ni energía.
- [Experimento 005](docs/EXPERIMENTO_005.md): ráfaga opcional implementada y ensayada con tres repeticiones de los tres modos. Captó la aparición breve con 10 inferencias y CPU mediana 4.5849 s por corpus, frente a 25 inferencias/10.7379 s a 5 FPS; tuvo menor recall global por frame (6 frente a 14 TP). Las variantes de un dibujo no estiman precisión real ni energía. Las predicciones de los modos fijos coinciden con las del ensayo previo.
- [Revisión transversal 002](docs/REVISION_002.md): fuentes/destinos inválidos se rechazan antes del modelo; el cierre de preview libera el perfil de memoria propio y conserva el fallo inicial. Corregidos manifests ilegibles y un frame perdido por redondeo en duraciones sintéticas. El evaluador evita grafos sin predicciones: CPU mediana aproximadamente 80 % menor en el caso artificial medido de 500 cajas, con todos los FN conservados; no es una mejora de inferencia ni energía. Exports reales de señal breve a 5 FPS y desplazada con ráfaga coinciden con el ensayo anterior.
- [Experimento 007](docs/EXPERIMENTO_007.md): barrido de 200 variantes/20.000 frames implementado. Base/5 FPS/ráfaga admitieron frames dentro de 81/170/139 presencias; la ráfaga pierde ventaja con fondo parpadeante. Contraste de ocho casos predeclarados: 143 forwards únicos, presencias detectadas 4/8, 8/8 y 6/8; métricas espaciales reconstruidas desde JSONL y verificadas. No se adopta una política nueva ni se estima precisión real a partir del dibujo.
- [Experimento 008](docs/EXPERIMENTO_008.md): corpus de 30 casos con grupos validation/test disjuntos, negativos, distractores, repeticiones y huecos; se rechazan duplicados exactos renombrados. Compensación opcional: JPEG 954→690, CPU ligera mediana 0.819→0.889 s (+8.6 %), tres repeticiones. Contraste de seis casos: 155 forwards únicos; ráfaga detecta 1/6→3/6 tramos, 5 FPS conserva 6/6 con menos admisiones. Se declaran costes, censura y dependencia del dibujo; defaults conservados. Corregido además el manifest mutable del lector de informes.

- [Experimento 009](docs/EXPERIMENTO_009.md): NanoDet local verificado y comparación de modelos en seis procesos aislados, tres repeticiones por red, 900 frames anotados por proceso, entradas/admisiones idénticas y exports reevaluados. CPU mediana de inferencia 60.180→10.152 s; RSS pico 325.15→94.91 MiB. A score0.4, YOLOX obtiene11 TP/55 FN y observa9/9 presencias; NanoDet0 TP/66 FN y0/9, sin cajas emitidas. El menor coste no justifica sustituir el modelo por defecto. Son resultados descriptivos de dibujos relacionados, sin precisión real ni medida de energía.

Falta medir precisión/recall de objetos sobre un conjunto representativo anotado, más allá de dibujos sintéticos, calidad semántica de incidentes, energía y rendimiento en el ordenador del usuario. La memoria nativa de la red y del decodificador no está limitada por el búfer JPEG ni medida por `tracemalloc`; el ensayo009 sí registra RSS de procesos completos aislados. Reducir la frecuencia neuronal puede omitir eventos rápidos; ese compromiso todavía debe evaluarse en escenas representativas.

## Continuidad de la línea de Santiago

Preparación offline: [extracción y catálogo](docs/FRAME_EXTRACTION.md), [selección de candidatos de Open Images](docs/LEARNING_DATA.md), [prototipos de objetos](docs/OBJECT_PROTOTYPES.md) y [optimización de ranking YOLOX](docs/EXPERIMENTO_016.md). También se incluye [regresión temporal escalar incremental](docs/EXPERIMENTO_017.md), con estado constante, horizonte acotado y abstención por residuos; los cambios de dirección no observados pueden empeorar la predicción. La [revisión numérica 019](docs/EXPERIMENTO_019.md) corrige residuos que se redondeaban a cero y comprueba el recorrido extracción/CVAT/auditoría sin convertir huecos en negativos. Herramientas offline experimentales, sin nuevos pesos. Ya se ha preparado un [corpus público exploratorio de 16 fotos](docs/PUBLIC_CORPUS_001.md), todavía sin referencias finales; no existe evaluación representativa. No cambian los defaults ni validan incidentes. No hay reconocimiento de vocabulario abierto conectado al motor. La [revisión 021](docs/EXPERIMENTO_021.md) corrige el desbordamiento del tamaño de lectura en la preparación de imágenes y mide las asignaciones Python del helper aislado; no cambia el modelo ni sus resultados.

[Alcance y estado de IA](docs/SANTIAGO.md) · [25 criterios](docs/SANTIAGO_PROGRESS.json) · [protocolo del corpus](docs/CORPUS_PROTOCOL.md). El [verificador explícito de bytes](docs/CORPUS_MEDIA.md) contrasta archivos locales con el manifiesto con presupuestos y búfer de 1 MiB; `python -m sanvic.corpus_preflight` comprueba mínimos estructurales. El [importador CVAT](docs/CVAT_IMPORT.md) conserva huecos y exige mapeo de clases y confirmación de revisión. El importador rechaza metadatos críticos ambiguos y contenido fuera de su perfil. Para colecciones, `--provenance` coteja dimensiones declaradas con la preparación, sin acreditar alineación visual. No certifican derechos, alineación ni representatividad. La [revisión 026](docs/EXPERIMENTO_026.md) reduce el pico Python de lectura/hash/parseo aislados al liberar el XML original antes de construir el árbol. El [cotejo de revisiones humanas](docs/REVIEW_AGREEMENT.md) separa cajas discrepantes y filas no revisadas; no genera verdad de referencia. [Experimento 027](docs/EXPERIMENTO_027.md): atajo de evaluación para cajas iguales, con conteos conservados y coste aislado medido.

Optimización matemática: [IoU espacial](docs/EXPERIMENTO_012.md), [NMS por clase](docs/EXPERIMENTO_013.md) y [matching determinista](docs/EXPERIMENTO_014.md). Las comparaciones conservan resultados en sus controles sintéticos; no acreditan precisión ni ahorro energético real. Los modelos y umbrales permanecen iguales.

## Siguiente paso y autoinstrucciones de continuidad

El objetivo inmediato es la primera demo física de #48; no repetir validaciones ya acreditadas ni abrir líneas secundarias. Las prioridades generales de corpus, comparación neuronal y test reservado se conservan en [el roadmap](docs/ROADMAP.md), pero no sustituyen ese bloque.

1. Consultar main, PR, ramas e issues actuales; leer [AGENTS.md](AGENTS.md), ambas [memorias vivas](READMEAI.md) desde un mismo SHA remoto y [el protocolo de colaboración](docs/COLABORACION.md). Reservar las rutas precisas, respetar el reparto y el nivel R3.
2. #230 integrada; #231 sincronizada, cotejo R3 favorable limitado al arnés sintético y CI vigente. Integrar solo con autorización aplicable. Verificar bases/controles de #233/#235 y conciliar documentación tras integración.
3. Conservar la confirmación de apoyo del fundador y completar referencia independiente de ocupación/contacto y continuidad; ratificar geometría y escala física antes de activar. Aprovechar #233/#235 sin convertir hipótesis de imagen en evidencia física. Desarrollar el productor físico experimental dentro del perfil r2, distinguir observación, hueco, abstención y error, y mantener la evidencia física separada del replay sintético v1.
4. Medir RSS, tiempos, cobertura y cierre en el host previsto; conservar omisiones, no fabricar continuidad ni atribuir intenciones. No activar vídeo/POST físico antes de los controles y acuerdo correspondientes. Ningún nuevo criterio se cierra con geometría sintética.
5. Ejecutar pytest, CLI, Ruff y auditoría según SECURITY.md, con pesos locales explícitos cuando proceda. Registrar pruebas omitidas o bloqueadas. Abrir PR, comprobar diff, CI/base y autorización, verificar el estado integrado y actualizar memorias y registro de progreso sin alterar criterios.

El [backend local](docs/BACKEND.md), la [consola](docs/FRONTEND.md) y el [adaptador sintético](docs/decisions/0033-synthetic-adapter-contract-proposal.md#ejecución-local) ya permiten revisar fixtures explícitos. El [contrato temporal](docs/decisions/0034-real-producer-temporal-contract.md) conserva su alcance; los criterios operativos de [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48), cerrada administrativamente, siguen abiertos hasta la evidencia correspondiente. RTSP/ONVIF, multicámara y piloto permanecen en el roadmap.

## Código y documentación

Para organizar el desarrollo en paralelo: [equipo y responsabilidades aprobadas](docs/TEAM.md) · [arquitectura lógica](docs/ARCHITECTURE.md) · [contratos y estado de aprobación](docs/INTERFACES.md) · [flujo de desarrollo](docs/DEVELOPMENT_WORKFLOW.md). La [auditoría inicial de captura](docs/CAPTURE_RESILIENCE_AUDIT.md) conserva la referencia histórica de #49.

`sanvic/sources.py` gestiona las fuentes; `engine.py` y `buffer.py`, el motor ligero; `detection.py`, YOLOX y metadatos de objetos; `nanodet.py`, el segundo contrato de red; `model_comparison.py`, comparación aislada y verificación de exports; `cadence.py`, la ráfaga acotada; `episodes.py`, los episodios; `evaluation.py`, las métricas temporales; `presence.py`, presencia anotada; `scenarios.py` y `presence_experiment.py`, el barrido temporal; `validation_scenarios.py` y `validation_experiment.py`, grupos/controles/compensación; `object_evaluation.py`, las métricas de objetos; `object_dataset.py` y `evaluate_objects.py`, JSONL y alineación incremental; `session_reports.py` y `compare_objects.py`, validación y comparación de informes; `benchmark.py` y `cadence_experiment.py`, los ensayos. `tests/` contiene las regresiones.

[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Detector](docs/DETECTORES.md) · [Episodios](docs/EPISODIOS.md) · [Evaluación](docs/EVALUACION.md) · [Benchmark](docs/BENCHMARK.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Experimento 002](docs/EXPERIMENTO_002.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md) · [Terceros](THIRD_PARTY_NOTICES.md).

## Privacidad y propiedad intelectual

No publicar grabaciones de personas, credenciales, URL privadas, datos personales ni pesos privados. No implementar identificación biométrica, historiales personales entre cámaras o puntuaciones individuales de peligrosidad. Las futuras incidencias exigirán revisión humana. Los pesos públicos no se incluyen en el repositorio. La licencia del código propio de Sanvic sigue pendiente de acuerdo de socios; la de sus componentes externos no sustituye ese acuerdo.
