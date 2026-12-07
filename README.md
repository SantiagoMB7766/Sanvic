# Sanvic

Prototipo de visión artificial local para investigar acontecimientos observables en vídeo. Proyecto empresarial y base de investigación del TFG de Matemáticas e Ingeniería de Software.

## Estado actual — 7 de diciembre de 2026

Sanvic procesa vídeo local, identifica cambios visuales, los agrupa en episodios temporales y puede ejecutar un detector neuronal de objetos. La red es opcional: requiere un modelo local aprobado y no se descarga nada durante la ejecución.

Detectar un objeto no permite concluir que se ha producido un hurto, una agresión o un accidente. Todavía no hay clasificador de incidentes ni validación para vigilancia operativa.

| Área | Implementado |
| --- | --- |
| Vídeo | Rectángulo y señal STOP sintéticos; corpus anotado de fondo, señal breve, desplazada y estática; webcam y archivos locales con liberación de captura. |
| Motor ligero | Cambios entre fotogramas, muestreo adaptativo y preprocesado dentro de 320 × 320 por defecto. Compensación global de luz y reset por hueco opcionales. |
| Datos retenidos | Búfer JPEG con límites de edad, bytes e ítems; colas acotadas de metadatos de episodios y objetos. |
| Objetos | Adaptador CPU OpenCV DNN para el export ONNX concreto de YOLOX-S de OpenCV Zoo; tamaño y SHA-256 verificados antes del parser. Cajas, clase y score, sin identidades. |
| Inferencia selectiva | Por defecto sobre frames seleccionados, con máximo independiente de 1 inferencia/s. Ráfaga opcional con créditos compartidos, pico y enfriamiento; un hilo OpenCV por defecto. |
| Episodios | Quietud, corte por huecos de captura y cierre en el último fotograma observado. |
| Presencia anotada | Evaluador temporal incremental con cobertura, primera observación y censura; barrido de fase/duración/fondo y contraste neuronal acotado. |
| Matemáticas | IoU temporal y espacial; emparejamiento de cardinalidad máxima; métricas por evento y evaluación incremental de objetos por clase y sesión (precisión, recall y F1 micro). |
| Calidad | Benchmark aislado, configuración/versiones en JSON, pytest, Ruff, pip-audit estricto, Actions fijadas por SHA y main protegida. |

## Instalación y prueba básica

Windows PowerShell, Python 3.12:

```powershell
git clone https://github.com/SantiagoMB7766/Sanvic.git
cd Sanvic
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test,quality]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m sanvic.cli --seconds 12
```

En Linux/macOS, crear el entorno con `python3 -m venv .venv` y usar `.venv/bin/python`. La instalación y la auditoría necesitan red; el procesamiento de vídeo funciona localmente. La prueba básica no necesita pesos neuronales.

Webcam, solo en un espacio autorizado:

```powershell
.\.venv\Scripts\python.exe -m sanvic.cli --source webcam --preview --seconds 60
```

Q cierra la vista previa. Las escenas sintéticas y los archivos se procesan offline; sus FPS de throughput no representan reproducción en tiempo real ni capacidad multicámara.

## Activar objetos

El modelo admitido ocupa 35.858.002 bytes. La descarga es explícita y opcional; el programa nunca la inicia. Instrucciones de descarga, hash, licencia y contrato en [DETECTORES.md](docs/DETECTORES.md).

Una vez proporcionado el archivo:

```powershell
.\.venv\Scripts\python.exe -m sanvic.cli --source synthetic_stop_sign --model models/public/yolox_s.onnx --seconds 12 --preview
```

La demo dibuja una señal STOP sin fotografías de personas. El modelo real ha reconocido esa señal en la comprobación local. Esto verifica la integración, no la precisión en un comercio.

`--detection-fps` regula la frecuencia neuronal independientemente de los FPS del búfer. `--max-detections` limita los objetos por fotograma y `--max-object-frames` los fotogramas inferidos retenidos en el informe. Los scores no están calibrados como probabilidades de incidentes. La vista previa muestra cajas solo en el fotograma inferido.

`--detection-burst` habilita experimentalmente una ventana de 0.4 s al inicio de cambio visual: base 1 FPS, pico 5 FPS, dos créditos compartidos repuestos a la frecuencia base y enfriamiento de 2 s. Requiere modelo y base <=5 FPS. Puede inferir en un frame no elegido para JPEG; no garantiza imagen almacenada de cada detección extra. `inference_policy` registra parámetros/contadores. Se mantiene desactivada por defecto; detalles en [DETECTORES.md](docs/DETECTORES.md).

`--compensate-lighting` resta un desplazamiento global de brillo al calcular cambio visual, con mediana de hasta 1024 puntos; no modifica la imagen que recibe la red. `--motion-max-gap 1` reinicia comparación/actividad y corta episodios/ráfaga ante saltos de más de 1 s. Son opciones explícitas: la compensación puede cancelar cambios dominantes de primer plano y añade CPU ligera. Contratos y mediciones en [ILUMINACION_VALIDACION.md](docs/ILUMINACION_VALIDACION.md).

El JSON conserva las métricas del motor y añade `object_detection`, configuración, versiones, tiempos y contadores de truncamiento. No incluye imágenes, rutas de la fuente ni identidades. Detectar la misma señal en dos fotogramas cuenta como dos detecciones, no como dos objetos distintos.

`--report reports/metrics-01.json` guarda métricas en una ruta nueva; crear antes `reports/`. La CLI y el benchmark rechazan archivos existentes antes de procesar, y publican resultados completos sin reemplazarlos. Si ya hay un perfil `tracemalloc` activo, se conserva y el campo `python_trace_scope=caller_trace` indica que el pico corresponde a ese perfil, no a una medición aislada de esta llamada. La memoria nativa sigue fuera de esa medida.

## Evaluación con anotaciones

El [formato JSONL](docs/ANOTACIONES.md) alinea sesión/fotograma, valida archivos completos y cuenta anotaciones sin inferencia como omisiones. Ejemplo sin pesos:

```powershell
.\.venv\Scripts\python.exe -m sanvic.evaluate_objects --annotations examples/objects/reference.jsonl --predictions examples/objects/predictions.jsonl
```

`--objects-jsonl reports/inferences.jsonl --session-id scene01` permite exportar todas las inferencias al ejecutar con `--model`, incluso si la cola de presentación se trunca. Estas salidas requieren rutas nuevas. Los resultados son por fotograma anotado, no recall de acontecimientos.

Para obtener también un JSONL por sesión, añadir `--sessions-report reports/sessions.jsonl --partition test` al comando de evaluación. Crear previamente `reports/`. La partición (`train`, `validation` o `test`) es una declaración del responsable del corpus; no comprueba por sí sola que las sesiones de ajuste y test sean distintas. El informe conserva cobertura y omisiones, no acumula sesiones en memoria y solo se publica tras validar las entradas completas.

Dos informes completos se comparan con `python -m sanvic.compare_objects --baseline reports/base.jsonl --candidate reports/candidate.jsonl`. Exige las mismas anotaciones, partición, umbrales y sesiones; valida conteos, cobertura y cierre antes de devolver diferencias candidato−base. `--sessions-report reports/deltas.jsonl` añade diferencias por sesión sin acumularlas en memoria. Comandos y límites en [COMPARACION_OBJETOS.md](docs/COMPARACION_OBJETOS.md).

El barrido se ejecuta con `python -m sanvic.presence_experiment --output-dir reports/presence-run`; crear antes `reports/` y elegir un directorio nuevo. No carga una red salvo que se indique `--model`. Separa oportunidades por admisión y detecciones emparejadas, conserva todos los omitidos y limita el contraste neuronal a un subconjunto fijado previamente. Comandos, salidas y métricas en [PRESENCIA.md](docs/PRESENCIA.md).

## Qué se ha comprobado y qué falta

- Evaluador por clase, alineación JSONL, exportación, informes por sesión y comparador verificados con datos matemáticos, archivos corruptos/incompletos y errores de cobertura. Probados 10.000 frames, 10.000 sesiones y dos informes de 10.000 sesiones sin historial retenido; el límite de `tracemalloc` comprueba asignaciones Python, no RSS. La integración con el modelo real conserva las omisiones por muestreo. Última batería local: 671 pruebas aprobadas con pesos explícitos; la prueba neuronal opt-in se omite si no se proporciona el modelo.
- Carga e inferencia real CPU, demo STOP positiva y rectángulo sin detecciones al umbral utilizado. CI omite expresamente la prueba del modelo real cuando no se ha proporcionado el archivo.
- Comparación del presupuesto neuronal sobre la misma escena sintética; condiciones, resultados y límites en [Experimento 002](docs/EXPERIMENTO_002.md).
- Ensayo de 1 frente a 5 FPS máximos sobre cuatro variantes de un dibujo anotadas por geometría, tres repeticiones: 4 frente a 14 TP por frame; CPU mediana 3.9562 frente a 10.7760 s para los mismos 200 frames. La aparición de 0.2 s se omitió a 1 FPS y se detectó en un frame a 5 FPS. Son resultados de esas escenas correlacionadas, sin estimar precisión real ni energía; [Experimento 003](docs/EXPERIMENTO_003.md) conserva método y datos.
- Checks obligatorios de Python 3.11 y 3.12 con pytest, CLI, Ruff y auditoría. [SECURITY.md](SECURITY.md) distingue controles verificados y pendientes.
- [Revisión transversal 001](docs/REVISION_001.md): corregidas sobrescrituras de informes, publicación prematura, interferencia con el perfil de memoria externo, desbordamientos de métricas temporales y redondeo de clips cortos. El evaluador de cajas filtra antes de ordenar: CPU mediana aproximadamente 11–13 % menor en los dos casos dispersos artificiales medidos; el caso denso no mejoró. No es una medida de inferencia neuronal ni energía.
- [Experimento 005](docs/EXPERIMENTO_005.md): ráfaga opcional implementada y ensayada con tres repeticiones de los tres modos. Captó la aparición breve con 10 inferencias y CPU mediana 4.5849 s por corpus, frente a 25 inferencias/10.7379 s a 5 FPS; tuvo menor recall global por frame (6 frente a 14 TP). Las variantes de un dibujo no estiman precisión real ni energía. Las predicciones de los modos fijos coinciden con las del ensayo previo.
- [Revisión transversal 002](docs/REVISION_002.md): fuentes/destinos inválidos se rechazan antes del modelo; el cierre de preview libera el perfil de memoria propio y conserva el fallo inicial. Corregidos manifests ilegibles y un frame perdido por redondeo en duraciones sintéticas. El evaluador evita grafos sin predicciones: CPU mediana aproximadamente 80 % menor en el caso artificial medido de 500 cajas, con todos los FN conservados; no es una mejora de inferencia ni energía. Exports reales de señal breve a 5 FPS y desplazada con ráfaga coinciden con el ensayo anterior.
- [Experimento 007](docs/EXPERIMENTO_007.md): barrido de 200 variantes/20.000 frames implementado. Base/5 FPS/ráfaga admitieron frames dentro de 81/170/139 presencias; la ráfaga pierde ventaja con fondo parpadeante. Contraste de ocho casos predeclarados: 143 forwards únicos, presencias detectadas 4/8, 8/8 y 6/8; métricas espaciales reconstruidas desde JSONL y verificadas. No se adopta una política nueva ni se estima precisión real a partir del dibujo.
- [Experimento 008](docs/EXPERIMENTO_008.md): corpus de 30 casos con grupos validation/test disjuntos, negativos, distractores, repeticiones y huecos; se rechazan duplicados exactos renombrados. Compensación opcional: JPEG 954→690, CPU ligera mediana 0.819→0.889 s (+8.6 %), tres repeticiones. Contraste de seis casos: 155 forwards únicos; ráfaga detecta 1/6→3/6 tramos, 5 FPS conserva 6/6 con menos admisiones. Se declaran costes, censura y dependencia del dibujo; defaults conservados. Corregido además el manifest mutable del lector de informes.

Falta medir precisión/recall de objetos sobre un conjunto representativo anotado, más allá de dibujos sintéticos, calidad semántica de incidentes, energía y rendimiento en el ordenador del usuario. La memoria nativa de la red y del decodificador no está limitada por el búfer JPEG ni medida por `tracemalloc`. Reducir la frecuencia neuronal puede omitir eventos rápidos; ese compromiso todavía debe evaluarse.

## Siguiente paso y autoinstrucciones de continuidad

Las particiones por grupos, los controles y la compensación opcional ya están implementados y ensayados en [EXPERIMENTO_008.md](docs/EXPERIMENTO_008.md). El estimador reduce algunas admisiones/JPEG y añade CPU ligera; no se adopta por defecto. Siguiente entregable: adaptador de un modelo menor, contrato/licencia del artefacto exacto y comparación de calidad, tiempo y RSS en procesos aislados sobre las mismas particiones. Mantener separación entre admisión, detección, recall por frame y entrega de alertas. Ampliar después con recreaciones consentidas e incertidumbre agrupada válida. El modelo, los umbrales y la cadencia por defecto siguen iguales.

1. Consultar main, PR, ramas e issues actuales; leer este README, [AGENTS.md](AGENTS.md) y el [protocolo de colaboración](docs/COLABORACION.md). El repositorio es la fuente de verdad.
2. Registrar un entregable concreto y sus archivos antes de editar. Trabajar en una rama independiente sin solapar cambios ajenos.
3. Comparar YOLOX-S con una alternativa menor, como NanoDet: verificar procedencia, contrato y licencias de código/pesos del artefacto exacto antes de descargarlo explícitamente. Reutilizar anotaciones, particiones, cobertura y exports completos; medir calidad, CPU/pared y RSS en procesos aislados con repeticiones. Conservar configuración anterior y escoger parámetros fuera del test.
4. Ampliar el corpus con recreaciones consentidas y contextos distintos del dibujo. Conservar grupos/sesiones y referencias independientes; comprobar incertidumbre agrupada con muestras adecuadas antes de validar semántica. Los hashes y grupos disjuntos no prueban independencia real. No cambiar defaults por estos dibujos.
5. Ejecutar pytest, CLI, Ruff y auditoría según SECURITY.md. Activar pruebas con pesos locales explícitos; nunca descargarlos implícitamente desde los tests. Registrar resultados y limitaciones reales.
6. Abrir PR, esperar CI en el SHA correcto, comprobar base/conflictos, integrar y verificar main. Cerrar el registro terminado, conservar pendientes en el roadmap y actualizar este README con estado comprobado y siguiente acción concreta. Mantener metodología e historiales extensos en docs.

RTSP/ONVIF, Windows, supervisión humana, multicámara y comprensión temporal semántica siguen pendientes en el [roadmap](docs/ROADMAP.md). Sanvic OS permanece como investigación futura, después de validar motor y modelos en hardware real.

## Código y documentación

`sanvic/sources.py` gestiona las fuentes; `engine.py` y `buffer.py`, el motor ligero; `detection.py`, el adaptador y los metadatos de objetos; `cadence.py`, la ráfaga acotada; `episodes.py`, los episodios; `evaluation.py`, las métricas temporales; `presence.py`, presencia anotada; `scenarios.py` y `presence_experiment.py`, el barrido temporal; `validation_scenarios.py` y `validation_experiment.py`, grupos/controles/compensación; `object_evaluation.py`, las métricas de objetos; `object_dataset.py` y `evaluate_objects.py`, JSONL y alineación incremental; `session_reports.py` y `compare_objects.py`, validación y comparación de informes; `benchmark.py` y `cadence_experiment.py`, los ensayos. `tests/` contiene las regresiones.

[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Detector](docs/DETECTORES.md) · [Episodios](docs/EPISODIOS.md) · [Evaluación](docs/EVALUACION.md) · [Benchmark](docs/BENCHMARK.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Experimento 002](docs/EXPERIMENTO_002.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md) · [Terceros](THIRD_PARTY_NOTICES.md).

## Privacidad y propiedad intelectual

No publicar grabaciones de personas, credenciales, URL privadas, datos personales ni pesos privados. No implementar identificación biométrica, historiales personales entre cámaras o puntuaciones individuales de peligrosidad. Las futuras incidencias exigirán revisión humana. Los pesos públicos no se incluyen en el repositorio. La licencia del código propio de Sanvic sigue pendiente de acuerdo de socios; la de sus componentes externos no sustituye ese acuerdo.
