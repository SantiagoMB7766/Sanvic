# Alcance efectivo de una ejecución DEV de Bottle

`tools.bottle_scope.produce_authorized` envuelve al [productor local](BOTTLE_HANDOFF.md).
Sirve para ejecutar un modelo en un proceso dedicado **después** de autenticar
en custodia la autorización de esa ejecución. No existe un comando que conceda
permiso. El control es optativo para el host y no modifica otros productores.

## Antes de entregar el trabajo al proceso

1. Verificar la identidad del operador y su acceso efectivo. Comprobar el
   expediente por copia, fuente y versión: derechos, referencia conciliada,
   lectura de metadatos y medios, inferencia con **ese** modelo, destino y
   conservación. Si falta una finalidad, mantener cerrados los archivos.
   Los permisos de anotación o `dev_reference_audit` no sirven para inferir.
2. Obtener por un canal de confianza la solicitud `Request` completa,
   incluido el SHA-256 del plan congelado, preparado por separado con los
   permisos correspondientes. Fijar `train` o `validation` y un solo rol:
   `baseline` para YOLOX-S o `candidate` para NanoDet. Una operación no cubre
   el otro modelo ni concede permiso de evaluación. TEST queda fuera.
3. La custodia aporta un `InferenceScope` con la solicitud anterior, el
   identificador técnico `recipient`, `purpose="dev_bottle_inference"`,
   `model_sha256` del artefacto público exacto y el intervalo común de todas
   las autorizaciones (`valid_from` inclusivo, `valid_until` exclusivo,
   segundos UTC enteros). Incluir:
   - `copies`: tupla de [CopyEvidence](CORPUS_BINDING.md) en orden de sesión.
     `original_sha256` identifica la fuente inmediata de la preparación PNG.
     Con un recorte, anclar también los antecedentes en el índice privado.
     `permission_sha256` identifica el expediente acreditado por copia para
     este uso. `version` y los compromisos de exposición, geometría, permiso
     y receta se toman del expediente autenticado, nunca del candidato.
   - `origins`: tupla de [Origin](CORPUS_PROTOCOL.md#parentesco-antes-de-congelar)
     del índice completo, incluidos históricos y vínculos transitivos.
     La copia preparada y su origen deben estar enlazados en la fila.
   - `withheld_sha256`: `frozenset` con todas las retenciones vigentes por
     huella. Si existe una exclusión por fuente o indicio aún sin anclar,
     **no habilitar la operación**. Un índice parcial no certifica libertad
     de uso ni ausencia de parentesco.
4. Antes de ejecutar, registrar `scope.commitment()` por separado en la
   autoridad del host. El compromiso incluye el orden de las tuplas y la
   escritura local de las rutas. No trasladarlo entre plataformas o
   reconstituirlo desde archivos recibidos. Conservar datos, compromisos y
   resultados en custodia privada fuera del repositorio.

```python
from tools.bottle_scope import produce_authorized

result = produce_authorized(
    request, recipient=authenticated_operator, resolve=resolve_in_custody,
    current=attempt_is_active, clock=utc_seconds,
)
```

`resolve_in_custody()` obtiene el expediente inmutable de la operación.
`attempt_is_active(pin)` debe comparar con el compromiso registrado antes,
comprobar la sesión, el intento y la vigencia de **todos** los permisos
subyacentes. Solo `True` habilita el paso. Una retirada, cambio de versión o
pérdida de acceso debe invalidar el compromiso completo. El host reserva el
intento de forma exclusiva y evita su reutilización. No usar como autoridad
un archivo de entrada, el primer valor recibido por el callback o un valor
persistido junto a los resultados.

## Qué comprueba y qué queda fuera

Antes de abrir la referencia, las imágenes o los pesos, el adaptador valida
la solicitud y el permiso actual, reconstruye el plan y contrasta el manifiesto,
el índice de medios, la procedencia y la agenda (máximo 4 MiB por archivo,
1.000 copias, 10.000 registros históricos incluidos los seleccionados).
Rechaza particiones mezcladas, versiones sin compromiso vigente, retenciones
sin anclar, familias retenidas, vínculos dudosos y cambios de fuente,
dimensiones o píxeles. Lee los metadatos por archivo y revalida el permiso
entre lecturas. El productor conserva sus verificaciones de archivos, pesos,
configuración, píxeles, recibos y publicación. El reloj no puede retroceder.

Se requiere una carpeta privada estable, de confianza y con un único escritor.
Una retirada no interrumpe trabajo nativo o E/S en curso. El último control y
el renombrado local no son una transacción con la autoridad. Antes de entregar
resultados, revalidar el permiso, registrar `result.delivery.seal` en custodia
autenticada separada y retener la salida ante cualquier duda. El adaptador
no firma, concede, consume o revoca permisos por sí solo ni valida los hechos
externos que constan en un expediente.

Pruebas con expedientes simulados y sin pesos:
`python -m pytest -q tests/test_bottle_scope.py`.
