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

## Cuándo una caja cabe en la geometría de salida

`tools.nanodet_geometry.geometry_bound` permite comprobar si alguna de
las 3.549 celdas del export podría representar una caja con IoU ≥0,50
o ≥0,75. Sirve para investigar objetos estrechos o pequeños sin cargar
pesos, abrir imágenes ni consultar predicciones. Se ejecuta por cuadro;
recibe `(alto, ancho)` antes del letterbox y hasta 500 `Box` en coordenadas
xyxy normalizadas de ese mismo cuadro. Ejemplo fabricado:

```python
from sanvic.object_evaluation import Box
from tools.nanodet_geometry import geometry_bound

box = Box(4/256, 0, 4.5/256, 1/64)
result = geometry_bound((416, 256), [box], min_iou=0.5)
assert result.reachable == result.single_cell == result.at_threshold == 1
assert result.by_stride == (1, 0, 0)
assert geometry_bound((416, 256), [box], min_iou=0.75).reachable == 0
```

En este ejemplo el centro más próximo del nivel 8 está en x=3,5 tras
quitar los 80 píxeles de relleno. Para incluir toda la caja, el intervalo
horizontal mínimo es [3,5; 4,5]. El ancho de la referencia es 0,5 y
se puede reproducir toda su altura. El máximo ideal de IoU es 0,50.

| Campo | Qué cuenta |
|---|---|
| `references` | Cajas suministradas, incluidas las repetidas |
| `reachable` | Referencias con al menos una celda compatible |
| `single_cell` | Referencias con una única celda compatible |
| `at_threshold` | Referencias cuyo mejor IoU ideal es exactamente el umbral |
| `perfect` | Referencias que admiten IoU 1 en la geometría ideal |
| `by_stride` | Referencias compatibles por nivel 8, 16 y 32, con solapamiento |
| `distinct_cells` | Máximo de referencias asignables a celdas distintas, una por celda |

Cada distancia DFL se deja variar libremente en el intervalo cerrado
de 0 a 7 veces el stride. Se recorta cada extremo posible al contenido
útil, incluso para centros en el relleno. Para maximizar IoU se lleva
cada borde tan cerca del de referencia como permita su intervalo.
Acortar el exceso reduce la unión sin perder intersección. Al recuperar
anchura interior, para referencia de área A, propuesta de ancho w y alto
h e intersección de lados i, j, la derivada de IoU tiene el signo de
`j · (A + (w − i) · h)`, siempre no negativo. El mismo argumento vale
en vertical. Después se aplica el emparejamiento de cardinalidad máxima
del proyecto a las celdas compatibles de los tres niveles juntos.

La comparación usa enteros sobre el valor exacto de cada número recibido.
Un decimal ya redondeado al crear la caja puede quedar a otro lado del
umbral o del centro de una celda. Por ejemplo, con ancho 2160 reducido
a 234 y relleno izquierdo 91, x=300 cae exactamente en 123,5. El `float`
de `300/2160` queda ligeramente a la derecha al proyectarlo con aritmética
exacta; puede cambiar `perfect` aunque se mantenga el resultado a 0,75.
El cálculo ideal tampoco reproduce el redondeo del decodificador
en coma flotante. Examinar los empates por separado. Se omiten aprendizaje,
clasificación, score, top-k, NMS y el máximo de detecciones, por lo que
la capacidad geométrica puede superar ampliamente los aciertos efectivos.
Este diagnóstico no acredita calidad ni cambia los criterios. Con datos
reales se requiere autorización de las referencias para este fin. Un cuadro
sin revisar debe permanecer pendiente; una lista vacía solo cuenta cero
cajas aportadas. No sumar cuadros como si fueran grupos independientes.

Contraste local: `python -m pytest -q tests/test_nanodet_geometry.py`.
