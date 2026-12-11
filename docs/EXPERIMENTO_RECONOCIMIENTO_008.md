# Fase 8 · Catálogo persistente de DINOv2

Laboratorio local macOS/Linux. DINOv2-Small es la línea activa. Conserva
el [checkpoint fijado en fase 6](EXPERIMENTO_RECONOCIMIENTO_006.md), el
encuadre completo (`letterbox224-v1`), CLS final FP32 convertido a
float64 y normalizado a norma L2 unitaria, y el prototipo medio. El
esquema 2 comprueba modelo, revisión, SHA-256, dimensión 384,
preprocesado, salida y normalización. El esquema 1 de MobileNet sigue
siendo compatible; se usan archivos y directorios privados distintos.

El catálogo guarda únicamente sumas float64 y recuentos. Admite 64
categorías, 64 ejemplos por categoría y 64 altas por transacción.
Cada JSON tiene un tope de 2 MiB antes del parseo. Las actualizaciones
validan la revisión esperada bajo el mismo bloqueo que protege la
publicación atómica; la copia anterior se recupera expresamente a otro
nombre. Se aplican los [límites de recuperación y borrado](OFFLINE_OBJECT_RECOGNITION.md#catálogo-persistente)
del laboratorio: compatibilidad sin prueba de linaje, posible presencia
de una categoría eliminada en la copia y durabilidad dependiente del
sistema de archivos. No se puede detectar que un ejemplo se repite
entre transacciones ni eliminar un ejemplo individual.

## Comandos

Usar el entorno neuronal aislado de fase 6 para las operaciones con
imágenes y apuntar `DINO` a los pesos locales verificados. `BATCH` es
el CSV local `development.csv` del ampliado de fase 7. Trabajar desde
la raíz del repositorio con un directorio nuevo para el catálogo:

```bash
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
umask 077
DINO_DIR="$(mktemp -d "$HOME/sanvic-dino.XXXXXXXX")"
catalog() {
  python -m tools.recognition_lab catalog \
    --file "$DINO_DIR/objects.json" --extractor dinov2-small "$@"
}
catalog create
for offset in 0 64 128 192 256; do
  catalog import --weights "$DINO" --batch "$BATCH" \
    --offset "$offset" --revision "$((offset / 64))" || break
done
catalog list
catalog classify --weights "$DINO" --image "$QUERY" \
  --min-similarity 0.49145429360033016 --min-margin 0.15954938658274787
```

La importación recorre solo las filas `example`, en el orden del CSV:
307 altas en cinco transacciones. Omite las consultas. Tanto `import`
como `add` en DINOv2 rechazan bytes repetidos dentro de la transacción,
incluso bajo otra ruta. Si
se interrumpe, consultar la revisión y los recuentos antes de retomar el
siguiente bloque con el mismo CSV y los mismos recortes. No repetir un
bloque ya publicado.

En un catálogo recién importado, estos ejemplos ilustran enseñar y
reforzar, borrar la categoría completa y recuperar la revisión 6 a otro
archivo. Ajustar la revisión a la que devuelva `list`:

```bash
catalog add --weights "$DINO" --revision 5 \
  --example "regleta=$NEW_STRIP" --example "taza=$ANOTHER_MUG"
catalog delete --revision 6 regleta
catalog recover --output "$DINO_DIR/before-delete.json"
python -m tools.recognition_lab catalog --file "$DINO_DIR/before-delete.json" \
  --extractor dinov2-small list
```

Para comprobar paridad de la revisión 5, después de que termine el
proceso de importación y antes de enseñar ejemplos nuevos:

```bash
python -m tools.dino_corpus_study --weights "$DINO" --stage expanded="$BATCH" \
  --verify-catalog "expanded=$DINO_DIR/objects.json" \
  --similarity 0.49145429360033016 --margin 0.15954938658274787
```

Aceptación local: **53 categorías / 307 ejemplos**, revisión 5,
418.140 bytes. Sumas y recuentos idénticos a la memoria reconstruida.
Las **234/234 predicciones** de `recognize` (etiqueta, candidata, coseno,
margen y motivo) coincidieron exactamente después de reabrir. En dos
procesos adicionales, `classify` produjo JSON idéntico byte a byte
para una consulta real. El estudio conserva su ranking matricial y
sus cortes estrictos de fase 7; la comparación de persistencia usa
`recognize` en ambos lados para evitar comparar dos aritméticas.

## Diagnóstico heredado de desarrollo

Sobre las 155 consultas conocidas con etiqueta común, el refuerzo de
37 clases cambia 134→131 primeros puestos. La caída incluye un
traspaso botella→vaso que sí supera el corte de coseno, y tres que
permanecen en abstención: libro→cuaderno y dos caja→cuaderno. La
ampliación de ese mismo soporte a 53 pierde otros dos primeros puestos
(cargador y destornillador→linterna), ambos por debajo del corte. El
nivel sustituye al teléfono como candidata incorrecta en dos consultas
de lata igualmente rechazadas. La memoria USB introduce una nueva
falsa aceptación sobre un desconocido que antes apuntaba a cargador.

En las 20 vistas nuevas de KITchen, las seis primeras candidatas
correctas se reparten entre lata (4), cuenco (1) y taza (1). Las tres
consultas de vaso tienen otra primera candidata. **20/20** quedan por
debajo del corte de coseno (máximo **0,48622** frente a **0,49145**);
**17/20** también quedan por debajo del corte de margen. El fondo,
la escala relativa, el material y el punto de vista pueden influir;
los controles correlacionados de un solo montaje no permiten separar
esas causas. El diagnóstico prioriza refuerzos de vaso, libro y
teléfono, y ejemplos difíciles para botella/taza/vaso.

## Ampliación y contraste de desarrollo

Se adquirieron 204 fotos candidatas de Commons (218.997.895 bytes de
originales). La revisión conservó 84 instancias o familias en 82
grupos; 71 fotos (70 grupos, 56 en contexto) entraron al estudio:
50 ejemplos y 21 consultas. El expediente local conserva atribución,
licencia y recorte. Se añadieron `bolsa_papel`, `carro_compra`, `cesta`,
`colador`, `cono_trafico`, `envase_carton`, `escoba`, `extintor`,
`regleta`, `salero` y `termometro`, cada una con dos o más grupos de
soporte y una consulta en otro grupo. Los grupos reducen fugas
conocidas, pero no prueban independencia.

Para reproducir el paso de 53 a 64, usar el CSV local `EXPANDED` con
los mismos 307 ejemplos como prefijo en idéntico orden. Aplicar sobre
una copia de la revisión 5, en el directorio privado, y cotejar:

```bash
catalog import --weights "$DINO" --batch "$EXPANDED" --offset 307 --revision 5
python -m tools.dino_corpus_study --weights "$DINO" --stage expanded="$EXPANDED" \
  --verify-catalog "expanded=$DINO_DIR/objects.json" \
  --similarity 0.49145429360033016 --margin 0.15954938658274787
```

La revisión 6 persistió **64 categorías / 357 ejemplos / 505.292 bytes**.
Coincidieron las sumas, los recuentos y **255/255 predicciones** tras
reabrir. La recuperación de la revisión 5 a un archivo nuevo devolvió
exactamente los bytes originales de las 53 categorías.

| Catálogo sobre las 234 consultas históricas | Aciertos / errores de clase / FA: coseno | Aciertos / errores de clase / FA: ambos cortes |
|---|---:|---:|
| 53 original (reproducción exacta) | 121 / 6 / 7 | 99 / 1 / 3 |
| 53 reforzado | 124 / 7 / 8 | 99 / 2 / 4 |
| 64 ampliado | 124 / 8 / 11 | 96 / 2 / 6 |
| 64 sin ocho fotografías de estudio de vasos | 125 / 7 / 10 | 96 / 1 / 5 |

Hay 191 conocidos y 43 desconocidos según las referencias históricas.
En consultas nuevas: 9/17 aciertos aceptados y 0/4 FA por coseno; en
las 11 clases nuevas, 7 primeras candidatas correctas y 5 aceptadas.
El catálogo ampliado ensaya cobertura; el aumento de falsas
aceptaciones no justifica sustituir la referencia de 53 por defecto.

**Escenas y recortes parciales.** El refuerzo recuperó un acierto de
libro, uno de teléfono y uno de lata. Vaso conservó 3/8 aciertos: en
los cuatro vasos de KITchen, opacos o de color y vistos desde arriba,
la primera candidata sigue siendo incorrecta. Once de sus catorce
ejemplos originales eran vasos transparentes aislados; añadir vistas
de materiales distintos y retirar ocho fotos de estudio redujo un error
de clase y una FA globales frente a 64, pero no resolvió esos cuatro
casos. En 73 consultas pareadas, recortar artificialmente el 25 %
derecho cambió los aciertos por coseno de 36→34; con el soporte
rebalanceado, 37→36. Es truncamiento artificial, no un ensayo
independiente de oclusión.

**Confusiones de envase.** `envase_carton` adelantó a cuatro cajas
históricas, con un error aceptado. Entre los desconocidos históricos
de KITchen recibió dos aceptaciones por coseno: la auditoría del
recorte y SKU confirmó un cartón de leche y una caja seca de
galletas. Se conservó la matriz histórica; reclasificar aparte los
dos envases de bebida identificados (leche y bebida de fruta) dejaría
una FA de 13 desconocidos y tres aciertos de 15 conocidos en KITchen.
Retirar el ejemplo de envase visto de frente y conservar tres vistas
con indicios de forma redujo las FA históricas de 11 a 10 por coseno
y de 6 a 5 con ambos cortes, pero perdió el acierto de la nueva
consulta de envase. Se conserva como diagnóstico, sin ajustar cortes
ni abrir el test reservado.
