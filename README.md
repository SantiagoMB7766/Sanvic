# Sanvic

Sanvic analiza vídeo en local para detectar objetos, seguir su movimiento
y revisar observaciones en una consola web. Cada revisión conserva el
intervalo observado, la incertidumbre declarada y el motivo de la decisión.

**Estado experimental.** La consola de demostración utiliza datos sintéticos.
Las pruebas con vídeo de desarrollo aún no acreditan la detección de
incidentes en comercios.

**[Siguiente paso y reparto de tareas](docs/CONTINUAR.md)** ·
[Registro de criterios](docs/SANTIAGO_PROGRESS.json) ·
[Cuadernos](#cuadernos-de-análisis)

[Instalación](#instalación-y-prueba-básica) · [Studio](#probar-studio) ·
[Consola web](docs/FRONTEND.md) · [Evaluación](#evaluación-con-anotaciones) ·
[Arquitectura](docs/ARCHITECTURE.md) · [Privacidad](#privacidad-y-propiedad-intelectual)

[Cruces con comprobación del fondo](docs/OFFLINE_BACKGROUND_GUARD.md) ·
Laboratorio opcional para interrumpir la sesión si cambia el encuadre.

[Comparación offline de asociaciones multibotella](docs/OFFLINE_MULTI_PAIRED.md) ·
Ensayo generado de errores y pérdidas por pista, sin activación en producto.

**[AutoLabel: preparar anotaciones de botellas](docs/AUTOLABEL.md)**.
En un entorno de desarrollo instalado en Mac o Linux, ejecuta
`python tests/autolabel/demo.py` y abre en Chrome el enlace local que imprime.
La demo desechable usa dibujos y propuestas simuladas. El editor permite
corregir cajas, revisar zonas sin detecciones, recuperar revisiones y sellar
una entrega TRAIN asistida. La [revisión individual de CIERRE40](docs/CONTINUAR.md#siguiente-paso)
ya terminó. Diez posiciones quedan fuera de las referencias exhaustivas.

## Estado del MVP — 2 de enero de 2027

**14 de 25 criterios integrados (56 %)** según el [registro oficial](docs/SANTIAGO_PROGRESS.json).
Este porcentaje mide entregables acreditados, no precisión del modelo ni preparación comercial.

| Área | Integrados | Pendientes |
| --- | ---: | --- |
| Fundamentos matemáticos y herramientas | 5/5 | — |
| Corpus y datos | 2/5 | C03–C05 |
| Evaluación de modelos | 0/3 | M01–M03 |
| Análisis temporal | 2/4 | T03–T04 |
| Rendimiento | 3/3 | — |
| Integración y piloto | 1/3 | I02, I03 |
| Trazabilidad y liberación | 1/2 | R01 |

### Qué funciona actualmente

- [Localización del borde de la base en vídeo móvil](docs/OFFLINE_BASE_RIM.md#medición-durante-la-captura-móvil). El host puede buscar una elipse en una zona indicada durante la misma captura. Necesita calibración externa y evidencia independiente de apoyo.

- [Separación entre la base y la mesa](docs/CONTACT_TRANSITION_LAB.md#medición-de-separación-en-una-vertical-calibrada) en una vista calibrada. El host puede calcular un intervalo en micrómetros con mediciones externas. Si se oculta la base sin una cota fiable, se conserva la incertidumbre.

- [Perfil móvil y revisión asistida](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#móvil-horizontal-y-anotación-asistida) opcionales en el host privado. Se puede comprobar el original antes de calibrar y localizar los intervalos sin seguimiento en la entrega verificada. El [contraste de contacto por ventanas](docs/CONTACT_TRANSITION_LAB.md#contraste-con-referencias-externas) mide omisiones y conserva la incertidumbre temporal. Studio conserva correcciones por cuadro. Falta validar I02 con un modelo autorizado y referencias independientes.
- Motor local con detección YOLOX-S por defecto, NanoDet como alternativa explícita y experimentos DINOv2 separados; seguimiento, geometría, asociación y análisis temporal con abstención ante evidencia insuficiente.
- Entrega de observaciones reales con reloj nativo, persistencia y reintentos sin duplicación (I01).
- Retirada y sustitución controlada del detector en archivo local (R02).
- Studio y consola web de revisión; la demostración de alertas utiliza datos sintéticos.

### Laboratorios de seguimiento integrados (sin activación en producto)

- [Asociación multibotella](docs/OFFLINE_MULTI_BOTTLE.md) y [cruce por semilla](docs/OFFLINE_MULTI_CROSSING.md): exclusividad, pérdida individual y continuidad explícita con geometría externa.
- [Evaluación temporal por semilla y sesión](docs/OFFLINE_MULTI_CROSSING_EVALUATION.md): conserva omisiones y abstenciones; distingue exposición objeto-tiempo y cámara-tiempo.
- [Comparación pareada](docs/OFFLINE_MULTI_PAIRED.md), [flujo visual](docs/OFFLINE_MULTI_VISUAL.md) y [veto de fondo](docs/OFFLINE_BACKGROUND_GUARD.md): contrastes opcionales. Una región parcial no acredita continuidad; un desplazamiento o pérdida del fondo puede interrumpir la escena.

Tras un corte, el [reinicio explícito](docs/OFFLINE_BACKGROUND_GUARD.md#reinicio-explícito-después-de-un-corte) permite evaluar nuevas pistas con el reloj original. En 48 cruces programados con imágenes generadas, se pasó de 18 a 30 aciertos y quedaron 18 omisiones. Las pistas de distintos tramos permanecen separadas.

Los cambios de [#548](https://github.com/SantiagoMB7766/Sanvic/pull/548), [#550](https://github.com/SantiagoMB7766/Sanvic/pull/550) y [#552–#555](https://github.com/SantiagoMB7766/Sanvic/pull/555) están integrados. No habilitan nuevos perfiles ni acreditan detección de incidentes. Las variantes locales de apariencia y oclusión siguen fuera del producto.

### Evidencia medida y alcance

| Ensayo | Resultado | Límite |
| --- | --- | --- |
| [Entrega visual DEV](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones) | 614 PTS, tres entregas y tres reintentos reconocidos | No certifica cruce físico |
| [Archivo Mac CPU](docs/ARCHIVE_COST.md) | 1842 inferencias, 4,014 FPS | No acredita tiempo real |
| [Postproceso YOLOX-S](docs/DETECTORES.md) | CPU −38,49 %, 1842 filas idénticas | No equivale a mejora global de FPS |
| [Estabilidad y portabilidad](docs/O03.md) | 144 entregas, 14 702 inferencias en tres campañas | Diferencias numéricas entre arquitecturas; no piloto |
| [Seguimiento #504](https://github.com/SantiagoMB7766/Sanvic/pull/504) | 6,66 → 5,57 ms/cuadro a 640×480; 20,09 → 15,30 ms a 720×1280 | Imágenes generadas, movimiento; no latencia neuronal integral |
| [Studio generado](docs/STUDIO_JOBS.md#reloj-de-los-segmentos-y-reanudación) | Reanudación en el cuadro 512 con perfiles de 600 y 1500 | Prueba del transporte y del diario, sin inferencia |
| [Evaluación pareada](docs/BOTTLE_HANDOFF.md#evaluación-de-la-entrega) | Cotejo de cuatro flujos, ambigüedad por instancia y [calidad y alarmas por condición](docs/BOTTLE_HANDOFF.md#interpretar-las-condiciones) | Falta una entrega real con permiso de evaluación |
| [Asociaciones #553](docs/OFFLINE_MULTI_PAIRED.md) | 21 673 aciertos y 126 enlaces erróneos en base; 6617 y 26 con veto, 6617 y 25 con coincidencia; 36 000 posiciones generadas | El veto pierde 15 056 aciertos; conservar la base |
| [Fondo #555](docs/OFFLINE_BACKGROUND_GUARD.md) | 154 → 0 admisiones fuera de cota, 628 → 555 dentro; 1102 casos generados | Menor cobertura válida; no activar en producto |

### Ruta crítica hacia un MVP validado

1. **C03–C05:** corpus final autorizado, grupos independientes, referencias representativas y auditoría.
2. **M01–M03:** comparación real de candidatos, negativos y condiciones difíciles; selección congelada y TEST reservado.
3. **T03–T04:** validación temporal independiente, omisiones, falsos avisos, cobertura e incertidumbre. [Medir confirmaciones por plazo](docs/SANTIAGO.md#confirmaciones-por-plazo) y [comprobar la sensibilidad por grupo](docs/SANTIAGO.md#sensibilidad-por-grupo).
4. **I02 y R01:** integración física de extremo a extremo y trazabilidad final de modelos, datos y evaluaciones.
5. **I03:** aceptación en piloto expresamente autorizado.

**Próximo paso.** Completar el expediente prospectivo autorizado y disjunto de desarrollo, las referencias independientes y la adjudicación de los casos resolubles de Bottle 39. Conservar los pendientes de custodia y derechos sin repetir verificaciones acreditadas. En paralelo, medir pérdidas por sesión, textura, oclusión, cambios de encuadre y tiempo de confirmación, sin unir tramos discontinuos ni elegir perfiles por resultados sintéticos.
Las 18 botellas de [QA11](docs/CORPUS_GROUP_SUPPORT.md) en validación proceden de una sola imagen; no representan 18 grupos independientes. TEST sigue cerrado, V4 congelado y M2 inactivo.

Santiago lidera evaluación independiente, geometría, seguimiento, temporalidad e integración; Miguel lidera corpus y entrenamiento experimental. Véase [equipo](docs/TEAM.md), [roadmap](docs/ROADMAP.md) y [continuación](docs/CONTINUAR.md).

## Primeros pasos

| Objetivo | Punto de partida |
| --- | --- |
| Probar el motor | [Instala el entorno con Python 3.12](#instalación-y-prueba-básica) y ejecuta la prueba básica. |
| Revisar alertas | [Inicia la consola local](docs/FRONTEND.md), abre **Ver pendientes** y consulta el detalle antes de confirmar o descartar una observación. |
| Analizar un vídeo de ejemplo | [Abre Studio en macOS](#probar-studio) y selecciona **Iniciar demo**. |
| Evaluar resultados | Consulta el [protocolo del corpus](docs/CORPUS_PROTOCOL.md) y las [pruebas con anotaciones](#evaluación-con-anotaciones). |

[![Panel de Sanvic con seis alertas sintéticas pendientes de revisión](docs/screenshots/sanvic-frontend/dashboard.png)](docs/FRONTEND.md)

[Ver la revisión en móvil](docs/screenshots/sanvic-frontend/revision-movil.png)

## Cuadernos de análisis

Usa el entorno del proyecto con la raíz del repositorio como directorio
de trabajo. Ejecuta las celdas en orden y evita guardar rutas o salidas privadas.

| Cuaderno | Pregunta que responde |
| --- | --- |
| [01 · Evaluación temporal](notebooks/01_temporal_evaluation.ipynb) | ¿Cómo se cuentan un acierto, una falsa alarma y una omisión? |
| [02 · Comparación temporal](notebooks/02_paired_temporal.ipynb) | ¿Qué cambia entre reglas cuando los tiempos son irregulares? |
| [03 · Comparación por grupos](notebooks/03_grouped_object_comparison.ipynb) | ¿Qué diferencia oculta el promedio al retirar un grupo? |
| [04 · Límites temporales](notebooks/04_temporal_bounds.ipynb) | ¿Cuándo permiten las cotas físicas descartar un contacto? |
| [05 · Coste de los detectores](notebooks/05_detector_soak.ipynb) | ¿Qué coste, dispersión y uso de memoria muestran dos informes locales? |

Los cuatro primeros usan datos generados. El quinto arranca sin informes.
Las pruebas de los cinco funcionan sin Jupyter ni pesos externos.

```bash
python -m pytest -q tests/test_temporal_notebook.py tests/test_object_comparison_notebook.py tests/test_offline_temporal_bounds.py tests/test_detector_soak_summary.py
```

[Historial técnico del 22 de diciembre](https://github.com/SantiagoMB7766/Sanvic/blob/d6818a5a335aee508a8b50a2acece1a718718fb7/README.md#historial-técnico--corte-del-22-de-diciembre-de-2026) · [Cambios posteriores](CHANGELOG.md)

## Probar Studio

En macOS, con el entorno preparado, abrir `./Sanvic-Studio.command` →
Revisión → **Iniciar demo**. La señal funciona sin pesos ni PyAV.
Con el paquete generado canónico #288, `./Sanvic-Studio.command --demo`
permite revisar y recuperar decisiones. El historial de vídeos es de pestaña;
las decisiones se consultan al servicio. [Instalación y límites](docs/STUDIO.md).

La inferencia completa, cámara IA, trabajos generados y fuente progresiva
son laboratorios opt-in. Su estado y condiciones están en
[Studio](docs/STUDIO.md), [Jobs](docs/STUDIO_JOBS.md),
[MVP16](docs/MVP16.md) y [GENERATED_STREAM.md](docs/GENERATED_STREAM.md).
No habilitar una ruta privada porque una demo generada haya pasado.

[Auditoría de apoyo #280](docs/SUPPORT_AUDIT.md): `python -m tools.support_audit I01 I02 R01 R02 --json`
consulta el registro oficial. Cotejos offline separados para entregas v1 y diario
generado. El host de ensayo comprueba la receta al conceder el trabajo,
revalida el permiso en las consultas del trabajador y rechaza retirar
trabajos vivos de otra receta.
Studio permite [revisar las observaciones confirmadas del detector](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#lectura-directa-del-diario-del-detector)
directamente desde el diario local. Requiere un host autorizado. La lectura
no repite la inferencia. Falta el contraste físico con referencias independientes.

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

[Paso visual con webcam](docs/WEBCAM_DEMO.md#paso-visual-de-una-etiqueta) · En Windows, abre `tools/webcam/Seguir-Etiqueta.cmd` con el entorno preparado. También puedes usar `python -m tools.visual_live`. La vista sigue una etiqueta desde el recuadro inicial y muestra el sentido y el intervalo de paso. YOLOX-S local optativo en los dos extremos. Sin grabación ni decisión física.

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
Antes de adquirir más ejemplos se puede [calcular cuántas familias distintas faltan](docs/GROUP_BUDGET.md) cuando varias condiciones compiten por las mismas escenas.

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

Para obtener también un JSONL por sesión en este ejemplo sintético, añadir `--sessions-report reports/sessions.jsonl --partition train` al comando de evaluación. No abrir el TEST reservado. Crear previamente `reports/`. La partición (`train`, `validation` o `test`) es una declaración del responsable del corpus; no comprueba por sí sola que las sesiones de ajuste y test sean distintas. El informe conserva cobertura y omisiones, no acumula sesiones en memoria y solo se publica tras validar las entradas completas.

Dos informes completos se comparan con `python -m sanvic.compare_objects --baseline reports/base.jsonl --candidate reports/candidate.jsonl`. Exige las mismas anotaciones, partición, umbrales y sesiones; valida conteos, cobertura y cierre antes de devolver diferencias candidato−base. `--sessions-report reports/deltas.jsonl` añade diferencias por sesión sin acumularlas en memoria. Comandos y límites en [COMPARACION_OBJETOS.md](docs/COMPARACION_OBJETOS.md). La [revisión 022](docs/EXPERIMENTO_022.md) corrige IoU en geometría de escala extrema y evita construir deltas por sesión cuando solo se solicita el resumen global, con validación completa conservada.

Para referencias exhaustivas de una sola clase, usar la [proyección por clase y el diagnóstico de negativos](docs/COMPARE_GROUPED_OBJECTS.md). La [ruta de diagnóstico Bottle 39](docs/IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112) exige autorización vigente por copia y evaluación; los exports de ingeniería y los permisos cerrados de auditoría no la sustituyen.
En TRAIN, [preparar las referencias por foto](docs/BOTTLE_REFERENCE.md) a partir de decisiones adjudicadas y comprobar los huecos antes de solicitar una entrega pareada.
[Comprobar la cobertura por condición](docs/BOTTLE_COVERAGE.md) permite identificar familias que compiten por varias plazas y medir el efecto de perder un grupo.
Para el clasificador experimental, [preparar las propuestas de TRAIN](docs/BOTTLE_BATCH.md) y localizar las botellas sin ejemplos utilizables.
Antes de ejecutar, [cotejar las dos solicitudes de TRAIN](docs/BOTTLE_PAIR.md) y el tiempo de vigencia que comparten.

El barrido se ejecuta con `python -m sanvic.presence_experiment --output-dir reports/presence-run`; crear antes `reports/` y elegir un directorio nuevo. No carga una red salvo que se indique `--model`. Separa oportunidades por admisión y detecciones emparejadas, conserva todos los omitidos y limita el contraste neuronal a un subconjunto fijado previamente. Comandos, salidas y métricas en [PRESENCIA.md](docs/PRESENCIA.md).

## Qué se ha comprobado y qué falta

El [informe de validación física](docs/SANTIAGO.md) distingue herramientas matemáticas,
pruebas generadas y evidencia física. El [roadmap](docs/ROADMAP.md) conserva
las puertas de calidad, recursos, integración y piloto. Las optimizaciones
anteriores tienen sus recetas en `docs/EXPERIMENTO_*.md`; los ahorros aislados
no implican menos CPU, RSS o energía del producto completo.

Las pruebas con modelos requieren archivos locales explícitos. Las omisiones
opt-in no se cuentan como pases. [SECURITY.md](SECURITY.md) contiene el lock,
Ruff, auditoría estricta y los controles administrativos todavía pendientes.

### Seguimiento y validación física

El [laboratorio de seguimiento](docs/OFFLINE_BOTTLE_TRACKING.md) combina
imágenes, detecciones y evidencias independientes de contacto. Si falta
calibración o se pierde la continuidad, el sistema puede abstenerse.
Queda por validar el cruce en movimiento y su retraso con referencias
independientes y reglas fijadas antes de medir. Los laboratorios multibotella
y de fondo mantienen la incertidumbre explícita: una pérdida terminal no
recupera identidad y el veto global de escena puede descartar cruces válidos.
Antes de considerar una activación, comparar cobertura, omisiones, enlaces
erróneos, falsos avisos y coste por sesión y familia; no extrapolar a piloto.

<details>
<summary>Calibración, tolerancias y diagnósticos de desarrollo</summary>

El laboratorio T02 calcula [bandas métricas con altura incierta](docs/SANTIAGO.md#bandas-métricas-con-altura-incierta) bajo calibración externa. También calcula la [tolerancia por observación y conjunta](docs/SANTIAGO.md#tolerancia-por-observación). El [ajuste de las marcas DEV](docs/SANTIAGO.md#error-mínimo-en-las-marcas-de-la-escena) descarta 1 mm por eje en las cuatro vistas. El [contraste de rectitud](docs/SANTIAGO.md#rectitud-de-las-marcas-y-error-en-imagen) localiza la mayor discrepancia en la fila inferior. Las ocho filas descartan que baste una [distorsión de división de un parámetro](docs/SANTIAGO.md#distorsión-radial-y-filas-de-cuatro-marcas) con medio píxel de error por eje. Sigue pendiente acreditar las cotas físicas en movimiento. El [diagnóstico de espera](docs/DETECTOR_SOAK.md#descomposición-opcional-de-espera) es optativo.

</details>

## Desarrollo y reproducibilidad

El [estado del proyecto](docs/CONTINUAR.md) reúne los entregables, las
dependencias y los comandos de verificación. El [registro de criterios](docs/SANTIAGO_PROGRESS.json)
distingue los resultados acreditados de los ensayos exploratorios.
Para contribuir, consulta las [reglas de desarrollo](AGENTS.md),
la [coordinación del equipo](READMEAI.md) y el [relevo técnico](docs/CONTINUAR.md#recuperar-una-sesión-sin-el-chat).

## Código y documentación

[Arquitectura](docs/ARCHITECTURE.md) · [Interfaces](docs/INTERFACES.md) ·
[Equipo](docs/TEAM.md) · [Flujo de desarrollo](docs/DEVELOPMENT_WORKFLOW.md) ·
[Backend](docs/BACKEND.md) · [Consola](docs/FRONTEND.md) ·
[Operación local](docs/LOCAL_OPS.md) · [TFG](docs/TFG.md) ·
[Historial](CHANGELOG.md) · [Terceros](THIRD_PARTY_NOTICES.md).

Los cortes anteriores del README se conservan en
[Git, antes de esta limpieza](https://github.com/SantiagoMB7766/Sanvic/blob/5e28e00cc57da80c3047d0ac7c96ab2e52df006a/README.md).
Los experimentos y contratos versionados mantienen sus referencias originales.

## Privacidad y propiedad intelectual

No publicar grabaciones de personas, credenciales, URL privadas, datos personales ni pesos privados. No implementar identificación biométrica, historiales personales entre cámaras o puntuaciones individuales de peligrosidad. Las futuras incidencias exigirán revisión humana. Los pesos públicos no se incluyen en el repositorio. La licencia del código propio de Sanvic sigue pendiente de acuerdo de socios; la de sus componentes externos no sustituye ese acuerdo.

