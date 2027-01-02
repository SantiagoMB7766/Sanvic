# Historial

## 02/01/2027 — Localización de la base en la captura móvil

- El host puede entregar al observador de contacto la posición del borde obtenida de los píxeles de la misma captura. La opción exige una rejilla nativa, una zona por cuadro y permiso de medición vigente.
- Una base ausente o ambigua conserva el hueco en la evaluación. Se rechazan mediciones de otro tramo.

## 02/01/2027 — Separación de la base en una vista calibrada

- El observador de contacto admite cotas de posición y altura por cuadro. Conserva los PTS y descarta mediciones sin correspondencia o con permiso retirado.
- El ensayo móvil cubre apoyo continuo, levantamiento, depósito, pérdida de evidencia y recuperación después de un corte.

## 02/01/2027 — Evaluación de contacto en el diario móvil

- El host puede contrastar candidatos de levantamiento y depósito con ventanas externas fijadas en PTS. La lectura reutiliza la entrega de Studio sin inferencia adicional.
- Se separan omisiones, candidatos erróneos, transiciones entre ventanas y tiempo sin evidencia. Se conserva la abstención física.

## 02/01/2027 — Cobertura de vídeo móvil

- El host privado puede comprobar la copia y los PTS antes de medir la escena. El perfil vuelve a comprobar ambos.
- La revisión de una entrega verificada separa los intervalos cubiertos por cada seguimiento, los huecos de reloj y las llamadas omitidas o vacías.

## 01/01/2027 — Vídeo móvil y revisión asistida

- El lector horizontal conserva los tiempos originales sin aplicar el giro del archivo histórico.
- Studio permite registrar y corregir valoraciones de propuestas por cuadro en un historial privado separado del diario, con permiso adicional.

## 01/01/2027 — Revisión del diario local en Studio

- El revisor autorizado puede consultar una entrega confirmada del detector
  sin exportarla a otra base ni ejecutar el modelo de nuevo. Se comprueban
  el ancla, los recibos y la vigencia del permiso. El modo previo sigue disponible.

## 01/01/2027 — Trazabilidad de las métricas temporales

- La [ficha de desarrollo](docs/SUPPORT_AUDIT.md#ficha-privada-de-la-evaluación-temporal-de-desarrollo)
  recalcula las métricas de las sesiones selladas y conserva las sesiones
  sin salida. La ficha sigue siendo privada y provisional.

## 01/01/2027 — Cruces después de una interrupción

- [SegmentedCrossing](docs/OFFLINE_BACKGROUND_GUARD.md) admite nuevas
  semillas tras dos cuadros estables y conserva el reloj original.
  Los cortes y las esperas siguen contando en la evaluación.

## 31/12/2026 — Comprobación del fondo en cruces

- [GuardedCrossing](docs/OFFLINE_BACKGROUND_GUARD.md) contrasta cuatro
  regiones al inicio y en cada cuadro. Un veto interrumpe las asociaciones
  de la sesión sin cambiar el comportamiento de OfflineMultiVisual.

## 31/12/2026 — Seguimiento multibotella offline

- [Comparador pareado](docs/OFFLINE_MULTI_PAIRED.md) del seguimiento base,
  veto cinemático y coincidencia de ambos sobre propuestas comunes. Registra
  pérdidas por pista y errores nuevos tras la retirada de un competidor.

## 28/12/2026 — AutoLabel para revisión asistida de botellas

- [Editor local en español](docs/AUTOLABEL.md), propuestas globales y por
  recortes de YOLOX-S y NanoDet, revisión de solapes y zonas sin detección,
  historial recuperable y verificación de la entrega.
- Enlace con la referencia TRAIN adjudicada y conversión opcional a COCO y
  YOLO. Las ausencias requieren confirmación explícita. Los huecos se conservan
  en el índice privado. Se mantienen los detectores y umbrales de la aplicación.

## 28/12/2026 — Sensibilidad de la comparación temporal

- Medir cuánto cambian las diferencias de recall y falsas alarmas por hora
  negativa al excluir cada grupo de sesiones sin repetir la inferencia.

## 28/12/2026 — Evaluación temporal por plazo

- `action_deadlines` distingue aciertos a tiempo, tardíos y omisiones sobre
  el mismo emparejamiento global o por clase. Conserva FP y desconocidos.

## 28/12/2026 — Comparación de Bottle por condiciones

- [Medir calidad y alarmas](docs/BOTTLE_HANDOFF.md#interpretar-las-condiciones)
  por condición del recibo verificado y comprobar cuánto cambia la diferencia
  entre modelos al retirar una familia. Opción desactivada por defecto.

## 27/12/2026 — Propuestas para aprender la clase Bottle

- [Preparar el lote completo de TRAIN](docs/BOTTLE_BATCH.md) en memoria.
  Conservar las familias y las fotos sin propuestas. Contar las propuestas
  utilizables de cada botella antes de solicitar características.

## 27/12/2026 — Comprobación previa de la pareja de Bottle

- [Contrastar los dos expedientes de TRAIN](docs/BOTTLE_PAIR.md) antes de
  ejecutar: agenda, selección, historial y tiempo común disponible. Cada
  modelo conserva sus comprobaciones individuales de autorización.

## 27/12/2026 — Cobertura por condición en TRAIN

- [Medir el déficit de familias](docs/BOTTLE_COVERAGE.md) con las decisiones
  adjudicadas y la agenda nativa. Distinguir la ausencia en una foto de la
  ausencia en todas las fotos de su grupo. Conservar los huecos visibles.

## 27/12/2026 — Referencias de Bottle por foto

- [Vincular las decisiones de TRAIN](docs/BOTTLE_REFERENCE.md) a la preparación
  nativa y la agenda. Conservar los huecos, distinguir la ausencia verificada
  y detener la conversión si se retira una copia de la familia.

## 27/12/2026 — Planificación de familias para el corpus

- [Calcular el déficit conjunto](docs/GROUP_BUDGET.md) de ejemplos cuando
  una familia puede cubrir distintas condiciones y solo se cuenta una vez.
  Incluye el peor caso de retiradas antes de congelar la selección.

## 27/12/2026 — Mantenimiento de las guías y de los informes de coste

- Unificar la continuación en [una guía](docs/CONTINUAR.md) y enlazar los
  cortes históricos desde Git. Actualizar los accesos a los cinco cuadernos.
- Rechazar claves duplicadas y valores no finitos en los informes pareados
  y el cuaderno 05. Comprobar las muestras de memoria de carga por separado
  y descartar el resumen anterior antes de repetir una comparación.

## 27/12/2026 — Reloj de Studio generado

- Evitar que un trabajador con tiempos incompletos deje un trabajo marcado
  como terminado. Cotejar cada segmento con el decodificador y validar su
  agenda al reanudar. Reutilizar la agenda fija sin guardar autorizaciones.

## 26/12/2026 — Inferencia local de diagnóstico Bottle 39

- Capturar el BGR previo a cada adaptador y publicar conjuntamente los
  recibos y las predicciones tras la comprobación completa. Requiere una
  autorización externa por modelo, versión, copia y uso.

## 26/12/2026 — Preparación privada de corpus DEV

- Seleccionar cuadros por PTS nativo y recorte revisado; comprobar todos los
  PNG antes de entregar el lote.
- Contrastar evidencia y referencias por imagen frente a compromisos
  independientes y verificar el par YOLOX-S/NanoDet con sus recibos.
- Sin activación de inferencia, permisos nuevos ni apertura de TEST.

## 22/12/2026 — Fallos de cierre

- Conservar `outcome_unknown` tras un 503 de ingesta sin confirmación posterior.
- Propagar la cancelación de lectura temporal con el fallo de cierre como causa.

## 22/12/2026 — Picos del archivo

- [Perfil de CPU en los máximos de pared](docs/ARCHIVE_COST.md#cpu-en-el-cuadro-del-pico)
  con desglose optativo de entrada, cuerpo y salida de las transacciones.

## 22/12/2026 — Seguimiento de etiquetas en la vista previa

- El [seguimiento local](docs/WEBCAM_DEMO.md) calcula las esquinas solo en las
  filas próximas a la etiqueta. Se mantiene la búsqueda de copias en todo el cuadro.

## 21/12/2026 — Correspondencia de alertas sintéticas

- Detectar acuses cruzados con el mismo ID dentro de un fixture y
  [cotejar el detalle pendiente](docs/BACKEND.md#cotejar-una-alerta-sintética-antes-de-revisar)
  con el evento original desde el lado lector.

## 21/12/2026 — Reloj de archivo

- [Diagnóstico de plazos](docs/ARCHIVE_COST.md#diagnóstico-de-plazos)
  para acuses y observaciones, sondas opcionales de carga y postproceso
  y espera fraccionada optativa en el lector del laboratorio.

## 21/12/2026 — Recuperación visual en archivo

- [Distribución opcional del banco de correlaciones](docs/decisions/COREML.md#recuperación-paralela)
  con receta propia, reducción en orden de semilla y espera de todos los
  cálculos antes de continuar o propagar un fallo.

## 21/12/2026 — Validación del reproductor de Studio

- Rechazar al leer la respuesta una caja sin coordenadas utilizables,
  una etiqueta vacía o un score o control incompatible. Conservar los
  cuadros sin detecciones, los bordes y las coordenadas fraccionarias.

## 21/12/2026 — Verificación de acuses

- [Rejilla preparada antes de la liberación](docs/ARCHIVE_COST.md#rejilla-preparada)
  opcional y [cotejo de la secuencia completa](docs/SUPPORT_AUDIT.md#acuses-individuales-de-archivo).
- El adaptador sintético deja el resultado incierto si un acuse HTTP
  incluye un identificador incompatible con las rutas del backend.

## 21/12/2026 — Cadencia individual de archivo

- [Reloj monotónico y acuse concurrente opcional](docs/decisions/COREML.md#acuse-concurrente)
  con nueva receta de Core ML. Comprobación completa del ONNX por bloques
  reutilizables. Menos plazos perdidos en el M3, sin acreditar tiempo real.

## 21/12/2026 — Archivo solapado y trazabilidad DEV

- [Core ML optativo](docs/ARCHIVE_COST.md#archivo-solapado-en-el-m3):
  una lectura adelantada y una inferencia protegida en paralelo con el
  seguimiento base. 33,91 % menos tiempo agregado en el M3, a mayor
  coste de CPU. No se cumplen los plazos de 24 Hz.
- [Cotejo de fichas de ingeniería](docs/SUPPORT_AUDIT.md#r01-entregas-de-archivo-dev)
  con recibos, agenda y testigo. Actualizada la exposición de 14 familias
  de transferencia en C03. C03 y R01 pendientes; 14/25 (56 %).

## 21/12/2026 — Archivo con Core ML experimental

- [Receta opcional de YOLOX-S](docs/decisions/COREML.md) en Mac arm64.
  Conversión verificada, concesión separada y acuse por detección solo con
  agenda de píxeles atestiguada. Se mantiene la receta CPU de referencia.
- [Comparación en el M3](docs/ARCHIVE_COST.md#core-ml-en-el-m3) a entrada
  libre y 24 Hz. Sin acreditar tiempo real. Actualizada la evidencia
  documental de C03/C04; 14/25 criterios integrados.

## 21/12/2026 — O03 · Contraste nativo del motor

- [O03 integrado](docs/O03.md#resultados-del-archivo), 14/25 (56 %).
  Ensayos prolongados en Mac, Linux y Windows: 14 702 inferencias y
  144 entregas sin omisiones. Sin cambios discretos entre los cuatro
  entornos en la agenda común. El alcance es archivo local CPU.

- [Diagnóstico y archivo generado](docs/O03.md). Un ciclo reproduce las
  dos huellas históricas de YOLOX-S; primer desacuerdo en el forward.
  CLI de comparación, ejecución manual en CPU x64 y auditor independiente
  de diarios, testigos, resultados originales, coste y estabilidad.

## 20/12/2026 — Contraste de estabilidad y portabilidad en Mac

- [Adaptadores CPU](docs/DETECTOR_SOAK.md#contraste-en-mac-cpu-del-2012):
  3600 inferencias por modelo, sin variaciones entre bloques del mismo
  proceso. Los recuentos de YOLOX-S coinciden con Linux y Windows, pero
  los hashes no. Procedimiento mínimo de contraste nativo. O03 pendiente.
- [Archivo sostenido](docs/DETECTOR_SOAK.md#archivo-sostenido-en-el-m3)
  con el candidato integrado: 1888,425 s de procesamiento en un solo
  custodio, 39 entregas y 7982 filas idénticas a la referencia.

## 20/12/2026 — O02 · Postproceso neuronal exacto

- [YOLOX-S](docs/DETECTORES.md): validar el intervalo de scores por
  extremos. CPU de postproceso −38,49 %, 1842 filas y nueve cierres
  idénticos. O02 integrado, 13/25 (52 %).
- El [arnés de estabilidad](docs/DETECTOR_SOAK.md) comprueba el perfil
  serial efectivo también con GCD. Portabilidad integral pendiente.

## 20/12/2026 — Referencia O01 de archivo local

- [Sondas optativas](docs/ARCHIVE_COST.md) de tiempos exclusivos y memoria
  simultánea. M3 CPU, YOLOX-S: 4,014 FPS y 601,86 MiB de RSS simultáneo
  máximo observado. NanoDet pierde la semilla. O01 integrado, 12/25 (48 %).

## 20/12/2026 — R02 en el Mac CPU del MVP local

- `run_local_archive` conecta la captura protegida y el commit de observaciones
  bajo `Authority`. Regresión de la primera entrega tras retirada y reapertura.
- [R02](docs/R02_WINDOWS.md#cierre-en-mac-cpu): evidencia de archivo con los
  dos exports y contraste independiente. 11/25 criterios integrados (44 %).

## 20/12/2026 — Retirada terminal con una inferencia pendiente

- [Matriz CPU v3](docs/R02_WINDOWS.md#retirada-terminal-con-trabajo-activo):
  interrumpir también al modelo recuperado antes del commit, comprobar el
  veto tras reabrir y registrar memoria del padre y de cada hijo por separado.
- Regresión optativa con YOLOX-S y una botella dibujada: seguimiento, pérdida,
  cierre, entrega y denegación de reenvío en otra generación.

## 20/12/2026 — Verificación por bloques en el detector local

- Después de inferir se vuelve a leer el export en bloques de 256 KiB.
  Con SQLite de Python 3.11+ también se cotejan así las entregas previas.
  La carga nativa sigue recibiendo los bytes completos verificados.
  [Comparación con dos exports](docs/R02_WINDOWS.md#coste-de-la-verificación-por-bloques).

## 20/12/2026 — Entrega local protegida por la autoridad del detector

- `capture_guarded` y `deliver_guarded`: vincular píxeles, PTS y resultados
  al intento y a la generación. Publicar entrega, recibo y testigo juntos.
- `tools.r02_matrix --report`: informe exclusivo desde revisión limpia.
  La matriz v2 incluye degradación persistente al fallar la carga y control
  de entregas contra retirada, caducidad y restauración.

## 20/12/2026 — I01 integrado, 10/25 (40 %)

- [Dictamen I01](docs/SANTIAGO.md#i01-integrado-el-20122026) tras integrar
  #446 y verificar el contrato de observaciones en `main`. El registro
  conserva los 25 criterios y su peso. I02 y la validación física siguen
  pendientes.

## 20/12/2026 — Entrega visual real

- `tools.visual_delivery`: contrato privado `visual-observations/v1`,
  captura de filas nativas, cierres de soporte neuronal y lectura de
  retorno idempotente en SQLite. El observador del comparador es opcional.
- Cotejo sobre tres clips DEV de un grupo: 614 resultados, cinco tramos
  con soporte y tres cierres por pérdida. Abstención física en los tres.

## 20/12/2026 — Ciclo del detector CPU

- `sanvic.detector_lifecycle`: adaptador `ObjectDetector` opcional con concesión
  persistente, control de versión, barrera de retirada, drenaje y recibos
  cotejables con un testigo separado. No modifica la selección por defecto.
- `tools.r02_matrix`: transición YOLOX-S → NanoDet → YOLOX-S verificada en
  macOS arm64 con exports reales, un hijo y controles de imagen generados.

## 20/12/2026 — Parentesco material del corpus

- `tools.corpus_lineage`: comprobar el inventario v1 completo contra los originales, escenas, copias, variantes y antecedentes sin abrir medios. Señalar posibles coincidencias perceptuales sin convertirlas en identidades.
- [Aplicación C03–C05](docs/C04_QUALITY.md#alcance-y-soporte-por-origen-r1): enlazar las 38 sesiones con el histórico y separar el soporte de Bottle 39 en 002 del vocabulario Y16.

## 20/12/2026 — Exposición y retirada en laboratorio DEV

- [#329](docs/ACTION_DEV_ONE.md): diagnóstico de PTS, ventanas de cinco cuadros, huecos, censura y costuras para una referencia DEV. Sin inferencia.
- [#343](docs/STUDIO_DEV.md): ensayo de replay con pares fabricados, autenticación del vínculo, permisos por rango, retirada antes del commit y reentrega sobre SQLite. Sin activar entrada DEV en Studio.

## 20/12/2026 — Referencia individual QA11 y retirada en laboratorio

- [REF20](docs/C04_QUALITY.md#referencia-conciliada-ref20): 89 decisiones de Miguel, 92 cajas, referencia privada sellada y recuperada de Drive. Alineación de preparación y cobertura por fuente. C03 y C04 pendientes.
- [R02](docs/CONTINUAR.md#retirada-con-dos-diarios): comprobar en POSIX la retirada entre dos permisos IPC antes del acuse del testigo, purga, reinicio y sustitución. Sin cambios del servicio ni de los criterios.

## 20/12/2026 — Recepción QA11 individual

- [Cotejo de las once hojas con B](docs/C04_QUALITY.md#recepción-individual-del-20122026) y comprobación de emparejamientos alternativos. Acta técnica con incertidumbre; C04 pendiente, 9/25.

## 20/12/2026 — QA11 individual

- Visor local opcional y comprobador de cobertura de once copias bajo DEC-M-UNICA20 r1. Sin cambios en la vía ciega, emisión de datos reales ni cierre automático de C04.

## 20/12/2026 — T02 integrado

- DEC-M-T02-CLOSURE20 r1. El componente temporal suma cuatro puntos en santiago-mvp-v1 (9/25). T03, T04 y la acreditación física siguen pendientes.

## 20/12/2026 — Ejecución local de la comparación visual

- Lanzador optativo sobre expediente Bottle DEV existente, identidad de bytes, agenda nativa y cierre de PyAV, modelos locales existentes y métricas pareadas. [Uso y límites](docs/OFFLINE_VISUAL_CROSSING_STREAM.md). Sin nuevos permisos, equivalencia histórica ni certificación física.

## 20/12/2026 — Comparación pareada del flujo visual

- Dos estados de seguimiento independientes sobre una pasada BGR, informes temporales, cobertura y costes por brazo; mismas validaciones y consumidor, sin retener imágenes históricas. [Uso y límites](docs/OFFLINE_VISUAL_CROSSING_STREAM.md). Sin nuevos datos ni criterios.

## 20/12/2026 — Composición visual con detector local

- Modo BGR optativo del flujo de cruce visual, con detección Bottle única, veto geométrico del ancla, ruptura de continuidad y recuperación sin resembrado tardío. [Uso y límites](docs/OFFLINE_VISUAL_CROSSING_STREAM.md). Sin cambios de runtime ni criterios.

## 20/12/2026 — Propuestas visuales ante compresión

- Registro de marca por correlación local de luminancia, control robusto del fondo, máscara optativa y comparación temporal por códec. [Método y límites](docs/OFFLINE_VIRTUAL_CODEC.md). Sin promoción física.

## 20/12/2026 — Segmentación y asociación temporal virtual

- #425: proveedor de fondo fijo con referencia vacía, compensación aditiva de luz y control de registro; 12/28 pasos y 0 extras en los perfiles generados correlacionados. [Documentación](docs/OFFLINE_VIRTUAL_BACKGROUND.md).
- Proveedor temporal optativo con selección de componentes, flujo LK y rechazo terminal; [comparación común](docs/OFFLINE_VIRTUAL_TRACKING.md). Sin promoción física, nueva autoridad o cierre de T02.

- #410 · El ensayo conserva el diario y el bloqueo durante la retirada ante cancelaciones. El fallo parcial exige reintento.

- #325 · El host de laboratorio deniega el siguiente permiso IPC tras perder
  la autorización y drena el trabajo aunque se pierda el aviso de retirada.

- #325 · La retirada directa tras reiniciar comprueba la receta del diario
  antes de revocar permisos, incluso si todavía no se ha consultado la lista.

- #280 · Diagnóstico offline de identidad, entrega y revisión, preflight de
  evidencia, comparación por grupo y perfiles, medición acotada y ensayo de
  retirada por candidato. Consulta del registro oficial en solo lectura.
  #325: extremos observados en PTS y fin exclusivo, inventario de partes
  SQLite, vínculo por intento y revisión, control de receta al reabrir y
  al conceder el primer trabajo del host aislado.

## 19/12/2026 — Composición de admisión histórica DEV (R3)

- Se reúnen los blobs de #350 y el delta de #371 sobre el main vigente, preservando los módulos comunes de #330. Adaptadores de laboratorio, no productor ni permisos efectivos. La unicidad de recibos solo corresponde a la base vigente, no a restauraciones dentro de una generación. Cotejos focales previos conservados; revisión independiente de la composición y CI requeridas. Sin inferencia, datos, TEST/V4/M2 ni cierre T02.

19/12/2026 · [Cuaderno 04](notebooks/04_temporal_bounds.ipynb) con tiempos racionales, tangencias, pérdida de cobertura y contraste por enumeración. Sin cambios del productor ni de los criterios.

## 19/12/2026 — Perfil Windows del Aorus

- [Resultados y diagnóstico por bloques](docs/DETECTOR_SOAK.md#resultados-del-aorus-1912). Cotejo reproducible de informes breves y ampliados sin nueva inferencia.

## 19/12/2026 — Medición local de ambos detectores

- [Lanzador O03](docs/DETECTOR_SOAK.md#aorus-y-otros-equipos-con-windows) con preparación opcional, prueba breve, ampliación explícita y resumen por pareja.

## 19/12/2026 — Estabilidad neuronal Linux

- [Perfil de los dos adaptadores](docs/DETECTOR_SOAK.md#comparación-linux-del-1912), comparación de bloques en el cuaderno 05, prueba optativa de cambio en frío y huella de entrada sin copia para imágenes contiguas.

## 19/12/2026 — Frontera finita

- El cuaderno 04 distingue la prolongación de la recta, sus extremos y el interior mediante dos coordenadas sincronizadas y cotas externas.

## 19/12/2026 — C04, cotejo poscierre en laboratorio

- [DEC-M-C04-POS r1](docs/C04_POSTSEAL.md): comprobación de los dos vínculos de cierre y progreso antes de reproducir en memoria los compromisos de distinta selección. Solo vectores fabricados, sin emisión, exportación ni activación.

## 18/12/2026 — Incertidumbre dimensional de silueta virtual

- Relajación racional de dimensiones y error de extremos, con intersección afín compartida y pruebas de monotonía y paridad. [1200 poses y límites](docs/OFFLINE_VIRTUAL_LAB.md#incertidumbre-dimensional-y-de-extremos). Sin nuevas dependencias, activación física ni cambios de criterio.

## 18/12/2026 — Cotas virtuales de silueta

- Intersección exacta de intervalos de profundidad y restricciones lineales laterales, con envolvente completa de la base y abstención en tangencia. [Hipótesis y rejilla de 720 poses](docs/OFFLINE_VIRTUAL_LAB.md#cotas-racionales-condicionadas-de-un-cuboide-vertical). Sin activación física ni criterios nuevos.

## 18/12/2026 — Replay virtual de vídeo DEV

- Ensayo FFV1/importador/notebook 02 con nueve escenarios y dos variantes de muestreo; cotejo de bytes y reloj declarado, decisiones idénticas para pares ambiguos, pérdida y referencia separadas. [Método y límites](docs/OFFLINE_VIRTUAL_LAB.md#replay-ffv1-mediante-el-importador-y-notebook-02). Sin criterios nuevos.

## 18/12/2026 — Laboratorio virtual DEV

- Generador cinemático racional 3D con BGR/PTS separados de la verdad, nueve escenarios, siete grupos, 11 focales; dos contraejemplos de observabilidad. [Método, coste y límites](docs/OFFLINE_VIRTUAL_LAB.md). Sin cambios de productor, criterio ni TEST/V4/M2.

## 17/12/2026 — Diagnóstico C04

- [Cotejo local Y16](docs/C04_QUALITY.md) de selección, hojas, cajas y soporte por grupo. Separa cambios literales de emparejamientos geométricos. El autocontrol conserva su procedencia DEV; C04 sigue pendiente.

## 17/12/2026 — Geometría de pose offline

- Soporte conjunto DEV de etiqueta y borde basal (#280). El giro vertical y el pivote fijo con inclinación son hipótesis distintas. Con posición axial libre, la proyección admite solapamiento en el punto medio. Sin acreditación física ni cambio de productor.

## 17/12/2026 — Flujo directo visual DEV

- Proyección nominal de ROI y consumidor de frames en una pasada, sin traza intermedia. 614 PTS originales/EOF, A cruce, B no cruce, C abstención. 10 focales nuevas, 32 junto al consumidor; 9,964 s de pared total local. [Método y límites](docs/OFFLINE_VISUAL_CROSSING_STREAM.md). Sin runtime ni criterio nuevo.

## 17/12/2026 — Decisión temporal visual DEV

- Consumidor offline de intervalos y segmentos: cruce/no cruce/abstención por clip completo, conserva pérdidas, reloj y exposición. Replay de 614 PTS de A/B/C; 22 focales. [Método y límites](docs/OFFLINE_VISUAL_CROSSING_TRIAL.md). Sin cambios de productor físico, TEST o progreso.

## 17/12/2026 — Continuidad T02

- Consolidar #365–#367 y el registro de progreso: 8/25, sin criterio nuevo. Evidencia condicionada y petición R3 separadas de cruce físico; conservar expediente privado y mandato monocular. Sin cambios de runtime, TEST/V4/M2.

## 17/12/2026 — Intervalos condicionados de cadenas visuales

- Comparación racional de lados, guardias de reloj y pérdida, brackets temporales offline; 23 focales, 29379 contrastes cadena/escenario. [Método y límites](docs/OFFLINE_CHAIN_BRACKETS.md). No consumidor ni cierre T02.

## 17/12/2026 — Registro de marcas estáticas

- Ajuste afín offline y predicciones LOO en tiempo lineal; 17 focales y 614 conjuntos DEV contrastados, sin consumidor ni cota física. [Método y límites](docs/OFFLINE_STATIC_REGISTRATION.md). T02 pendiente.

## 17/12/2026 — Arco inferior visual

- Búsqueda acotada por contraste normal firmado, 488/614 hipótesis DEV; optimización de recorte y vistas con igualdad exacta en 614 filas y 100 imágenes generadas. 14 regresiones focales, sin flags físicos ni cierre T02.

## 17/12/2026 — T02 composición exterior y contacto

- Cota exterior corroborada para determinar lado; testigos independientes para contacto. Diámetro máximo opcional si la envolvente externa está certificada. Conserva abstención por pérdida e incertidumbre, sin activar escena ni cambiar progreso.

## 17/12/2026 — T02 composición experimental

- Integrada #360: consistencia proyectiva necesaria, 12/12 CI y 3992/40; no certifica tolerancia.
- Composición offline de huella a partir de testigos físicos y diámetro máximo corroborado, seguimiento y decisión global. Sin activación ni cierre T02.

## Arcos basales fragmentados — 17/12/2026

- #357 integrada: semillas geométricas condicionadas, asociaciones múltiples y abstención visual acotada. Dos asociaciones en la foto DEV, ninguna en A0.
- Vectorización de admisión de vecinos del grafo, sin alterar cadenas ni recorrido. Oráculo exhaustivo 3×3 y regresión de orden. [Método y coste](docs/OFFLINE_RIM_FRAGMENTS.md). Sin cambios del productor físico, criterios o TEST.

## Borde basal offline — 17/12/2026

- Ajuste elíptico local con presupuesto de componentes/puntos, cobertura angular, rechazo de anillos ambiguos y extremos de imagen. Sin indicadores físicos automáticos.
- Centrado float64 antes del ajuste float32; 27 regresiones y diagnóstico inicial de dos imágenes indeterminado. Método y límites en [OFFLINE_BASE_RIM](docs/OFFLINE_BASE_RIM.md).

## Seguimiento visual Bottle offline — 16/12/2026

- Flujo bidireccional y consenso de hasta 16 puntos, comprobaciones de apariencia y competidores, recuperación de semilla inmutable por segmento y reloj global.
- Laboratorio con el evaluador físico por bloques existente; conserva todos los indicadores físicos falsos, la costura y el cierre. Sin runtime, modelos ni dependencias nuevas.
- DEV real: 496/614 hipótesis frente a 324/614; 118 desconocidos de C y 614 abstenciones físicas. Coste y límites en [OFFLINE_BOTTLE_TRACKING](docs/OFFLINE_BOTTLE_TRACKING.md). 8/25 sin cambios, TEST cerrado.

- 16/12 · Continuidad Santiago: entradas actualizadas desde main y las memorias
  vivas, matriz de los 25 criterios, T02/V4 con vínculo y permiso separados,
  MAN37 r2 y comandos de reanudación. Historial previo conservado en Git.
  Cotejo independiente #340: 1/1, cuadro 75 frente al AVI y misma revisión
  después de reinicio/reentrega, sin inferencia nueva.
  Capturas explícitas de frame/detections en relative_motion_lab eliminan
  dos F821 de Ruff sin cambiar el recorrido ni sus métricas de calidad.

- #280 · Studio evita anunciar la URL con JS o CSS vacío y muestra en la
  Terminal la etapa y el código de arranque mientras reintenta.

- #280 · Filtro rápido de pendientes, orden del lote y borrador en memoria
  por acción y revisión. Verificación tras corte del envío y conflicto visible.

- #280 · Atajo `--demo` y diagnóstico separado del intento fallido.

- #280 · Studio: arranque básico sin PyAV, demo rápida, progreso en cuadros,
  recuperación de consultas y cancelación del AVI al recargar. Historial de
  pestaña numerado y diagnóstico copiable. Acceso por cierre al replay,
  filtros de acción y revisión, y confirmación visual nueva al reabrir el visor.

- #280 · Laboratorio #321 de trabajos locales generados en Studio, aislado y apagado
  por defecto. Supervisión, reinicio dentro de la concesión, revisión humana,
  trayectoria y marcas temporales en evidencia verificada. Sin cambios de modelo.

- #280 · Prueba opcional de Studio: comparar la confirmación con el AVI generado
  y cotejar la identidad de la acción y su revisión en SQLite tras reiniciar.

- #280 · Flujo sintético por demanda, separación entre PTS y entrega,
  contador de retrasos y cortes explícitos. Banco de oclusión: cruces,
  distractores y rechazo de pares posición/velocidad imposibles, sin tomar
  decisiones de identidad ni cambiar V4.

- #280 · Studio espera la salud del servicio y el build servido en su propio
  puerto antes de abrir el navegador; reintenta sin duplicar la instancia.

- Composición revisable de #314–317, cadencia corregida de #316 y EOF de
  #319, preservando los blobs funcionales de origen y el progreso 32 %.
  Sin activación; conserva controles de custodia y cotejo R3 pendientes.

- Recepción diagnóstica de revisiones de imágenes: comprobar vinculación con
  originales, decisiones y cierres, y reutilizar el cotejo sin convertir dudas
  en negativos ni propuestas de IA en referencias humanas.
  Cola exacta de diferencias y recibos de confirmación humana ligados a los
  bytes originales; preservan dudas, multiplicidad de cajas y metadatos previos.

- Propuesta R3 EOF: acuse del hijo por segmento antes de persistir, terminal
  validado antes del último commit, rechazo de checkpoints sin acuse y retry
  del tramo pendiente. Sin activación; requiere cotejo independiente.

- MVP16 experimental: diario y recuperación por costuras, PyAV separado
  para dibujos verticales, visor desmontado, hojas ciegas y bancos sintéticos.

- Studio: inicio guiado y puntos iniciales opcionales en el dibujo V4. Prototipo
  aislado de análisis integral y cámara de mesa sintética, con revisión efímera.

- Studio permite bloquear y rehabilitar cada ejemplo por usuario, muestrear un segundo por segmento con el modelo local y probar una cámara simulada. Nuevo lanzador POSIX Sanvic-Studio.command.

- Studio incorpora un ensayo opcional de preparación local con permiso por vídeo, cancelación, comprobación del reloj por segmentos y limpieza temporal. Sin entrada privada.

- Studio comprueba la vigencia de la credencial al adquirir el turno, durante la inferencia y antes de emitir cada cuadro. La caducidad interrumpe el proceso de V4 o DINO-CPU y libera el turno.

- #280 reúne Studio, los recuentos por filtro y la recuperación con desconexión previa al primer envío. Sin habilitar vídeo privado.

- DEC-M-WRITE-FIFO r1: orden de escritores locales antes de admisión, sin
  reintentar operaciones ni ampliar la espera. Se conserva 503 ante indisponibilidad.

- Studio generado: cancelación al salir y al desconectar durante la recuperación,
  cotejo de derivados y fotogramas por el servidor, limpieza al reiniciar de
  sesiones marcadas sin propietario activo. Pendiente cotejo R3.

- Studio visual: selector de MP4 generados con huellas de fuente y derivados,
  recuperación explícita de entregas pendientes y tiempos por etapa.

- Studio visual (#306, borrador): validación causal del lote antes de entrega,
  anclajes vinculados al perfil, reproducción por evento y archivo generado
  con caducidad y retirada independiente de la revisión. Sin entrada privada.

- Studio r2 experimental: perfil generado con base manual, trabajador V4 local
  opcional y cierres revisables en SQLite separado. Sin importación de medios.

- Derivación orientada: normalización contigua del BGR con padding de PyAV; conserva contrato estricto, píxeles previos a recodificar, índices/PTS y exposición. Regresión generada160×90/265cuadros. #285 integrada; #301 ya tiene prueba NTFS, pendiente cotejo independiente. TEST sin autorización ni scores, progreso32%.

- Candidatura R3 de private_transfer Windows: lectura NTFS con denegación de escritura/borrado, digest externo en split, identidad y nacimiento nativos, ctime estable por vista; POSIX y join conservados. CI nativa aislada Python3.12/3.14 con archivos generados. No implica nueva transferencia ni validación sobre originales.

Guía de #280: [preparación y recuperación](docs/ACTION_RUN.md) con verificación del paquete generado desde #289.

## En desarrollo

- Studio #300: agenda exacta por perfil, límites NDJSON, métricas obligatorias,
  cancelación durante arranque, resúmenes volátiles, ensayo de segmentos generados
  y medición aislada CPU/MPS. Entrada privada pendiente de acuerdo.

- [Studio #280](docs/STUDIO.md): consola local opt-in con perfiles generados,
  vídeo VFR, comparación de detectores, asociación offline y verificación
  temporal. Pendiente de cotejo R3; sin cambios en `/api/v1`.

- #280: [demo opt-in de acciones](docs/ACTION_DEMO.md) con productor, API v1, revisión persistente y consola con PTS exactos. Fixture sintético o replay neuronal generado fijado por hash.
- #280: `tools.action_check` comprueba una versión del productor, incluidos mapa y BGR, sin repetir la importación.
- #280: editor local de intervalos, diagnóstico y mapa 1:1, borrador recuperable, export validado y referencias de test en custodia separada.
- #280: salto al primer hueco entre clips y aviso de espacio en la confirmación del editor.
- #280: cotejo real de #299, 32 derivados orientados y 7.632 PTS/índices íntegros por PyAV, lector Sanvic y mapa. Paquete técnico privado, sin BGR masivos ni referencias/scores TEST; admisión multisegmento todavía pendiente.
- #280: normalizador espacial independiente para matrices de presentación ortogonales completas, con permutación exacta de BGR y errores explícitos; cotejado con autorrotación FFmpeg sobre TRAIN. Sin activar admisión/entrenamiento ni modificar importador, lector o modelo.
- #280: transferencia privada real completada; tres originales íntegros contra Drive y agenda técnica privada. Sigue pendiente admisión R3 por segmentos/orientación y referencias TEST separadas; sin entrenamiento nuevo.
- #280: transporte privado reversible por partes de 128 MiB y auditor offline de segmentos en el reloj original; exposición en costuras/omisiones conservada. Candidatura R3, sin cambiar admisión #288/#290 ni entrenar con TEST.
- #280: inventario y receta de importación, tiempos por etapa y `--verify` del export temporal con replay ciego en proceso nuevo. Ensayo solo generado.
- #288: importación local con `PhysicalVideoSource`, PTS e índices de origen, cortes explícitos, cobertura desconocida y test sin etiquetas.
- #280: [entrada privada y cabeza temporal causal sobre DINOv2-Small](docs/ACTION_DINO.md); pendiente de clips autorizados y evaluación ciega.
- Desarrollo: alinear Ruff 0.17.7 del extra `quality` con hashes del lock y documentación; conservar las demás versiones y reglas de análisis.
- #48/#52: recuperación privada del original y expediente candidato, integridad y 33/33 mapeos PTS exactos; sin nueva escena ni evidencia independiente de contacto físico.
- #48/#52: concilia cierre #273, conformidad condicional de la alternativa física y recuperación del expediente existente; sin nuevas escenas, validaciones ni criterios.
- #52: [cotas exactas de revisión parcial](docs/OFFLINE_REVIEW_BOUNDS.md), utilidad estadística offline con proporciones micro/macro y cobertura; sin cambios operativos.
- #52: [cotas dirigidas y perfil de radios](docs/OFFLINE_CONTACT_BOUNDS.md) condicionados a incertidumbre externa de referencia, histogramas por grupo y omisiones explícitas, sin cambio operativo ni nuevos criterios.
- #52: [evaluación independiente de huella](docs/OFFLINE_CONTACT_ERROR.md), Hausdorff discreta en dos direcciones, recorte exacto, omisiones y resumen por grupos; sin promoción de radio físico ni cambio del productor.
- #48: evidencia nativa comunicada por Santiago, Playwright replay sintético A–D 1/1 en Windows 11 con Node 24.22.0 fuera del rango declarado. No certifica el entorno ni la escena física; se conservan las comprobaciones Aorus previas.
- Reconocimiento offline (#51): [fase 14](docs/EXPERIMENTO_RECONOCIMIENTO_014.md), curva hasta 5.069 originales y pilotos privados de cabezas multiclase y genérica sobre YOLOX-S congelado. Se documentan regresiones del rechazo en minorías y de localización al ampliar el lote. Sin cambios operativos.
- Reconocimiento offline (#51): fase 13 amplía el corpus experimental a 3.006 originales, compara lineal y prototipos en nueve escalones y separa el rechazo y las omisiones de YOLOX-S en 620 escenas de desarrollo. Las falsas aceptaciones aumentan al corte principal y el test reservado no se abre.
- Reconocimiento offline (#51): fase 12 amplía 113 originales de entrenamiento y compara curvas de prototipos y lineal congelando DINOv2-Small; mejora en desarrollo nuevo y en cajas de YOLOX-S ya localizadas. El contraste con transformaciones no muestra una ventaja consistente.
- Reconocimiento de escenas offline: CLI DINOv2 por caja de un export de detección, con resultados separados, abstención, tiempos por recorte y PNG anotado opcional. Catálogo experimental rebalanceado y diagnóstico de cajas en dos escenas de desarrollo.
- Reconocimiento de laboratorio: catálogo persistente DINOv2-Small de encuadre completo, importación por lotes de desarrollo y verificación de paridad tras reabrir. Mantiene el formato y la CLI anterior para MobileNet.
- Reconocimiento de laboratorio: estudio agrupado DINOv2-Small con 53 clases de desarrollo, un único embedding en memoria por recorte y evaluación pareada a cortes congelados. Informe por clase, grupo y procedencia, con diagnósticos de recorte y resolución en KITchen.
- Reconocimiento de laboratorio: banco local de DINOv2-Small y MobileNetV3-Small con comparación agrupada de embeddings, prototipos y recursos. DINOv2 requiere un entorno aislado y pesos locales explícitos.
- Preparación Aorus/Windows 11: preflight sintético aislado de la composición física, procedencia local y memoria residente del proceso propio mediante Win32, con fallos explícitos. Sin fuentes reales, HTTP, cambios de runtime o criterios; validación nativa del host pendiente.
- Reconocimiento de laboratorio: adquisición acotada de Commons y Amazon Berkeley Objects, revisión y proyección al evaluador existente, con un catálogo experimental de 17 clases y contrastes de desarrollo por procedencia.
- Reconocimiento offline (#51): catálogo local versionado para enseñar, listar, clasificar, eliminar y recuperar categorías desde la CLI experimental. Conserva sumas y recuentos, con revisión esperada, bloqueo y publicación atómica.
- SEM-01 (#51): evaluación local de recortes por lotes con grupos, confusiones y abstenciones; diagnóstico offline por clase separa errores espaciales y semánticos sobre exports completos.
- #48: replay experimental sintético A–D, del núcleo de cruce a una alerta local revisable con reenvío idempotente.
- Proyección métrica offline: enteros de escala común para evaluar extremos exactos, conservando redondeo exterior y abstención; regresión por bytes y microensayo pareado sin cambios del productor físico.
- #94: el soak efímero usa un reloj monotónico que incluye suspensión en macOS/Linux, omite tandas vencidas y revalida la vigencia de las credenciales en el trabajador antes de enviar, contabilizando `omitted_operations`; conserva informe si se agota la vigencia o aparece un 401, sin renovar ni reintentar. Si en una tanda coinciden un 401 y omisiones por vigencia, prevalece `authentication_failed`.
- Demostración local: `tools.unified_demo --verify` arranca la SQLite restaurada y coteja por HTTP las alertas, la revisión y la auditoría del punto de copia.
- Evaluación agrupada offline (#51): regenerar informes de sesión desde predicciones, verificar admisiones y huellas entre pasadas, conciliar cobertura y calcular deltas descriptivos por grupo; sin nuevos criterios ni cambios de runtime.
- CLI: tipado de episodios y precondiciones explícitas de exportación y ráfaga; se conservan las opciones y los informes válidos.
- Operación local: manejo seguro de JSON de instancia demasiado anidado y rechazo de snapshots que no son objetos; se conserva el límite de lectura de 64 KiB y el formato de los estados válidos. Matriz de integración y referencia de tipado actualizadas.
- Demostración local: `tools.unified_demo --state-dir ... --empty` arranca la consola con una SQLite nueva sin cargar alertas de ejemplo.
- Experimentos 042/043: perfil de latencia por etapas y comparación 1/2/4 hilos sobre escena STOP sintética; no se modifican valores predeterminados ni runtime. Igualdad de recuentos y de registros de predicción en dos escenas sintéticas; equivalencia general y retest físico pendientes.
- Detectores: validación numérica coherente con motor y cadencia para umbrales, FPS y timestamps; rechazo de entradas inválidas sin avanzar la sesión.
- Motor y preprocesado neuronal: mediana inferior de iluminación con diferencia int16 y partición privada in situ; letterbox evita resize de identidad y escribe resize directamente en la ROI del canvas. Experimento 041.
- Preprocesado YOLOX/NanoDet: omitir resize y canvas redundantes en imágenes del tamaño exacto; softmax NanoDet reutiliza exclusivamente los logits privados. Sin cambios en pesos, resultados, umbrales o formatos. Experimento 040.
- Evaluación de objetos offline: barrido exacto de proyecciones para evitar pares disjuntos, con fallback directo en escenas pequeñas o densas; conserva IoU, empates y TP/FP/FN. Experimento 039.
- Ranking neuronal YOLOX/NanoDet: selección parcial top-k estable para listas grandes de candidatos; conserva exactamente scores, empates, geometría y resultados, sin cambiar la red ni los umbrales. Experimento 038.
- Evaluación temporal offline: barrido de extremos para conjuntos dispersos, sin calcular IoU de intervalos disjuntos; conserva orden, cardinalidad y retardos. Camino original en entradas pequeñas/densas. Experimento 037.
- Evaluación matemática: las permutaciones de multiconjuntos de cajas exactamente iguales evitan construir el grafo sin cambiar TP/FP/FN; la predicción escalar combina los factores de incertidumbre antes de multiplicar el residuo para evitar redondeo prematuro a cero. Experimento 036.
- Mantenimiento del motor: validación numérica coherente con la cadencia y eliminación del resize de identidad cuando el frame ya cabe en el presupuesto espacial. Sin cambios en JPEG, estadísticas, cadencia, formatos ni dependencias para entradas válidas; ver experimento 035.
- Webcam (#160): perfil equilibrado por defecto, prioriza personas a 96 px, otros objetos a 64 px y hasta dos intentos; `--fast`, `--detail` y `--boxes` disponibles. Experimento 034: CPU mediana de contornos 11,458→6,250 ms frente al estándar en la escena sintética; mismas detecciones en smoke YOLOX real. Retest físico pendiente; inferencia síncrona.
- Corpus (#151): informe offline separado de soporte por grupo y clase, con positivos/negativos completos y grupos incompletos positivos/desconocidos. Reutiliza el recorrido estricto, sin cambios de JSONL o salida v1. Evidencia aislada; sin cierre C03/C04.
- Fluidez de la demo webcam (#149/#150): perfil rápido (64 px, dos contornos), detalle o cajas; CLI estándar/modelo sin cambios. Preparador Windows con lock y hash. CPU de contornos sintéticos en Windows: -57,1% para una figura, -80,8% para cuatro (dos contornos). Pendiente retest físico.
- Demo webcam (#149): lanzadores CMD, PowerShell y Bash sobre el checkout actualizado, con contornos aproximados por defecto, selección explícita de modelo, duración y presupuesto de inferencia; modo WSL que invoca Python Windows cuando se indica un checkout Windows. Sin cambio de captura, contratos o defaults del motor; primera prueba física Windows correcta en apertura y detección, con lag; WSL y fluidez pendientes.
- NanoDet (#146): selección de máximos por cabeza y extracción de logits elegidos sin concatenar matrices completas; conserva orden global, umbrales, geometría y NMS. Experimento 030, sin nueva evaluación neuronal.
- Webcam (#138): contornos aproximados opcionales, una iteración GrabCut en ROI de hasta 96 px por lado y cuatro cajas frescas; respaldo de caja y sin cambios de detección/export. Experimento 024 mide coste sintético. Retención visual de polígonos con edad y color distinto, sin recomputar GrabCut.
- Mantenimiento coordinado (#144/#48): precondiciones explícitas de referencias opcionales y score_floor, mapa SHA-256 separado del manifiesto heterogéneo de webcam; mismos formatos y comportamiento en entradas válidas.
- Evaluación de cajas (#50): evita el grafo cuando listas ordenadas por clase son exactamente iguales tras el filtro de score; conserva conteos y matching general. Experimento 027: coste aislado, sin nueva evaluación neuronal.
- Corpus (#50): cotejo incremental de dos revisiones humanas con IoU explícito, coincidencias por clase y filas ausentes separadas de vacías. Informe privado de discrepancias; sin generar referencias ni certificar independencia o alineación.
- Corpus CVAT (#50): comprobación opt-in de dimensiones declaradas contra el expediente original de preparación ligado al manifiesto; rechaza incoherencias antes de publicar referencias. Mantiene huecos, importación de clips y verificación manual de bytes/contenido. Se evita una copia completa del búfer XML; ensayo aislado EXPERIMENTO_023.md con coste y límites. La revisión 026 libera bytes antes de parsear; pico Python aislado medido, sin cambio de hash/árbol.
- #48: contrato v1 aprobado para traducir fixtures locales al perfil sintético existente, con vector de referencia y puertas de aceptación. Sin cambios de ejecución.
- #48: adaptador CLI para fixtures completos v1, validación previa a la ingesta, reintentos acotados en loopback y viaje completo hasta revisión y auditoría sobre SQLite desechable.
- #94: evidencia de ocho horas de estabilidad sintética en Apple M3, con 115.200 peticiones correctas y cierre íntegro; procedimiento aislado de 24 horas con comprobación previa.
- #48: contrato temporal aprobado e implementado en `sanvic/temporal.py`: ns enteros relativos a sesión, conversión exacta con empate al par, empates/reset, cobertura semiabierta, huecos abiertos censurados, partición sin solapes ni omisiones, inferencia declarada aparte de la captura y cadenas decimales canónicas. Sin conectar productor real ni cambiar defaults.
- #48: inclusión de cobertura de inferencia en O(n+m) con índice monotónico, integrada desde #148; 13 regresiones y EXPERIMENTO_031. Sin cambio de contrato.
- Lectura de imágenes (#50): se lee el tamaño observado en vez del presupuesto máximo, con detección de discrepancias de tamaño y SHA-256 previo al decodificador. Regresión de desbordamiento y comparación aislada en EXPERIMENTO_021.md; sin cambios de contratos ni puntuación de progreso.
- Corpus público 001 (#128): 16 fotografías de los autores con licencia/versionado y expediente conservados fuera de Git; preparación PNG acotada y colección CVAT → sesiones de un fotograma sin inventar negativos. Control explícito de hilos en la nueva CLI y liberación de buffers medidos en EXPERIMENTO_020.md. C02 aporta cuatro puntos tras integrar; anotaciones, test reservado y evaluación real pendientes.
- Incertidumbre temporal (#123): factores de raíz cuadrada y rotación de Givens conservan residuos pequeños que antes desaparecían por cancelación o underflow; mantienen el estado O(1) y los límites públicos. Oráculo de alta precisión, comparación de coste y regresiones del recorrido extracción/CVAT/auditoría en EXPERIMENTO_019.md. Sin validación de incertidumbre real ni nuevos criterios del MVP.
- Presencia (#144): media combinada anclada en el grupo de mayor peso para evitar cancelación por redondeo; conserva conteos, unidades y memoria O(1). Experimento 028.
- Cotejo humano (#144): evita evaluador temporal/resumen en frames explícitamente vacíos para ambos revisores, con conteos y omisiones conservados. Experimento 029.
- Línea Santiago (#50/#90): consolidación de extracción PNG y catálogo, selección offline de candidatos Open Images, prototipos vectoriales y filtro exacto de objectness YOLOX. Cache de normas y recorte escalar de similitud medidos aisladamente; no mejora neuronal real demostrada.
- Regresión temporal escalar experimental (#114): mínimos cuadrados centrados incrementales, estado constante, horizonte y segmento acotados, abstención y comparación reproducible con persistencia y recálculo. No es un modelo de incidentes ni una probabilidad calibrada.
- Artefacto interno (#102): ZIP de fuente desde Git, manifiesto SHA-256, SBOM CycloneDX desde locks y staging offline de candidatos de backend sin activación.
- Contención tras muerte del guardián (#101): Linux termina el hijo directo mediante señal del kernel; macOS detecta la ocupación tras perder el guardián sin señalizar PIDs observados.
- Tipado Python (#99): contratos de backend, captura supervisada y operaciones sin cambiar OpenAPI; referencia reproducible para los módulos compartidos y de evaluación.
- Diagnóstico exportable (#92): informe JSON local con campos técnicos permitidos, publicación exclusiva y exclusión de secretos, identificadores y datos de eventos.
- Actualización sintética (#96): preparación local de builds estáticos, comprobaciones de compatibilidad, copia previa y rollback de selección sin revertir SQLite.
- Compatibilidad de backend (#103): ensayo sintético con runtimes separados, escrituras en ambos sentidos, retención y rechazo de esquemas fuera del perfil reversible.
- Transición de backend (#103): laboratorio HTTP con barrera de admisión, drenaje y recuperación sobre la misma base sintética, con fallos inducidos.
- Ensayo de estabilidad local (#94): carga constante o variable sobre una instancia nueva, histograma de latencia acotado, serie de recursos y verificación de SQLite y apagado.
- Medición de carga local (#57): `loadtest` sobre instancias sintéticas desechables con concurrencia progresiva, escrituras simultáneas, duplicados/conflictos, saturación y recuperación; p50/p95/p99, CPU/RSS, tamaño e integridad de SQLite y errores de transporte. No sustituye los criterios de capacidad de #57 ni la evaluación del despliegue de #56.
- Diagnóstico de saturación (#57): omitir los sondeos de escritura después de una ingesta incompleta evita que una sonda rellene plazas y oculte altas fallidas en el conteo.
- Recuperación de servicios no responsivos (#86): vigilancia periódica con gracia, fallos consecutivos, reinicio acotado con espera exponencial, código del lado no sano, comprobación HTTP (no solo PID) y desactivación opcional. La base SQLite se conserva y nunca se envían señales a PID leídos de disco.
- Copias y restauración de SQLite sintético (#85): snapshot con `Connection.backup()`, SHA-256, `quick_check`, metadatos, retención/cuota, permisos privados y restauración atómica con purga de registros caducados; una validación fallida no sustituye la base existente.
- Laboratorio de copias cifradas (#93): almacén `age` v1 opt-in con dos destinatarios, recuperación aislada y migración voluntaria sin retirar copias existentes.
- Operación de la consola sintética (#83): instalación desde locks, configuración privada, supervisor con recuperación acotada, diagnóstico sin secretos y benchmark de API sobre SQLite desechable. Instalación completa y ciclo de vida verificados en macOS Apple Silicon y Linux ARM64; presupuesto de arranque de las pruebas ampliado para runners fríos.
- Demostración unificada (#48): lanzador aislado y ciclo verificable de revisión, copias, actualización del frontend y recuperación sin perder escrituras.
- Consola local de alertas sintéticas (#55): consulta paginada, revisión humana con verificación de conflictos, auditoría por rol y pruebas de navegador contra el backend real.
- Consola sintética (#48): rechaza detalles de otra alerta y verifica identidad, revisión, decisión y motivo antes de confirmar una revisión.
- Línea Santiago: integración conjunta de #61/#64/#67/#69/#72/#74; corpus preflight, verificación acotada de bytes y protocolo (#50 sigue abierto), demo de cajas legibles sin más inferencias, rechazo temprano de IoU, NMS por clase y matching con poda de regiones cerradas; experimentos 010–014.
- #80: importación CVAT estricta ante metadatos ambiguos y lecturas cortas; auditoría de corpus evita asignaciones temporales redundantes por caja. Sin cambios de contrato, conteos ni dependencias.
- Importación offline de referencias CVAT con mapeo explícito, huecos conservados y publicación exclusiva; comprobar límites en píxeles antes de normalizar para rechazar coordenadas subnormales negativas. Sin nuevas dependencias, cambios de contratos ni datos reales.
- ADR espacial renumerado 0022 para conservar ADR 0020 del backend.
- Backend local opt-in (#54): API v1 FastAPI/OpenAPI, SQLite transaccional, credenciales técnicas por rol, revisión y auditoría persistentes, retención y borrado verificable de alertas sintéticas.
- Alertas sintéticas v1 (#53): simulador reproducible, validación estricta, cola acotada con deduplicación y revisión manual concurrente con auditoría en memoria. Sin persistencia ni integración neuronal.
- Registrado el reparto acordado entre Miguel y Santiago y la referencia histórica de captura previa a #49.
- Fase 1.5: propuesta de reparto, arquitectura lógica y contratos versionados para trabajar en paralelo; guía de coordinación y backlog por fases. No modifica el comportamiento del motor.
- Estabilización del núcleo: hilos de OpenCV solicitados y reportados por separado; timestamps de archivos compatibles con VFR cuando el backend los facilita, diagnóstico de fin incierto y métricas separadas de lectura, procesamiento y RSS.
- Instalación de desarrollo con lock de versiones/hashes y comprobación de macOS 3.12 en CI sin alterar los nombres de los checks Linux obligatorios.
- Auditoría local de manifiestos y referencias JSONL: separación de grupos, huellas declaradas duplicadas, cobertura, negativos completos y soporte por clase reproducible sin decodificar vídeo.
- NanoDet FP32 local opt-in con contrato/licencia/tamaño/hash verificados antes de aprovisionar; decodificación DFL estable, validación de seis tensores, canvas acotado y NMS por clase. Selector explícito de CLI y comprobación de bytes compartida; YOLOX-S sigue por defecto, sin descargas o dependencias nuevas.
- Comparación de modelos en procesos nuevos con presupuesto/timeout, tres repeticiones alternadas, CPU/pared/RSS y calidad completa por frame/presencia. Exports reevaluados por partición, entradas/admisiones y predicciones estables; errores no anuncian comparación completa. EXPERIMENTO_009.md registra menor coste de NanoDet junto a pérdida de detecciones en el dibujo al umbral fijado, sin adoptar otro default.
- Compensación de iluminación global opt-in mediante mediana en rejilla acotada; reset de comparación temporal configurable y compartido en CLI con episodios/ráfaga. Defaults conservados; menos actividad/JPEG a cambio de más CPU ligera en el ensayo, con límites explícitos.
- Presencia con censura por huecos y merge compatible; corpus con validation/test por grupos, negativos, distractores, apariciones repetidas y huecos. Hashes rechazan streams idénticos renombrados. Tres repeticiones y contraste neuronal acotado registrados en EXPERIMENTO_008.md.
- Corregida la mutabilidad pública del manifest de SessionReportReader: copia de consulta y parámetros privados para impedir cambios accidentales del contrato durante validación.
- Evaluador incremental de presencia anotada: cobertura de tramos y frames, primera observación en tiempo de vídeo, censura y fusión ponderada sin historial. Admisión y detección emparejada se mantienen separadas de alertas e incidentes.
- Barrido reproducible de fase/duración/fondo, 200 casos sin red y ocho casos neuronales predeclarados, con presupuesto de forwards y salidas completas. Una carga del modelo y reutilización del resultado por frame entre políticas; métricas verificadas desde JSONL. Resultados y límites en EXPERIMENTO_007.md; defaults conservados.
- Segunda revisión transversal: validación de fuentes y reserva de outputs antes del modelo, rechazo de destinos que son enlaces simbólicos colgantes, limpieza de tracemalloc independiente del cierre de preview y conservación del error inicial. El exportador rechaza metadata no válida antes de escribir el manifest.
- Límite racional exacto para los generadores sintéticos: evita perder un último frame válido por redondeo de duración × FPS y rechaza configuraciones no representables antes de dibujar.
- Evaluación de objetos sin grafos cuando falta un lado del emparejamiento, con FN/FP completos. Medición pareada y límites en REVISION_002.md; precisión y cadencia sin cambios.
- Evaluación offline (#50): IoU de intersección subnormal mediante mantisas/exponentes y comparación global sin deltas por sesión innecesarios. Validación de flujos, soporte y ratios indefinidos conservada; EXPERIMENTO_022.md documenta el coste también desfavorable de geometría extrema.
- Ráfaga neuronal opt-in con presupuesto compartido, pico, enfriamiento y estado O(1), observable en cada frame; parámetros/contadores en informes y exports. Comparación 1/5/ráfaga con orden rotado y modelo real en EXPERIMENTO_005.md. Valor por defecto conservado y menor cobertura global que 5 FPS declarada.
- Revisión transversal: CLI y benchmark protegen informes existentes y publican resultados completos; la CLI conserva el perfil tracemalloc externo y declara su ámbito. Los exports se mantienen provisionales hasta serializar métricas, sin anunciar éxito antes de publicar.
- IoU temporal estable mediante longitud del casco; tasas horarias no representables fallan explícitamente. Repeticiones booleanas rechazadas y frames sintéticos fraccionales completos con cierre temporal exclusivo.
- Evaluador de cajas filtra aristas por IoU antes de ordenarlas; mismos conteos, con menor CPU en los casos dispersos artificiales medidos. Método, regresiones y límites en REVISION_001.md.
- Corpus sintético anotado desde geometría (fondo, señal breve, desplazada y estática) y experimento de cadencia 1/5 FPS con procesos nuevos, repeticiones alternadas, exports completos y evaluación/comparación. Resultados reales y límites en EXPERIMENTO_003.md; no cambia el presupuesto por defecto.
- Comparador incremental de informes de objetos por sesión, con diferencias candidato−base por clase/global/sesión, cobertura y hashes. Lector estricto que valida parámetros, conteos, ratios, orden y totales sin retener el historial; publicación solo tras completar ambos informes.
- Actualizadas Actions checkout a 7.0.1 y setup-python a 7.1.0, fijadas por SHA, con revisión de cambios y CI conjunto en Python 3.11/3.12; se conservan permisos y protecciones.
- Informe opt-in por sesión con partición declarada, conteos por clase y cobertura; salida JSONL completa tras validar ambas entradas. Suma de conteos sin repetir matching ni promediar porcentajes, memoria independiente del número de sesiones y sin dependencias nuevas.
- Anotaciones y predicciones JSONL validadas por línea, alineación incremental por sesión/frame, cobertura explícita, hashes y evaluación CLI sin cargar el corpus completo.
- Exportación opt-in completa de inferencias, independiente de la cola de metadatos; suelo de score declarado y salidas completas sin sobrescribir archivos existentes.
- Evaluador incremental de objetos por clase: IoU espacial estable, emparejamiento uno a uno de cardinalidad máxima, precisión/recall/F1 micro y por clase; acumulación acotada sin imágenes ni historial de frames.
- Detector ONNX local opcional de objetos con OpenCV CPU, verificación de tamaño/SHA-256, decodificación raw YOLOX-S, clipping y NMS por clase sin dependencias de ejecución nuevas.
- Presupuesto neuronal independiente (1 inferencia/s por defecto), colas de metadatos acotadas, métricas y demo STOP dibujada; sin identificación ni clasificación de incidentes.
- README reorganizado como punto de continuidad con estado comprobado, comandos, límites, próximo entregable y autoinstrucciones; experimento de recursos y avisos de terceros documentados.
- Pendientes de issues y actualizaciones mayores consolidados en docs/ROADMAP.md por limpieza administrativa; se distingue el trabajo completado del pendiente y se conservan los enlaces de seguimiento.
- CI añade Ruff (E9/F) y auditoría estricta de dependencias con pip-audit dentro de los checks existentes; Actions fijadas por SHA y jobs limitados a 10 minutos.
- CI usa un entorno virtual aislado y versiones corregidas de setuptools (>=84.1.0, también en el backend de construcción) y pip (>=26.2), tras detectar vulnerabilidades de las herramientas preinstaladas.
- Episodios incrementales de actividad visual, corte por huecos de captura y cierre sin extrapolar al terminar la fuente; metadatos acotados en los informes de la CLI.
- Límites de ancho y altura en preprocesado, validación de fotogramas BGR y rechazo de capacidades no enteras/no finitas que podían eludir límites del búfer.
- Las entradas rechazadas y los errores de preprocesado no adelantan el estado temporal del motor.
- Benchmark reproducible de recursos con ensayos aislados, orden alternado, métricas CPU/RSS/payload y resumen JSON; sin dependencias nuevas.
- Evaluación temporal: emparejamiento bipartito de cardinalidad máxima mediante caminos aumentantes iterativos; sin dependencias nuevas.
- Pruebas de eventos solapados, oráculo exhaustivo de grafos pequeños y caminos largos.
- Captura supervisada opt-in para fuentes sintéticas y archivos locales (#49): plazos, cancelación, transporte acotado y recuperación en directo simulado. Se conservan el iterador, la CLI predeterminada y los formatos de evaluación.

## Alpha 0.1 — 2026-12-06
- Captura local, muestreo adaptativo y búfer limitado.
- Separación de fuentes de vídeo y liberación de captura.
- Evaluación temporal de eventos con métricas por evento.
- Documentación de TFG, seguridad y coordinación; pruebas y CI.
- Protocolo de colaboración autónoma: integración propia tras CI, reserva de tareas y comprobación de conflictos.
- Sin redes neuronales ni validación de incidentes reales.

## 20/12/2026 — Geometría offline de Santiago

- [Bandas métricas](docs/SANTIAGO.md#bandas-métricas-con-altura-incierta) para dos ejes con error de homografía y altura. Sin cambios en el productor ni en los criterios.
- [Sensibilidad por observación](docs/SANTIAGO.md#tolerancia-por-observación) del certificado de paso material, con umbral conjunto separado y contraste por enumeración.
- [Marcas DEV](docs/SANTIAGO.md#error-mínimo-en-las-marcas-de-la-escena) con prueba de incompatibilidad y ajuste racional por vista. [Espera del replay](docs/DETECTOR_SOAK.md#descomposición-opcional-de-espera) separada por origen temporal con `--diagnose-wait`.
- [Rectitud por fila y ajuste en píxeles](docs/SANTIAGO.md#rectitud-de-las-marcas-y-error-en-imagen) sobre los centros conservados. El auditor de espera coteja rachas, plazos y percentiles cuando hay diagnóstico opcional.
- [Contraste de círculo o recta](docs/SANTIAGO.md#distorsión-radial-y-filas-de-cuatro-marcas) con cajas cerradas para cuatro marcas. Diagnóstico offline sin cambios de admisión.
- [Vídeo virtual a paso material](docs/OFFLINE_VIRTUAL_LAB.md#paso-de-la-base-desde-vídeo). Reproducción FFV1 y variante de luminancia para vídeo con pérdidas, con ida y vuelta, omisiones, abstenciones y resultados por grupo.
