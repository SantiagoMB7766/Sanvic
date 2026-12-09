# Corpus público 002 — desarrollo, no test

Recuperación de los seis PNG originales del corpus 002 v4. Los blobs coinciden exactamente con la copia conservada y con los del tag público `scikit-image v0.26.0`. Se incluyen los originales (1.284.776 bytes), inventario, atribuciones y referencias visuales preliminares. No se incluye el ZIP histórico privado, versiones duplicadas de PNG preparados, expedientes ni pesos. Las imágenes conservan su licencia individual: cinco CC0 1.0 y un reloj declarado de dominio público; véase `source-provenance.json` y la [documentación oficial de los datos](https://scikit-image.org/docs/0.26.x/api/skimage.data.html). El código Sanvic no relicencia las imágenes.

Todas las seis imágenes son `train`; cuatro grupos conservadores por procedencia. No contienen personas identificables. No son muestras independientes demostradas, imágenes de incidentes ni un test reservado. Podrían haber formado parte del entrenamiento de modelos existentes. `preliminary-reference.jsonl` reproduce las etiquetas visuales IA del lote 002 (tres vacíos preliminares, cuatro cajas), no son anotaciones humanas finales. `unreviewed-reference.jsonl` contiene cero referencias finales. No confundir ausencia de etiqueta con negativo. No usar para escoger el modelo definitivo ni acreditar C03–C05, M01–M03 o eficacia.

## Preparación reproducible

Desde el checkout de Sanvic con dependencias del lock instaladas y una carpeta de salida nueva:

```bash
python -m sanvic.corpus_media --manifest examples/public-corpus-002/source-manifest.jsonl --media-index examples/public-corpus-002/source-media-index.jsonl --media-root examples/public-corpus-002/source --report /tmp/002-source-check.json
python -m sanvic.prepare_image_corpus --manifest examples/public-corpus-002/source-manifest.jsonl --media-index examples/public-corpus-002/source-media-index.jsonl --source-root examples/public-corpus-002/source --output /tmp/002-prepared
python -m sanvic.corpus_audit --manifest /tmp/002-prepared/manifest.jsonl --annotations examples/public-corpus-002/preliminary-reference.jsonl --report /tmp/002-preliminary-audit.json
```

La preparación canónica puede cambiar bytes PNG frente a la variante comprimida v4; mantiene geometría/píxeles según la comprobación correspondiente y conserva sus nuevas huellas. Los resultados deben identificarse por manifest y versión del código. No abrir test ni alterar defaults. Para una comparación representativa, ampliar fuentes/grupos, revisar las etiquetas exhaustivas por la vía independiente definida en el protocolo, congelar las particiones y ejecutar preflight. La revisión R3 de la excepción acotada de publicación está pendiente; este candidato no cambia la política general de privacidad ni el `.gitignore` global.
