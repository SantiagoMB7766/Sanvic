# DEC-M-VISUAL-DELIVERY20 r1 · observaciones de una fuente real

Aceptación de Miguel por el mandato de DEC-M-UNICA20 r1, 20/12/2026.
[Decisión previa](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7892649343).
Este perfil compartido de productor y consumidor se limita a desarrollo
offline privado sobre la sesión ya entregada. No otorga permisos sobre un
medio, evaluación de calidad ni publicación remota. Mantiene independientes
`synthetic-mvp/v1`, `ActionEvent` y la evidencia física de T01.

## Contrato `visual-observations/v1`

1. Entrada: archivo regular estable de custodia, lector y geometría de
   [#431](https://github.com/SantiagoMB7766/Sanvic/pull/431). Identificar
   intento (64 hex minúsculas), commit limpio, modelo y ajustes, entorno,
   orientaciones, tamaños, semilla expuesta, fuente y tres metadatos exactos
   en `header`. Para la comprobación real: YOLOX-S verificado, CPU OpenCV
   un hilo sin OpenCL, perfil de tracking por defecto, sin referencias.
2. `frames`: de 2 a 4096 filas ordenadas sin huecos ni duplicados. Índice
   base cero, PTS nativos 1/600 y ns relativos al primer tick, redondeo
   racional al par. Huella SHA-256 de BGR de trabajo final, cajas xyxy en
   esa rejilla y scores originales sin redondear. `[]` es una llamada sin
   resultados; `null` es omisión del detector tras fallar el inicio. En
   cada brazo se conserva índice, ns, segmento e intervalo proyectado
   nominal; los dos últimos son nulos conjuntamente si falta observación.
3. `closure` requiere agotar el decodificador y cerrar el medio íntegro.
   Contiene recuento de llamadas y ambas decisiones visuales de #431:
   resultado, causa, recuentos, cobertura, extensión y bracket si existe.
   `hybrid_support` cierra cada tramo máximo con al menos dos observaciones
   consecutivas enlazadas del mismo segmento y una botella detectada por
   cuadro. Conservar primer y último índice y ns observados. Confirmar al
   perder soporte, exceder 80 ms o cambiar segmento, con el índice de
   confirmación; al agotar el medio `closed_at=null`, razón `eof`. Nunca
   extender el tramo hasta el cuadro de pérdida. Un EOF sin soporte no
   genera un cierre de tramo. No equivale a presencia continua entre PTS.
4. Para esta sesión, `physical=abstain`, causa `missing_external_evidence`
   en los tres clips. Un tramo o un cambio visual de lado no identifican la
   huella, la frontera finita, el contacto ni la continuidad física.
5. JSON canónico de Python (claves ordenadas, separadores compactos,
   ASCII, sin NaN), máximo 16 MiB. El productor entrega por otro canal el
   `Witness` del intento: cabecera y cierre sellados y huella incremental
   de valores nativos **antes** de formar las filas del export. El custodio
   liga intento, revisión y originales por separado; un digest aportado por
   el receptor o recalculado del export no acredita origen. `native_sink`
   recibe datos provisionales de confianza, no debe mutarlos ni conservar
   imágenes. Un fallo impide entregar un prefijo.
6. El consumidor `verify` coteja tipos, agenda, huellas, perfil, soporte
   neuronal y decisiones temporales. `deliver` relee bytes exactos antes del
   commit local. Reintento idéntico: sin segunda alta. Mismo intento y otros
   bytes: conflicto. La conexión dedicada no debe tener otras transacciones
   ni escritores no confiables. El custodio debe serializar retirada y commit;
   las dos consultas de permiso por sí solas no impiden una carrera externa.

## Aceptación técnica

Para verificar la conformidad real se exige al menos un cierre de soporte
neuronal real y un caso observado de ausencia, interrupción o abstención,
además de contrastar todas las filas y cierres con el original de productor
en custodia, sin diferencias tras reabrir. Comprobar los rechazos mediante
vectores negativos. Un error o solo EOF no satisface la prueba. Se aplica
[DEC-S-I01-R02-EVIDENCE r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7735020443).
Esta prueba no mide eficacia, no sustituye referencias independientes para
I02/T03 ni acepta una alerta de cruce.

## Extensión opcional de custodia local · 20/12

Decisión de Miguel bajo DEC-M-UNICA20, reserva `RES-M-AVANCE20`. Para
evitar que un recibo de inferencia aislado autorice una entrega posterior,
`capture_guarded` liga cada llamada al dominio, generación, intento, medio,
índice, tick y SHA de los píxeles antes del detector. Solo hay omisiones
después de una pérdida inicial. `deliver_guarded` exige ese dominio y los
recibos correspondientes en orden y reconstruye su huella de resultados.
Se conserva el formato de observaciones; el campo de metadatos de modelo
incorpora `domain`. Las entregas anteriores sin este vínculo siguen en su
custodia original y no pueden importarse por esta vía.

`Authority.publish` verifica concesión, permiso y cadena, inserta y relee
los bytes, comprueba de nuevo permiso y reloj y confirma el resultado con
el testigo en la transacción que excluye `stop`. Una retirada anterior
impide el commit; una posterior conserva la evidencia. La revocación de
una autorización externa debe seguir coordinándose con el custodio. El
modelo es de procesos locales confiables: un callback no debe hacer E/S de
red, bloquearse ni reclamar el mismo diario. El retorno de `capture_guarded`
es provisional. No publicarlo, ni retransmitir el contenido del diario.

## Custodio del MVP local

Para el [destino elegido por Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894102223)
usar el siguiente punto de entrada en un proceso dedicado. El custodio
aporta el perfil cotejado con el archivo autorizado, la revisión limpia,
un intento nuevo, el lector PyAV y una concesión vigente de `Authority`.
Conservar los avisos de [ambos exports](../../THIRD_PARTY_NOTICES.md).

```python
from tools.visual_delivery import run_local_archive

created = run_local_archive(
    directory, profile, authority, grant, candidate, model_path, open_video,
    attempt=attempt, revision=revision, decoder_version=decoder_version,
    permitted=current_scope, witness_sink=save_separately,
    stage_private=retain_for_retry,
)
```

La función fija `setNumThreads(0)` y desactiva OpenCL antes de cargar.
Solo admite los ajustes de `Candidate` por defecto. Los dos destinos de
custodia son privados y de confianza. `stage_private` es opcional; recibe
los bytes provisionales después de salir de `capture_guarded`. Para
reintentar, recuperar el testigo por separado y usar `deliver_guarded`
con los mismos bytes, perfil y concesión. `True` indica un alta, `False`
una confirmación idéntica ya existente. Ante una excepción comprobar el
diario, nunca dar por hecha la entrega. Solo el commit de `Authority.publish`
autoriza al consumidor local. El comparador directo de #431 y `deliver`
sin autoridad quedan fuera de esta ruta. [Evidencia R02](../R02_WINDOWS.md#cierre-en-mac-cpu).

## Extensión opcional del 01/01/2027 · revisión desde el diario

Santiago autoriza el alcance interno de RES-S-JOURNAL01 conforme a
DEC-M-UNICA20. La publicación confirmada por la autoridad es la única
fuente de esta modalidad. Studio abre el diario y el ancla en solo lectura.
El host fija la autoridad y concesión originales junto al testigo externo
y la autorización de revisión. No existe selección de origen desde HTTP.

La proyección comparte el verificador de la entrega v1. Se rechazan
generaciones distintas, permisos caducados, recibos incoherentes y
sustituciones del testigo. Se conserva el bloqueo de retirada para la
entrega y se revalida el estado antes de responder. La retirada de una
vista ya recibida sigue siendo cooperativa. El host debe coordinar los
cambios de permisos y la publicación de respuestas.

Se evita persistir otra copia en visual_v1. El modo de archivo anterior
sigue separado. Sin migración, interfaz HTTP nueva ni habilitación
automática en el lanzador. [Ejemplo y límites](../OFFLINE_VISUAL_CROSSING_STREAM.md#lectura-directa-del-diario-del-detector).

## Extensión DEV de móvil y revisión asistida · 01/01/2027

Santiago autoriza NATIVEREVIEW01 en #280 según DEC-M-UNICA20. Se preserva
la ruta histórica y el formato de los recibos v1. El modo privado nuevo
requiere autorización de cada operación y datos de la escena actual.

### Perfil horizontal

`visual-observations/mobile-v2` utiliza la base nativa 1/N con N entero
entre 1 y 1 000 000 000. Conserva los PTS enteros y calcula los ns relativos
mediante redondeo racional al par desde el primer PTS. La preparación
verifica primero la huella externa y comprueba la agenda decodificando el
original. La inferencia vuelve a verificar archivo, orientación y agenda.
No hay conversión de cadencia, corte en 256 cuadros ni giro automático.
La preparación y la inferencia requieren dos lecturas autorizadas.

Se usa una pista horizontal sin matriz de presentación, con píxel cuadrado
o relación sin especificar, de hasta 1280 × 720, 256 MiB, 1024 cuadros y
30 segundos entre el primer y último PTS. La huella del medio, la agenda,
la semilla y las hipótesis de proyección quedan vinculadas al encabezado.
El plan optativo y los recibos de inferencia separan el dominio móvil del
histórico. Si hay entrega individual, se identifica como
`local-detections/mobile-v2` con su frecuencia explícita.
El umbral nominal histórico de 302,5 mm solo sirve de diagnóstico visual.
No es una frontera medida en la nueva mesa. El resultado físico se abstiene.

### Registro de revisiones

Sin `ReviewAudit`, Studio conserva el modo de consulta. Si el host lo
configura sobre el diario confirmado, se exige un permiso adicional para
leer y escribir las revisiones. El revisor valora la proyección sin vídeo
original. Sus marcas no son referencias ciegas, cajas corregidas, eventos
físicos ni ejemplos aptos para entrenamiento automático.

Cada petición POST a `/studio/visual-mark` reúne índice, marca y sello
opaco de la vista. El servidor vuelve a verificar la entrega, calcula la
huella de la proyección del cuadro y coteja la revisión vigente dentro de
una transacción exclusiva de escritura. Una marca repetida con sello
vigente no añade filas. Una pestaña desactualizada recibe 409 y necesita
reabrir la vista. Tras una interrupción de red, volver a consultar antes
de reintentar porque el commit puede haber terminado.

El registro separado encadena mediante HMAC-SHA256 revisor, testigo,
secuencia, índice, PTS, huella de proyección, elección y hora local en ns.
La hora no certifica el orden externo. La secuencia sí fija el orden local.
Límite de 8192 entradas por archivo. El coste de verificación crece con
el historial. El custodio debe proteger la clave y conservar por separado
el último recibo para detectar la restauración de una copia antigua válida.
El registro no aporta firma personal ni impide por sí solo esa restauración.
Serializar retirada y commit. Aplicar retención y borrado también al historial.
