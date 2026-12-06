# Componentes externos

## Contrato de YOLOX-S de OpenCV Zoo

La implementación del adaptador local se basa en el contrato de entrada/salida y la documentación del ejemplo de OpenCV Zoo, con validación explícita de integridad, NMS por clase, límites y métricas de Sanvic. No se incorpora el archivo ONNX al repositorio.

- Origen: https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox
- El README de ese directorio declara que todos sus archivos están bajo Apache License 2.0.
- Atribución del ejemplo: OpenCV; Google Summer of Code 2022; colaborador Sri Siddarth Chakaravarthy, proyecto de detección ligera de objetos. YOLOX original: Megvii-BaseDetection/YOLOX.
- Copia de la licencia de origen: [OpenCV-Zoo-Apache-2.0.txt](docs/licenses/OpenCV-Zoo-Apache-2.0.txt).
- Artefacto, tamaño y SHA-256 admitidos: [DETECTORES.md](docs/DETECTORES.md).

La documentación y los pesos de otros proveedores deben revisarse por separado antes de añadirlos. Estas atribuciones no otorgan una licencia al código propio de Sanvic, cuyo acuerdo entre socios sigue pendiente. Las dependencias instaladas (incluidos NumPy/OpenCV) conservan sus propios avisos y licencias; esta nota no reemplaza sus archivos de distribución.
