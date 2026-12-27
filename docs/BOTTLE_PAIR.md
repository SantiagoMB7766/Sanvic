# Comprobación previa de las dos solicitudes de Bottle en TRAIN

Dos solicitudes válidas por separado pueden designar versiones distintas
de una copia o basarse en historias de exposición diferentes. Además, el
segundo permiso podría vencer antes de poder ejecutar el segundo modelo.
`tools.bottle_pair.check_pair` permite detectar estos problemas **antes del
primer proceso de inferencia**. Es una comprobación optativa de preparación
para una agenda TRAIN congelada en una sola máquina.

## Preparación en custodia

1. Verificar los derechos vigentes, revisar la [referencia](BOTTLE_REFERENCE.md)
   y comprobar los [píxeles y el expediente de cada copia](CORPUS_BINDING.md).
   Comprobar el índice de medios con el lector estricto durante la preparación.
   Fijar [el plan y su huella](BOTTLE_HANDOFF.md).
2. Obtener por separado los dos registros de [alcance de inferencia](BOTTLE_SCOPE.md)
   y confirmar en custodia que se pueden consultar sin consumir sus intentos.
   No se puede verificar el par con el permiso de un único modelo.
3. Fijar un presupuesto positivo en segundos enteros para las dos ejecuciones
   **sucesivas**, incluyendo arranque, validaciones, producción, registro de los
   cierres y margen. El custodio debe disponer de una estimación aplicable al
   equipo y las entradas; la herramienta no estima la duración.
4. Registrar de manera independiente `PairReview(baseline, candidate,
   reserve_seconds).commitment()`, donde `baseline` es el `InferenceScope`
   de YOLOX-S y `candidate` el de NanoDet. Este tercer registro corresponde
   solo al cotejo de metadatos. Vincula ambos registros completos, en ese orden,
   y el presupuesto. El host autentica el operador y autoriza el acceso actual
   a los cinco archivos, incluida cualquier vigencia más corta del cotejo.

```python
from tools.bottle_pair import check_pair

summary = check_pair(
    recipient=operator, resolve=custodian.resolve_pair_review,
    current=custodian.current_for_metadata, clock=custodian.utc_seconds,
)
```

`resolve` devuelve el expediente de comprobación desde el canal de confianza.
`current` consulta el registro del cotejo y los dos de ejecución, por su
compromiso, al inicio, alrededor de las lecturas y al final. Solo se acepta
`True` literal. No registrar como válido el primer valor que se reciba. Este
callback debe comprobar los usos declarados, identidad, sesión, retiradas y
permisos subyacentes sin reservar ni gastar los intentos de ejecución.
Mantener los informes privados.

## Qué comprueba

- Mismo operador y partición TRAIN. Coincidencia de plan, huella y rutas
  escritas de manifiesto, índice, procedencia, referencia, agenda y raíz de
  medios. Pesos y destinos separados. Se rechazan nombres coincidentes
  incluso tras plegar mayúsculas y normalizar Unicode.
- Historial completo en el mismo orden y mismas retenciones, incluidas las
  de parientes fuera de selección. Igualdad en versión, fuente, dimensiones,
  BGR, geometría, exposición y receta de preparación. El campo
  `permission_sha256` puede variar por modelo y permanece vinculado en cada
  registro. Se rechazan fuentes o píxeles nativos repetidos.
- Se aplica una sola vez el cotejo de selección de `tools.bottle_scope` a
  los datos comunes. Se leen plan, manifiesto, procedencia, índice de medios
  y agenda nativa. El índice se coteja por su huella congelada. No se leen
  la referencia, los PNG, los pesos ni las salidas de inferencia.
- El reloj UTC no puede retroceder. Si los intervalos son `[100, 200)` y
  `[115, 190)` y hacen falta 20 s, se admite comprobar desde 115 hasta 170
  inclusive. A 171 quedan 19 s y se detiene. Estas cifras solo ilustran el
  cálculo. Toda operación real debe seguir autorizada y finalizar antes del
  vencimiento exclusivo.

`PairSummary` devuelve huellas del cotejo y del plan, vistas por brazo,
último segundo comprobado y vencimiento común. El número de vistas procede
de las solicitudes cotejadas; no se ha ejecutado ningún modelo. Las rutas
deben pertenecer a un entorno local estable y de confianza, con un único
escritor. Comprobar por separado ausencia de enlaces, alias de montaje,
permisos de directorio y destinos disponibles. El cotejo anterior solo
compara nombres y no interrumpe lecturas en curso.

Si hay diferencias, retener el par y corregir el expediente en custodia.
Cada ejecución válida posterior vuelve a comprobar su autorización
individual mediante `produce_authorized` en un proceso dedicado, incluso
si ya pasó este cotejo. El resumen no habilita ejecución, evaluación,
transferencia ni acceso a otras particiones. La verificación de ambos
exports y la evaluación independiente se realizan después, con su propio
alcance y control de admisiones.

```sh
python -m pytest -q tests/test_bottle_pair.py tests/test_bottle_scope.py
```

Las pruebas usan dibujos y compromisos ficticios. Incluyen expedientes que
pasan por separado y fallan juntos, retiradas en cada consulta, falta de
tiempo durante la lectura y ejecución sin PNG, referencia ni pesos disponibles.
