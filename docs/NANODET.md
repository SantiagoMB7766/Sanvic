# NanoDet local, opción explícita

El segundo adaptador usa exclusivamente `object_detection_nanodet_2022nov.onnx` FP32 de OpenCV Zoo, revisión `48b10fa505aeb51fbd127fc60a5c660040e823b7`. El README lo identifica como NanoDet-m-plus-1.5x_416. No se admiten variantes INT8 ni otros exports. YOLOX-S sigue siendo el contrato por defecto al proporcionar `--model`; sin modelo no se carga ninguna red.

| Campo | Valor verificado |
| --- | --- |
| Identificador Sanvic | opencv-zoo-nanodet-2022nov-fp32 |
| Tamaño | 3.800.954 bytes |
| SHA-256 | 4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186 |
| Entrada | NCHW 1×3×416×416 float32 |
| Cabezas | strides 8, 16, 32; 2704, 676 y 169 celdas |
| Salidas, orden exacto | 792/795, 814/817, 836/839 |
| Formas por cabeza | (1,celdas,80) clases y (1,celdas,32) regresión |
| Ejecución | OpenCV DNN CPU; OpenCV >=4.10 para este adaptador |

Verificados antes de la descarga explícita de desarrollo: [README/licencia declarada](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/README.md), [LICENSE](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/LICENSE), [puntero LFS con tamaño/hash](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/object_detection_nanodet_2022nov.onnx), [nanodet.py](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/nanodet.py) y [demo.py](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/demo.py). El directorio declara Apache-2.0 para todos sus archivos; copia y atribución en [avisos de terceros](../THIRD_PARTY_NOTICES.md). No se ha auditado jurídicamente todo el corpus de entrenamiento.

## Contrato y límites

BGR uint8 se reduce a un canvas negro centrado de 416 con INTER_AREA y se convierte a RGB. Sobre esos canales RGB se aplican exactamente los vectores del demo fijado: media `(103.53,116.28,123.675)` y desviación `(57.375,57.12,58.395)`. No se intercambian por convenciones de otro proveedor ni por resultados del dibujo. Solo el canvas se convierte a float32; las imágenes extremadamente finas conservan al menos un píxel por eje.

El score es el máximo de 80 clases, sin objectness; no está calibrado y el mismo umbral numérico en dos redes no representa la misma probabilidad. La regresión DFL consta de cuatro distribuciones de ocho bins (0..7). Se resta el máximo antes de softmax, se calcula la esperanza y se multiplica por stride; los centros son `stride*(x,y)+(stride-1)/2`. Se recortan las cajas y se deshacen padding y escalas reales enteras por eje. Se validan forma, tipo y finitud, con rechazo de scores fuera de [0,1] y logits candidatos patológicos antes de exponenciar.

El ejemplo original inicializa además anchors de stride64, pero este archivo devuelve seis tensores, correspondientes a tres cabezas. El adaptador exige sus nombres y formas. Sanvic filtra globalmente los 300 mejores candidatos antes de reconstruir geometría y aplica NMS por clase, máximo50 cajas e IoU0.5. Es una modificación declarada respecto al top-k por cabeza y NMS global del ejemplo; no se afirma equivalencia bit a bit. Los empates conservan el orden del export.

El lector comparte con YOLOX la comprobación acotada de tamaño/hash. OpenCV recibe esos mismos bytes, sin reabrir el archivo. No hay Torch, pickle, descarga implícita ni dependencia nueva. Se ejecutó OpenCV4.14; siguen pendientes Windows, aceleradores y otras versiones. La integridad no sustituye la confianza en el origen o los controles del parser nativo.

## Aprovisionamiento y uso

Descarga manual explícita, fuera de git:

```bash
mkdir -p models/public
curl --fail --location 'https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/object_detection_nanodet_2022nov.onnx' -o models/public/nanodet_m.onnx
sha256sum models/public/nanodet_m.onnx
python -m sanvic.cli --source synthetic_stop_sign --seconds 2 --detector nanodet --model models/public/nanodet_m.onnx
```

En PowerShell, crear el directorio con `New-Item -ItemType Directory -Force models/public`, descargar con `Invoke-WebRequest` usando la misma URL y comprobar con `Get-FileHash models/public/nanodet_m.onnx -Algorithm SHA256`. Comparar hash y tamaño con la tabla; el adaptador también los comprueba. Una ruta existente no autoriza otro modelo.

```bash
SANVIC_TEST_MODEL=models/public/yolox_s.onnx SANVIC_TEST_NANODET=models/public/nanodet_m.onnx python -m pytest -q
```

Sin variables, ambas pruebas neuronales se omiten expresamente; CI no descarga pesos. Las otras pruebas usan tensores matemáticos y dobles, y no validan calidad neuronal. Una salida vacía de NanoDet sobre el dibujo a score0.4 es válida; no se fuerza una prueba positiva cambiando umbrales.

Comparación reproducible y límites en [EXPERIMENTO_009.md](EXPERIMENTO_009.md). Los exports completos, cadencia, retención y ráfaga mantienen los contratos comunes de [DETECTORES.md](DETECTORES.md).

## Selección por nivel (#146)

Se evita concatenar las matrices completas de clases y regresión. Los máximos
por cabeza se reúnen antes del umbral y ranking estable global; solo se
extraen los logits elegidos en float64. Se mantienen los controles sobre
todos los tensores y el DFL/NMS original. [Experimento 030](EXPERIMENTO_030.md):
comparación aislada de selección sobre tensores sintéticos, sin nueva
validación neuronal ni cambio de modelo por defecto.
