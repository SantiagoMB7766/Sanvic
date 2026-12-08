# Preparación local de fotogramas y catálogo de objetos

Preparación independiente de #50, no un nuevo detector ni una validación de corpus.
No cambia la captura de Miguel, los adaptadores ONNX o los formatos compartidos.

## Catálogo

`python -m sanvic.object_catalog` muestra las 80 clases COCO del detector actual en
orden alfabético inglés, conservando los IDs originales contiguos. No carga pesos,
no ejecuta inferencia y no necesita red. No confundir índices COCO originales
dispersos con estos IDs. El catálogo no aumenta el vocabulario aprendido; añadir
nombres no modifica los tensores de salida ni enseña geometría.

Para ampliar clases, documentar una taxonomía acotada, fuentes y permisos de
evaluación/entrenamiento/uso comercial por separado, grupos, anotaciones revisadas,
validación y test reservado. Comparar primero YOLOX-S y NanoDet sobre las mismas
referencias; distinguir errores de clase, localización, umbral y admisión. Solo
justificar entrenamiento o un detector alternativo con evidencia. Cualquier nuevo
export requiere contrato, licencia, integridad y pruebas propios. No sustituir
el hash de un modelo existente para aceptar otros pesos.

## Extracción exploratoria

Usar un vídeo local autorizado y un directorio privado fuera de Git:

```bash
python -m sanvic.extract_frames --video /ruta/privada/clip.mp4 --output /ruta/privada/clip-frames --step 15
```

El directorio padre debe existir y el destino no. Se guardan PNG originales en
`frames/frame_000000000000.png` y un informe `session.json` sin rutas. El índice
corresponde al orden de decodificación observado, no a timestamps ni a un ID
interno de CVAT. El paso 1 guarda todos los frames observados. Anotar solo
imágenes revisadas y seguir [CVAT_IMPORT.md](CVAT_IMPORT.md). Los huecos no son
negativos. No usar test reservado para ajuste.

Presupuestos por defecto: 18.000 frames decodificados, 1.000 PNG, 512 MiB de PNG
y 3840 × 2160 píxeles por frame. Se parametrizan con --max-frames, --max-images,
--max-output-bytes y --max-pixels. El límite de píxeles se comprueba después de
decodificar y el de bytes después de codificar: no son límites de RAM nativa,
energía o tiempo. El programa no acumula una lista de imágenes, no carga una
red y no descarga nada. No usar medios remotos ni directorios modificados
concurrentemente. Ante error manejado se elimina la carpeta creada; un cierre
abrupto puede dejar salida incompleta. No se sobrescribe una carpeta previa.
No se garantiza distinción EOF/error del backend, alineación entre decodificadores,
consentimiento, independencia o revisión de referencias; el informe conserva
estos estados en falso. Los checks de stat detectan cambios ordinarios, no
constituyen aislamiento contra un atacante.

No publicar grabaciones, PNG, anotaciones, rutas o hashes privados en GitHub.
Ver [CORPUS_PROTOCOL.md](CORPUS_PROTOCOL.md) y [CORPUS_MEDIA.md](CORPUS_MEDIA.md).
No se inicia la fase de comparación #51 ni de eventos #52.

## Evaluación futura

Elegir clases según el contexto autorizado y medir precisión, recall, falsos
positivos/negativos por clase, distancia, iluminación, oclusión y frecuencia de
inferencia. Comparar costes en procesos aislados (CPU, RSS y latencia; energía
requiere medición propia). Para eventos observar secuencias físicas revisables,
sin inferir intención, culpabilidad ni identidad. Los casos ambiguos requieren
abstención. Acuerdos de contexto y aceptación siguen pendientes en #48.

## Evidencia

El prototipo aislado previo aprobó 10 pruebas sobre vídeo artificial. Esta
adaptación añade validación de dtype, reporte CLI sin rutas de error, catálogo y
pruebas pytest. No es el mismo código exacto del prototipo; su suite y el lock
se validarán con CI del commit publicado. No se midió mejora de precisión,
rendimiento neuronal ni energía. Progreso integrado anterior y actual: 24%,
sin nuevos criterios preparados/completados.
