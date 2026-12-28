# Entrega privada DEV de Bottle (COCO 39)

`python -m tools.bottle_handoff` prepara el plan de una partición de imágenes
y contrasta dos entregas antes del [diagnóstico focal](IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112).
Lee metadatos, JSONL y compromisos locales. No abre PNG, pesos ni red, no ejecuta
detectores ni compara cajas. No concede acceso, inferencia ni evaluación.
TEST permanece cerrado.

Para comprobar la concesión del host por modelo, versión, copia y familia
antes de producir, ver [alcance de inferencia DEV](BOTTLE_SCOPE.md).

## Ensayo reproducible sin datos reales

Desde la raíz del checkout, en Bash con el entorno de desarrollo instalado:

```bash
.venv/bin/python -m pytest -q tests/test_bottle_handoff.py
.venv/bin/python -m ruff check tools/bottle_handoff.py tests/test_bottle_handoff.py

export D="$(mktemp -d)"
PYTHONPATH=tests .venv/bin/python - <<'PY'
import os
from pathlib import Path
from test_bottle_handoff import generate
generate(Path(os.environ["D"]), "validation")
PY
```

`generate` fabrica tres PNG de tamaños distintos en dos grupos, una referencia
focal, una agenda y un plan. Llama a `predict_image_partition` con dos dobles
que registran los BGR y usan los métodos de metadatos de los adaptadores sin
cargar ONNX. Simula el cierre de cada entrega en `pins/`. Estos compromisos
de prueba carecen de autoridad. Las filas incluyen una referencia vacía,
exports vacíos y detecciones de otra clase.

```bash
corpus=(--partition validation --manifest "$D/prepared/manifest.jsonl"
  --media-index "$D/prepared/media-index.jsonl" --provenance "$D/prepared/provenance.jsonl"
  --annotations "$D/references")

.venv/bin/python -m tools.bottle_handoff prepare "${corpus[@]}" \
  --schedule "$D/schedule" --environment "$D/environment" \
  --revision aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --report "$D/plan-copy"
cmp "$D/plan" "$D/plan-copy"

.venv/bin/python -m tools.bottle_handoff verify "${corpus[@]}" \
  --plan "$D/plan" --plan-pin "$D/pins/plan" \
  --baseline "$D/baseline" --baseline-receipts "$D/baseline.receipts" \
  --baseline-pin "$D/pins/baseline" \
  --candidate "$D/candidate" --candidate-receipts "$D/candidate.receipts" \
  --candidate-pin "$D/pins/candidate" --report "$D/verified"
```

El ejemplo debe devolver `both_present=3`, `groups=2` y `evaluation_performed=false`
en `verified`. Cada salida exige una ruta nueva y se publica de forma exclusiva
al finalizar. El ejemplo usa una revisión ficticia y dos copias idénticas del
plan para comprobar la reproducción. Para ensayar `train`, generar otro
directorio con `generate(..., "train")` y usar `--partition train` en ambos pasos.

## Preparación independiente

Antes de leer datos reales se requiere en custodia autorización vigente por
copia, versión, operador y finalidad, revisión de procedencia, transformaciones,
exposición, grupos y adjudicación exhaustiva de Bottle. Mantener los archivos,
identificadores y huellas fuera de Git. Aplicar las puertas de
[corpus](CORPUS_PROTOCOL.md) y el protocolo predeclarado por separado.

1. Aislar una sola partición `train` o `validation` desde la preparación.
   `prepare` valida el manifiesto de imágenes, el índice canónico y la
   procedencia con los lectores de `sanvic.predict_image_corpus`. Exige de 1 a
   1.000 sesiones de un cuadro, índice 0, PNG declarados sin repetir y una
   referencia v1 por clave. Todas las cajas de referencia deben ser de clase 39.
   Una fila explícita sin cajas solo representa ausencia de Bottle si la revisión
   lo acredita. Resolver los desconocidos antes de congelar la selección.
2. Predeclarar `--schedule` **independientemente de los exports** a partir de
   la agenda y la comprobación autorizada de píxeles. Es una línea por imagen,
   en orden del manifiesto, con el formato de
   [Receipt](../tools/support_objects.py) del [control de soporte](SUPPORT_AUDIT.md):
   `canonical(vars(receipt))`
   más LF, sin cabecera ni pie. `canonical` es el de `tools.mvp16`. Ejemplo
   fabricado de una línea:

   ```json
   {"conditions":["small"],"height":8,"key":["a",0],"pixels":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","pts_ns":null,"rejected":null,"width":12}
   ```

   `pixels` es SHA-256 de los bytes BGR uint8 contiguos antes de transformar
   la entrada para cada red. `width,height` corresponden al PNG preparado;
   se conservan orden y etiquetas técnicas de condiciones (hasta 32 distintas,
   64 caracteres cada una). El plan liga cada recibo a su grupo y SHA del PNG.
   La misma geometría y huella BGR en grupos distintos interrumpe la entrega.
3. Fijar `--revision` (SHA Git completo del productor), `--max-forwards`
   (por defecto 1.000) y `--environment` (objeto JSON en una línea con los
   campos de `predict_image_partition`: `python`, `numpy`, `opencv`, `os`,
   `architecture`, `opencv_threads_reported: 1`, `opencl: false`). Usar el
   perfil CPU sin calentamiento, con `DetectionSettings()` y OpenCV
   ≥4.10. La receta CPU de `Candidate` se reconstruye con las versiones
   declaradas del productor. El plan incluye la identidad y los metadatos
   estables de YOLOX-S y NanoDet FP32, y las huellas de las cuatro entradas.
4. Contrastar el plan con el expediente independiente y conservar el SHA-256
   de sus bytes exactos, incluido LF, en custodia separada (`--plan-pin`).
   `prepare` genera un borrador. Calcular el compromiso a partir de una copia
   recibida junto con las predicciones no acredita su origen.

## Producción local de un brazo

`tools.bottle_production.produce` ejecuta el predictor de imágenes y registra
el BGR que recibe cada adaptador. Requiere un proceso dedicado, checkout
limpio en la revisión fijada y rutas locales absolutas de confianza. No
cambia la configuración global de OpenCV. Antes de crear el plan y en
cada proceso de producción, comprobar el entorno real:

```python
import cv2
from tools.bottle_production import environment

cv2.setNumThreads(0)  # desactivar regiones paralelas, también en GCD
cv2.ocl.setUseOpenCL(False)
producer_environment = environment()
```

En un M3 con GCD, `setNumThreads(1)` devolvió 8 al consultar el entorno
y se rechazó antes de inferir. Desactivar las regiones paralelas dio 1.
Conservar la solicitud y el valor observado por separado. El valor informado
no acredita ocupación real de CPU.

El custodio debe autenticar al operador, código, configuración, selección
íntegra, referencias, raíz y destino, autorizar explícitamente la inferencia
del modelo sobre **cada** copia y su versión, y resolver vigencia, retirada y
retención antes de toda lectura. Pasar una función `current` de ese sistema;
recibe la solicitud exacta en cada control y debe devolver `True` solo si
continúa íntegramente autorizada. Un plan firmado por sí solo no confiere
permiso. No hay CLI de concesión. Ejemplo de integración en ese host:

```python
from tools.bottle_production import Request, produce

request = Request(corpus, plan_path, external_plan_sha256, schedule_path,
                  prepared_root, role, weights_path, new_private_folder)
production = produce(request, current=custody.current)
delivery = production.delivery
```

Usar `role="baseline"` para YOLOX-S y `"candidate"` para NanoDet FP32,
un proceso y una carpeta nueva por ejecución. Los adaptadores rechazan
pesos distintos de los públicos previstos. El destino debe estar fuera
del repositorio y de la raíz de medios, con un único escritor, sin enlaces ni
montajes compartidos. Cada una de las cuatro entradas comunes tiene un
límite adicional de 32 MiB para la copia en memoria. Siguen vigentes los
límites del predictor para el conjunto de PNG. La agenda canónica requiere
filas de hasta 32 KiB.

El productor verifica entorno, plan y agenda, fija los cuatro flujos del
predictor y coteja cada BGR antes de llamar a la red. Registra el recibo
solo tras la llamada y controla que la entrada no haya cambiado. Si
falla una lectura posterior puede haber ejecutado forwards anteriores.
La retirada se comprueba por etapas y antes y después de cada llamada;
no interrumpe lecturas, decodificación o ejecución nativa ya iniciadas.
Tras una terminación abrupta el custodio retira los temporales `.bottle-*`.

El cierre comprueba el export y los recibos y publica conjuntamente
`predictions.jsonl` y `receipts.jsonl`. Registrar `delivery.seal` en custodia
autenticada separada **antes** de transferir nada. Si falla ese registro,
retener la salida. Los tiempos individuales `detect_wall_ns` y `detect_cpu_ns`
miden la llamada al adaptador, incluido pre/postprocesado. El informe del
predictor incluye además comprobaciones, recibos y normalización; el pico RSS
cubre el proceso. Estos tiempos no miden energía o latencia de alertas.

Pruebas sin pesos: `python -m pytest -q tests/test_bottle_production.py`.

## Cierre por modelo y comprobación

El productor de confianza debe conservar el JSONL original y los recibos
nativos **observados en esa ejecución** con la misma serialización que la
agenda. La CLI ordinaria `sanvic.predict_image_corpus` por sí sola no entrega
esos recibos. Su informe agregado tampoco permite reconstruirlos.
`tools.accel_inputs.capture_validation` ilustra la captura en su
[ámbito restringido](decisions/ACCEL_280.md#imágenes-y-control-independiente);
no se amplía a train. Si faltan evidencias, detener la entrega. Una nueva
inferencia requiere permiso expreso por copia y modelo.

El registro externo autentica cada cierre en origen. Para este control privado
se calcula con `tools.mvp16.fingerprint`, sobre las huellas SHA-256 hexadecimales
de los bytes íntegros de cada archivo:

```python
baseline_pin = fingerprint([plan_sha256, "baseline", yolox_jsonl_sha256, yolox_receipts_sha256])
candidate_pin = fingerprint([plan_sha256, "candidate", nano_jsonl_sha256, nano_receipts_sha256])
```

Conservar los tres compromisos por un canal independiente de la entrega.
Cada `--*-pin` apunta a un archivo externo de 64 dígitos hexadecimales en
minúsculas, con LF final opcional. No regenerar compromisos en recepción.
Estos índices privados no sustituyen los sellos `Run` de #325.

`verify` revalida el plan, los cuatro archivos comunes, ambos recibos completos
y cada export, incluidos cabecera, versión, ajustes, geometría, admisiones,
claves, cajas, scores, recuento y EOF. Rechaza reutilizar el mismo archivo de
recibos para ambos brazos. Conserva todas las clases de predicción y exige
una fila incluso sin detecciones. El informe enlaza los bytes comprobados
mediante las cuatro huellas que usa `sanvic.compare_paired_objects` con
`class_id=39`. No se calcula calidad ni se modifica el comparador.

Los compromisos presuponen procedencia y custodia fiables. Dos copias de un
recibo idéntico son indistinguibles de dos capturas iguales sin la evidencia
externa. El cotejo no demuestra ejecución nativa, identidad de los píxeles
reales, revisión humana, permisos, independencia de grupos o representatividad.
Usar directorios privados estables, revalidar accesos y bytes antes del uso
posterior y detenerse ante cambios o retirada. Sin cierre de C05 ni M01–M03.

## Evaluación de la entrega

Tras autorizar la evaluación, `python -m tools.bottle_evaluation` comprueba
el plan y los recibos y vuelve a cotejar las huellas de los cuatro flujos
realmente puntuados. Usar los mismos archivos y compromisos externos que en
`verify`, más una ruta de informe nueva y los valores fijados antes de mirar
los resultados para `--seed`, `--resamples`, `--min-iou` y `--score-threshold`.

- `--instance-support` distingue pérdidas o ganancias ciertas y posibles.
  No sumar posibilidades individuales como si fueran simultáneas.
- `--denominator-support` indica cuándo un remuestreo por grupos puede dejar
  indefinida una métrica, aunque la semilla elegida no produzca ese caso.
- `--condition-support` añade `quality.condition_support.strata` con las
  condiciones de las fotos fijadas en el plan. Se comprueba de nuevo la huella
  del recibo leído. No se repite el emparejamiento ni se cargan imágenes.

### Interpretar las condiciones

El ordinal sigue el orden de primera aparición en los recibos, desde 1.
El 0 agrupa fotos sin etiqueta. Para consultar el significado, usar el plan
privado y su agenda. El resumen por condición no copia nombres ni identifica
familias. Una foto con dos condiciones cuenta entera en ambas. No sumar
estratos ni interpretar la etiqueta de una foto como tamaño de cada objeto.

Cada brazo acumula TP, FP y FN antes de calcular precisión, recall y F1.
En negativos de Bottle, tres cajas falsas en la misma foto son tres FP y una
foto con alarma. `negative_frames` separa las alarmas exclusivas de cada
brazo, las comunes y las fotos sin alarma.
`candidate_minus_baseline.alarm_rate` es la diferencia entre las proporciones
de fotos negativas con alarma. Por ejemplo, pasar de dos a tres de cuatro
da +0,25 y supone un empeoramiento.

`leave_one_group_out` recalcula cada diferencia retirando por turno una
familia presente en la condición. Muestra extremos definidos y el número de
retiradas sin denominador. Si la única familia con botellas se retira, el
recall queda indefinido en esa retirada. Los extremos no son intervalos de
confianza. Con una sola familia ambos son nulos. No elegir umbrales a partir
de estos resultados ni usar TRAIN para acreditar generalización.

El [comparador](COMPARE_ADMISSIONS.md) separa las omisiones de los fallos
observados. La entrega verificada exige una fila por imagen en ambos modelos.
Una fila explícita sin detecciones sí es válida. El informe no acredita
derechos, independencia de grupos ni calidad de la referencia.

Comprobación de instalación sin material privado ni pesos:

```bash
python -m tools.bottle_evaluation --help
python -m pytest -q tests/test_bottle_evaluation.py tests/test_bottle_conditions.py tests/test_paired_denominators.py tests/test_object_instance_support.py
```
