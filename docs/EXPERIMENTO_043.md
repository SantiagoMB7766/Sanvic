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
hash del modelo. El recuento coincide; no se han comparado coordenadas,
clases y scores de las predicciones, por lo que no se acredita equivalencia
de salidas. Tampoco es una medida de precisión o recall sobre datos reales.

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
nuevo valor por defecto. Primero cotejar exportaciones por frame
(clase, caja, score y admisión), repetir sobre equipos de destino y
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
acreditado. Corpus independiente, equivalencia de predicciones, parámetros
por perfil, retest físico Windows/WSL y energía siguen pendientes.
