# Admisión histórica DEV — implementación aislada r1

Diseño bilateral [DEC-S-HISTORICAL-DEV r1, #348](https://github.com/SantiagoMB7766/Sanvic/blob/24586a97604c877bb22bdb255f671389a8827ba0/docs/decisions/HISTORICAL_DEV_ADMISSION.md),
aceptado por Miguel en [7770045079](https://github.com/SantiagoMB7766/Sanvic/pull/348#issuecomment-7770045079).
Esta implementación requiere cotejo R3 independiente antes de integrar.
No contiene una autoridad real, emite permisos ni ofrece un comando de
evaluación real. TEST permanece cerrado; T02 sigue pendiente.

## Qué hace

`tools.historical_dev_admission.evaluate_archived` es una entrada separada al
lector #330 `572bc63d`. No modifica `Run`, `AttemptManifest`, `Comparison` ni
sus sellos. Proyecta el enlace de una **admisión actual de puntuaciones
archivadas**, sin atribuir una ejecución nativa al experimento original.

La concesión se identifica por `Scope(kind, admission_seal, comparison_seal)`.
Cada guardia consulta esa terna completa. El mismo Comparison con otra admisión
no reutiliza el permiso. El hash exterior identifica el contenido; no firma al
emisor ni demuestra autorización. No hay un modo local permisivo por defecto.

`Admission` fija emisor, fecha UTC declarada, propósito, procedencia,
inventario ordenado de once roles y el enlace exacto de original, contexto,
intento, ledger y extremos. El campo interno `run` es el identificador de
contexto que necesita el lector; esta vía no lo convierte en un Run nativo.
El inventario incluye la declaración de entorno, que debe conservar los datos
desconocidos como desconocidos. No se rellena con el ordenador del cotejador.

Tras comprobar permiso, se toma una copia privada de los argumentos mutables.
Resolver custodia no puede cambiar las filas que se evaluarán. El lector
comprueba el original, agenda absoluta, sello, extremos enteros, filas y EOF;
se conservan omisiones, censuras y denominadores. No se ejecutan un modelo,
extracción ni acceso a medios.

El resultado se envuelve con admisión, ámbito, procedencia y declaraciones
`native_run_attested=false` e `independent_review_verified=false` antes de
publicarlo. Los flags originales de la referencia no se modifican. La función
devuelve solo una huella con dominio `historical-score-publication/v1`, no las
métricas sueltas.

## Frontera de autoridad que falta conectar

El protocolo `Custodian` exige tres operaciones del expediente autorizado:

| Operación | Obligación del custodio |
| --- | --- |
| `authorized(scope)` | Consultar autoridad vigente, finalidad, fecha, vigencia y retirada para la terna exacta; solo `True` literal concede uso |
| `resolve(scope)` | Autenticar admisión/emisor/fecha y verificar bytes, inventario y enlace, sin fabricar un registro nativo ni deducir autoridad de hashes |
| `publication(scope)` | Transacción privada: preparar bytes, confirmar solo al salir sin error y con concesión vigente, serializando confirmación y retirada; revertir preparación en cualquier fallo |

La función vuelve a consultar antes/después de resolver, en todas las guardias
del lector y antes/durante la transacción. El custodio debe comprobar
también la salida de su transacción bajo el mismo bloqueo de retirada. Un
callback que escriba inmediatamente en un archivo, una comprobación cacheada
o un proveedor que permita todo **no cumplen este contrato**. La doble guardia
del llamador no sustituye la atomicidad del custodio. La salida correcta de la transacción es el punto de confirmación. Después se
devuelve la huella de la publicación confirmada sin otra guardia que aparente
rollback. La retirada posterior a esa confirmación corresponde a la política
de retención y de acceso futuro del custodio, sin invalidar el recibo del acto
ya realizado. Una retirada previa a la confirmación o un fallo de preparación
sigue rechazando el resultado y obliga a revertir el temporal.

El custodio debe registrar el commit y deduplicar publicaciones de la misma
terna y bytes. Ante un fallo anterior al commit no hay recibo confirmado; antes
de reintentar se consulta de nuevo la concesión vigente. Ante un commit válido
se conserva su huella/estado; no reintentar como si hubiera rollback. La consulta
posterior de un recibo es una operación con sus propios controles de acceso.

No se incluye proveedor persistente real: el doble de las pruebas solo simula
esta frontera. Su conformidad no acredita autenticidad o facultades de un
expediente privado. Antes del uso real faltan cotejo independiente del adaptador
y del proveedor efectivo, admisión autenticada, plan adoptado con cortes y
parámetros justificados y concesión vigente. El borrador privado existente no
satisface esas condiciones por tener hashes coincidentes.

## Comprobación reproducible

Desde la composición de esta PR, con el entorno fijado de desarrollo:

```bash
python -m pytest -q tests/test_historical_dev_admission.py
python -m ruff check tools/historical_dev_admission.py tests/test_historical_dev_admission.py
```

Todos los casos son fabricados. Incluyen permiso denegado sin resolver, misma
comparación con otra admisión, registro nativo sustituido, cambios de candidato
y traza, manifiesto resellado discordante, bool/float en extremos o plan,
costura/cola a un nanosegundo con PTS superiores a 2^53, mutación de argumentos,
retirada durante resolución/cálculo/preparación/confirmación y fallo de escritura,
retirada estrictamente posterior al commit con recibo confirmado y reintento
idéntico deduplicado por el doble del custodio.
El control válido conserva el informe del lector, incluido un falso positivo;
no optimiza umbrales a partir del resultado.

La integración de este adaptador no cierra T02 ni habilita Studio #343. El
evento T01 sigue siendo cruce de límite con continuidad positiva; V4 conserva
el propósito diagnóstico de levantar/depositar. El porcentaje se obtiene del
registro de main y solo cambia al acreditar e integrar un criterio completo.
