# Experimento 043 — perfil CPU de uno, dos y cuatro hilos

Fecha: 2026-12-09. Base exacta: `7702addd923da2cdb0adf49baf97ade6cfda75d4`. Responsable: Santiago.

## Hipótesis y protocolo

El experimento [042](EXPERIMENTO_042.md) localizó los picos de la demo
en la inferencia síncrona. Aumentar el paralelismo interno de OpenCV puede
reducir la latencia de un forward a costa de mayor tiempo agregado de CPU.
Se compara el mismo modelo YOLOX-S, sin alterar pesos, umbrales, cadencia,
preprocesado, resolución, ni perfil equilibrado de la vista previa.
No se modifica el valor predeterminado (un hilo) ni el contrato.

[Receta exacta](https://github.com/SantiagoMB7766/Sanvic/blob/7126ee4bfb47049022d27a5cb54b2cca025434a6/.github/workflows/santiago-thread-profile.yml)
en una rama runner desechable (no integrar).
[Run 48266159270](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48266159270),
job 148172036908: success, checkout exacto, entorno Linux x86_64,
cuatro CPU lógicas accesibles al proceso, Python 3.12.16, OpenCV 4.14.0,
NumPy 2.5.5, OpenCL desactivado; entorno instalado con lock. El peso
local YOLOX-S fue adquirido explícitamente para desarrollo y comprobado
con SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`.
No hay imágenes reales ni descargas implícitas en la aplicación.

Tras instalar el lock y preparar el peso según [DETECTORES](DETECTORES.md),
ejecutar desde raíz:

```bash
for order in "1 2 4" "2 4 1" "4 1 2"; do
  for n in $order; do
    python docs/experiments/042-preview-latency.py --seconds 4 \
      --model models/public/yolox_s.onnx --profile balanced --threads "$n"
  done
done
```

Cada llamada es un proceso independiente. Tres repeticiones por condición,
orden rotado, escena STOP sintética de 4 s a 25 frames/s; GUI simulada,
medición inclusiva por frame según Exp.042. Se conserva la primera
inferencia fría; el tiempo de carga se registra por separado.
Se reportan medianas de estadísticas por proceso, sin tratar fotogramas
correlacionados como repeticiones independientes.

## Resultados

En los nueve procesos: 100 frames, cuatro inferencias y cuatro
detecciones por proceso, hilos solicitados/reportados coincidentes, mismo
hash del modelo. El recuento coincide; en el primer perfil no se compararon coordenadas,
clases y scores. El cotejo separado descrito abajo verifica igualdad exacta
solo en dos escenas sintéticas. Tampoco es una medida de precisión o recall sobre datos reales.

| Hilos | p50 inferidos (ms) | p99 todos (ms) | p95 no inferidos (ms) | CPU CLI (s) | RSS pico (rango en bytes) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 504,851463 | 506,740877 | 1,039802 | 2,2346 | 394989568–395075584 |
| 2 | 271,752431 | 272,151679 | 0,910070 | 2,4144 | 394899456–395096064 |
| 4 | 210,319450 | 212,623407 | 1,106156 | 3,8299 | 394928128–395091968 |

Para un perfil n, reducción relativa de latencia: 1 - L(n)/L(1);
incremento de coste CPU: C(n)/C(1) - 1. Los cocientes de medianas
describen el ensayo, no son estimadores de una garantía de servicio.

- Dos hilos: reducción p50 inferidos 46,17 %, CPU +8,05 %.
- Cuatro hilos: reducción p50 inferidos 58,34 %, CPU +71,39 %.

No se aprecia una reducción de pico RSS; los rangos se solapan.
La latencia menor no implica menor consumo energético, ni estos
resultados en un runner establecen rendimiento de webcam, ni capacidad
multicámara. Los cuantiles por proceso se basan en cuatro inferencias
y son descriptivos. No combinar directamente las cifras de este runner
con las de otro host (incluido el Exp.042).

Pruebas del runner: 12 focales aprobadas, pip check, Ruff del experimento
y pruebas y CLI sintética de 12 s correctos. La #165 se integró después
de 12/12 controles del head `9012c7c`; no se presenta esa CI previa como
nueva ejecución independiente de la suite completa en este laboratorio.
No se modificaron código de producto, pesos, ni dependencias.

## Decisión y referencias externas

Dos hilos son el candidato a evaluar en hardware modesto, no un
nuevo valor por defecto. Tras el cotejo sintético de exportaciones por frame, repetir sobre equipos de destino y
medir contención con captura/presentación. Conservar el perfil de un
hilo y distinguir omisión de resultado negativo. No iniciar ejecución
asíncrona ni alterar contratos sin acuerdo (DEC-S-PREVIEW-LATENCY).

- [OpenCV 4.12, Utility and system functions](https://docs.opencv.org/4.12.0/db/de0/group__core__utils.html):
  el control de hilos corresponde a las regiones paralelas de OpenCV;
  no equivale a reservar núcleos ni a medir todos los hilos del sistema.
- [ONNX Runtime, Thread management](https://onnxruntime.ai/docs/performance/tune-performance/threading.html):
  distingue paralelismo intraoperador, interoperator y espera activa.
  Es alternativa a estudiar mediante adaptador y evaluación independiente,
  no una dependencia añadida.
- [ONNX Runtime, Quantize ONNX models](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html):
  la cuantización estática necesita entradas de calibración y puede
  alterar resultados; aplazar hasta corpus independiente y criterios
  predeclarados.
- Banbury et al., [MLPerf Tiny Benchmark](https://arxiv.org/abs/2106.07597),
  2021: evaluación conjunta de calidad, latencia y energía; se adopta
  el principio de separar mediciones, no código ni resultados ajenos.
- [OpenCV Zoo, licencia](https://github.com/opencv/opencv_zoo/blob/main/LICENSE):
  Apache-2.0 para el repositorio; las licencias y hashes específicos de los
  exports utilizados permanecen en DETECTORES/NANODET y THIRD_PARTY_NOTICES.
  No se incorpora código externo ni se presupone permiso para otros pesos.

Progreso del MVP: F01–F05 y C01–C02, 7/25 (28 %), sin nuevo criterio
acreditado. Corpus independiente, equivalencia general de predicciones, parámetros
por perfil, retest físico Windows/WSL y energía siguen pendientes.

## Cotejo adicional de predicciones — 9 de diciembre

Cotejo adicional [48267250513](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48267250513): 18 procesos, dos escenas sintéticas, 1/2/4 hilos, tres repeticiones por condición y escena; registros frame/end idénticos byte a byte por fuente, sin diferencias en clases, cajas, scores ni índices de inferencia. Los manifiestos no son idénticos salvo la referencia; no se atribuye causa sin desglose. No generalizar a otros datos o equipos.

Receta [6807a408](https://github.com/SantiagoMB7766/Sanvic/blob/6807a408ce11cdcbdae2f3fefdf50ab1818c6a27/.github/workflows/santiago-thread-parity.yml), runner aislado, checkout `7702add`, job 148175713200. Se ejecutó la CLI sin GUI, 4 s por proceso, export JSONL temporal completo, fuente `synthetic_stop_sign` y `synthetic`, mismo peso verificado. Hilos efectivos reportados coincidentes, 100 frames por proceso y cuatro índices inferidos [0,26,52,78] en los 18 procesos. Validación de cierre, recuento, orden y sesión por stream. Tres repeticiones por condición y fuente, orden rotado. Doce focales, Ruff, pip check y CLI 12 s aprobados; comparación de streams aprobada.

| Fuente | Procesos | Detecciones por proceso | Frames distintos vs. referencia | SHA-256 de registros frame/end |
| --- | ---: | ---: | ---: | --- |
| synthetic_stop_sign | 9 | 4 | 0 | `7550ebdbf951c36384131bd235f8128013a3771f201334f83e8dbc1ff931c295` |
| synthetic | 9 | 0 | 0 | `cc67541401c7220539df2cf15529538e2198be103d9adc9a2e2c6b59dc752bfc` |

Diferencias absolutas máximas de coordenadas y scores: cero en los objetos comparables. Los resultados vacíos coinciden, no prueban negativos anotados. Los SHA excluyen la línea manifest y conservan el cierre; no afirmar igualdad de archivos JSONL completos. No demuestra equivalencia de inferencia en hardware diverso ni ausencia de regresiones en imágenes reales. El siguiente paso es retest físico autorizado, con el perfil existente `--threads 2` frente a 1 y corpus independiente. No cambiar el default.


## Repetición Windows con el mismo peso — 10 de diciembre de 2026

[Run 48510518841/job 149027280300](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48510518841/job/149027280300), [receta aislada](https://github.com/SantiagoMB7766/Sanvic/blob/f477d39db8632412db8de84592cc2805702657ec/.github/workflows/santiago-windows-thread-profile.yml), checkout `d88d248cedb388120786f9a8ea8c74f7bee2b5f6`. Windows AMD64, cuatro CPU lógicas, CPython 3.12.10, NumPy 2.5.5/OpenCV 4.14.0, lock/pip check y 30/30 pruebas focales; tamaño 35858002 bytes y hash YOLOX-S aprobados. Tres procesos por condición, orden (1,2), (2,1), (1,2), fuente STOP sintética de 12 s con GUI simulada y perfil balanced. Cada proceso 300 frames, 12 inferencias y 12 detecciones. Medianas por condición:

| Hilos | p50 frames inferidos (ms) | p99 todos (ms) | p95 no inferidos (ms) | CPU CLI (s) | RSS |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 540,5865 | 546,9381 | 1,7152 | 6,9844 | No disponible |
| 2 | 557,6314 | 561,8971 | 1,7876 | 10,8281 | No disponible |

Dos hilos aumentaron la mediana de latencia inferida 3,15% y el coste CPU 55,03% en este host. Contrasta el ensayo Linux anterior; no comparar cifras absolutas de hosts ni extrapolar a cámara física. Cotejo separado sin GUI, 4 procesos, 12 inferencias STOP y 11 sintético por hilo; todas las observaciones retenidas (0 evicciones). SHA-256 de JSON canónico de observaciones coincidentes intra-fuente: STOP `fff0d7129501b9499194d2938cf3d5dc7b637756cfc3607d4e678f6a6b2386c0`, sintético `172b3800a9dedd9b6c8abe2a2f80d08534077286a41d47909eb67cbeda40bf11`. No equivalencia general, RSS, energía, latencia física ni corpus real. Mantener default de un hilo; evaluar dos solo como opción en el equipo de destino, mismas escenas no personales y repetición autorizada. No cambiar arquitectura ni promover concurrencia R3. No completar O01/O02/O03.
