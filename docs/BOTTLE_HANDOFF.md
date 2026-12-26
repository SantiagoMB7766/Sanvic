# Entrega privada DEV de Bottle (COCO 39)

`python -m tools.bottle_handoff` prepara el plan de una partición de imágenes
y contrasta dos entregas antes del [diagnóstico focal](IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112).
Lee metadatos, JSONL y compromisos locales. No abre PNG, pesos ni red, no ejecuta
detectores ni compara cajas. No concede acceso, inferencia ni evaluación.
TEST permanece cerrado.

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
   perfil CPU de la CLI, sin calentamiento, con `DetectionSettings()` y OpenCV
   ≥4.10. La receta CPU de `Candidate` se reconstruye con las versiones
   declaradas del productor. El plan incluye la identidad y los metadatos
   estables de YOLOX-S y NanoDet FP32, y las huellas de las cuatro entradas.
4. Contrastar el plan con el expediente independiente y conservar el SHA-256
   de sus bytes exactos, incluido LF, en custodia separada (`--plan-pin`).
   `prepare` genera un borrador. Calcular el compromiso a partir de una copia
   recibida junto con las predicciones no acredita su origen.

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
