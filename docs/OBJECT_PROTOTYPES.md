# Investigación de IA y prototipos de objetos (08/12/2026)

Refs #50/#51/#57. Investigación externa y preparación matemática offline;
no inicia las fases bloqueadas ni modifica el motor, API o captura.

## Repositorios candidatos

| Repositorio | Licencia declarada | Aplicación y puerta de entrada |
|---|---|---|
| [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO) | Apache-2.0 | Anotación asistida por texto, evaluar checkpoint local y coste antes de usarlo. |
| [DINOv2](https://github.com/facebookresearch/dinov2) | Apache-2.0 para el núcleo/pesos generales; excluir variantes con otras condiciones | Extractor de características de recortes de objetos; congelar revisión, pesos, preprocesado, dimensión y métrica. |
| [SAM 2](https://github.com/facebookresearch/sam2) | Apache-2.0 para código y checkpoints descritos | Máscaras para anotación offline, no asumir que identifica categorías. |
| [PaddleDetection](https://github.com/PaddlePaddle/PaddleDetection) | Apache-2.0 | PP-PicoDet como candidato ligero; contrastar export y precisión. |
| [RT-DETR](https://github.com/lyuwenyu/RT-DETR) | Apache-2.0 | Detector alternativo; comparar recursos y calidad. |
| [MMAction2](https://github.com/open-mmlab/mmaction2) | Apache-2.0 | Referencias de clasificación y localización temporal de eventos físicos; solo después de acordar evento y corpus. |
| [CVAT](https://github.com/cvat-ai/cvat) | MIT, núcleo comunitario | Anotación y revisión local; ya existe importador Sanvic. |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | Comparación de runtimes en igualdad de pesos y hardware. |
| [OpenVINO](https://github.com/openvinotoolkit/openvino) | Apache-2.0 | Inferencia CPU; no cambiar backend por defecto sin prueba. |
| [NNCF](https://github.com/openvinotoolkit/nncf) | Revisar revisión exacta | Compresión y cuantización con validación de pérdida de calidad. |
| [YOLO-World](https://github.com/AILab-CVC/YOLO-World) | GPL-3.0 | Vocabulario abierto; evaluar obligaciones antes de incorporar. |
| [YOLOE](https://github.com/ultralytics/ultralytics) | AGPL-3.0 / Enterprise | Texto y ejemplos visuales; no incorporar sin revisión jurídica. |

Consulta de documentación upstream el 8 de diciembre. Son candidatos, no
dependencias aprobadas. Antes de importar código/pesos fijar commit, hash,
licencia y atribución exactos, verificar seguridad y derechos de datos, y
medir coste. No se copiaron implementaciones externas. No se infiere que
una licencia de código resuelva los derechos de cada peso o dataset.

## Clasificación experimental por prototipos

`sanvic.object_prototypes.ObjectPrototypes` recibe un vector por recorte de
objeto (no personas/identidades). Un extractor fijo y autorizado, todavía no
integrado, debe producir siempre el mismo espacio de características. Cada
ejemplo etiquetado se normaliza a norma L2 unitaria. Por clase se acumula su
suma y número de ejemplos, sin guardar imágenes ni vectores individuales.
La similitud coseno entre consulta y suma normalizada determina la clase
provisional; se rechazan prototipos cancelados, baja similitud y empates o
márgenes insuficientes. Los umbrales de ejemplo no son calibrados. Una clase
puede ser multimodal; una media puede perder información. No hay persistencia,
entrenamiento del extractor, localización de objetos ni aprendizaje de
incidentes. No usar con biometría, perfiles ni seguimiento de personas.

Memoria de datos numéricos O(CD), actualización O(D), predicción O(CD + C log C)
por orden lexicográfico; límites explícitos de dimensión, clases y ejemplos.
La normalización por máximo absoluto evita desbordamiento en normas de
vectores float64 finitos. La aplicación no descarga pesos ni añade dependencias.

## Evidencia local y reproducibilidad

Linux x86_64, AMD EPYC 9V74, Python 3.13.5, NumPy 2.3.5, pytest 9.0.2.
13 pruebas aisladas aprobadas, código y tests verificados por hash Git:
40de5d9fc223a2c46ddb83a9dd0ee77b49c6e066 y
fccb6301d1dc25e7e86238966e86e610af326306.

```python
import numpy as np
import time, statistics
from sanvic.object_prototypes import ObjectPrototypes
rng = np.random.default_rng(42)
m = ObjectPrototypes(384)
for i in range(128):
    for _ in range(5):
        m.add(f"object_{i}", rng.normal(size=384))
q = rng.normal(size=384)
for _ in range(10):
    m.predict(q)
runs = []
for _ in range(5):
    t = time.process_time()
    for _ in range(100):
        m.predict(q)
    runs.append((time.process_time() - t) / 100 * 1000)
print(runs, statistics.median(runs))
```

CPU ms/consulta: 0.6230, 0.6171, 0.5916, 0.6056, 0.6082;
mediana 0.6082. 128 × 384 × 8 = 393216 bytes (384 KiB) de arrays
persistentes, sin contar metadatos/temporales/RSS. Vectores aleatorios, no
características de fotos. No se midió extractor, precisión, energía,
aceleración frente a otro algoritmo ni capacidad real. Hardware y tiempos
no representan un equipo de cliente. DNS impide checkout/lock y suite
completa local; Ruff/CLI/pip-audit pendientes de CI. No se modifican defaults,
contratos compartidos ni código de Miguel. El progreso integrado sigue 24%.

Siguiente paso: revisión del checkpoint concreto, experimento de extracción
local autorizado, comparación de clasificador con ejemplos y negativos de
grupos independientes. No convertir predicciones en etiquetas sin revisión
humana ni ajustar con test. Mantener modelos ligeros como base.

## Optimización de consulta (consolidación 08/12)

Se guarda la norma L2 de cada suma al actualizar la clase, evitando recalcularla por consulta. No se cambia el orden de clases, puntuación, empate, umbral ni abstención. Se añade O(C) de escalares y coste O(D) por actualización; los arrays persistentes siguen siendo 384 KiB en el control. 128 clases, dimensión 384, cinco muestras por clase, NumPy RNG seed 42. Se compararon 100 consultas con actualizaciones intercaladas, exigiendo igualdad exacta de etiqueta, similitud y margen. Tras 10 consultas de calentamiento por modelo, siete repeticiones alternando orden, 100 consultas cada una. Medianas CPU 0.64700559 → 0.42888999 ms/consulta (−33.7%). Rangos 0.62538–0.70052 y 0.41714–0.44714. Base exacta blob 40de5d9fc223a2c46ddb83a9dd0ee77b49c6e066; candidato 7e235391f6ba2c7831c87056fa88a736d02e8bef. Entorno local Python 3.13.5, NumPy 2.3.5; no lock. Sin extractor, RSS, energía, calidad de imágenes ni medición del coste de actualización. Se añaden dos regresiones para cancelación/recuperación y oráculo coseno; CI conjunta pendiente. No cambia el 24% integrado.

## Recorte escalar (08/12, sesión 12:43)

Se sustituye np.clip sobre un escalar por min/max de Python, tras el mismo producto punto y división. Las entradas se normalizan y los acumulados de unitarios tienen cardinalidad acotada; se omiten normas canceladas, de modo que la similitud es finita. Conserva recorte [-1,1], orden, umbrales y abstención. No añade estado persistente. El cálculo sigue siendo O(CD + C log C). Baseline blob 7e235391f6ba2c7831c87056fa88a736d02e8bef, candidato 506937a50f38cea8bee6b1b7a5c369b9357367bd; 15 pruebas locales del blob 2d937d8a2ae68cc67eb4c7a07ea2ff56bdd3a517 aprobadas (0.06 s). Entorno Linux AMD EPYC 9V74, Python 3.13.5, NumPy 2.3.5, pytest 9.0.2. Semilla 42, 128 clases de 384 dimensiones, cinco ejemplos por clase, 100 consultas, 20 actualizaciones intercaladas, dos pares de umbrales (0.8/0.1 y -1/0), 200 resultados exactamente iguales (etiqueta, similitud, margen). Tras 10 consultas de calentamiento, 7 tandas alternadas de 100 consultas: CPU mediana 0.42245124→0.12958624 ms (−69.3%), rangos 0.40764–0.48856 y 0.12338–0.14160. Reproducir con `python docs/experiments/018-prototype-clip.py /ruta/baseline.py sanvic/object_prototypes.py` extrayendo baseline del head histórico 2058e20. No se midió RSS, energía, calidad de imágenes, entrenamiento ni inferencia neuronal completa. Sin checkout/lock local por DNS; Ruff no instalado. CI anterior #113 verde no valida este nuevo commit.
