# Experimento 011 - Legibilidad y coste de la retención gráfica

Fecha: 7 de diciembre de 2026. Corrección de preview #63. Base original `dfa1d2d` frente al arreglo de caché gráfica. Modelo YOLOX-S local con SHA-256 aprobado; no se descarga otro modelo.

## Método

Mismos 100 frames del dibujo STOP (4 s a 25 FPS), misma política seleccionada/1 inferencia por segundo y cola de objetos de un frame. Seis procesos nuevos, tres repeticiones por variante, con orden alternado. Rasterización e inferencia reales de CPU; `imshow`, `waitKey` y cierre de ventana sustituidos por callbacks. Se cuentan frames con cajas al dibujar, sin analizar píxeles extra ni ejecutar IA para ese conteo. Se comprueba identidad del contenido de todas las predicciones, frames admitidos, forwards y peso/modelo. Los tiempos de carga incluidos en el manifiesto JSONL no forman parte del hash de contenido comparado.

Linux x86_64/Python 3.12.16, NumPy 2.5.5/OpenCV 4.14.0, entorno con CPU AMD EPYC 9V74, un hilo OpenCV solicitado; entorno compartido, sin asegurar exclusividad del host. Los tiempos son de la CLI, sin arranque/carga del modelo y con rasterización/callbacks. RSS es pico de toda la vida del proceso, incluido modelo/interprete; tracemalloc no incluye memoria nativa.

## Resultados

| Medida | Original | Retención 1,5 s |
| --- | ---: | ---: |
| Frames de vídeo | 100 | 100 |
| Inferencias reales | 4 | 4 |
| Frames con cajas visibles | 4 | 100 |
| CPU mediana | 1,9228 s | 1,8758 s |
| CPU mín.-máx. | 1,7249-2,0209 s | 1,8559-1,8969 s |
| Pared mediana | 1,9245 s | 1,8768 s |
| RSS pico mediana | 322,1641 MiB | 322,2617 MiB |
| Pico Python mediano | 13.342.072 bytes | 13.342.199 bytes |

Mismas cuatro inferencias y mismas predicciones en las seis ejecuciones. La presentación deja de omitir cajas entre esos análisis sin cambiar datos de evaluación. La diferencia de mediana RSS es de 100 KiB de proceso completo; no puede atribuirse íntegramente a la caché. Los rangos de CPU se solapan: no se afirma una mejora de velocidad, consumo cero ni equivalencia estadística. Mostrar más gráficos tiene trabajo adicional y puede variar con resolución/cantidad de objetos.

[Resultados completos](experiments/011-results.json) y [script](experiments/011-preview-cost.py). Para reproducir con checkouts separados y rutas nuevas:

```bash
python docs/experiments/011-preview-cost.py \
  --baseline-code /ruta/checkout-dfa1d2d \
  --candidate-code /ruta/checkout-arreglo \
  --model /ruta/local/yolox_s.onnx \
  --output-dir reports/preview-cost-new
```

La comparación no mide una webcam física, el compositor de ventanas de Windows, energía ni precisión representativa. En movimiento real, la caja retenida conserva una posición pasada, indicada por la edad; no es seguimiento continuo. La caducidad/vaciado se prueban aparte con relojes controlados y exportación invariante.

Suite de la rama del arreglo: 783 pruebas locales con ambos ONNX. Combinación temporal con el código de captura de la PR #62: 811 pruebas con ambos ONNX; no se modificó esa rama ni se fusionó nada. La prueba Windows/webcam permanece pendiente.
