# Sanvic

**[Probar Studio en el Mac](docs/STUDIO.md#demo-rápida-en-macos).** Con el entorno
preparado abre `./Sanvic-Studio.command` → Revisión → **Iniciar demo**. La señal
funciona sin pesos ni PyAV. Con el replay generado y `--actions` puedes pasar
del resultado a su confirmación, revisarla y recuperarla al volver a entrar.
El historial de vídeos es de pestaña; el de decisiones se consulta al servicio.
Con el paquete generado #288, `./Sanvic-Studio.command --demo` abre la demo
revisable. En **Historial de acciones y revisiones → Solo pendientes** puedes
ordenar el lote, abrir el cuadro y retomar un borrador de la misma sesión.

La composición #320 (cadencia y EOF) se integró en `96600a3` y el laboratorio
de [trabajos generados de Studio](docs/STUDIO_JOBS.md) #321 en `5c34323`.

El [arranque local de Studio](docs/STUDIO.md#conexión-al-arrancar) verifica
servicio e interfaz antes de abrir el navegador.
Si el build está incompleto, la Terminal indica la etapa y vuelve a probar
sin abrir otra instancia.

En modo aislado y opt-in: 600/1500 cuadros, DINOv2 y V4 CPU, pausa en EOF,
recuperación y revisión local. Desactivado por defecto. Siguiente paso:
contrastar la continuidad del dibujo progresivo sin trasladar identidades
entre cortes ni habilitar fuentes reales.

[Fuente progresiva de mesa](docs/GENERATED_STREAM.md) · diagnóstico offline
con `python -m tools.generated_stream --frames 100`. Solo dibujo, sin
inferencia ni dispositivos. Incluye la sonda de hipótesis conjuntas de #280.

[Recepción de revisiones de corpus](docs/REVIEW_INTAKE.md): cotejo offline de
exports de imágenes, vinculación con originales y separación de dudas/omisiones.
No adjudica ni acredita revisión humana independiente. C03–C05/T02–T04 siguen
pendientes; progreso oficial 8/25 (32 %), TEST cerrado.
La cola exacta conserva diferencias de cajas aunque superen IoU y distingue
dudas de ausencia. Los recibos externos registran confirmaciones humanas sin
reescribir los exports ni adjudicar automáticamente referencias.

[#280 · Custodia y conexión offline](docs/decisions/ACCEL_280.md) (candidato R3):
lector del cierre DEV único, cotejo del reloj absoluto con el intento autenticado,
QA selectivo, recibos BGR y prueba de retirada. `python -m pytest -q tests/test_accel_*.py`.
Sin conexión al servicio ni permisos de ejecución. Siguiente paso: cotejo
independiente y recuperar el vínculo histórico y el permiso específico de
`Comparison`. `evaluate_lab` conserva el diagnóstico de reloj local.

[MVP16](docs/MVP16.md) y [EOF](docs/decisions/MVP16.md): transporte
aislado, acuse antes de confirmar SQLite, terminal del último segmento
y revisión ciega.

Studio ofrece una [demostración guiada y un prototipo R3](docs/STUDIO.md#mesa-mvp15).
Con V4 local, usa «Iniciar demostración con IA» para el ejemplo de 50 cuadros.
La inferencia completa de 600/1500 y la cámara IA se han ensayado en laboratorio;
siguen fuera del lanzador. Próximo paso: cotejar el contrato de progreso,
autorización y evidencia antes de activar la ruta experimental.

Ensayo opcional de [preparación de vídeos largos](docs/STUDIO.md#preparación-temporal-de-vídeos-generados) para #280. En POSIX con PyAV, añade `--rehearse-import` al lanzador de Studio. Solo ejemplos generados de 24 y 60 segundos. En macOS abre `Sanvic-Studio.command` con las dependencias instaladas. Incluye bloqueo por vídeo, cámara simulada y muestreo neuronal opcional sin guardar alertas.

Studio para #280, integrado en #311. El perfil V4 solo admite ejemplos generados. El cambio de perfil conserva el resultado anterior en el historial. La revisión distingue el total de las acciones filtradas. La recuperación comprueba la desconexión antes de enviar el primer evento. Al caducar la credencial, Studio cancela la inferencia local y deja de enviar cuadros. La admisión privada DEV sigue desactivada.

Backend experimental: los escritores de una misma instancia de `Repository`
esperan por orden de llegada. La espera se descuenta del segundo de bloqueo
SQLite; otros procesos y lectores siguen sujetos a SQLite. Comprobar con
`python -m pytest -q tests/test_backend.py tests/test_local_ops_loadtest.py`.

[Studio #280 · reproductor, inferencia CPU y revisión generada](docs/STUDIO.md)
— borrador local opt-in: con el entorno de desarrollo y la consola compilada,
`.venv/bin/python -m tools.studio`. Sin datos privados ni pesos incluidos.
El consumidor comprueba agenda y costes antes de guardar resultados.
En Studio visual, vuelve a autorizar después de ajustar la base. Si se corta
la entrega, abre Historial local V4 y recupera solo el resultado ya guardado.
Experimento adicional: [anclaje y V4 sobre dibujo generado](docs/STUDIO.md#ensayo-v4-generado).
Studio visual permite elegir o arrastrar los MP4 generados junto al fichero
de acceso, reanclar entre dos segmentos, recuperar entregas, abrir el cuadro
de confirmación desde la alerta y retirar evidencia local del historial V4.
Requiere trabajador privado verificado localmente. Siguiente puerta: cotejo
independiente de implementación y del extractor desde píxeles. Sin entrada privada.

Último cierre Santiago (14-12-2026): #285 integrada en a76e78db tras E2E generado y ambos cotejos. Censura r1 adoptada con recibo privado, TEST sigue sin candidato autorizado. #301 acredita10/10NTFS por Python3.12 y3.14. Integrada en 93169bf6. Studio#300 corrigió sus seis vectores; el recotejo detectó paddingBGR160×90 y se corrigió en #302 sin alterar reloj ni contrato. V4 en recuperación privada; no otro entrenamiento. Progreso oficial8/25,32%.

Transferencia privada Windows: corrección R3 integrada, hash externo obligatorio en split, bloqueo nativo NTFS y snapshots separados. Validación solo con archivos generados pequeños; no repetir los paquetes ya preparados. Prueba NTFS acreditada: 10/10 en Python 3.12 y 10/10 en 3.14.

[Demo de acciones #280: arranque, anotación, recuperación y entrega generada](docs/ACTION_RUN.md) · checkouts experimentales separados.

Prototipo de visión artificial local para investigar acontecimientos observables en vídeo. Proyecto empresarial y base de investigación del TFG de Matemáticas e Ingeniería de Software.

## Estado actual — 14 de diciembre de 2026

**Demo local de acciones (#280).** Tras la [preparación inicial](docs/ACTION_DEMO.md),
`.venv/bin/python -m tools.action_demo` abre un servicio local con productor, API v1,
SQLite y consola. Probado en Chromium: levantar, revisar, reiniciar y reenviar sin duplicar.
También admite `--generated` con el replay neuronal exacto de símbolos de #288.
El E2E generado independiente pasa con el par canónico existente: dos cierres,
dos abstenciones, revisión persistida y reenvío tras reinicio, sin reentrenar.
Es una prueba generada; no mide reconocimiento de acciones reales.

**14/12 · custodia TEST y siguiente puerta.** V9 y su propuesta de evaluación
están congeladas en Drive privado. DEC-S-ACTION-CENSOR r1 conserva censuras y
desconocidos separados del denominador binario y las omisiones completas del
original; adopción bilateral r1 confirmada, pendiente de candidato compatible
congelado antes de autorizar scores TEST. V4 y la revisión independiente DEV se reutilizan
sin otro ajuste. Studio #300 permanece en borrador por cotejo R3; la corrección
Windows del transporte requiere acuerdo y prueba nativa sobre archivos generados.
8/25 (32 %), sin criterio nuevo por pruebas o integraciones.

**14/12 · admisión r2 integrada y preparación recibida.** #296–#299 y #290 integradas; Miguel confirma la recepción y relectura de los 22 segmentos TRAIN/DEV. Los originales y los 32 segmentos verificados se reutilizan. Se consolidan #291/#292 conservando su código: recuperación del lote sin importar de nuevo, navegación de pendientes y aviso de espacio. Las referencias TEST siguen bajo revisión independiente, sin sello ni predicciones consultadas; la inspección parcial no acredita exposición exhaustiva. Falta anotar TRAIN/DEV y entrenar el candidato antes de comparar calidad y recursos. 8/25 (32 %), sin criterio nuevo.

**14/12 · reloj r2 cotejado con los originales.** Miguel acepta r2 y publica [#299](https://github.com/SantiagoMB7766/Sanvic/pull/299) `70365d5c`; codificación/relectura independiente de los 32 segmentos conserva los 7.632 cuadros, todos los PTS, índices, parentescos y orientación registrados. Tres tomas independientes confirmadas por el fundador. [Expediente y límites](docs/ACTION_LONG_SESSIONS.md): admisión técnica en borrador comprobada, sin lote etiquetado listo para entrenar; referencias TEST pendientes de adjudicación/sello y ninguna predicción consultada. #288, #289, #293 y #295 integradas. 8/25 (32 %), sin criterio nuevo.

**13/12 · normalizador de orientación preparado.** [Matrices de presentación completas](docs/OFFLINE_VIDEO_ORIENTATION.md): cuartos de vuelta sin interpolación/recorte, fuente inalterada y rechazo de transformaciones no soportadas. 38 focales, 576 perfiles contra oráculo escalar y coincidencia exacta con autorrotación FFmpeg del primer cuadro TRAIN. CPU aislada −73,49 % frente a NumPy con copia contigua en ese 4K; no mejora global ni de reconocimiento. Sin cambios en importador/lector/modelo: adaptación espacial y reloj cotejados en #299; borradores multisegmento cotejados y referencias TEST todavía pendientes. 8/25 (32 %).

**13/12 · transferencia real resuelta (#280).** Tres originales completos recuperados por navegador autenticado y cotejados con tamaños/SHA-256 de Drive. [Admisión técnica y siguiente acuerdo](docs/ACTION_LONG_SESSIONS.md): agenda completa privada y preparación de segmentos; orientación y parentesco técnico comprobados; pendientes anotación, continuidad adjudicada y cierre R3 de integración. Sin nuevas grabaciones, duplicados BGR, entrenamiento ni predicciones TEST. Se conserva 8/25 (32 %).

**13/12 · sesiones largas y transporte privado (#280).** [Auditor y receta ejecutable](docs/ACTION_LONG_SESSIONS.md): mapas exactos al original, rechazo de solapamientos y fuga entre particiones, exposición de costuras y omisiones conservada. Transporte local reversible en partes de 128 MiB, sin recodificar ni publicar medios. 48 focales, incluido archivo generado >256 MiB y 6.464 contrastes de exposición. Candidatura R3 pendiente de cotejo; no cambia la admisión #288/#290 ni acredita transferencia real, entrenamiento o calidad neuronal. Tres sesiones autorizadas inventariadas; transferencia ya resuelta; originales y agenda privados conservados. TEST independiente sin abrir. 8/25 (32 %) intacto.

13/12 · [Anotación local de vídeo y custodia separada](docs/ACTION_ANNOTATION.md)
(#280). Con Tk y PyAV opcional instalados, `.venv/bin/python -m tools.action_annotate "$HOME/Sanvic-anotacion"`.
Pulsa **P** para buscar el primer hueco entre clips; comprueba el espacio antes de confirmar la versión.
Ensayado con símbolos generados; faltan sesiones independientes autorizadas y cotejo R3.
Reanudar una versión del productor: `.venv/bin/python -m tools.action_check "$V"` (directorio publicado, sin volver a importar).

13/12 · [Candidato temporal levantar/depositar](docs/ACTION_DINO.md) (#280):
importación, ajuste DINOv2 congelado con cabeza causal, exportación y recarga
comprobados con símbolos generados, sin eficacia real medida. Siguiente paso: anotar TRAIN/DEV y sellar las referencias independientes TEST
de las tres tomas autorizadas ya recuperadas.

**12/12 · recuperación privada confirmada.** #274 integrada en `cda9f2f`, 12/12 controles y árbol exacto. El acceso directo al original permitió localizar los 23 archivos en la raíz de Mi unidad y recuperar el expediente candidato. [Cotejo de procedencia y PTS](docs/PHYSICAL_DEMO_MINIMAL.md#recuperación-confirmada-del-candidato-12122026): hashes coincidentes con expediente, 33/33 mapeos temporales exactos, derivado de un solo stream vídeo. La imagen muestra desplazamiento transversal, no certifica contacto/apoyo ni continuidad física. Falta referencia independiente, cota externa y acuerdo de escena; no repetir Aorus. 8/25 (32 %), T02–T04/I02 pendientes.

**12/12 · cierre #273 y recuperación de evidencia física.** Main `450c1d7`: #273 integrada, 12/12 controles y árbol exacto. Los listados privados de Drive no devuelven medios ni expedientes visibles; no prueba de eliminación. [Recuperación y cotejo del expediente existente](docs/PHYSICAL_DEMO_MINIMAL.md#recuperar-y-revisar-el-expediente-existente-12122026). Conformidad técnica condicional de Miguel para la alternativa mínima r1, autorización de escena pendiente. Sin repetición de Aorus ni nuevos ensayos; 8/25 (32 %), T02–T04 e I02 pendientes. Y17 de Miguel continúa en su laboratorio privado sin promoción.

**12/12 · revisión parcial.** [Cotas exactas de revisión parcial](docs/OFFLINE_REVIEW_BOUNDS.md) separa cobertura y proporciones micro/macro de una población finita, sin imputar pendientes ni asumir representatividad. 18/18 focales, 361 pares y 1.681 completados sintéticos contrastados; sin nuevo criterio ni evidencia física.

**12/12 · incertidumbre de referencia de contacto.** [Cotas dirigidas y perfil de radios](docs/OFFLINE_CONTACT_BOUNDS.md) propaga incertidumbre externa asimétrica a Hausdorff mediante desigualdad triangular, conserva omisiones y referencia sin cota, y agrega 33 radios por grupo con histogramas. 24/24 focales, 3.375 ternas exhaustivas y 1.000 aleatorias; CPU aislada −81,32 a −88,91 % frente a barrido repetido de resultados ya calculados. Sin cota física nueva, selección de radio, escena o cambio de criterios: 8/25 (32 %), T02–T04 pendientes.

**12/12 · evaluación independiente de huella.** [Error de contacto](docs/OFFLINE_CONTACT_ERROR.md) calcula Hausdorff L-infinito discreta exacta en dos direcciones y conserva omisiones y denominador por grupo. 25/25 focales, 3.969 pares exhaustivos y 300 aleatorios; CPU aislada −95,50 a −97,60 % en dos regiones compactas frente a transformada completa. No extrapolar a huella real, inferencia o presupuesto Aorus; falta predicción y referencia física corroboradas. T02–T04, I02 y 8/25 sin cambios.

**12/12 · base `3b76b8c`.** El fundador acredita 1/1 de Playwright en Aorus/Windows 11 (replay sintético A–D, 4,7 s de prueba, 8,1 s total), con Node 24.22.0 fuera del rango declarado `^26.14.0`. Se confirma el recorrido sintético de productor/API/revisión/reenvío tras reinicio, no la certificación del entorno ni una escena física. [Detalle y límites](docs/AORUS_PHYSICAL_VALIDATION.md#recorrido-sintético-api-y-consola--12122026). #262–#269 integradas; proveedor de contacto y contraste espacial de #268/#269 disponibles. Pendientes: huella, apoyo, calibración e identidad corroborados, referencias independientes, acuerdo conjunto de escena y medición integral. No repetir preflight 5/5, códec 9/9, matemáticas 33/33, laboratorio 120/120 ni este replay por rutina. 8/25 (32 %), T02–T04 e I02 pendientes.

Sanvic procesa vídeo local, identifica cambios visuales, los agrupa en episodios temporales y puede ejecutar un detector neuronal de objetos. La red es opcional: requiere un modelo local aprobado y no se descarga nada durante la ejecución.

El mantenimiento de [#161](https://github.com/SantiagoMB7766/Sanvic/pull/161), [#162](https://github.com/SantiagoMB7766/Sanvic/pull/162) y [#163](https://github.com/SantiagoMB7766/Sanvic/pull/163) está integrado: evaluación espacial/temporal, ranking estable, reducción de intermediarios en preprocesado, mediana de iluminación y validación numérica de detectores. Cada PR superó sus 12 controles antes de integrarse; los [experimentos 040](docs/EXPERIMENTO_040.md) y [041](docs/EXPERIMENTO_041.md) documentan ensayos aislados, no latencia física ni eficacia real. La evaluación representativa sigue pendiente.

La PR [#165](https://github.com/SantiagoMB7766/Sanvic/pull/165) integra el [perfil de latencia 042](docs/EXPERIMENTO_042.md). El [experimento 043](docs/EXPERIMENTO_043.md) compara 1/2/4 hilos en nueve procesos YOLOX sobre STOP sintético: dos hilos reducen p50 inferidos 46,17 % con CPU +8,05 %, cuatro reducen 58,34 % con CPU +71,39 %. El cotejo adicional de dos escenas sintéticas conserva exactamente cajas, clases, scores e índices de inferencia; falta validación representativa y física. Se mantiene un hilo por defecto.

**Continuidad del equipo:** consultar el [estado de Santiago](docs/SANTIAGO.md), el [roadmap](docs/ROADMAP.md) y las dos [memorias vivas de coordinación](READMEAI.md). La rama `coordination/ai` es independiente de `main`; no se fusiona ni se elimina por el aviso «Compare & pull request».

Detectar un objeto no permite concluir que se ha producido un hurto, una agresión o un accidente. Todavía no hay clasificador de incidentes ni validación para vigilancia operativa.

| Área | Implementado |
| --- | --- |
| Vídeo | Escenas sintéticas, webcam y archivos locales con liberación de captura, timestamps del backend cuando son utilizables y diagnóstico de fin de lectura. |
| Motor ligero | Cambios entre fotogramas, muestreo adaptativo y preprocesado dentro de 320 × 320 por defecto. Compensación global de luz y reset por hueco opcionales. |
| Datos retenidos | Búfer JPEG con límites de edad, bytes e ítems; colas acotadas de metadatos de episodios y objetos. |
| Objetos | Adaptadores CPU OpenCV DNN para exports concretos YOLOX-S y NanoDet FP32 opt-in; tamaño y SHA-256 verificados antes del parser. Cajas, clase y score, sin identidades. |
| Reconocimiento de recortes | [Catálogo local DINOv2-Small](docs/EXPERIMENTO_RECONOCIMIENTO_008.md): aprender, guardar y reconocer en otro proceso. Solo laboratorio en macOS/Linux. [Compatibilidad MobileNetV3-Small](docs/OFFLINE_OBJECT_RECOGNITION.md#catálogo-persistente) conservada. |
| Reconocimiento de una escena | [CLI offline DINOv2](docs/EXPERIMENTO_RECONOCIMIENTO_009.md): clasifica cada recorte propuesto por un export de detección y genera JSON y un PNG anotado, preservando la etiqueta del detector y las abstenciones. |
| Aprendizaje supervisado offline | [Fase 14](docs/EXPERIMENTO_RECONOCIMIENTO_014.md): 5.069 originales, DINOv2-Small congelado y cabezas experimentales sobre YOLOX-S. En desarrollo, 379/418 primeras clases correctas y 50/593 falsas aceptaciones; el rechazo empeora en minorías. A tres propuestas por foto, 343→351/620 localizaciones en el primer piloto, 341 en el ampliado. Siguiente paso: adjudicación ciega y contraste independiente de negativos, pequeños y regresiones COCO/Bottle. |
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

El [replay experimental A–D](docs/UNIFIED_DEMO.md#replay-experimental) conecta el núcleo de cruce con el adaptador y la consola usando geometría generada. El siguiente paso físico requiere referencia independiente de contacto y continuidad y verificar los límites de recursos en el host previsto.

El host elegido es el Aorus con Windows 11 de Santiago. El [preflight local](docs/AORUS_PHYSICAL_VALIDATION.md) de #241 está acreditado por el fundador (5/5, memoria Win32 disponible); también constan 33 pruebas matemáticas nativas y 9/9 comprobaciones aisladas del códec ([#250](https://github.com/SantiagoMB7766/Sanvic/pull/250)). No repetirlas ni ejecutar otra escena sin acuerdo conjunto. No acreditan el productor completo: siguen pendientes proveedor independiente, incertidumbre/calibración física, huella y continuidad verificadas, integración y presupuesto en host. La composición offline [#240](https://github.com/SantiagoMB7766/Sanvic/pull/240) y las calibraciones condicionales #245/#246 están integradas. La [proyección exacta optimizada](docs/OFFLINE_PHYSICAL_DECISION.md#optimización-exacta-de-proyección--11122026) conserva los intervalos en 4.096/4.096 casos pareados y reduce CPU aislada un 56,18 % con calibración reutilizada; no es una medida de fluidez real ni de energía.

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

Reconocimiento semántico: el [laboratorio offline](docs/OFFLINE_OBJECT_RECOGNITION.md)
aprende de recortes y evalúa por lote. En SEM-01 de desarrollo reconoció
3 de 4 vistas de botella y se abstuvo en las dos vistas de taza y en los
diez distractores con el catálogo original a 0,30/0,08. El siguiente paso
es conseguir referencias de caja revisadas y contrastar el detector y el
reconocedor sobre las mismas localizaciones, con nuevos grupos reservados.
La [fase 4 de laboratorio](docs/VISUAL_CORPUS_004.md) amplió el catálogo en
memoria a 17 clases y preparó 375 referencias. La mejora con 172 ejemplos
fue menor en YCB y no recuperó aciertos en KITchen; falta revisión
independiente y un test sellado antes de elegir umbrales.
La [fase 5](docs/EXPERIMENTO_RECONOCIMIENTO_005.md) amplió el catálogo
persistente a 29 clases. El [banco de la fase 6](docs/EXPERIMENTO_RECONOCIMIENTO_006.md)
compara DINOv2-Small con MobileNet y tres reglas de clasificación sobre los
mismos recortes. DINOv2 mejora la ordenación, con mayor coste en CPU y un
déficit persistente en KITchen. La [fase 7](docs/EXPERIMENTO_RECONOCIMIENTO_007.md)
amplía DINOv2 a 53 clases de desarrollo. Al corte congelado acepta 5 de
las 16 consultas nuevas de las clases incorporadas y ninguna de las 20
vistas nuevas de KITchen. La [fase 8](docs/EXPERIMENTO_RECONOCIMIENTO_008.md)
mantiene la referencia persistente de 53 clases y ensaya un catálogo
de 64. DINOv2 es la línea activa, con MobileNet compatible. La ampliación
recuperó algunos aciertos pero aumentó las falsas aceptaciones; el
siguiente contraste requiere escenas independientes, vasos opacos y
distractores de envases y cajas.

El segundo adaptador y la comparación aislada ya están implementados y medidos en [EXPERIMENTO_009.md](docs/EXPERIMENTO_009.md). NanoDet consume menos CPU/RSS en ese ensayo, pero pierde detecciones al punto operativo fijado; se conserva YOLOX-S. La herramienta de [auditoría de corpus](docs/CORPUS.md) ya está implementada y probada con datos sintéticos. El siguiente entregable es anotar y revisar las imágenes públicas ya adquiridas, importar la colección CVAT y ampliar fuentes/contextos con grupos y particiones revisados antes de inferir; ver [estado y comandos](docs/PUBLIC_CORPUS_001.md). La auditoría inicial ya refleja los 16 huecos existentes. Mantener separación entre admisión, detección, recall por frame y entrega de alertas. Los umbrales y la cadencia por defecto siguen iguales.

1. Consultar main, PR, ramas e issues actuales; leer este README, [AGENTS.md](AGENTS.md) y el [protocolo de colaboración](docs/COLABORACION.md). El repositorio es la fuente de verdad.
2. Registrar un entregable concreto y sus archivos antes de editar. Trabajar en una rama independiente sin solapar cambios ajenos.
3. Fijar protocolo y fuentes autorizadas; preparar un manifiesto local y ejecutar la auditoría de grupos, duplicados declarados y cobertura antes de inferir. Revisar la procedencia y la separación de grupos fuera de la herramienta.
4. Ampliar el corpus con recreaciones consentidas y contextos distintos del dibujo. Conservar grupos/sesiones y referencias independientes; comprobar incertidumbre agrupada con muestras adecuadas antes de validar semántica. Los hashes y grupos disjuntos no prueban independencia real. No cambiar defaults por estos dibujos.
5. Ejecutar pytest, CLI, Ruff y auditoría según SECURITY.md. Activar pruebas con pesos locales explícitos; nunca descargarlos implícitamente desde los tests. Registrar resultados y limitaciones reales.
6. Abrir PR, esperar CI en el SHA correcto, comprobar base/conflictos, integrar y verificar main. Cerrar el registro terminado, conservar pendientes en el roadmap y actualizar este README con estado comprobado y siguiente acción concreta. Mantener metodología e historiales extensos en docs.

El [backend local](docs/BACKEND.md) y la [consola de revisión](docs/FRONTEND.md) permiten probar alertas sintéticas con persistencia. RTSP/ONVIF, Windows, multicámara e integración de eventos reales siguen en el [roadmap](docs/ROADMAP.md). Sanvic OS permanece como investigación futura, después de validar motor y modelos en hardware real.

El [adaptador sintético](docs/decisions/0033-synthetic-adapter-contract-proposal.md#ejecución-local) admite fixtures completos v1 desde una CLI, valida su cobertura y solo envía eventos explícitos al backend local. D1–D6 y el [contrato temporal](docs/decisions/0034-real-producer-temporal-contract.md) están integrados con evidencia de las puertas A/B. El siguiente paso de infraestructura es acordar un perfil sintético con reloj, presupuesto de historial y criterio de aceptación antes de conectar un productor. La [matriz de preparación](docs/INFRASTRUCTURE_READINESS.md) resume las dependencias restantes de [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48), cerrada administrativamente.

## Código y documentación

Para organizar el desarrollo en paralelo: [equipo y responsabilidades aprobadas](docs/TEAM.md) · [arquitectura lógica](docs/ARCHITECTURE.md) · [contratos y estado de aprobación](docs/INTERFACES.md) · [flujo de desarrollo](docs/DEVELOPMENT_WORKFLOW.md). La [auditoría inicial de captura](docs/CAPTURE_RESILIENCE_AUDIT.md) conserva la referencia histórica de #49.

`sanvic/sources.py` gestiona las fuentes; `engine.py` y `buffer.py`, el motor ligero; `detection.py`, YOLOX y metadatos de objetos; `nanodet.py`, el segundo contrato de red; `model_comparison.py`, comparación aislada y verificación de exports; `cadence.py`, la ráfaga acotada; `episodes.py`, los episodios; `evaluation.py`, las métricas temporales; `presence.py`, presencia anotada; `scenarios.py` y `presence_experiment.py`, el barrido temporal; `validation_scenarios.py` y `validation_experiment.py`, grupos/controles/compensación; `object_evaluation.py`, las métricas de objetos; `object_dataset.py` y `evaluate_objects.py`, JSONL y alineación incremental; `session_reports.py` y `compare_objects.py`, validación y comparación de informes; `benchmark.py` y `cadence_experiment.py`, los ensayos. `tests/` contiene las regresiones.

[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Detector](docs/DETECTORES.md) · [Episodios](docs/EPISODIOS.md) · [Evaluación](docs/EVALUACION.md) · [Benchmark](docs/BENCHMARK.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Experimento 002](docs/EXPERIMENTO_002.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md) · [Terceros](THIRD_PARTY_NOTICES.md).

## Privacidad y propiedad intelectual

No publicar grabaciones de personas, credenciales, URL privadas, datos personales ni pesos privados. No implementar identificación biométrica, historiales personales entre cámaras o puntuaciones individuales de peligrosidad. Las futuras incidencias exigirán revisión humana. Los pesos públicos no se incluyen en el repositorio. La licencia del código propio de Sanvic sigue pendiente de acuerdo de socios; la de sus componentes externos no sustituye ese acuerdo.

