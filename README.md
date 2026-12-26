# Sanvic

Sanvic analiza vídeo en local para detectar objetos, seguir su movimiento
y revisar observaciones en una consola web. Cada revisión conserva el
intervalo observado, la incertidumbre declarada y el motivo de la decisión.

**Estado experimental.** La consola de demostración utiliza datos sintéticos.
Las pruebas con vídeo de desarrollo aún no acreditan la detección de
incidentes en comercios.

Para preparar la revisión de imágenes de desarrollo: [cuadros autorizados por
PTS](docs/REVIEWED_FRAMES.md), [cotejo por copia](docs/CORPUS_BINDING.md)
y [entrega focal Bottle 39](docs/BOTTLE_HANDOFF.md). El [productor local](docs/BOTTLE_HANDOFF.md#producción-local-de-un-brazo)
registra por separado las entradas de cada modelo autorizado. Se mantienen 14/25
criterios de visión. Quedan pendientes el corpus definitivo y la comparación
real con referencias y permisos específicos.

[Instalación](#instalación-y-prueba-básica) · [Studio](#probar-studio) ·
[Consola web](docs/FRONTEND.md) · [Evaluación](#evaluación-con-anotaciones) ·
[Arquitectura](docs/ARCHITECTURE.md) · [Privacidad](#privacidad-y-propiedad-intelectual)

## Estado del MVP — 24 de diciembre de 2026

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

- Motor local con detección YOLOX-S por defecto, NanoDet como alternativa explícita y experimentos DINOv2 separados; seguimiento, geometría, asociación y análisis temporal con abstención ante evidencia insuficiente.
- Entrega de observaciones reales con reloj nativo, persistencia y reintentos sin duplicación (I01).
- Retirada y sustitución controlada del detector en archivo local (R02).
- Studio y consola web de revisión; la demostración de alertas utiliza datos sintéticos.

### Evidencia medida y alcance

| Ensayo | Resultado | Límite |
| --- | --- | --- |
| [Entrega visual DEV](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones) | 614 PTS, tres entregas y tres reintentos reconocidos | No certifica cruce físico |
| [Archivo Mac CPU](docs/ARCHIVE_COST.md) | 1842 inferencias, 4,014 FPS | No acredita tiempo real |
| [Postproceso YOLOX-S](docs/DETECTORES.md) | CPU −38,49 %, 1842 filas idénticas | No equivale a mejora global de FPS |
| [Estabilidad y portabilidad](docs/O03.md) | 144 entregas, 14 702 inferencias en tres campañas | Diferencias numéricas entre arquitecturas; no piloto |
| [Seguimiento #504](https://github.com/SantiagoMB7766/Sanvic/pull/504) | 6,66 → 5,57 ms/cuadro a 640×480; 20,09 → 15,30 ms a 720×1280 | Imágenes generadas, movimiento; no latencia neuronal integral |
| [CI de #504](https://github.com/SantiagoMB7766/Sanvic/actions/runs/51565485539/job/159370942718) | 5301 pruebas superadas, 56 omitidas, 40 subpruebas | Calidad de ingeniería, no precisión en comercios |

### Ruta crítica hacia un MVP validado

1. **C03–C05:** corpus final autorizado, grupos independientes, referencias representativas y auditoría.
2. **M01–M03:** comparación real de candidatos, negativos y condiciones difíciles; selección congelada y TEST reservado.
3. **T03–T04:** validación temporal independiente, omisiones, falsos avisos, cobertura e incertidumbre.
4. **I02 y R01:** integración física de extremo a extremo y trazabilidad final de modelos, datos y evaluaciones.
5. **I03:** aceptación en piloto expresamente autorizado.

El próximo entregable es la [evaluación focal DEV pareada](docs/IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112), condicionada a admisión efectiva de medios, referencias y exports. No consta un par habilitado en el expediente revisado. La reserva independiente tampoco está acreditada. TEST permanece cerrado, V4 congelado y M2 inactivo.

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

<details>
<summary><strong>Estado técnico, resultados de rendimiento y límites de validación</strong></summary>

## Historial técnico — corte del 22 de diciembre de 2026

Un [503 de ingesta](docs/BACKEND.md) puede llegar después de guardar la
alerta. Sin confirmación válida, el adaptador informa de un resultado
incierto. El [evaluador offline](docs/OFFLINE_PHYSICAL_DECISION.md#cancelación-durante-la-lectura)
conserva una cancelación aunque falle también el cierre de la fuente.

El [perfil de picos](docs/ARCHIVE_COST.md#cpu-en-el-cuadro-del-pico) permite
localizar el cuadro más lento del cotejo y de cada transacción, con CPU
de proceso y, en mediciones detalladas, del hilo que hizo el trabajo.

Antes de revisar una alerta sintética se puede [cotejar el detalle con
el evento original](docs/BACKEND.md#cotejar-una-alerta-sintética-antes-de-revisar).
Dos eventos del mismo fixture con idéntico ID de alerta quedan sin confirmar.
Prueba: `python -m pytest -q tests/test_synthetic_reconciliation.py`.

El [diagnóstico de plazos](docs/ARCHIVE_COST.md#diagnóstico-de-plazos)
separa el coste propio del retraso heredado en un archivo. En el lector
de un MOV generado, fraccionar la espera redujo el p95 de retraso del
reloj de 9,74 a 1,00 ms. Falta medirlo con el detector real.
`python -m pytest -q tests/test_archive_deadlines.py`.

La [recuperación en tres escalas](docs/ARCHIVE_COST.md#recuperación-con-tres-mapas)
se puede repartir entre el consumidor y dos auxiliares. Prototipo en el
archivo C: el p95 de observación bajó de 152 a 83 ms. Hubo 153 acuses
tardíos de 720. No se acredita tiempo real. Pruebas sin pesos:
`python -m pytest -q tests/test_archive_maps.py`.

El [lector de Studio](docs/STUDIO.md) valida las cajas y el control
opcional antes de contar el cuadro. Una caja incompleta interrumpe la
lectura. Prueba: `npm --prefix frontend run test -- src/studio/stream.test.ts`.

En el [contraste de entregas individuales en M3](docs/ARCHIVE_COST.md#cadencia-de-detecciones-en-el-m3),
la preparación adelantada y el acuse concurrente redujeron los plazos
incumplidos de 1697 a 1293 sobre 1842 cuadros. Ambos brazos alcanzaron
21,90 FPS integrales; la latencia media del acuse empeoró. Al preparar
también la rejilla antes del tick, otro ensayo dio 22,24 FPS y 647 tardíos
de 1842. **No se han acreditado 24 Hz**. El [cotejo incremental](docs/SUPPORT_AUDIT.md#acuses-individuales-de-archivo)
contrasta cada acuse con el plan y el archivo final. Prueba portable:
`python -m pytest -q tests/test_archive_cadence.py tests/test_release_trace.py`.

En el M3, [YOLOX-S con Core ML experimental](docs/decisions/COREML.md)
procesó los tres archivos DEV a **25,11 FPS sin limitador** al solapar
lectura, seguimiento base e inferencia (16,59 en serie en las mismas
rondas). A 24 Hz, la [entrega por detección](docs/ARCHIVE_COST.md#archivo-solapado-en-el-m3)
llegó a **20,97 FPS** y excedió 609 de 614 plazos. CPU serie sigue siendo
el perfil por defecto. Controles portables:
`python -m pytest -q tests/test_coreml_detector.py tests/test_archive_pipeline.py`.

La [entrega visual de desarrollo](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones)
conservó los 614 cuadros y resultados de YOLOX-S de una sesión real. Un
contraste independiente reconstruyó las tres entregas sin diferencias.
En B se perdió una detección y el brazo híbrido se abstuvo. Para comprobar
el contrato sin medios: `python -m pytest -q tests/test_visual_delivery.py`.

El [MVP local en Mac CPU](docs/R02_WINDOWS.md#cierre-en-mac-cpu) usa
[`run_local_archive`](docs/decisions/VISUAL_DELIVERY.md#custodio-del-mvp-local)
con YOLOX-S y relevo autorizado NanoDet FP32. Tras retirar el titular,
la primera entrega pendiente se rechazó incluso al reabrir el diario.
Dos entregas válidas y ninguna indebida. Para la matriz de ciclo del
detector, ejecutar `python -m tools.r02_matrix` con ambos archivos aprobados.
No necesita cámara ni red. La [verificación por bloques](docs/R02_WINDOWS.md#coste-de-la-verificación-por-bloques)
reduce las copias temporales sin saltarse la lectura íntegra de los pesos.

Antes de congelar el corpus, [contrastar el manifiesto con sus derivados](docs/CORPUS_PROTOCOL.md#parentesco-antes-de-congelar).
El control incluye vínculos transitivos a través de registros excluidos y retiene reservas con exposición desconocida.

El [ejecutable local del comparador](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#ejecutable-local-sobre-el-expediente-existente-2012), `python -m tools.visual_crossing_execute`, reutiliza el perfil archivado y el modelo local verificado sin abrir datos no autorizados.

El comparador pareado `compare_visual_crossing_lab` mide el seguimiento gris y el híbrido sobre una única decodificación, con decisiones y costes separados ([uso](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#comparación-pareada-sobre-la-misma-decodificación-2012)).

El [flujo híbrido visual offline](docs/OFFLINE_VISUAL_CROSSING_STREAM.md#composición-optativa-con-detector-de-objetos-2012) conecta detecciones Bottle del modelo local con el ancla visual y el consumidor temporal, sin rellenar pérdidas ni certificar física.

El [laboratorio de transporte visual](docs/OFFLINE_VIRTUAL_CODEC.md), `python -m tools.virtual_codec --codec MJPG`, compara propuestas de máscara y asociación sobre vídeo comprimido; no acredita el paso físico ni cambia defaults.

El [proveedor de fondo fijo](docs/OFFLINE_VIRTUAL_BACKGROUND.md) de #425 es optativo. `python -m tools.virtual_background` compara segmentación por color, luminancia y referencia vacía; no acredita identidad ni cruce físico. `python -m tools.virtual_tracking` añade [asociación temporal con LK](docs/OFFLINE_VIRTUAL_TRACKING.md) al mismo comparador generado, sin cambiar el productor ni los criterios.

[Admisión histórica DEV](docs/HISTORICAL_DEV_ADMISSION.md) y [laboratorio ACCEL](docs/decisions/ACCEL_280.md): composición de #330/#350/#371 para revisión R3, sin proveedor de autoridad efectivo ni habilitación. La admisión de puntuaciones archivadas no equivale a Run nativo; no acredita el evento físico ni abre TEST.


Ejecutar `python -m tools.virtual_passage` para [detectar pasos desde vídeo generado](docs/OFFLINE_VIRTUAL_LAB.md#paso-de-la-base-desde-vídeo). El ensayo devuelve dirección, intervalo temporal y motivo de abstención. Detecta 4 de 7 pasos previstos, incluidos ida y vuelta dentro del mismo clip. La oclusión y el muestreo a 1 FPS dejan tres omisiones. Requiere dimensiones y condiciones de escena conocidas. La [variante con pérdidas](docs/OFFLINE_VIRTUAL_LAB.md#vídeo-con-pérdidas) admite MJPG, mp4v y VP80 si están disponibles.

[Resultados del Aorus](docs/DETECTOR_SOAK.md#resultados-del-aorus-1912)
con 3600 inferencias por modelo en CPU. Las salidas coinciden con Linux en
estos dibujos. Se detectaron dos periodos lentos de YOLOX-S.
En el [M3](docs/DETECTOR_SOAK.md#contraste-en-mac-cpu-del-2012) los recuentos
coinciden, pero los resultados de YOLOX-S difieren al comparar los bytes.
El [ensayo sostenido de archivo](docs/DETECTOR_SOAK.md#archivo-sostenido-en-el-m3)
en el M3 completó 39 entregas en más de 31 minutos con 7982 inferencias
y sin omisiones. [Contraste nativo de O03](docs/O03.md): la diferencia
aparece en la salida de red, antes de decodificar. Una ULP en las dos
confianzas retenidas, sin cambio de clase ni NMS en el diagnóstico.
[O03 integrado](docs/O03.md#resultados-del-archivo): más de 30 minutos
por destino en M3, Linux y Windows x64, con idénticas decisiones en los
archivos comunes. Las mediciones son de procesamiento local sin cadencia.

El [cuaderno 04](notebooks/04_temporal_bounds.ipynb) calcula cuándo una coordenada podría tocar cero con una velocidad máxima conocida. Distingue entre alcanzar una recta y atravesar el [tramo finito](docs/SANTIAGO.md#t02--frontera-finita-1912), con abstención ante huecos. Sigue pendiente la validación física. El [cuaderno 05](notebooks/05_detector_soak.ipynb) compara coste y memoria de las [3600 inferencias por detector en Linux](docs/DETECTOR_SOAK.md#comparación-linux-del-1912). NanoDet no dio detecciones en los dibujos. Se mantiene YOLOX-S por defecto.

La [relajación dimensional](docs/OFFLINE_VIRTUAL_LAB.md#incertidumbre-dimensional-y-de-extremos) conserva cotas de toda la base cuando dimensiones y extremos tienen incertidumbre externa. 1200 poses generadas; la abstención aumenta con el margen. Sin activación física ni nuevo criterio.

El [cálculo virtual de cotas](docs/OFFLINE_VIRTUAL_LAB.md#cotas-racionales-condicionadas-de-un-cuboide-vertical) resuelve intervalos racionales de toda la base para una caja ideal con dimensiones y cámara conocidas. 720 poses generadas contienen la verdad; no acredita esas hipótesis en vídeo real ni modifica T02.

El [replay virtual DEV](docs/OFFLINE_VIRTUAL_LAB.md#replay-ffv1-mediante-el-importador-y-notebook-02) integra el generador con FFV1, importador y notebook 02. Once clips, siete grupos, comparación de tres reglas diagnósticas con entradas indistinguibles y pérdida explícita; sin entrenamiento, inferencia real ni certificación física.

El [laboratorio virtual cinemático](docs/OFFLINE_VIRTUAL_LAB.md) (#389) separa verdad geométrica racional de BGR/PTS en nueve escenas y siete grupos. Reproduce una ambigüedad espacial (101 imágenes idénticas por par) y una temporal (extremos iguales, trayectoria diferente). No es inferencia neuronal ni validación física; TEST cerrado.

El registro [santiago-mvp-v1](docs/SANTIAGO_PROGRESS.json) de main acredita
**14/25 criterios, 56 %**. [O01](docs/ARCHIVE_COST.md) mide 4,01 FPS de
archivo con YOLOX-S en el Mac CPU. [O02](docs/DETECTORES.md#o02--postproceso-exacto-de-yolox-s-en-mac)
reduce la CPU del postproceso un 38,49 % con salidas idénticas. R02 acredita el ciclo del detector y la entrega
local protegida. I01 acredita la conformidad de las salidas reales
al [contrato de observaciones](docs/decisions/VISUAL_DELIVERY.md).
Ese porcentaje mide criterios integrados, no precisión,
plazo ni preparación comercial. TEST permanece cerrado.
Siguiente paso para [el corpus](docs/CORPUS_PROTOCOL.md): comprobar
permisos por copia, origen y exposición antes de reservar grupos y
justificar condiciones y negativos globales.

El [laboratorio temporal 02](notebooks/02_paired_temporal.ipynb) compara siete variantes de tres métodos sobre seis secuencias generadas. Para comparar resultados DEV, el [cotejo de manifiestos](docs/SANTIAGO.md#procedencia-y-reloj-de-dev) comprueba las fuentes declaradas y los tiempos antes de agrupar sesiones. El [replay de DEV](docs/SANTIAGO.md#reproducción-causal-en-dev) reconstruye las decisiones a partir de las puntuaciones antes de cargar las referencias. El modo opcional con cabeza y pesos locales también recalcula las puntuaciones desde los fotogramas BGR. Las pruebas usan datos generados y un extractor de diagnóstico.

```bash
python -m pytest -q tests/test_temporal_notebook.py tests/test_action_alignment.py tests/test_action_dev_alignment.py tests/test_offline_action_evaluation.py tests/test_offline_action_dino_evaluation.py
```

El [contraste independiente de T02](docs/SANTIAGO.md#contraste-independiente-de-a101-y-a171) confirma separación visual entre los extremos fijados tras corregir la orientación. El [análisis de pose](sanvic/offline_joint_support.py) sigue condicionado a cotas físicas externas.

| Frente | Acreditado | Próxima puerta |
| --- | --- | --- |
| Núcleo y evaluación | Detectores verificados, lectores acotados, evaluación espacial/temporal e informes con omisiones | Calidad y coste representativos; sin cambiar defaults por dibujos |
| Corpus Y16 | MAN37 r2 conserva 38 respuestas y 323 cajas originales. [QA11 individual conciliada](docs/C04_QUALITY.md#referencia-conciliada-ref20): 11 hojas, 89 decisiones y 92 cajas. [Cotejo poscierre sintético](docs/C04_POSTSEAL.md) separado | Justificar negativos, condiciones y grupos del ámbito objetivo. Conservar las alertas externas a QA11 y las reservas por separado |
| Retirada R02 y coste O01/O02 | [Ciclo y publicación en destino](docs/R02_WINDOWS.md#cierre-en-mac-cpu), [referencia integral](docs/ARCHIVE_COST.md) y [postproceso exacto](docs/DETECTORES.md) | Validar la estabilidad prolongada y portabilidad del motor completo |
| V4 histórico / T02 | Original y derivado recuperados; cabeza, fuentes y correspondencia temporal de la traza cotejables | Diseño histórico #348 integrado; composición #416 integrada. Faltan custodia efectiva, plan adoptado y concesión exacta; cruce T01 por separado |
| Studio | [Cotejo #340](docs/STUDIO_ONE.md) independiente 1/1: cuadro 75 contra AVI y misma revisión tras reinicio y reentrega | Acreditar salida autorizada del productor vinculada al clip y custodia efectiva por rango |
| Laboratorio DEV | [Soporte temporal y exposición](docs/ACTION_DEV_ONE.md) de una referencia; [replay fabricado](docs/STUDIO_DEV.md) con retirada antes del commit SQLite | Cotejar procedencia, cobertura y concesión vigente antes de cualquier uso real. Ambos ensayos están aislados de Studio |
| Aorus Windows | Preflight, transporte NTFS y replay generado acreditados en sus expedientes | Proveedor físico, escena acordada y medición integral; reutilizar pruebas anteriores |

El [seguimiento visual offline](docs/OFFLINE_BOTTLE_TRACKING.md) mejora el
diagnóstico DEV de 324 a 496 hipótesis en 614 cuadros y conserva 118
desconocidos de la oclusión. Las 614 observaciones físicas se abstienen:
faltan evidencias externas de huella, apoyo, continuidad y cota.
[T02 integrado](docs/SANTIAGO.md#t02-integrado-el-20122026) cubre el componente temporal con esas entradas.

El [cálculo de intervalos de cadenas visuales](docs/OFFLINE_CHAIN_BRACKETS.md)
contrasta sensibilidad temporal frente a incertidumbre adicional sobre 1399
cadenas DEV, sin confundirlas con eventos ni acreditar tolerancia física.
[#367](https://github.com/SantiagoMB7766/Sanvic/pull/367) integrada con 12/12
controles: 43 brackets condicionados, no eventos; 19 en el eje a margen
adicional cero. [Cotejo R3 pendiente](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7817168920)
para decidir si la evidencia por punto material es admisible bajo T01.
El fundador ya entregó todas las medidas disponibles; trabajar con A/B/C
sin pedir otra cámara, repetir capturas o elegir tolerancias por resultado.

El [consumidor temporal visual por clip](docs/OFFLINE_VISUAL_CROSSING_TRIAL.md)
reutiliza las trazas DEV de A/B/C y devuelve cruce, no cruce y abstención
respectivamente, con sus pérdidas y exposición, sin adoptar aún un productor
físico ni inferir precisión de tres clips.

El [flujo directo de cruce visual](docs/OFFLINE_VISUAL_CROSSING_STREAM.md)
une frames, tracker, proyección y decisión sin traza intermedia. Una pasada
real de A/B/C reproduce cruce, no cruce y abstención (614/614 PTS y EOF);
9,964 s de pared para 25,413 s de span, solo DEV en host local. No requiere
medidas ni cámaras adicionales, no es aún productor físico de runtime.

El [registro temporal de marcas estáticas](docs/OFFLINE_STATIC_REGISTRATION.md)
contrasta H fija con correcciones de imagen sobre 614 cuadros DEV; la deriva
observada no se convierte en calibración ni continuidad física.

El [extractor local del borde basal](docs/OFFLINE_BASE_RIM.md) añade ajuste
elíptico y rechazo de arcos incompletos o anillos ambiguos. El diagnóstico
inicial conserva la abstención; la huella física sigue sin corroborarse.
La [agrupación de arcos fragmentados](docs/OFFLINE_RIM_FRAGMENTS.md) integrada
por #357 conserva dos asociaciones visuales ambiguas en la foto y ninguna en
A0. La vectorización del grafo mantiene las cadenas exactas, sin acreditar
huella, apoyo, continuidad ni cota física.

El [diagnóstico de inclinación de cámara](docs/OFFLINE_BASAL_ARC.md#nueva-medición-y-evaluador-de-inclinación-1712)
utiliza la altura lente–suelo y la homografía nominal; ~16,5° de cuerpo
es una hipótesis DEV, no calibración física. El evaluador offline reutiliza
la invariante por H y mantiene el detector principal intacto. #364 integrada
con CI12/12; el fundador corroboró después 16,5–17° con transportador.
La [transferencia analítica](docs/OFFLINE_BASAL_ARC.md#corroboración-angular-externa-y-transferencia-analítica-1712)
reduce la sensibilidad nominal de tapa a base, sin certificar contacto.

</details>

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
Próximo: cotejo independiente y traza real autorizada.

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
independientes y reglas fijadas antes de medir.

<details>
<summary>Calibración, tolerancias y diagnósticos de desarrollo</summary>

El laboratorio T02 calcula [bandas métricas con altura incierta](docs/SANTIAGO.md#bandas-métricas-con-altura-incierta) bajo calibración externa. También calcula la [tolerancia por observación y conjunta](docs/SANTIAGO.md#tolerancia-por-observación). El [ajuste de las marcas DEV](docs/SANTIAGO.md#error-mínimo-en-las-marcas-de-la-escena) descarta 1 mm por eje en las cuatro vistas. El [contraste de rectitud](docs/SANTIAGO.md#rectitud-de-las-marcas-y-error-en-imagen) localiza la mayor discrepancia en la fila inferior. Las ocho filas descartan que baste una [distorsión de división de un parámetro](docs/SANTIAGO.md#distorsión-radial-y-filas-de-cuatro-marcas) con medio píxel de error por eje. Sigue pendiente acreditar las cotas físicas en movimiento. El [diagnóstico de espera](docs/DETECTOR_SOAK.md#descomposición-opcional-de-espera) es optativo.

</details>

## Desarrollo y reproducibilidad

El [estado del proyecto](docs/CONTINUAR.md) reúne los entregables, las
dependencias y los comandos de verificación. El [registro de criterios](docs/SANTIAGO_PROGRESS.json)
distingue los resultados acreditados de los ensayos exploratorios.
Para contribuir, consulta las [reglas de desarrollo](AGENTS.md),
la [coordinación del equipo](READMEAI.md) y el [relevo técnico](docs/SANTIAGO_CHAT_HANDOFF.md).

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

