# Preparar referencias de Bottle en TRAIN

`tools.bottle_reference.build_reference` convierte decisiones externas por
imagen a una referencia JSONL v1 en memoria. Vincula cada fila al inventario
de PNG preparados, al grupo, al antecedente revisado y a los píxeles de la
agenda. El custodio puede medir los huecos antes de preparar una
[entrega DEV](BOTTLE_HANDOFF.md). Solo se admite `train`, una imagen nativa
por sesión, clase COCO 39. La función no abre medios ni ejecuta modelos.

## Cuándo representar una ausencia

| Dictamen externo sobre todas las botellas físicas visibles | `status` | `boxes` | Resultado |
|---|---|---|---|
| Todas adjudicadas y localizadas | `positive` | Tupla de una o más cajas | Fila con objetos |
| Ausencia verificada en la vista completa | `negative` | `()` | Fila explícita sin objetos |
| Incompleta, rechazada, pendiente o con zona sin resolver | `gap` | `()` | Se conserva la sesión en el inventario y se omite la fila |

Una hoja con una taza y ninguna botella marcada sigue necesitando un
dictamen focal. Revisar también el fondo, las posibles omisiones comunes,
los reflejos y las zonas dudosas. Una nota, un recuento o la aceptación de
la segunda propuesta no constituyen una adjudicación. Las cajas parciales
permanecen en su expediente de origen. Una ausencia focal no acredita una
escena vacía de otras clases.

`gap` presupone permiso para procesar los metadatos de esa imagen. Si falta
permiso o se ha retirado una copia, detener la operación. Una retirada que
afecte a la familia de una sesión impide emitir todo el resultado, incluso
si el elemento retirado pertenece al historial sin seleccionar.

## Entradas privadas y vigencia

1. Verificar por separado la identidad del operador y los permisos para
   leer, transformar y custodiar los materiales. Preparar las imágenes en
   la orientación **ya revisada**, con dimensiones nativas y sin aplicar un
   cambio de escala. Contrastar el BGR de cada copia con el de la revisión.
   Conservar los comprobantes, incluidas las transformaciones y la exposición.
2. Construir en custodia, independientemente de los archivos candidatos,
   un `ReferenceScope` con operador, intervalo UTC `[valid_from, valid_until)`,
   SHA-256 de los cuatro flujos completos, decisiones ordenadas como el
   manifiesto, historial `Origin` y claves de origen retiradas. Se requieren
   todas las variantes y relaciones relevantes, incluidas las no seleccionadas.
   El [control de linaje](../tools/corpus_lineage.py) comprueba únicamente
   los vínculos declarados. Los grupos requieren revisión de contexto.
3. En cada `BottleDecision`, `review_sha256` vincula la fila de revisión a
   su posición e identidad. `ruling_sha256` identifica el dictamen externo
   por posición, también para cada hueco. Si el mismo acta cubre varias
   fotos, vincular cada posición a su fila dentro de esa acta. Reutilizar
   el mismo sello de fila en dos posiciones interrumpe la preparación.
   Adjuntar la `CopyEvidence` de la
   preparación. `original_sha256` es la copia que entró a `prepare_images`;
   si procede de un vídeo, conservar el vídeo, el cuadro y su geometría
   en el historial correspondiente. `pixels_sha256` se refiere al BGR
   contiguo verificado, no a los bytes comprimidos.
4. Generar previamente la [agenda nativa](BOTTLE_HANDOFF.md#preparación-independiente).
   `current` comprueba el compromiso **externo**, operación, operador y
   retiradas en cada consulta. No usar como autorización un valor calculado
   con la entrega que se pretende comprobar. Las entradas deben estar ya
   autorizadas cuando se ofrecen al programa. La función vuelve a consultar
   durante el recorrido y antes de devolver los bytes; una operación en curso
   puede completarse antes de la siguiente comprobación.

Ejemplo de uso en el host privado, con las cuatro entradas como `bytes`:

```python
from io import BytesIO
from sanvic.corpus_group_support import audit_group_support
from tools.bottle_reference import build_reference

annotations = build_reference(
    manifest, media_index, provenance, schedule, recipient=operator,
    resolve=custodian.reference_scope, current=custodian.current,
    clock=custodian.utc_seconds,
)
support = audit_group_support(BytesIO(manifest), BytesIO(annotations), (39,))
```

`custodian` representa las funciones de confianza que debe proporcionar el
host. Esta llamada no acredita el origen del dictamen, la integridad material
de la selección ni que se hayan leído los píxeles. Conservar todo fuera de
Git. Antes de persistir, revalidar el uso correspondiente. Para una selección
completa, cotejar [medios y compromisos por fila](../tools/corpus_binding.py)
y congelar las referencias antes de producir predicciones. La autorización de
[inferencia por modelo](BOTTLE_SCOPE.md) y la de evaluación son distintas.
Una agenda incompleta no pasa a la entrega pareada.

## Límites y prueba independiente

Hasta 1.000 posiciones, 500 cajas por foto y 20.000 en conjunto. Cada caja
es una tupla `(izquierda, arriba, derecha, abajo)` de enteros en píxeles;
el límite derecho e inferior puede coincidir con el borde de la imagen.
Se rechazan duplicados, fuentes repetidas, tamaños incompatibles, BGR
repetido a igual geometría, particiones ajenas y archivos de metadatos de
más de 4 MiB por flujo. El compromiso incluye todo el historial y los huecos.

```sh
python -m pytest -q tests/test_bottle_reference.py
```

Las pruebas usan expedientes ficticios. Cubren las 27 combinaciones de
tres estados en tres fotos, cotejan las 26 con alguna fila contra el
importador CVAT y verifican aparte el caso sin filas, el soporte agrupado,
la lectura de la agenda, el tope de cajas y las retiradas transitivas.
