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
no se descargan ni se incorporan al repositorio.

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
El ensayo de tests usa imágenes generadas y un detector doble, nunca
predicciones neuronales reales. No completar M01 ni C03–C05 por este cambio.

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
