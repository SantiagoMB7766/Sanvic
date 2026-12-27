# Inferencia offline sobre imágenes preparadas

Adaptador de #50/#51 para ejecutar los detectores existentes sobre un corpus
local autorizado, en lugar de limitarse a escenarios sintéticos. No es un
nuevo modelo ni un protocolo de evaluación final. No cambia el contrato de
predicción JSONL v1 ni el motor.

## Antes de inferir

Recuperar el corpus exacto, o preparar un corpus nuevo con procedencia y
licencias comprobadas según [CORPUS_PROTOCOL.md](CORPUS_PROTOCOL.md).
Usar la carpeta producida por `sanvic.prepare_image_corpus`, mantener sus
inventarios y provenance.jsonl y revisar las anotaciones. Las referencias
de entrada deben contener exactamente una fila por imagen de la partición
escogida, incluidas las negativas revisadas. Una referencia vacía explícita
no equivale a una referencia ausente. Conservar medios, informes, pesos y
huellas de datos reales fuera de Git.

Ejecutar el preflight y la auditoría de medios antes del estudio. Una
partición de train permite pruebas de desarrollo, no inferir generalización.
Fijar parámetros con validation y no utilizar test hasta autorización
explícita de apertura, después de congelar el protocolo.

## Ejecutar cada modelo en un proceso nuevo

Ejemplo en Bash; en PowerShell usar una línea o la continuación propia.
Los pesos son los dos exports exactos aprobados en DETECTORES.md y NANODET.md;
la CLI no los descarga ni se incorporan al repositorio. La provisión explícita
para desarrollo se describe en sus fichas.

```bash
python -m sanvic.predict_image_corpus \
  --model yolox-s --weights models/public/yolox_s.onnx \
  --manifest private/prepared/manifest.jsonl \
  --media-index private/prepared/media-index.jsonl \
  --provenance private/prepared/provenance.jsonl \
  --media-root private/prepared --annotations private/validation.jsonl \
  --partition validation --predictions private/yolox-validation.jsonl
```

Repetir con `--model nanodet`, sus pesos aprobados y un nombre de salida
nuevo. La CLI mantiene DetectionSettings por defecto y solicita un hilo
OpenCV y CPU sin OpenCL. No hay calentamiento; las medidas incluyen la
primera detección. La función reutilizable no cambia parámetros globales.
Usar `--authorize-test` solo en la apertura acordada del test; no sustituye
la autorización. Guardar stdout de cada ejecución como informe privado.

```bash
python -m sanvic.evaluate_objects --annotations private/validation.jsonl \
  --predictions private/yolox-validation.jsonl --partition validation \
  --sessions-report private/yolox-sessions.jsonl
python -m sanvic.compare_admissions --annotations private/validation.jsonl \
  --baseline private/yolox-validation.jsonl \
  --candidate private/nanodet-validation.jsonl --report private/admissions.json
```

Evaluar NanoDet con los mismos parámetros, cotejar informes mediante
compare_objects y continuar con comparación por grupos cuando se integren
sus herramientas. No seleccionar un modelo por este ensayo sin corpus
adecuado, soporte, incertidumbre y test independiente.

## Garantías y límites

- Inventario de hasta 1.000 sesiones de una imagen, sin duplicados de
  huellas declaradas ni grupos cruzados. Índice canónico y procedencia
  íntegros, referencias exactas de la partición antes de cargar el modelo.
- SHA-256 de los bytes seleccionados antes de decodificar; comprobar
  dimensiones IHDR y luego dimensiones decodificadas contra provenance.
  Leer una imagen cada vez, hasta 16 MiB por PNG y 256 MiB en total,
  20 millones de píxeles por imagen. No es aislamiento de un filesystem
  hostil ni límite duro de RAM o tiempo del decodificador.
- Cada imagen seleccionada recibe exactamente una llamada al detector;
  exportación vacía explícita si no hay detecciones. Rechazar resultados
  fuera de los límites, sin recortar cajas silenciosamente. Publicación
  exclusiva al terminar, con el escritor atómico existente.
- Medir carga y detect+normalización en CPU y pared, sin sumar E/S ni
  decodificación a ese tiempo. RSS es el máximo del proceso hasta el
  punto de medición, no memoria incremental ni energía. Las medidas
  son comparables solo bajo entorno y condiciones fijados.

No se valida automáticamente que las anotaciones sean correctas, que
los grupos sean independientes o que el material sea representativo.
Las pruebas unitarias usan imágenes generadas y un detector doble. El
ensayo de regresión neuronal separado se documenta a continuación. No
completar M01 ni C03–C05 por estos resultados.

## Regresión con los dos modelos reales — 9 de diciembre de 2026

La PR [#183](https://github.com/SantiagoMB7766/Sanvic/pull/183) se integró
en `ae88617f6140821970b541206094174da65330dd` con 12/12 controles del head `ea1119a`.
El [ensayo 48363644312, job 148516638438](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48363644312/job/148516638438)
se ejecutó con el checkout exacto anterior y la receta de laboratorio
[`862ba88c`](https://github.com/SantiagoMB7766/Sanvic/blob/862ba88c6a4b367c4e761a806a882ec90362d8d9/.github/workflows/santiago-image-neural-smoke.yml),
no integrada en main. El lock, 32 pruebas focales, tamaños y SHA-256 de
ambos pesos aprobados se verificaron antes de ejecutar.

Ubuntu 24.04, AMD EPYC 9V45, cuatro CPU visibles, Python 3.12.16,
NumPy 2.5.5, OpenCV 4.14.0, un hilo OpenCV y OpenCL desactivado.
Se generaron seis PNG de 640×640 con los grupos 0–2 de la escena STOP:
tres positivos con caja geométrica y tres fondos negativos. Los seis se
declararon validation exclusivamente para este ensayo de regresión; son
escenas conocidas de desarrollo, no un conjunto independiente. No se
utilizó el corpus público ni se abrió test. Se ejecutó cada CLI dos veces
en procesos nuevos (orden YOLOX, NanoDet, NanoDet, YOLOX), sin
calentamiento, con score 0,4, IoU de matching 0,5, NMS 0,5, top-k 300,
máximo 50 detecciones. Los mismos 158.212 bytes de PNG preparados y
referencias se suministraron en cada ejecución.

| Modelo | Repetición | CPU detect+normalización (s) | Pared detect+normalización (s) | RSS pico (B) | TP/FP/FN |
|---|---:|---:|---:|---:|---:|
| YOLOX-S | 0 | 1,962884 | 1,963272 | 378.130.432 | 3/0/0 |
| YOLOX-S | 1 | 1,886266 | 1,886469 | 378.081.280 | 3/0/0 |
| NanoDet | 0 | 0,455147 | 0,324214 | 141.574.144 | 1/0/2 |
| NanoDet | 1 | 0,462672 | 0,322205 | 141.438.976 | 1/0/2 |

Ambos exportaron las seis filas en cada repetición (24 forwards totales),
con cero omisiones de admisión. Los registros frame/end de las dos
repeticiones de cada modelo son exactamente iguales; no se exige igualdad
del manifiesto, que contiene tiempos de carga. El número de filas vacías
es 3 para YOLOX y 5 para NanoDet. Las dos referencias positivas omitidas por
NanoDet son falsos negativos de detección, no frames omitidos.

Media aritmética de los dos procesos y división por seis para el tiempo
por imagen: YOLOX-S 320,76 ms CPU/320,81 ms pared y 360,59 MiB de pico
RSS; NanoDet 76,48 ms CPU/53,87 ms pared y 134,95 MiB.
Reducción descriptiva respecto a YOLOX-S: 76,16% CPU, 83,21% pared y
62,57% RSS pico. No es una optimización equivalente: recall 1 frente a
1/3 y F1 1 frente a 0,5, con precisión 1 en ambos y soporte positivo 3.
No elegir modelo ni cambiar defaults a partir de este resultado.

Las mediciones excluyen E/S, decodificación y carga; la primera inferencia
está incluida. RSS es el pico de todo el proceso, no memoria incremental
del modelo. Dos repeticiones no permiten estimar incertidumbre robusta,
ni generalizar a otros hosts, escenas, condiciones físicas o energía.
La referencia metodológica [MLPerf Inference Edge](https://mlcommons.org/benchmarks/inference-edge/)
separa calidad, rendimiento y potencia; este ensayo no declara conformidad
MLPerf. Conservar el protocolo de evaluación por grupos y el corpus
independiente para #51. Sin nuevos criterios del MVP.

## Fuente adicional candidata (no adquirida)

El [YCB Object and Model Set](https://ycb-benchmarks.s3.amazonaws.com/index.html)
publica imágenes RGB de objetos capturados desde múltiples ángulos y
declara CC BY 4.0 para los datos. Referencia: Calli et al., IEEE RAM 2015,
[DOI 10.1109/MRA.2015.2448951](https://doi.org/10.1109/MRA.2015.2448951).
Es un candidato útil para un contraste de objetos controlado: no es una
cámara fija de comercio ni un corpus de incidentes. Las vistas de una
misma instancia deben mantenerse juntas, y una colección con un único
objeto por clase no demuestra generalización por clase. Verificar los
archivos exactos, contenido, derechos de terceros y cobertura de etiquetas
antes de incorporar o inferir. No se ha descargado ningún archivo YCB.

## Diagnóstico real por clase y revisión pendiente

La PR [#192](https://github.com/SantiagoMB7766/Sanvic/pull/192) integrada en
`f8780d6` permite evaluar exclusivamente una clase verificada. El ensayo
[48409603007](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48409603007)
se ejecutó con 24 focales, dos procesos por modelo ABBA, cuatro fotos de
BeerBB-1K (un grupo train, sin negativos), mismos pesos y umbrales de arriba.
Cuatro admisiones por repetición y filas idénticas intra-modelo: YOLOX TP4/FP0/FN0,
NanoDet TP2/FP0/FN2. Promedios por imagen CPU 505,0/87,4 ms y pared 505,0/78,7 ms;
RSS pico medio 365,0/132,6 MiB. No equivalencia de calidad, energía ni hardware
destino. Mantener YOLOX. No cerrar M01 u O02.

La [hoja de revisión humana](CORPUS_BOTTLE_REVIEW.md) añade seis negativos
preliminares de corpus 002 y separa los diez ejemplos de desarrollo de la futura
reserva. No utilizar las 46 fotos Open Images sin verificar derechos por imagen.

El [diagnóstico mixto](CORPUS_BOTTLE_REVIEW.md#diagnóstico-de-desarrollo) completó
40 forwards y 10/10 admisiones comunes, con 4/0/0 frente a 2/0/2 y 0 detecciones
Bottle en los seis negativos preliminares de ambos modelos. Cinco grupos
declarados, 334/1.000 remuestreos indefinidos; no intervalo ni validación final.
[Run exacto](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48411099644).


## Ruta de diagnóstico DEV focal 21/12

Esta ruta prepara la aplicación de los evaluadores ya integrados al
objeto Bottle (COCO 39), sin una campaña de captura ni entrenamiento.
No concede acceso, no es la evaluación final de #51, y no sustituye C05.
El resultado de [#193](CORPUS_BOTTLE_REVIEW.md#diagnóstico-de-desarrollo)
es evidencia histórica: 10 imágenes train, cuatro positivos de un grupo,
seis negativos preliminares y 40 forwards. No se repite ese ensayo ni se
usa como referencia representativa.

**Puerta previa.** Según [el dictamen de custodia](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7914696349),
no existe un par de exports acreditado para esta finalidad en los
expedientes vigentes. Antes de acceder, registrar privadamente:

- Titular y derechos por copia/versión, operador autorizado, finalidad
  de diagnóstico interno de Bottle 39, vigencia, retirada, conservación
  y acceso efectivo. El permiso de auditoría REF20 anterior está cerrado.
- Manifiesto congelado de una partición DEV, huellas de copia y píxeles
  con identidad de agenda, admisiones, transformaciones y condiciones;
  referencia focal exhaustiva y adjudicada para Bottle 39. Excluir las
  filas desconocidas con justificación previa, sin inventar negativos.
- Dos exports ya existentes, si están disponibles y autorizados, con
  huellas, versiones, recetas, recibos nativos y cobertura exacta. Si
  falta alguno, su generación requiere además permiso expreso de
  inferencia por copia y modelo. No heredar concesiones del archivo ni
  reutilizar resultados de otro origen.
- Predeclarar los parámetros y separar TRAIN de VALIDATION. No usar
  el único grupo positivo de validación como muestra representativa.
  Conservar resultados, huellas e identificadores únicamente en custodia.

Con todos los requisitos satisfechos, para cada partición usar la
[comparación focal de agenda y claves comunes](COMPARE_ADMISSIONS.md#diagnóstico-focal-en-una-sola-pasada),
que reúne calidad y falsos positivos por grupo en una sola pasada.
El siguiente comando es un ejemplo de parámetros históricos, **no una
orden de ejecución ni una concesión**; las rutas corresponden a archivos
privados que el custodio debe verificar y no existen necesariamente:

```bash
python -m sanvic.compare_paired_objects --class-id 39 \
  --manifest private/manifest.jsonl --annotations private/bottle-only.jsonl \
  --baseline private/yolox.jsonl --candidate private/nanodet.jsonl \
  --partition validation --seed 31 --resamples 1000 \
  --min-iou 0.5 --score-threshold 0.4 \
  --report private/bottle-comparison.json
```

La referencia para este comando contiene exclusivamente Bottle 39.
Una fila explícita sin cajas certifica ausencia de botella solo cuando
la revisión focal así lo establece. No es un negativo COCO global.
El diagnóstico de negativos conserva omisiones y falsas detecciones
por grupo; no se sustituye una fila faltante por una predicción vacía.
Si las entradas cambian, se pierde el permiso o no se acredita cierre,
detener y no publicar resultados. No ajustar parámetros con TEST ni
afirmar eficacia, independencia o representatividad a partir de este
diagnóstico. Para cierre final de M01/M02, aplicar C05, el protocolo
predeclarado y los recibos de [soporte](SUPPORT_AUDIT.md).


## Puntuación ligada a una entrega verificada (26/12)

La entrega de Miguel [#509](BOTTLE_HANDOFF.md) y el comparador de Santiago
[#506](COMPARE_ADMISSIONS.md) se componen mediante
`tools.bottle_evaluation`. El comando verifica los compromisos externos,
la referencia y ambos recibos nativos antes de puntuar; después coteja
los SHA-256 de los cuatro streams efectivamente puntuados y el soporte
completo con el informe de entrega. Una sustitución incluso de espacios
JSON después del cotejo impide publicar. No se vuelven a ejecutar modelos
ni se repite el matching para producir los dos informes. No reemplaza
`compare_paired_objects` cuando se diagnostican omisiones de una entrega
parcial: #509 exige todas las filas presentes.

Para un expediente privado **ya autorizado**, con parámetros
predeclarados y los tres compromisos autenticados externamente:

```bash
python -m tools.bottle_evaluation --partition validation \
  --manifest private/prepared/manifest.jsonl \
  --media-index private/prepared/media-index.jsonl \
  --provenance private/prepared/provenance.jsonl \
  --annotations private/references.jsonl --plan private/plan.json \
  --plan-pin private/pins/plan --baseline private/yolox.jsonl \
  --baseline-receipts private/yolox.receipts --baseline-pin private/pins/baseline \
  --candidate private/nano.jsonl --candidate-receipts private/nano.receipts \
  --candidate-pin private/pins/candidate --seed 31 --resamples 1000 \
  --min-iou .5 --score-threshold .4 --report private/scored-new.json
```

Ejemplo de parámetros históricos, no permiso, rutas reales ni nuevo
criterio. El informe único contiene el cotejo y las métricas por grupo,
soporte negativo y positivo, incertidumbre agrupada y parámetros.
El informe de entrega conserva `evaluation_performed=false` en su
propio ámbito; el informe exterior registra la evaluación de exports.
Se conservan los límites de revisión, derechos, autenticidad de
inferencia, identidad física, independencia y representatividad;
no se promueve ningún detector. Los inputs deben permanecer en un
snapshot local estable, con autorización externa vigente y sin escritores
concurrentes. No es un control de revocación en vivo. TEST queda fuera.

Prueba reproducible con el fixture artificial de #509:
`python -m pytest -q tests/test_bottle_evaluation.py`. No carga pesos,
no abre los vídeos pendientes ni ejecuta inferencia neuronal real.
