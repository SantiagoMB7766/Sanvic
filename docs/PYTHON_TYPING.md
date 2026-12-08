# Referencia piloto de tipado Python

Con el intérprete de proyecto instalado desde `requirements-dev.lock`, ejecutar **mypy 2.4.1** desde un entorno de herramientas separado:

```bash
"$MYPY_PYTHON" -m mypy --python-executable "$SANVIC_PYTHON" --ignore-missing-imports sanvic
```

La opción solo indica cómo tratar bibliotecas externas sin metadatos de tipos. La referencia usa el mismo intérprete de proyecto antes y después; no hay exclusiones de módulos Sanvic, nuevos silenciamientos ni requisito de CI. Este resultado no implica que todas las funciones sin anotación estén comprobadas en modo estricto.

Esta rama corrige contratos de tipos de cabeceras, catálogos de estados HTTP y OpenAPI sin cambiar su representación, un identificador SQLite opcional antes de confirmar la transacción, streams y valores numéricos de captura, tuberías de subprocesos, observaciones SQLite y contadores del ensayo prolongado. El contrato de salida OpenAPI se sigue verificando con el frontend.

Sobre `18f1cc2`: 117 observaciones (28 archivos) antes y 89 (21 archivos) después, con 54 módulos analizados en ambas ejecuciones. Los módulos de backend, alertas, captura y operación local quedan sin hallazgos de esta invocación.

| Responsable propuesto | Módulos pendientes | Observaciones | Prioridad y causa |
|---|---|---:|---|
| Ambos | `cli` (6), `engine` (2), `synthetic` (2) | 10 | Alta: precondiciones de sesiones y streams; media: representación NumPy/OpenCV. |
| Santiago | `detection` (2), `nanodet` (4), `preview` (1), `cadence` (1) | 8 | Media: forma de cajas, tipo de arrays, ramas opcionales y validación escalar. |
| Santiago | `corpus_audit` (13), `corpus_media` (1), `cvat_import` (2), `object_dataset` (3), `object_evaluation` (3), `evaluate_objects` (1), `session_reports` (3), `evaluation` (2), `presence` (3) | 31 | Alta: metadatos JSON sin estrechar, nodos y umbrales opcionales, contratos de lectores; media: anotaciones y variables reutilizadas. |
| Santiago | `cadence_experiment` (2), `model_comparison` (3), `presence_experiment` (12), `validation_experiment` (18), `validation_scenarios` (5) | 40 | Media: tipos de colecciones, destinos de exportación, presencia de detectores y operaciones de OpenCV. |

El informe completo de mypy coloca archivo, línea, mensaje y código en cada hallazgo. Las prioridades indican el impacto potencial de un contrato estático incorrecto, no reproducen un fallo en ejecución.
