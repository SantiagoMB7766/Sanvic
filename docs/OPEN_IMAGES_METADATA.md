# Preparar una cola de revisión de derechos: Open Images V6

Siguiente paso offline de #50 y #51. No es adquisición de corpus ni revisión
jurídica. El selector existente `sanvic.open_images_candidates` produce IDs
positivos por clase, no referencias exhaustivas ni negativos verificados.

La [documentación oficial de V6](https://storage.googleapis.com/openimages/web/download_v6.html#image-ids)
describe las columnas ImageID, Subset, URL original/de origen, licencia,
autor, título, tamaño, MD5, miniatura y rotación. La
[descripción de V6](https://storage.googleapis.com/openimages/web/factsfigures_v6.html)
distingue anotaciones CC BY 4.0 e imágenes declaradas CC BY 2.0, y pide
verificar los derechos de cada imagen; no ofrece garantías individuales.
No se incorpora código, dependencias, imágenes ni anotaciones externas.
V6 se mantiene porque el selector existente está definido para esa versión,
no porque sea la última. Referencia científica: Kuznetsova et al.,
*The Open Images Dataset V4*, [arXiv:1811.00982](https://arxiv.org/abs/1811.00982).

## Uso local

Obtener los CSV oficiales por separado y conservar procedencia y versión
fuera de Git. Seleccionar categorías de objetos acordes al caso de estudio;
usar el mismo subconjunto de cajas y metadatos. Ejemplo tras generar
`candidates.json` con el selector existente:

```bash
python -m sanvic.open_images_metadata \
  --candidates private/candidates.json \
  --metadata private/image-metadata.csv \
  --subset train --output private/metadata-review.json
```

La cola une por ID, conserva clases múltiples y ausencias, rechaza duplicados
de IDs seleccionados incluso al final del CSV y registra SHA-256 de las dos
entradas completas. El orden de salida es determinista. Las URL, autor, título,
licencia y demás campos son declaraciones no verificadas; no se abren URL.
Los registros con licencia CC BY 2.0 declarada, autor, URLs de origen y
subconjunto coherentes pasan a `manual_review_required`, nunca a admitidos.
Los demás requieren resolver metadatos o constan como ausentes. Se valida
la sintaxis y el rango del puerto explícito de ambas URL de origen; esta
comprobación local no comprueba disponibilidad, destino ni derechos. MD5, tamaño y
rotación son valores originales sin cotejar. No usar miniaturas variables
para afirmar identidad con los bytes originales. No asignar grupos ni splits
Sanvic a partir del subset de Open Images.

La lectura usa una pasada sobre el CSV: O(R + C log C) para R registros y C
IDs únicos (incluye ordenar la salida), sin cargar todo el fichero. Presupuestos:
4 MiB de JSON, hasta 64 clases x 1000 IDs, 64 KiB por registro CSV lógico
(incluye campos multilínea), 32 MiB de registros seleccionados, 20 millones
de filas por defecto. Los límites de bytes no son mediciones de RSS; hay
sobrecoste de objetos Python y de la salida JSON.

Revisar manualmente las páginas originales y sus licencias vigentes,
atribución, derechos de terceros, contenido, duplicados/variantes y grupos.
Excluir medios no autorizados, personas identificables y casos dudosos
del lote de objetos previsto. Guardar evidencia fuera de Git; no publicar
la cola con datos de autoría ni URLs individuales. Preparar después
referencias independientes sobre los medios admitidos, particiones por
grupos y preflight. Una cola correcta no completa C03–C05 ni acredita
M01–M03. Sin corpus adecuado no comparar detectores de forma representativa.
