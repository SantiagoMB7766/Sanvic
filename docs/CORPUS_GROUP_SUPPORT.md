# Soporte de anotaciones por grupo declarado

Entregable preparatorio de C03/C04 (#151). No modifica el informe
`corpus_audit` v1, los JSONL, el preflight ni contratos de producto.
No abre imágenes, vídeos o modelos, ni accede a red.

```bash
python -m sanvic.corpus_group_support \
  --manifest /ruta/privada/manifest.jsonl \
  --annotations /ruta/privada/reference.jsonl \
  --class-id 0 --class-id 5 --report reports/group-support-01.json
```

Crear antes el directorio reports. Elegir clases COCO del protocolo
predeclarado y un destino nuevo. El comando usa el mismo auditor estricto
en un único recorrido; comprueba orden, referencias, huellas declaradas,
separación por grupo y ambos cierres antes de publicar. El resultado
incluye solo contadores, clases y hashes de entradas para correlación
local: no publicar el informe de un corpus privado en GitHub.

Por cada partición y clase se cuentan cuatro categorías disjuntas:

- `complete_positive_groups`: todos los frames de todas las sesiones del
  grupo están anotados y existe al menos una caja de esa clase.
- `complete_negative_groups`: todas las sesiones están anotadas y ninguna
  caja pertenece a esa clase; pueden existir cajas de otras clases.
- `incomplete_positive_groups`: falta alguna referencia, pero se ha
  observado al menos una caja de la clase.
- `unknown_groups`: falta alguna referencia y no hay caja observada de
  esa clase. No se cuenta como negativo.

Ejemplo: 20 fotos de un montaje compartido son como máximo un grupo
declarado, no veinte muestras independientes. Un grupo que contiene una
sesión completamente anotada sin cajas y otra sin referencias es
desconocido, salvo que haya evidencia positiva en otra sesión.
La suma de los cuatro contadores coincide con el número de grupos de
cada partición para cada clase solicitada, incluso si no aparece.

El acumulador guarda una máscara de 80 bits y una bandera de completitud
por grupo, además de la partición; sin historial de frames ni cajas.
Límite heredado de 10.000 sesiones. Memoria adicional O(G + C), con G
grupos y C clases objetivo y tres particiones fijas. El resumen recorre las máscaras por partición y cuenta los bits
objetivo presentes. Las ausencias se obtienen por diferencia. Coste
O(G + C + H), donde H es la suma de clases objetivo distintas presentes
por grupo. En el peor caso H = G × C, con C ≤ 80.

No demostrar independencia por IDs, ni derechos por hashes. El resultado
indica explícitamente `group_independence_verified: false`. La revisión
humana de grupos, la calidad de anotaciones y la selección independiente
de test siguen siendo necesarias. No fija mínimos de aceptación, ni
estima precisión o intervalos de confianza a partir de grupos sin
independencia justificada.

## Cobertura DEV y retirada de un grupo

La [auditoría autorizada DEV](CORPUS_PROTOCOL.md#permisos-revocables-y-retenciones-dev)
devuelve además `coverage`. El comando y el informe v1 conservan su formato.
No se vuelven a leer las anotaciones. Para cada partición y clase, consultar
`coverage[part]["per_class"][str(class_id)]`. En `complete_groups`:

| Contador | Qué contiene el grupo completo |
|---|---|
| `target_only` | Solo la clase objetivo |
| `target_with_others` | La clase objetivo y alguna otra |
| `other_classes_only` | Otras clases, sin la objetivo |
| `empty` | Ninguna caja en ninguna sesión |

Las dos primeras filas suman `positive` y las dos últimas, `negative`.
Otras clases incluyen las anotadas fuera de los objetivos solicitados.
Un grupo mixto puede tener los objetos en cuadros distintos. El recuento
no demuestra una confusión visual, un negativo temporal ni que la revisión
humana haya descartado todas las omisiones. Los grupos incompletos quedan
fuera de esta tabla.

`minimum_after_one_removal` da el menor recuento de cada categoría al
retirar un grupo completo de la partición. Si hay k grupos de esa categoría,
se puede quitar uno cuando k > 0. Por tanto el mínimo es max(0, k − 1).
Sin grupos completos el diagnóstico es nulo. Cada mínimo se calcula por
separado. No sumar mínimos ni interpretarlos como intervalos de confianza.

### Aplicación a los recuentos de preparación del 21/12

La [referencia conciliada](C04_QUALITY.md#cobertura-y-límites-de-c03-y-c04)
y el [cruce EXC21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896791063)
permiten calcular la sensibilidad por grupo declarado para botella sin
reabrir los expedientes. Se mantienen separadas las primarias sin contraste.

| Estrato documental | Con botella | Otras clases sin botella | Sin cajas | Mínimo con botella | Mínimo sin botella |
|---|---:|---:|---:|---:|---:|
| QA11 train | 5 | 2 | 0 | 4 | 1 |
| QA11 validation | 1 | 3 | 0 | 0 | 2 |
| Primarias train sin contraste | 11 | 5 | 0 | 10 | 4 |

Las 18 botellas de validación dependen del mismo grupo. Ninguna de las
16 primarias añade un segundo grupo positivo de validación y ninguna aporta
un vacío global. Conservar su asignación para evitar una selección posterior
a la exposición. El cálculo es descriptivo y no fija una cuota de admisión.

## Verificación

El 21/12 se comprobó el recorrido real del auditor con JSONL generados,
incluido un grupo con una sesión vacía y otra con cajas. Se compararon los
mínimos con la eliminación explícita de grupos en 100 casos generados.
La comparación de coste de CPU corresponde solo al resumen en memoria.

### Registro histórico de la primera versión

Validación local del acumulador: 8 pruebas aisladas (0,16 s), incluidas
250 realizaciones aleatorias contrastadas con un oráculo explícito
de listas/conjuntos. El blob de la implementación publicada coincide
con el probado localmente. Se usaron dobles mínimos para los imports
del lector y escritor: no se ejecutó el recorrido real del auditor.
13 casos de prueba de repositorio preparados para CI, incluyendo
compatibilidad del informe anterior, fuga entre particiones, referencia
truncada y publicación exclusiva. Checkout/lock bloqueados por DNS.
Sin nuevos criterios completados ni evaluación sobre corpus real.
