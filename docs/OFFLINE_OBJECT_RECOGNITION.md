# Reconocimiento experimental por ejemplos

La herramienta local aprende etiquetas de objetos inanimados a partir de
recortes autorizados. Usa `ObjectPrototypes` sin modificarlo, no necesita
COCO y recompone el catálogo en memoria en cada ejecución. El detector, la
asociación geométrica, el seguimiento y los formatos compartidos siguen
independientes. No se guardan imágenes, embeddings ni prototipos.

## Probar

Con el entorno de Sanvic instalado, preparar recortes locales PNG/JPEG de
objetos individuales y proporcionar el ONNX exacto. El modelo no se descarga
al ejecutar la herramienta. Se verifica tamaño (10.178.712 bytes) y SHA-256
antes de cargarlo; usar el [export de ONNX Model Zoo, revisión `0149c155`](https://huggingface.co/onnxmodelzoo/mobilenetv3_small_100_Opset17/tree/0149c155d0512cb0f19173d797db03003e8537fc),
archivo `mobilenetv3_small_100_Opset17.onnx`. SHA-256 esperado:
`6bfccfd39c49295c353ee96da83eaa47b1a4f2fbbfc300f39779ca8dee9c73b7`.

Desde la raíz del checkout (una línea en PowerShell):

```bash
python -m tools.recognition_lab --weights /ruta/local/mobilenetv3_small_100_Opset17.onnx \
  --example botella=/ruta/local/botella-a.png --example botella=/ruta/local/botella-b.png \
  --example taza=/ruta/local/taza.png --example reloj=/ruta/local/reloj.png \
  --image /ruta/local/consulta.png --compare /ruta/local/botella-a.png \
  --min-similarity 0.30 --min-margin 0.08
```

`label` es la categoría aceptada o `null`; `candidate` puede conservar la
mejor categoría única incluso al abstenerse. La similitud coseno y el margen
no son probabilidades. `pair_similarity` compara los dos recortes si se
proporcionó `--compare`; no identifica una instancia ni acredita continuidad.
Los umbrales son obligatorios y los del ejemplo son de demostración. La
CLI acepta hasta 64 ejemplos y archivos locales regulares de hasta 8 MiB.
Usar entradas de confianza: el límite de píxeles se comprueba después de
decodificar y no constituye un límite de memoria del decodificador nativo.
Se ignora la orientación EXIF; preparar los recortes en la orientación deseada.
Una abstención ante una imagen válida (por similitud, margen, empate o
falta de detalle) devuelve estado 0. Una consulta inválida devuelve JSON
con `reason: "invalid_image"` y estado 2. Un fallo de modelo, ejemplos o
comparación solicitada produce un error de CLI sin resultado parcial.

## Modelo y frontera de integración

MobileNetV3-Small se eligió por disponibilidad de un export FP32 para CPU
y por reutilizar OpenCV DNN sin instalar PyTorch ni otro runtime. ONNX Model
Zoo declara Apache-2.0 para el export y
[timm declara Apache-2.0 para el checkpoint de ImageNet-1k `76b303e`](https://huggingface.co/timm/mobilenetv3_small_100.lamb_in1k/tree/76b303ec28c466e9df37f4745dfb7aef20ab87ae);
los pesos y sesgos de la proyección y del clasificador coincidieron
exactamente entre ambos. Esto no resuelve derechos sobre los datos de
preentrenamiento ni autoriza su redistribución o uso comercial. DINOv2-S/14
es una segunda opción de calidad (384 dimensiones, ~88 MB en el
[checkpoint general](https://huggingface.co/facebook/dinov2-small/tree/ed25f3a31f01632728cabb09d1542f84ab7b0056),
Apache-2.0 declarada); no se descargó ni se midió. Windows no se ha probado.

`MobileNetEmbedding.extract(crop_bgr)` recibe un arreglo `uint8` de tres
canales. Conserva la proporción usando bicúbica, RGB y la normalización de
ImageNet, con relleno cero en el espacio normalizado a 224×224; esta receta
difiere del recorte central del clasificador de timm. Devuelve 1.024 valores
finitos de norma L2 unitaria del nodo anterior a los logits. Valida forma,
tipo y norma de la salida. Los recortes uniformes o que no preservan 16
píxeles en ambos ejes se abstienen. Un recorte ambiguo todavía puede
obtener un coseno alto: los umbrales deben contrastarse con distractores.

Un futuro adaptador puede pasar un recorte BGR del detector a `extract`
y luego a `recognize`, con prototipos construidos en el mismo espacio.
Usar una instancia serialmente. El resultado representa una hipótesis
semántica, separada de identidad, geometría y seguimiento.

## Resultados de desarrollo

Cuatro fotografías de [BeerBB-1K](CORPUS_BOTTLE_REVIEW.md) (CC BY-SA 4.0,
revisión fija y cajas de origen; las cuatro del mismo grupo conservador)
aportaron dos ejemplos y dos consultas de botella. Del
[corpus público 002](../examples/public-corpus-002/README.md) se usó un
recorte preliminar de taza y uno de reloj como ejemplos, y fotos de
ladrillo, césped y grava como desconocidos de desarrollo. Una taza y un
reloj dibujados completaron las consultas. Sin revisión humana independiente
de esas referencias ni test reservado.

| Consultas | Candidata correcta | Aceptadas al 0,60/0,08 inicial | Aceptadas al 0,30/0,08 posterior |
|---|---:|---:|---:|
| Botella real | 2/2 | 0/2 | 2/2 |
| Taza y reloj dibujados | 2/2 | 0/2 | 0/2 |
| Texturas desconocidas | — | 0/3 | 0/3 |

El segundo punto se eligió **después** de observar el mismo lote; solo
demuestra el recorrido. Similitudes de las dos consultas de botella:
0,369 y 0,473. Una comparación entre dos recortes de botellas dio 0,410,
frente a 0,086 entre una botella y grava. No se estimó generalización,
precisión comercial, rechazo de distractores difíciles ni calibración.
El próximo ensayo requiere instancias/grupos separados y distractores reales.

Apple M3 ARM64/macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0.
Tres procesos: 30 extracciones calientes por proceso (preparación y red,
sin decodificación), medianas 4,78–4,80 ms de pared; 300 consultas directas a
`ObjectPrototypes.predict` por proceso, ~0,010 ms. Carga 16,37–26,25 ms;
primera extracción 7,42–14,19 ms. RSS pico de proceso 125,5–127,6 MiB.
OpenCL apagado; se pidió un hilo y OpenCV informó 8. Cinco repeticiones de
extracción por proceso idénticas bit a bit; mismos resultados en los tres
procesos. Ensayo de desarrollo de la misma receta, sin medir energía ni
presupuesto del motor completo.

Para comprobar la red exacta de forma opt-in, sin descargar pesos en CI:

```bash
SANVIC_RECOGNITION_MODEL=/ruta/local/mobilenetv3_small_100_Opset17.onnx \
  python -m pytest -q tests/test_offline_object_recognition.py
```
