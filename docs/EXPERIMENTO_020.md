# Experimento 020 — preparación de fotografías y coste

8 de diciembre de 2026 · #128 · [corpus público 001](PUBLIC_CORPUS_001.md).

Se prepara el mismo subconjunto de 16 fotografías reales con tres variantes:

1. Primer borrador: retiene los buffers de la foto anterior hasta asignar los
   siguientes, con nueve hilos OpenCV, el valor observado en este entorno.
2. Liberación explícita de esos buffers, manteniendo nueve hilos.
3. Liberación y solicitud de un hilo, política predeterminada de la nueva CLI.

La referencia es el primer borrador de esta herramienta nueva, no una función
que ya existiera en una versión anterior de Sanvic. La función Python conserva
el ajuste de hilos del llamante; solo la CLI solicita uno en su propio proceso.
Los datos originales no se modifican. No se carga ningún modelo neuronal.

Tres procesos nuevos por variante, con orden rotado. Cada proceso lee los
mismos manifiestos e imágenes y escribe en un directorio nuevo. Se contrastan
los bytes de PNG, inventarios, procedencia y referencia incompleta; todos
coinciden. El informe de configuración identifica los hilos y se excluye
de esa igualdad porque debe reflejar la opción utilizada.

Linux x86_64, AMD EPYC 9V74, Python 3.12.16 con lock, OpenCV 4.14.0.
CPU medida con process_time durante preparación; pared con perf_counter;
RSS pico de vida del proceso con el helper existente, incluidas importaciones.
Los hilos reportados fueron 9/9/1; no se presume que eso limite todos los
hilos nativos. No se mide energía ni hardware de cliente.

| Mediana de tres procesos | Borrador, 9 hilos | Buffers liberados, 9 hilos | CLI final, 1 hilo |
| --- | ---: | ---: | ---: |
| CPU, segundos | 3.4046 | 3.4299 | 3.1812 |
| Pared, segundos | 1.8933 | 1.8759 | 2.5234 |
| RSS pico, bytes | 153.047.040 | 142.671.872 | 142.434.304 |

Borrador → CLI final: CPU mediana **−6,6 %**, RSS pico **−6,9 %**, con mayor
tiempo de pared (**+33,3 %**). Se prioriza menos CPU acumulada y memoria en
preparación offline, aceptando esa espera mayor. No se declara mejora de
latencia, precisión, inferencia o energía. Son tres repeticiones descriptivas,
no un intervalo de confianza ni garantía para cualquier codec o plataforma.

Los originales suman 56.562.105 bytes y los PNG preparados 30.922.685.
La diferencia mezcla resolución y codificación: no se presenta como mejora
del compresor ni prueba de ausencia de pérdida perceptual. La referencia de
anotación será el PNG preparado, no otra resolución de las fotos.

Resultados completos y hash del módulo medido en
[020-image-corpus-cost-results.json](experiments/020-image-corpus-cost-results.json).
Se conserva el ensayo previo sin cambiar hilos en
[020-image-corpus-buffer-results.json](experiments/020-image-corpus-buffer-results.json):
CPU **+7,5 %**, RSS **−6,8 %**. Ese resultado desfavorable no se oculta.
Su código corresponde al primer estado de la entrega, conservado en el
historial de la PR. La comparación posterior separa liberación y control de hilos.

Con los medios externos, elegir un directorio de medición nuevo:

```bash
PYTHONPATH=. .venv/bin/python docs/experiments/020-image-corpus-cost.py \
  --manifest /ruta/privada/source-manifest.jsonl \
  --media-index /ruta/privada/source-media-index.jsonl \
  --source-root /ruta/privada/source --output /ruta/privada/cost-run
python -m pytest -q tests/test_image_corpus.py tests/test_cvat_import.py
```

El script reconstruye el borrador eliminando únicamente la liberación explícita
del módulo local confiable, y fija los hilos en cada proceso del experimento.
No ejecuta código de terceros ni descarga datos. Los resultados públicos no
contienen rutas, nombres de fotos o huellas del corpus. Los medios temporales
del ensayo se eliminan después de contrastar sus salidas.

Las pruebas incluyen integridad antes del parser, límites, metadatos EXIF,
conservación de fuentes, fuga entre grupos, duplicados tras normalización,
omisión de anotaciones, IDs CVAT distintos del índice y publicación exclusiva.
No se ha desplegado CVAT en esta sesión; se contrasta el perfil soportado
con su [documentación oficial](https://docs.cvat.ai/docs/dataset_management/formats/format-cvat/).
No se copian implementaciones ni se añaden dependencias de CVAT.

La primera CI de #130 (91b41f0) detectó una suposición incorrecta del test:
macOS reportó tres hilos tras solicitar uno. Se corrige la prueba para
comprobar la solicitud y que el informe conserva el valor reportado, además
de reproducir esa discrepancia en Linux con un backend simulado. No se
sustituye por uno el valor reportado, no se elimina la comprobación ni se cambia producción.
OpenCV documenta que la interpretación de
[getNumThreads depende del framework](https://docs.opencv.org/4.x/db/de0/group__core__utils.html).
No se identifica el backend concreto de ese runner solo a partir del valor tres.

El corpus sigue con 16 huecos y sin referencias finales. El expediente puede
completar C02 tras integrar; estas pruebas no completan C03–C05, una evaluación
representativa o reconocimiento de acontecimientos.
