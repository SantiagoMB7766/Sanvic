# Componentes externos

La preparación del corpus público 001 usa, fuera de este repositorio, 16
fotografías de Horea Muresan y Mihai Oltean de Fruits-360, revisión
`ffda2d14eada57a0c5537700190b309cfea2e120`, que publica licencia MIT.
El paquete externo conserva LICENSE, readme.md y atribución exactos; aquí no
se redistribuyen fotografías ni código del dataset. No extrapolar la licencia
a otras versiones. Ver [expediente técnico](docs/PUBLIC_CORPUS_001.md).

## Contrato de YOLOX-S de OpenCV Zoo

La implementación del adaptador local se basa en el contrato de entrada/salida y la documentación del ejemplo de OpenCV Zoo, con validación explícita de integridad, NMS por clase, límites y métricas de Sanvic. No se incorpora el archivo ONNX al repositorio.

- Origen: https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox
- El README de ese directorio declara que todos sus archivos están bajo Apache License 2.0.
- Atribución del ejemplo: OpenCV; Google Summer of Code 2022; colaborador Sri Siddarth Chakaravarthy, proyecto de detección ligera de objetos. YOLOX original: Megvii-BaseDetection/YOLOX.
- Copia de la licencia de origen: [OpenCV-Zoo-Apache-2.0.txt](docs/licenses/OpenCV-Zoo-Apache-2.0.txt).
- Artefacto, tamaño y SHA-256 admitidos: [DETECTORES.md](docs/DETECTORES.md).

## Contrato de NanoDet de OpenCV Zoo

`sanvic/nanodet.py` adapta el preprocesado, anchors y regresión DFL del ejemplo de OpenCV Zoo: OpenCV / Google Summer of Code 2022, Sri Siddarth Chakaravarthy; NanoDet original de RangiLyu/NanoDet. Origen fijado: [object_detection_nanodet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet). Su README declara Apache-2.0 para todos los archivos del directorio. Se conserva su LICENSE en [OpenCV-Zoo-NanoDet-Apache-2.0.txt](docs/licenses/OpenCV-Zoo-NanoDet-Apache-2.0.txt); no se reemplaza el aviso de Megvii del adaptador YOLOX.

Modificaciones Sanvic: validación estricta de bytes/tensores, canvas acotado, softmax estable, top-k global previo a geometría y NMS por clase, en lugar del postprocesado del ejemplo. El artefacto FP32 y contrato exactos se documentan en [NANODET.md](docs/NANODET.md); los pesos no se distribuyen en git. No se incorporan Torch ni dependencias de entrenamiento.

La documentación y los pesos de otros proveedores deben revisarse por separado antes de añadirlos. Estas atribuciones no otorgan una licencia al código propio de Sanvic, cuyo acuerdo entre socios sigue pendiente. Las dependencias instaladas (incluidos NumPy/OpenCV) conservan sus propios avisos y licencias; esta nota no reemplaza sus archivos de distribución.
