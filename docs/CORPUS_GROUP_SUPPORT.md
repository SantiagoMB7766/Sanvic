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
grupos y C clases objetivo y tres particiones fijas. El resumen tiene
coste O(G*C), C <= 80. La complejidad no mide RAM total, energía o CPU
del motor; no se ha hecho una comparación temporal representativa.

No demostrar independencia por IDs, ni derechos por hashes. El resultado
indica explícitamente `group_independence_verified: false`. La revisión
humana de grupos, la calidad de anotaciones y la selección independiente
de test siguen siendo necesarias. No fija mínimos de aceptación, ni
estima precisión o intervalos de confianza a partir de grupos sin
independencia justificada.

Validación local del acumulador: 8 pruebas aisladas (0,16 s), incluidas
250 realizaciones aleatorias contrastadas con un oráculo explícito
de listas/conjuntos. El blob de la implementación publicada coincide
con el probado localmente. Se usaron dobles mínimos para los imports
del lector y escritor: no se ejecutó el recorrido real del auditor.
13 casos de prueba de repositorio preparados para CI, incluyendo
compatibilidad del informe anterior, fuga entre particiones, referencia
truncada y publicación exclusiva. Checkout/lock bloqueados por DNS.
Sin nuevos criterios completados ni evaluación sobre corpus real.
