# Experimento 010 - Coste de verificar bytes locales

Fecha: 7 de diciembre de 2026. Entregable preparatorio de #50, continuación de la PR #61. No evalúa vídeo, modelos ni calidad del corpus.

## Método

Archivo artificial de **64 MiB**, patrón repetido generado por el script. Manifiesto e índice privado sintéticos idénticos en ambos modos. Se compara `verify_media()` con su hashing por bloques de 1 MiB frente a una **referencia experimental de lectura completa**: únicamente se sustituye `_hash_stream` por `read(limit + 1)` y SHA-256; se mantienen las comprobaciones de inventarios, rutas, tamaños, identidad, cambios y presupuestos. No es una comparación contra una versión anterior de Sanvic.

Mismo entorno Linux 6.18.64 x86_64/glibc 2.41, Python 3.12.16; la CPU expuesta por el entorno es AMD EPYC 9V74. Seis procesos nuevos, tres repeticiones por modo, orden alternado y caché del sistema de archivos caliente. Sin reiniciar caches ni asegurar exclusividad del host. El resultado completo de verificación fue idéntico en los seis procesos, incluidos hashes de inventarios, bytes, particiones y campos no verificados.

Los tiempos abarcan la llamada a `verify_media`, sin creación de fixture ni arranque/importaciones. RSS pico es de toda la vida del proceso, con intérprete y librerías, medido por `peak_rss_bytes`. No es una asignación exclusiva del búfer, un límite de RAM global ni energía.

## Resultados descriptivos

| Medida, tres repeticiones | Referencia de lectura completa | Implementación por bloques |
| --- | ---: | ---: |
| CPU mediana | 0,218717 s | 0,046415 s |
| CPU mín.-máx. | 0,151153-0,221215 s | 0,045957-0,048617 s |
| Pared mediana | 0,218730 s | 0,046414 s |
| RSS pico mediana | 79,375 MiB | 16,625 MiB |
| RSS pico mín.-máx. | 79,375-79,500 MiB | 16,625-16,625 MiB |
| Bytes verificados por ejecución | 67.108.864 | 67.108.864 |

La diferencia describe este archivo y entorno, sin estimar significación o una mejora de inferencia. Una lectura completa materializa el archivo; la implementación reutiliza un búfer y conserva solo contadores/huellas. El archivo sí permanece en disco y en las caches del sistema. No extrapolar a discos fríos, corpus reales, otras plataformas o consumo energético.

Los [resultados completos](experiments/010-results.json) conservan repeticiones, orden, entorno y hash del módulo. Para reproducir con el Python del entorno instalado y elegir un directorio nuevo:

```bash
python docs/experiments/010-media-integrity.py --output-dir reports/media-cost-new
```

El [script](experiments/010-media-integrity.py) genera únicamente bytes artificiales, no descarga nada y usa trabajadores con límite de 60 s. El modo de referencia solo vive en esos trabajadores; no está disponible en la CLI del producto. Se conservaron las mismas verificaciones al cambiar únicamente la rutina de checksum.

## Validación de integración neuronal de esta pasada

Se proporcionaron explícitamente los dos ONNX locales, con tamaños/hashes coincidentes con los contratos existentes. La suite final y el resultado de CI se registran en [SANTIAGO.md](SANTIAGO.md); la CI no recibe los pesos ni los descarga.

Además se ejecutó CLI → export JSONL → evaluador con ambos modelos sobre 50 frames del dibujo STOP a 25 FPS, límite neuronal de 1 FPS y cola de presentación de un frame. Las referencias proceden de `object_scene_reference("static", index)`, sin consultar las predicciones. Cada modelo exportó dos filas inferidas completas, retuvo una en su cola y conservó 48 frames sin inferencia en la evaluación. YOLOX: 2 TP/0 FP/48 FN; NanoDet: 0 TP/0 FP/50 FN. Una fila inferida vacía se mantiene como alineada y no se confunde con un frame omitido.

Esto verifica el recorrido real del software y sus omisiones, no estima precisión representativa. No se modifican modelos, umbrales, cadencia ni la conclusión del experimento 009. Sigue pendiente el corpus autorizado y el evento acordado antes de publicar afirmaciones de calidad operativa.
