# Fase 10 · Escenas reales por lotes, offline

Usar el [entorno DINOv2 de fase 6](EXPERIMENTO_RECONOCIMIENTO_006.md),
tres catálogos locales opcionales y fotos autorizadas de desarrollo.
El manifiesto JSON admite entre 1 y 64 escenas, cada una con `image`
(ruta local relativa al manifiesto), `sha256` del original, `group`,
`review` y `references`. `partition` debe ser `development`. Ejemplo
de fila por revisar (sustituir la huella):

```json
{"partition":"development","scenes":[{"image":"photo.jpg","sha256":"<64 caracteres hexadecimales>","group":"mesa_1","review":"pending","references":[]}]}
```

Para `provisional` o `independent`, cada referencia contiene `box` xyxy
normalizada, `label` del catálogo (o `null` para desconocido explícito)
y `coco`, lista de etiquetas COCO admisibles o `null` si no son
comparables. El estado `independent` lo declara quien aporta las
referencias: la herramienta no verifica su independencia. Fijar cajas
y etiquetas sin consultar predicciones, juntar tomas correlacionadas
en el mismo grupo y conservar archivos de revisión fuera de Git.

```bash
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
umask 077
python -m tools.dino_scene_batch detect "$MANIFEST" "$OUT/yolox.jsonl" \
  --weights "$YOLOX" > "$OUT/detect.json"
python -m tools.dino_scene_batch replay "$MANIFEST" "$OUT/yolox.jsonl" \
  --weights "$DINO" --catalog "$CATALOG53" --catalog "$CATALOG64_ORIGINAL" \
  --catalog "$CATALOG64_REBUILT" --min-similarity 0.49145429360033016 \
  --min-margin 0.15954938658274787 --annotated-dir "$OUT/png" > "$OUT/replay.json"
```

El export espacial conserva los datos originales de YOLOX-S, incluso
filas sin cajas, y liga sus imágenes a sus huellas en orden. Replay
verifica el vínculo local y comparte un embedding por recorte entre
catálogos. Los PNG se escriben en un directorio nuevo. Un error por
recorte deja el diagnóstico disponible y devuelve 1; entrada inválida,
desacople o fallo global devuelven 2. Para reintentar PNG, usar otro
directorio. Usar JPG/PNG de confianza; el límite de píxeles se aplica
después de decodificar.

El emparejamiento uno a uno usa solo IoU ≥ 0,5 y es común a todos los
catálogos. Las referencias sin caja permanecen `not_localized`; las
propuestas sin adjudicar y las escenas pendientes se cuentan aparte.
El JSON conserva caja, clase y score del detector, candidato DINOv2,
clase aceptada, similitud, margen y razón. Una clase COCO sin equivalente
explícito no cuenta como error. La abstención por cortes, recorte
inadmisible y error técnico se distinguen, y una etiqueta ausente del
catálogo se trata como fuera de su vocabulario. No inferir identidad,
continuidad ni sucesos a partir de este informe.

## Pasada recuperada de desarrollo

macOS ARM64, 12 fotos autorizadas en 10 grupos, 36 cajas, 36 PNG privados.
Sin referencias revisadas: las aceptaciones son predicciones, no
aciertos; no hay estimación de cobertura ni de falsas aceptaciones.

| Catálogo | Aceptadas | Ambiguas | Desconocidas |
|---|---:|---:|---:|
| Referencia 53/307 | 10 | 2 | 24 |
| Candidato 64/357 | 11 | 3 | 22 |
| Candidato 64/348 | 11 | 3 | 22 |

Los dos catálogos de 64 dieron los mismos candidatos y estados en estas
cajas, sin implicar igualdad de cosenos o márgenes. En una caja `bottle`
apareció la nueva aceptación `envase_carton`; en otras tres del mismo
grupo `extintor` pasó a primer candidato frente a `botella`, con
abstención. Priorizar su revisión y la distinción taza/vaso/cuenco.
No se observaron propuestas `cell phone` en este primer lote.

Una pasada: detector 2,474 s pared / 2,438 s CPU en detección;
DINOv2 2,487 s de carga y 1,093 s pared / 1,053 s CPU en extracción
compartida; 5,465 s de pared para replay con anotación y tres catálogos.
Picos RSS separados: 509.411.328 B detector, 611.434.496 B replay.
Son mediciones locales, sin comparación independiente ni promoción
de candidatos, sin cambiar cortes, runtime o partición reservada.

## Móviles, llaves y baraja

Dos fotos adicionales de Commons, CC BY-SA 4.0, con SHA-1, dimensiones
y autoría contrastados con los expedientes de la revisión concreta.
Referencias provisionales preparadas antes de consultar sus salidas:
ocho teléfonos con teclado en una única toma de estudio y un llavero
parcialmente desenfocado en un salpicadero. La baraja del lote
recuperado se examinó aparte como un conjunto fuera del vocabulario.

YOLOX-S localizó y etiquetó los 8/8 teléfonos en esa toma. En las
mismas cajas, el 53/307 aceptó **1 teléfono y 4 calculadoras** y se
abstuvo en 3. Cada candidato de 64 aceptó **1 teléfono y 3
calculadoras** y se abstuvo en 4. Ningún error del detector se corrigió.
El llavero y la baraja no recibieron caja; esas dos omisiones no se
atribuyen a DINOv2. COCO no tiene clases propias para llaves ni
barajas. Las cajas de los teléfonos tenían IoU 0,875–0,968 frente
a la referencia provisional. Al proporcionar directamente los
recortes de referencia, el acierto siguió en 1/8; se aceptó como
`calculadora` en 5/8 (referencia) y 4/8 (candidatos). Los tres
catálogos aceptaron el recorte de llaves y se abstuvieron en el
de baraja, con `cuaderno` como candidato. Este control excluye al
detector y no mejora su cobertura.

`telefono` tiene 6/7/7 ejemplos y `llaves` 4 en cada catálogo. Se
conserva un lote ciego de ocho grupos para revisión humana. Una sola
toma con teléfonos correlacionados orienta un diagnóstico de
teclados físicos; no da soporte para promover una variante ni
reforzar con ejemplos del mismo grupo.
