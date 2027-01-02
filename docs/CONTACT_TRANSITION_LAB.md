# Laboratorio DEV de transiciones de contacto y separación

Santiago · RES-S-CONTACT29-R2 · #280 · 29/12/2026. Candidato aislado,
sin activación de producto. Extiende el prototipo local de transiciones
sobre intervalos físicos de separación en micrómetros; no sustituye el
cruce físico de T02 ni sus criterios. El vídeo por sí solo no acredita apoyo.

## Recorrido y límites

`tools.contact_transition_lab.stream_contact_transitions_lab` conecta una
fuente local ya admitida de pares (ObservationRef, imagen gris o None) con
BottleTracker y un proveedor independiente de GapWitness. El perfil de
seguimiento y el perfil físico son explícitos y no son valores operativos
por defecto. El custodio debe verificar agenda nativa, calibración, copia
y operación autorizadas, identidad de la observación, continuidad física y
cierre íntegro. El testigo liga sesión, índice, PTS exacto y segmento.
No reutilizar altura, caja o puntuación visual como medida de apoyo.

- Contacto confirmado y separación confirmada requieren permanencia en dos
  o más observaciones y duración predeclarada. Un intervalo intermedio
  acotado puede enlazar extremos; un desconocido rompe la cadena.
- Una pérdida, salto de reloj, corte o recuperación no enlaza extremos.
  Después de recuperar, se exige un nuevo origen confirmado.
- El informe conserva recuentos de las cuatro clases de evidencia y una
  tupla de candidatos con cotas temporales y confirmación; no son instantes
  físicos exactos, ni exposición de evaluación, ni eventos API.
- Agenda de hasta 32768 marcas estrictamente crecientes de reloj de vídeo
  reportado. Las marcas repetidas se rechazan en vez de inventar tiempos.
- El informe no se devuelve si faltan o sobran observaciones, hay errores,
  testigos desalineados, retirada de permiso o cierre no comprobado.
  Las funciones de autoridad y cierre deben proceder de un host de confianza;
  no constituyen una autorización nueva. No guardar un iterador parcial.
- El estado del núcleo es constante; la agenda y candidatos devueltos están
  acotados por la longitud declarada. No se retienen imágenes ni trayectoria.
  Sin cambios en detectores, contrato compartido, Studio, TEST, V4 o M2.

La vía de composición de tracks ya producidos usa
`evaluate_contact_tracks_lab` con las mismas puertas de agenda y cierre.
La fuente debe conservar toda observación nativa, también las omisiones.
No se inicia lector, cámara, captura o evaluación real desde este módulo.

## Reproducción

```sh
python -m pytest -q tests/test_contact_transition_lab.py
```

15 pruebas del núcleo replicadas; 12 pruebas de la frontera con extractos
de los tipos de reloj y seguimiento pasaron localmente. Contraste por
runs máximos sobre 16.384 secuencias de siete marcas a 100 ms sin
discrepancias; prueba de 22.750 marcas a 25 Hz sin testigo, todas
desconocidas. La prueba adicional usa el rastreador real y queda para
CI de checkout completo. DNS impidió clonar GitHub en el entorno local:
no se afirma suite integral, auditoría de dependencias ni ejecución
del tracker real local. No se ha medido eficacia física, latencia de
extremo a extremo ni calidad neuronal. Ningún incremento de 14/25.

Siguiente: cotejar el testigo de separación con geometría independiente
en las tres grabaciones autorizadas cuando estén disponibles, congelar
perfil y referencias antes del ensayo; no inferir levantamiento a partir
de una caja, ni equiparar el ensayo mínimo con T03, T04 o I02.

## Cotejo de adquisición y cierre (REQ-M-COTEJO539)

Miguel contrastó 28/28 pruebas específicas con módulos reales del head
ef530cb3 y detectó apertura prematura y certificación anterior al cierre
explícito. La ruta tracker requiere agenda relativa con primer PTS cero;
la composición de tracks conserva su admisión anterior. No se desplazan
PTS. La adquisición del lector se difiere hasta validar agenda y permiso,
se vuelve a comprobar permiso tras abrir y tras cada lectura, y se valida
la identidad temporal antes de actualizar el tracker. Se invoca close del
iterador adquirido (cuando existe) y del tracker antes de consultar el
testigo de cierre; ambos intentos se garantizan si uno falla. No se entrega
informe ante retirada o excepción. Si la adquisición falla antes de
devolver un recurso, el propio proveedor debe gestionar su limpieza.
El permiso sigue siendo cooperativo: no se afirma atomicidad frente a una
retirada concurrente entre comprobación y operación.

36 pruebas locales (incluidas nueve nuevas pruebas de ciclo de vida con
lector y tracker instrumentados, diez subtests) en la copia parcial de
interfaces; una prueba del tracker real excluida localmente. Compileall
correcto. DNS impide checkout integral. CI del nuevo head y contraste
independiente pendientes; no acreditar validación física.

## Diagnóstico local de la secuencia

Con `diagnostics=True` en cualquiera de las dos entradas de seguimiento,
el informe incluye `runs`. Cada tramo contiene índices inclusivos, tiempos
nativos del primer y último cuadro, segmento visual cuando existe, estado,
motivo y corte anterior. El último tiempo no incluye la cola del cuadro.
Se agrupan observaciones consecutivas con el mismo motivo. Un grupo de
pérdidas describe la falta de evidencia, sin continuidad física implícita.

El diagnóstico separa, entre otros, cuadro ausente, asociación ambigua,
rechazo del flujo, ausencia de testigo, geometría sin verificar, intervalo
demasiado ancho y apoyo contradictorio. Un intervalo intermedio válido con
apoyo desconocido sigue siendo intermedio. Una recuperación corta la
continuidad incluso con un identificador repetido. No se guardan imágenes
ni se publican resultados parciales. El coste adicional de memoria crece
con el número de tramos, acotado por la agenda de 32 768 muestras.
Sin la opción se conserva el informe anterior. El informe por sí solo no confirma acciones reales.

## Revisión opcional en Studio

El custodio puede pasar el resultado de `tools.contact_review.contact_observer`
como `committed_tracks` a `run_local_archive`. Debe usar la misma instancia
de ArchiveProfile, el mismo identificador de intento y un reloj nativo de
la sesión. El permiso de captura debe incluir retención temporal de las
pistas híbridas. Se conserva la agenda completa, incluso si falla la primera
detección. No hay otra lectura de vídeo, inferencia ni copia de imágenes.

Solo después del cierre y del commit visual se evalúan las pistas con
`evaluate_allowed` y el proveedor de testigos externos. Un fallo posterior
no revierte el commit visual. El custodio debe reservar un observador por
intento y mantener el resultado de `retain` en memoria privada. Para revisar,
usar el mismo testigo independiente y el archivo visual ya admitido mediante
el procedimiento de entrega de Studio. Pasar ese resultado como `contact`
a VisualReview, con permiso adicional `review_allowed` vinculado a la copia,
los testigos, la operación y el revisor. Descartarlo al retirar el acceso.
Nunca reconstruir este objeto desde datos enviados por el cliente.

La página muestra el motivo del tramo y solo incorpora un candidato donde
se alcanza la confirmación temporal. Las posiciones se numeran desde uno
en pantalla. La retirada de cualquiera de los dos permisos retira la vista
completa con el sondeo existente. El sello visual no acredita las medidas
externas. La decisión física de la entrega sigue en abstención.

En la revisión de Studio, «Ir al cuadro» acepta posiciones desde 1 hasta
el total del vídeo. «Cuadro anterior» y «Cuadro siguiente» atraviesan los
límites de página. En un candidato, «Estado anterior» y «Primer cambio»
llevan a los extremos del intervalo. «Volver a la confirmación» recupera
el cuadro donde el candidato estuvo disponible. El aviso se muestra solo
en la confirmación. Este recorrido no asigna un instante exacto a la acción.

Al cruzar una página se descarta la anterior y se solicita la página
de destino con la comprobación habitual de acceso. La vista se retira si
cambian el total, los índices esperados o la correspondencia del candidato.
El retorno solo guarda el índice en memoria mientras dure la revisión.

## Candidata: región parcial en la misma captura

La opción privada `committed_partials` de `run_local_archive` requiere
`partial_permitted` explícito, vinculado a la copia, intento, diagnóstico
y retención temporal. Activa únicamente en el tracker híbrido el guard
de semilla y el diagnóstico parcial de #545 en modo `diagnostic_only`.
La trayectoria primaria, las llamadas al detector, el reloj y el formato
visual-observations/v1 permanecen separados. No se repiten la decodificación,
la inferencia, la conversión gris ni LK; sí se añade el coste de las búsquedas
y vetos de semilla. No se afirma una mejora de FPS.

Los metadatos provisionales se acumulan en memoria privada (hasta una
región por cuadro, agenda de 4096), sin imágenes ni huellas adicionales.
Solo tras verificar cierre y publicar el archivo visual se llama al
observador. La retirada impide la entrega diagnóstica, sin revertir un
commit visual ya terminado. El permiso es cooperativo, no atómico frente
a retirada concurrente. El host debe descartar el objeto al retirar acceso.

El custodio usa `tools.partial_review.partial_observer` para el mismo
ArchiveProfile, intento y revisor, con otro permiso explícito
`review_allowed`. Conserva el objeto recibido de retain y lo pasa como
`partial` a VisualReview. Nunca se construye a partir del cliente ni se
persiste junto al archivo visual. El servidor comprueba agenda, orden,
reloj, vértices, puntuaciones, testigo y revisor; la página solo contiene
regiones de sus cuadros. Cualquier retirada de revisión retira toda la vista.
El contorno discontinuo representa la región compatible con la semilla,
no una detección completa, evidencia de oclusión certificada, identidad,
geometría física ni contacto. No altera los candidatos de contacto existentes.
La ausencia de región no acredita ausencia del objeto. La opción queda
desactivada por defecto y no autoriza datos reales o cámaras.

## Contraste con referencias externas

El host privado puede comparar los candidatos de contacto del diario móvil
con una referencia DEV. Se reutilizan el testigo de la entrega, el permiso
de Studio y el informe de contacto retenido en memoria. Hace falta también
una sesión autenticada vigente y permiso específico de evaluación.
No se añade una ruta HTTP ni se guardan referencias en el diario.

**Antes de la inferencia.** El custodio comprueba los derechos de la copia,
la independencia del anotador y la cobertura de las escenas. Fija primero
el perfil, la semilla y la agenda. Divide toda la línea temporal en ventanas
contiguas abiertas a la izquierda y cerradas a la derecha, del primer PTS al
último. Cada ventana debe tener a lo sumo una transición. Cada límite debe
existir en la pista original. El primer cuadro establece el estado inicial.

- Usar `lift` o `deposit` solo cuando exista una referencia física independiente.
- Usar `none` para un tramo revisado sin transición. Un deslizamiento con
  apoyo continuo puede ser un control negativo. La etiqueta no mide el
  desplazamiento horizontal.
- Usar `unknown` si la oclusión o la evidencia impiden adjudicar el tramo.
  No recortar estos intervalos ni convertirlos en negativos.

```python
from tools.contact_evaluation import Window, reference_digest

windows = tuple(Window(start, end, label) for start, end, label in adjudicated_pts)
sealed = reference_digest(profile, windows)
```

Custodiar fuera del proceso las ventanas, la huella, la fecha, la identidad
del perfil físico y la versión de detector prevista. La huella comprueba
copia, sesión, sellos del perfil visual, reloj y ventanas. Por sí sola no
demuestra cuándo se hizo el trabajo ni la independencia de la referencia.

**Tras cerrar la entrega.** El host recupera la huella anterior y las
ventanas sin modificarlas. Proporciona la misma vinculación de Studio
que conserva el informe del observador, la credencial ya autenticada y
una función que verifica en vivo la sesión y la operación sobre ese intento.

```python
from tools.contact_evaluation import evaluate_mobile_contact

result = evaluate_mobile_contact(binding, authenticated_reviewer, windows,
                                 expected_digest=custodied_digest,
                                 permitted=can_evaluate_this_attempt)
```

Si falta el informe tras reiniciar, detener el contraste. El diario visual
no certifica contacto. No reconstruirlo a partir de las correcciones asistidas.

El recuento sigue el orden de confirmación. Solo se empareja una vez por
ventana y acción. Un segundo candidato o una acción incompatible cuenta
como `false_candidate`. En referencia desconocida queda `unjudged`.
Si la cota temporal cruza una frontera, se registra `boundary` y los positivos
afectados sin emparejar quedan `unresolved`. Si falta continuidad desde
el origen hasta la confirmación, el candidato queda `unsupported`. Los
positivos restantes sin acierto cuentan como `missed`, incluso tras pérdidas.
La suma de aciertos, omisiones y positivos sin resolver conserva el total
positivo. Los errores describen candidatos DEV, no alarmas de producto.

`delay_ticks` acota el retardo de confirmación respecto a los extremos
de la ventana de referencia. Puede incluir valores negativos si se confirmó
antes de que acabara la ventana. Dividir por `coverage["ticks_per_second"]`.
`exposure_ticks` cuenta cada par contiguo una vez, por orden de prioridad
de hueco de reloj, pérdida híbrida, corte, evidencia desconocida, intermedia
y extremos acotados. La suma coincide con `coverage["span_ticks"]`.
No hay duración inventada tras el último cuadro. El estado físico permanece
en abstención. No se estiman tasas de una población con estas pruebas.

## Medición de separación en una vertical calibrada

`tools.contact_gap.projective_contact_observer` adapta mediciones externas a
`GapWitness`. Se instala en el host privado como `committed_tracks` del
archivo móvil. Es opcional y utiliza el mismo diario y la misma revisión de
contacto. El host aporta las lecturas en memoria, ligadas a una copia, un
intento y una pista. El módulo no busca automáticamente marcas en la imagen.

### Qué medir

Usar imagen sin distorsión o incluir su efecto en las cotas. En cada cuadro
se necesita una vertical física que pase por el punto visible medido. Las
ordenadas crecen hacia abajo y se dan en milésimas de píxel del original.
El host debe justificar la correspondencia espacial y la calibración en
esa posición y profundidad. Una regla al fondo de la mesa puede tener otra
escala. Si se mueve la botella, volver a proyectar las referencias sobre la
vertical correspondiente. La homografía del tablero por sí sola no determina
alturas fuera del plano.

| Símbolo | Entrada | Significado |
| --- | --- | --- |
| T | table | Ordenada del plano de la mesa en la vertical medida |
| M | marker | Ordenada de una marca a altura conocida sobre T |
| V | vanishing | Ordenada del punto de fuga vertical finito |
| H | height_um | Altura de la marca en micrómetros |
| Y | visible | Ordenada del punto visible de la base |
| D | hidden_um | Cota superior del desnivel hasta el punto más bajo de la botella |

Las primeras cinco entradas son intervalos enteros cerrados. D es una
distancia física, no el número de píxeles tapados. Usar cero únicamente
si el punto más bajo está acreditado. Si la parte oculta podría llegar
más abajo sin una cota justificada, usar `None`. Si no hay punto medible,
conservar la posición con una lectura `None`.

La altura del punto visible en esa vertical es

```text
z = H (T − Y) (M − V) / ((T − M) (Y − V))
```

La función vale cero en T y H en M. En una caja de incertidumbre sin polos
es una fracción de funciones afines en cada variable por separado. Fijadas
las demás, sus extremos se alcanzan en los extremos de esa variable. Por
tanto bastan hasta 32 vértices, incluso cuando la altura cambia de signo.
El cálculo usa enteros y devuelve desde el suelo matemático del mínimo
menos D hasta el techo del máximo. Si V intersecta el tramo de proyección
o falta D, se devuelve una separación desconocida. Una cámara con fuga
en el infinito queda fuera de esta versión.

### Conexión con la entrega

```python
from tools.contact_gap import projective_contact_observer

observer = projective_contact_observer(
    archive, clock, contact_profile, attempt=attempt,
    source_sha256=admitted_sha256, readings=readings,
    evaluate_allowed=can_measure, reviewer=reviewer,
    review_allowed=can_review, retain=retain_private_contact,
)
# Pasar observer como committed_tracks a run_local_archive.
```

Cada `Reading` incluye la referencia nativa, PTS, segmento, vertical,
cotas visibles y ocultas y las declaraciones externas de apoyo, geometría
y continuidad. Mantener el orden de todos los cuadros. El host debe verificar
la correspondencia de los segmentos, los permisos de la operación y la
independencia de las referencias. No usar las etiquetas de evaluación como
entradas del proveedor. No derivar apoyo del borde de una caja, del centro
de una máscara ni de un intervalo que incluya cero.

La medición no reemplaza los umbrales predeclarados ni la permanencia.
Un cambio de segmento interrumpe la transición. Un nuevo tramo puede
establecer otro origen. Un desplazamiento con apoyo continuo sirve de
control negativo para levantamiento, sin clasificar por sí solo el movimiento
horizontal. La entrega visual conserva la abstención física.

Para reproducir el ensayo generado con PyAV instalado, ejecutar
`python -m pytest -q tests/test_contact_gap.py tests/test_studio_visual_review.py`.
Se utiliza vídeo generado, detector simulado y mediciones programadas. No se
ha validado la calibración de una escena real.
