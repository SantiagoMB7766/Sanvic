# Referencia piloto de tipado Python

Con el intérprete de proyecto instalado desde `requirements-dev.lock`, ejecutar **mypy 2.4.1** desde un entorno de herramientas separado:

```bash
"$MYPY_PYTHON" -m mypy --python-executable "$SANVIC_PYTHON" --ignore-missing-imports sanvic
```

La opción solo indica cómo tratar bibliotecas externas sin metadatos de tipos. La referencia usa el mismo intérprete de proyecto antes y después; no hay exclusiones de módulos Sanvic, nuevos silenciamientos ni requisito de CI. Este resultado no implica que todas las funciones sin anotación estén comprobadas en modo estricto.

La revisión inicial corrigió contratos de tipos de cabeceras, catálogos de estados HTTP y OpenAPI sin cambiar su representación, un identificador SQLite opcional antes de confirmar la transacción, streams y valores numéricos de captura, tuberías de subprocesos, observaciones SQLite y contadores del ensayo prolongado. Sobre `18f1cc2` pasó de 117 a 89 observaciones. OpenAPI se sigue verificando con el frontend.

## Inventario de estabilización — 9 de diciembre de 2026

Sobre `12f0642` y el candidato, Mypy 2.4.1 con Python 3.12.15 en macOS ARM64:
**98 → 98**, mismos diagnósticos en 23 archivos de los 69 analizados.
Diez son compartidos y 88 de la línea de Santiago; backend, captura,
adaptador, temporal y operación local tienen cero con el comando global.
Son **diagnósticos estáticos**: los riesgos de ejecución de abajo son
candidatos a confirmar con regresión, no defectos reproducidos por el recuento.

| Archivo(s) en `sanvic/` | Componente | Diagnósticos | Causa y riesgo |
| --- | --- | ---: | --- |
| `cli.py` | CLI compartida | 6 | Tipado de episodios (1); estrechamiento de stream, id de sesión y detector opcionales (5). Prioridad alta: revisar las precondiciones de export y su cierre con Santiago. |
| `engine.py`, `synthetic.py` | Motor/fuentes compartidos | 2 + 2 | Estado inicial de array (1); firma escalar de OpenCV (1, discrepancia de stub); construcción de matriz NumPy y error derivado de `warpAffine` (2). Riesgo medio si se cambia la representación para satisfacer al analizador. |
| `detection.py`, `nanodet.py`, `preview.py`, `cadence.py` | Detección/cadencia/vista previa | 2 + 4 + 3 + 1 | Colección y tuplas de cajas; firmas/dtype y salida DNN; resultados opcionales y tuplas inferidas como vacías; estrechamiento numérico. Prioridad media; comprobar optional/salida DNN separadamente de los stubs. |
| `corpus_audit.py`, `corpus_group_support.py` | Auditoría de corpus | 13 + 2 | Diccionarios heterogéneos sin tipos internos y contadores `object`. Prioridad alta para preservar la distinción captura/omisión/anotación. |
| `corpus_media.py`, `prepare_image_corpus.py`, `cvat_import.py` | Ingesta offline | 1 + 6 + 2 | Interfaz de stream `readinto` (1); colecciones sin tipos y resultado opcional de decodificación (6); ramas de nodos XML opcionales (2). Prioridad alta: comprobar precondiciones antes de los parsers y codecs. |
| `object_dataset.py`, `session_reports.py`, `evaluate_objects.py` | JSONL/validación/reporte | 2 + 3 + 1 | Estrechamiento numérico y protocolo del temporal (2); opcional del informe (3); umbral opcional (1). Prioridad alta en validación y cierre; `TextIO` sobreespecifica el temporal. |
| `evaluation.py`, `object_evaluation.py`, `presence.py` | Evaluación | 2 + 3 + 3 | Cola sin anotación y valor opcional; variable reutilizada en dos representaciones; estrechamiento numérico y valor opcional iterable. Riesgo medio; casos opcionales primero. |
| `cadence_experiment.py`, `model_comparison.py`, `presence_experiment.py`, `validation_experiment.py`, `validation_scenarios.py` | Experimentos | 2 + 3 + 12 + 18 + 5 | Colecciones, variables reutilizadas, streams de escritura sobreespecificados, detector opcional, matrices y stubs OpenCV. Riesgo de reproducibilidad offline; revisar primero el camino de salida y luego separadamente las firmas nativas. |

La comprobación adicional de `tools/` (`--explicit-package-bases --follow-imports=silent tools`
en lugar de `sanvic`, para medir solo los scripts del paquete de espacio de
nombres) da **0 → 0** en ocho scripts. No se modifican.
Para detectar deuda propia que queda fuera de la comprobación global
se ejecutó por separado:

```bash
"$MYPY_PYTHON" -m mypy --python-executable "$SANVIC_PYTHON" --ignore-missing-imports \
  --disallow-untyped-defs sanvic/local_ops/config.py
```

Resultado focal **5 → 0**: firmas del lector/escritor y del bloqueo, inicialización
de `Config` y opción `create`. El lector expone `object` hasta que el consumidor
estrecha su estructura. Los dos defectos reproducidos de estado local se
describen en [la revisión de seguridad](INFRASTRUCTURE_READINESS.md#revisión-dirigida-de-seguridad-del-laboratorio)
y son independientes de los 98 diagnósticos heredados. No se agregan `Any`,
silenciamientos, exclusiones ni un nuevo requisito a CI.
