# Sanvic

Prototipo de visión artificial local para investigar acontecimientos observables en vídeo. Proyecto empresarial y base de investigación del TFG de Matemáticas e Ingeniería de Software.

## Estado actual — 6 de diciembre de 2026

Sanvic procesa vídeo local, identifica cambios visuales, los agrupa en episodios temporales y puede ejecutar un detector neuronal de objetos. La red es opcional: requiere un modelo local aprobado y no se descarga nada durante la ejecución.

Detectar un objeto no permite concluir que se ha producido un hurto, una agresión o un accidente. Todavía no hay clasificador de incidentes ni validación para vigilancia operativa.

| Área | Implementado |
| --- | --- |
| Vídeo | Rectángulo y señal STOP sintéticos, webcam y archivos locales; liberación de captura al finalizar o fallar. |
| Motor ligero | Cambios entre fotogramas, muestreo adaptativo y preprocesado dentro de 320 × 320 por defecto. |
| Datos retenidos | Búfer JPEG con límites de edad, bytes e ítems; colas acotadas de metadatos de episodios y objetos. |
| Objetos | Adaptador CPU OpenCV DNN para el export ONNX concreto de YOLOX-S de OpenCV Zoo; tamaño y SHA-256 verificados antes del parser. Cajas, clase y score, sin identidades. |
| Inferencia selectiva | Solo sobre fotogramas seleccionados y con máximo independiente de 1 inferencia/s por defecto. Un hilo de OpenCV por defecto. |
| Episodios | Quietud, corte por huecos de captura y cierre en el último fotograma observado. |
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

El JSON conserva las métricas del motor y añade `object_detection`, configuración, versiones, tiempos y contadores de truncamiento. No incluye imágenes, rutas de la fuente ni identidades. Detectar la misma señal en dos fotogramas cuenta como dos detecciones, no como dos objetos distintos.

## Evaluación con anotaciones

El [formato JSONL](docs/ANOTACIONES.md) alinea sesión/fotograma, valida archivos completos y cuenta anotaciones sin inferencia como omisiones. Ejemplo sin pesos:

```powershell
.\.venv\Scripts\python.exe -m sanvic.evaluate_objects --annotations examples/objects/reference.jsonl --predictions examples/objects/predictions.jsonl
```

`--objects-jsonl reports/inferences.jsonl --session-id scene01` permite exportar todas las inferencias al ejecutar con `--model`, incluso si la cola de presentación se trunca. Estas salidas requieren rutas nuevas. Los resultados son por fotograma anotado, no recall de acontecimientos.

Para obtener también un JSONL por sesión, añadir `--sessions-report reports/sessions.jsonl --partition test` al comando de evaluación. Crear previamente `reports/`. La partición (`train`, `validation` o `test`) es una declaración del responsable del corpus; no comprueba por sí sola que las sesiones de ajuste y test sean distintas. El informe conserva cobertura y omisiones, no acumula sesiones en memoria y solo se publica tras validar las entradas completas.

## Qué se ha comprobado y qué falta

- Evaluador por clase, alineación JSONL, exportación completa e informes por sesión verificados con datos matemáticos, archivos corruptos/incompletos y errores de cobertura. Probados 10.000 frames y 10.000 sesiones generadas sin historial retenido; el límite de `tracemalloc` comprueba asignaciones Python, no RSS. La integración con el modelo real conserva las omisiones por muestreo. Última batería local: 293 pruebas aprobadas con pesos explícitos; la prueba neuronal opt-in se omite si no se proporciona el modelo.
- Carga e inferencia real CPU, demo STOP positiva y rectángulo sin detecciones al umbral utilizado. CI omite expresamente la prueba del modelo real cuando no se ha proporcionado el archivo.
- Comparación del presupuesto neuronal sobre la misma escena sintética; condiciones, resultados y límites en [Experimento 002](docs/EXPERIMENTO_002.md).
- Checks obligatorios de Python 3.11 y 3.12 con pytest, CLI, Ruff y auditoría. [SECURITY.md](SECURITY.md) distingue controles verificados y pendientes.

Falta medir precisión/recall de objetos sobre un conjunto anotado, calidad semántica de incidentes, energía y rendimiento en el ordenador del usuario. La memoria nativa de la red y del decodificador no está limitada por el búfer JPEG ni medida por `tracemalloc`. Reducir la frecuencia neuronal puede omitir eventos rápidos; ese compromiso todavía debe evaluarse.

## Siguiente paso y autoinstrucciones de continuidad

Ya están implementados el evaluador de cajas por clase, el lector JSONL, la exportación completa, la alineación y los informes incrementales por sesión con cobertura explícita. Los conteos de las sesiones se suman sin repetir el matching ni promediar sus porcentajes; los cocientes sin denominador siguen siendo `null`. No se retienen historiales ni se aplican intervalos binomiales a frames correlacionados. API y límites en [EVALUACION_OBJETOS.md](docs/EVALUACION_OBJETOS.md) y [ANOTACIONES.md](docs/ANOTACIONES.md). Siguiente entregable: comparación de dos configuraciones sobre las mismas anotaciones y partición, validando hashes, umbrales, sesiones y cobertura; después estimar incertidumbre agrupada por sesiones cuando haya datos suficientes.

1. Consultar main, PR, ramas e issues actuales; leer este README, [AGENTS.md](AGENTS.md) y el [protocolo de colaboración](docs/COLABORACION.md). El repositorio es la fuente de verdad.
2. Registrar un entregable concreto y sus archivos antes de editar. Trabajar en una rama independiente sin solapar cambios ajenos.
3. Implementar la comparación de dos configuraciones usando los informes completos por sesión: exigir la misma referencia/partición/umbrales, comprobar integridad y totales, alinear sesiones y mostrar diferencias de TP/FP/FN, métricas y cobertura. No ocultar las omisiones por muestreo ni declarar un ganador estadístico sin incertidumbre válida. Preparar escenas sintéticas anotadas y recreaciones consentidas, separando ajuste y test por escena/sesión. No presentar el score como probabilidad calibrada ni como culpabilidad.
4. Comparar después YOLOX-S con una alternativa menor, como NanoDet. Verificar contrato y licencias de código/pesos y medir precisión junto a recursos antes de reducir más los FPS o cuantizar.
5. Ejecutar pytest, CLI, Ruff y auditoría según SECURITY.md. Activar pruebas con pesos locales explícitos; nunca descargarlos implícitamente desde los tests. Registrar resultados y limitaciones reales.
6. Abrir PR, esperar CI en el SHA correcto, comprobar base/conflictos, integrar y verificar main. Cerrar el registro terminado, conservar pendientes en el roadmap y actualizar este README con estado comprobado y siguiente acción concreta. Mantener metodología e historiales extensos en docs.

RTSP/ONVIF, Windows, supervisión humana, multicámara y comprensión temporal semántica siguen pendientes en el [roadmap](docs/ROADMAP.md). Sanvic OS permanece como investigación futura, después de validar motor y modelos en hardware real.

## Código y documentación

`sanvic/sources.py` gestiona las fuentes; `engine.py` y `buffer.py`, el motor ligero; `detection.py`, el adaptador y los metadatos de objetos; `episodes.py`, los episodios; `evaluation.py`, las métricas temporales; `object_evaluation.py`, las métricas de objetos; `object_dataset.py` y `evaluate_objects.py`, JSONL y alineación incremental; `benchmark.py`, los ensayos aislados. `tests/` contiene las regresiones.

[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Detector](docs/DETECTORES.md) · [Episodios](docs/EPISODIOS.md) · [Evaluación](docs/EVALUACION.md) · [Benchmark](docs/BENCHMARK.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Experimento 002](docs/EXPERIMENTO_002.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md) · [Terceros](THIRD_PARTY_NOTICES.md).

## Privacidad y propiedad intelectual

No publicar grabaciones de personas, credenciales, URL privadas, datos personales ni pesos privados. No implementar identificación biométrica, historiales personales entre cámaras o puntuaciones individuales de peligrosidad. Las futuras incidencias exigirán revisión humana. Los pesos públicos no se incluyen en el repositorio. La licencia del código propio de Sanvic sigue pendiente de acuerdo de socios; la de sus componentes externos no sustituye ese acuerdo.
