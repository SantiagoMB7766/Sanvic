# Seguimiento visual offline de la botella

El seguimiento produce hipótesis visuales. El [registro](SANTIAGO_PROGRESS.json)
separa el desarrollo de T02 de la validación independiente de T03 y T04.

## Algoritmo y límites

`BottleTracker` recibe una ROI inicial explícita de un objeto inanimado,
grises uint8 y `ObservationRef` nativos. Nunca recibe referencias de evaluación.
Conserva hasta 16 esquinas visuales y calcula flujo LK de ida y vuelta.
Reutiliza `fit_similarity` para rechazar correspondencias inconsistentes y
estimar traslación, escala y giro a partir de puntos realmente observados.
Rectifica la nueva región y contrasta su apariencia con el parche anterior.
Una búsqueda de competidores espacialmente separados veta asociaciones ambiguas.

Perfil fijado antes de la comparación completa:

| Parámetro | Valor experimental |
| --- | --- |
| NCC mínimo entre parches consecutivos | 0,72 |
| Separación mínima del competidor | 0,08 |
| Error máximo del ciclo de flujo | 1 píxel |
| Desplazamiento máximo por punto | 48 píxeles por observación |
| Residuo máximo del ajuste | 1,5 píxeles |
| Correspondencias mínimas | 6 de hasta 16 |
| Escala entre observaciones | 0,8–1,25 |
| Hueco máximo | 80 ms |
| Recuperación | Semilla inicial inmutable a escalas 0,85 / 1 / 1,15 |

Los umbrales NCC/separación numéricos de la línea base se conservan; la
comparación con el parche consecutivo tiene un significado diferente a la
comparación con una plantilla inicial fija. La adaptación puede derivar
gradualmente. Un ciclo corto o un residuo pequeño no certifican identidad,
ausencia de oclusión ni incertidumbre física. La unicidad del parche actual
es un veto de competidores; su autocorrelación no prueba apariencia.

Al buscar una segunda coincidencia se descartan únicamente posiciones
de la ventana local anterior que comparten al menos un píxel con la caja
ganadora. Dos parches que se tocan por el borde o la esquina siguen
compitiendo, incluso a escalas distintas. Antes, dos copias idénticas de
50 × 40 píxeles juntas podían dar una recuperación tras un hueco, mientras
que separarlas un píxel la impedía. El veto se aplica en serie y con los
mapas paralelos del archivo. No distingue sustituciones por una copia única.

El ranking reutiliza el máximo de cada mapa cuando queda fuera de la
máscara de exclusión. Si la cota del mapa no supera el competidor ya
observado, tampoco necesita una segunda búsqueda del máximo: la máscara
solo introduce -2 y el competidor parte de -1. Se conserva la máscara de
cada mapa, el desempate y el resultado exacto, tanto para mapas completos
como locales. Los mapas se generan por separado y se consumen en el
ranking. No se acorta la búsqueda ni se cambian umbrales o hilos.

El banco de recuperación se crea solo si la selección inicial supera
los controles de borde, unicidad y puntos de interés. Si el primer parche
es ambiguo o tiene pocos puntos, los fotogramas posteriores conservan
su referencia temporal sin posición ni segmento. Aunque luego quede
una sola copia, hace falta otra selección explícita en un intento nuevo.

Tras pérdida, hueco o índice ausente, la recuperación comienza otro segmento
visual. No rellena observaciones desconocidas con predicciones. La sesión,
el índice global y los enteros temporales permanecen intactos, también al
pasar 254/255/256. Una entrada inválida cierra el tracker. `close` libera las
imágenes y permite un cierre repetido, sin reabrir el tracker.

`VisualTrack.physical_observation()` conserva cada referencia y devuelve
huella ausente y los tres indicadores físicos falsos. El laboratorio
`run_tracking_lab` usa el evaluador de bloques existente, conserva su límite
de 4096 observaciones, cierra la fuente y el tracker y nunca activa runtime.

## Diagnóstico sobre los tres vídeos DEV existentes

El NCC archivado perdía permanentemente A desde i154, B desde i49 y C desde
i122, con una pérdida adicional aislada en A i150. En muestras próximas a
esas transiciones se observan cambios de apariencia/orientación en A y B y
oclusión en C. Una sonda pequeña con plantillas rotadas recuperó parte de A,
sin resolver B ni C. No se atribuye toda la pérdida a una única causa ni se
afirma haber medido desenfoque, reflejos o deformación por separado.

La comparación posterior decodificó una vez cada original, verificó sus
bytes contra la recepción y conservó los 614 PTS nativos y EOF correcto.
Ambas variantes recibieron exactamente el mismo gris: reducción previa
bilineal a ancho 1200 y después AREA a 600. La línea base reprodujo los
614 indicadores de admisión archivados. No se rebajaron sus umbrales.

| Clip | Fotogramas | NCC fijo | Nuevo seguimiento | Desconocidos nuevos |
| --- | ---: | ---: | ---: | ---: |
| A | 277 | 153 | 277 | 0 |
| B | 97 | 49 | 97 | 0 |
| C | 240 | 122 | 122 | 118 |
| Total | 614 | 324 | 496 | 118 |

Son **hipótesis visuales**, no TP, precisión, recall ni cobertura física.
C deja de aceptar hipótesis en i122 y no recupera la etiqueta tras su
oclusión y cambio de apariencia. No se fuerza una recuperación. La
inspección de doce muestras superpuestas fue consistente con la etiqueta
en los casos admitidos; no constituye una referencia independiente ni
permite estimar falsos positivos. Los tres clips son material expuesto de
desarrollo de una misma escena, sin independencia de TEST.

Las 614 filas físicas se abstienen, sin candidatos ni cobertura física.
La etiqueta está elevada y no es una huella sobre el suelo. Siguen faltando
huella, apoyo, continuidad y calibración con una cota física corroboradas.
Las dimensiones nominales 600×400 mm, franja 135 mm, base 80 mm y altura
255 mm no suministran por sí solas tolerancias, distorsión ni una cota total.
El error numérico de transformación, el residuo del ajuste visual y la
sensibilidad nominal de la homografía deben conservarse separados de ese
error físico. Reutilizar la proyección y sus intervalos cuando existan
entradas físicas admisibles; no proyectar la etiqueta ni inventar errores cero.

## Coste observado

Linux x86_64, AMD EPYC 9V45, Python 3.12.16, NumPy 2.5.5, OpenCV 4.14.0,
un hilo OpenCV y OpenCL desactivado; FFmpeg con dos hilos de decodificación.
Una pasada descriptiva; orden alternado por índice, mismas imágenes.
El preprocesado y la construcción de las plantillas antiguas quedan fuera del
tiempo de actualización. El constructor nuevo queda fuera; su primera llamada
update sí incluye la creación del banco y de las características visuales.
La suite pytest estaba activa en el mismo entorno: no es un benchmark de
host aislado ni una validación Aorus. No generalizar la mejora.

| Tiempo de actualización agregado | NCC fijo | Nuevo |
| --- | ---: | ---: |
| p50 | 7,591 ms | 5,358 ms |
| p95 | 11,230 ms | 9,120 ms |
| p99 | 14,969 ms | 10,872 ms |
| Suma sobre 614 cuadros | 5,024 s | 3,607 s |

En C el p99 empeora de 10,447 a 10,872 ms. B no tiene p99 individual
publicado porque aporta solo 97 muestras. No son latencias de alerta ni
coste integral por variante. La memoria máxima del proceso compartido no
permite atribuir una reducción de RSS al nuevo algoritmo. CPU no es energía.

El estado retiene un gris anterior de hasta 921600 píxeles, hasta 16 puntos,
un parche y tres plantillas acotadas. Las búsquedas usan como máximo tres
mapas de respuesta temporales, sin historial de imágenes. El coste de LK y
NCC depende de resolución, pirámide, tamaño de plantilla y backend OpenCV;
el consenso enumera como máximo 120 parejas con hasta 16 residuos por
hipótesis. La memoria de imagen no crece con la duración; las trazas del
laboratorio retienen como máximo 4096 filas de metadatos.

## Reproducir

Desde un checkout con el entorno del lock de `SECURITY.md`:

```bash
python -m pytest -q tests/test_offline_bottle_tracking.py tests/test_physical_tracking_lab.py
python -m tools.physical_tracking_lab --synthetic
```

PowerShell usa los mismos argumentos con `.\.venv\Scripts\python.exe`.
La demo genera 277 cuadros, conserva la costura y una ausencia en i270;
espera 276 hipótesis visuales y 277 abstenciones físicas. No descarga medios
ni modelos. Las pruebas incluyen transformaciones de solución conocida,
oclusiones, competidores idénticos, recuperación, pérdida, reloj >2^53,
orden inválido, cancelación, truncación, fallo de fuente, cola y particiones
equivalentes. Las comprobaciones completas y el SHA final constan en la PR.

El driver de comparación exacto, las 614 trazas y sus tiempos permanecen
en la custodia privada existente, enlazados en su índice único. No subir
imágenes ni localizadores privados a GitHub. Próximo entregable: localizar
la base con evidencia independiente y justificar sus intervalos antes de
conectar una huella a `PlaneProjection` y `PhysicalObservation`.

## Del cuadro BGR a la evaluación física por bloques

`tools.physical_tracking_lab.run_hybrid_contact_lab` procesa una sesión
offline en una sola pasada. Usa el mismo control de caja que el comparador
visual, el seguimiento de puntos y el proveedor externo de contacto de
`compose_contact_tracks_lab`. No carga pesos ni publica resultados.
El código que lo invoca conserva la propiedad del detector y debe verificar
permisos, origen, reloj, correspondencia de la cuadrícula con la calibración
y cierre efectivo de la fuente. Se exige una única cuadrícula nativa. No
pasar una proyección de otra resolución.

El proveedor recibe una pista visual, sin etiquetas de evaluación. Debe
justificar de forma independiente apoyo, región de contacto, continuidad
y cotas físicas. Ni el centro del parche ni la base de la caja demuestran
contacto. Sin calibración verificada se omite la consulta al proveedor.
Si hay pérdida o cambio de segmento, no se une el cruce a través del hueco.
El permiso se consulta durante la pasada y antes de devolver el resultado.
Una retirada, un fallo de lectura o un cierre sin confirmar impiden devolver
una predicción. El llamante conserva la sesión en el plan aunque falte la
salida. Este laboratorio no sustituye las barreras de entrega protegida.

El resultado contiene `run` para la [evaluación por bloques](OFFLINE_PHYSICAL_DECISION.md#evaluación-offline-de-una-sesión-repartida-en-bloques).
Una vez cerrada la predicción, se une al plan congelado independiente:

```python
from sanvic.offline_physical_trial import assess_physical_blocks_lab

report = assess_physical_blocks_lab(
    frozen_plans, (item.run for item in completed_sessions),
    tolerance_ns=declared_tolerance_ns,
)
```

Para investigar pérdidas, revisar primero `visual_reasons`. Los recuentos
son por cuadro, incluida la recuperación, sin persistir píxeles.

| Señal | Qué ocurrió |
|---|---|
| `missing_frame` | Faltó el cuadro. No se llamó al detector. |
| `no_bottle` / `multiple_bottles` | La salida no ofreció una caja única de botella. |
| `detector_disagreement` | Hubo una caja única pero no contenía la región seguida. |
| `unseeded` | No se estableció el anclaje inicial. No se reintenta con otro objeto. |
| `seed`, `flow`, `reacquired` | Hubo hipótesis visual. La recuperación abre otro segmento. |

Los demás motivos proceden del seguimiento. `witness_requests` cuenta
consultas y `missing_witnesses` las que devolvieron ausencia. Una respuesta
presente todavía puede ser insuficiente. Comprobar la decisión física
y sus abstenciones antes de interpretar el resultado.

### Prueba sin archivos privados

```bash
python -m pytest -q tests/test_visual_physical_lab.py
```

El detector de prueba encuentra marcadores brillantes por componentes de
imagen. El movimiento y el contacto son generados. La prueba larga usa
262 cuadros y comprueba un único cruce en los índices 254, 255 y 256.
El caso de cinco sesiones distingue dos sentidos, permanencia, un contacto
desconocido y un positivo sin calibración. El último permanece como omisión.
Esto prueba la conexión de componentes. No mide eficacia neuronal ni
acredita contacto físico en DEV, T03, T04 o I02.


## Extracción por filas en el rastreador base (24/12/2026)

Se traslada la idea de #488 de la vista previa al archivo: redondear
las coordenadas absolutas, recortar la franja vertical de los vértices
con tres filas de halo a cada lado, conservar todo el ancho y devolver
las coordenadas a la imagen. Si el polígono no cabe en ella se mantiene
la extracción íntegra. La máscara es local a la franja; la vista gris
comparte memoria con el cuadro. No se restringen LK, la búsqueda de
competidores, el banco de recuperación o las comprobaciones físicas.
La vista previa existente puede llamar a la extracción sobre su franja
sin una segunda reducción efectiva. No se edita visual_live ni #489.

Linux, Python 3.13.5, NumPy 2.3.5, OpenCV 4.13.0. Blobs exactos del
rastreador base db7a1356 y candidato 49a4a5d5, similitud 0fd6292a.
1610/1610 extracciones exactas (1600 en diez dimensiones, texturas
aleatorias, repetidas, planas y vistas strided, bordes y medios píxeles,
1/4 hilos OpenCV; diez casos adicionales fuera del cuadro o junto al
borde). 1600/1600 cotejos del método override de vista previa transcrito
sobre ambas versiones. Comparación de forma, dtype y bytes en orden.
240 filas únicas de trazas visuales completas y bytes de puntos iguales
en ocho perfiles y en cada tanda cronometrada. 9/9 nuevas pruebas
aisladas en 0,35 s y compileall; extracto de ObservationRef/validadores
y sustituto de datos PhysicalObservation, no evaluación física ni
checkout integral por DNS. CI completa requerida.

Medianas de siete tandas alternadas AB/BA por perfil, 30 cuadros
generados por tanda, ms por cuadro, incluida construcción del tracker,
update, extracción de traza y cierre, OpenCV 1 hilo y OpenCL apagado,
OpenBLAS 1. Los perfiles de movimiento no tienen pérdidas inyectadas,
aunque aparece un rechazo de apariencia y recuperación; los mixtos
incluyen ausencias, cuadro plano y copias distantes. El último perfil
vertical mixto se midió en una llamada separada tras el límite temporal
del primer ensayo; no se usan tandas incompletas.

| Ancho × alto | Perfil | Antes | Después |
| --- | --- | ---: | ---: |
| 240 × 160 | movimiento | 1,577738 | 1,469395 |
| 240 × 160 | mixto | 1,385401 | 1,318169 |
| 640 × 360 | movimiento | 5,069196 | 4,302292 |
| 640 × 360 | mixto | 5,728808 | 5,376946 |
| 640 × 480 | movimiento | 6,658725 | 5,573232 |
| 640 × 480 | mixto | 8,074670 | 7,533060 |
| 720 × 1280 | movimiento | 20,089953 | 15,301704 |
| 720 × 1280 | mixto | 29,540384 | 23,687455 |

En extracción aislada (nueve tandas de 30, misma política AB/BA y
44×44 píxeles de ROI) a 640×480: 1,674070→0,207194 ms. La máscara
nominal pasa de 307200 a 32000 bytes en ese ejemplo; no es RSS.
Medidas descriptivas sobre dibujos en el mismo host, sin inferencia,
decodificación, hardware real, calidad neuronal ni latencia de alertas.
Sin medios privados, cambios de criterio, nuevos procesos, hilos o
dependencias. No acredita continuidad ni identidad física.

### Seguimiento y testigo de contacto en una pasada

`tools.physical_tracking_lab.stream_contact_lab` consume una fuente local
ya admitida de pares (ObservationRef, imagen gris o None). Conecta
BottleTracker con el mismo proveedor externo ContactWitness y la decisión
de [agenda larga](CROSSING_AGENDA.md). Mantiene el reloj global, sin lista
de trayectorias ni tiempos de actualización por cuadro. Si se necesita
inspeccionar cada fila, se conserva la vía previa de hasta 4096 marcas.

La continuidad visual y física comparte el máximo intervalo del perfil.
Con el perfil habitual de 80 ms, 5 Hz deja 200 ms entre cuadros y no aporta
continuidad. No relajar el perfil para ganar cobertura. Una fuente nativa
a 25 Hz requeriría 22 750 marcas por 910 s y sigue necesitando comprobar
cada intervalo, el final de fuente y la geometría. El proveedor requiere
testigos independientes. La etiqueta visual no demuestra apoyo. No se
activa un decodificador, cámara ni consumidor de Studio.

Comparación local con `tests/test_long_contact_stream.py`, auxiliares
`frames(1024)` y `config(1024)`, caja BOX, reloj CLOCK, mismo testigo
generado, 120 × 180 a 25 Hz. Linux AMD EPYC 9V45, CPython 3.12.16,
OpenCV 4.14.0 con un hilo. Tras calentar ambas vías con 10 cuadros,
tres pares en orden alterno, recolección antes de cada medición y
`tracemalloc` desde la construcción de la configuración hasta el retorno
de la decisión. Picos en bytes de `run_tracking_lab` seguido de
`compose_contact_tracks_lab` con 80 ms frente a la vía en flujo.

| Par | Con trayectoria | En flujo |
| --- | ---: | ---: |
| 1 | 1 340 504 | 544 188 |
| 2 | 1 340 440 | 544 172 |
| 3 | 1 340 416 | 544 092 |

Decisiones idénticas en los tres pares. La reducción del 59,4 % entre
medianas corresponde a asignaciones rastreadas en este caso generado.
No mide RSS, memoria nativa completa, rendimiento de cámara ni eficacia.

## Veto experimental con la semilla inicial

`BottleTracker(..., seed_guard=True)` y `stream_contact_transitions_lab`
con la misma opción permiten comparar la trayectoria ordinaria con una
versión más restrictiva. La opción está desactivada por defecto. No cambia
el perfil del archivo visual ni la revisión en Studio.

El flujo compara dos cuadros consecutivos. Durante una oclusión gradual
esa comparación puede seguir siendo favorable aunque el parche cambie mucho
desde el inicio. La comprobación de duplicados del recorte actual también
puede ignorar una copia de tamaño distinto. El veto compara el parche
rectificado con la semilla original y busca competidores de la semilla en
las tres escalas del banco de recuperación. Usa el mínimo NCC y el margen
del perfil existente. Solo cuentan posiciones que no comparten píxeles
con el rectángulo actual. Un competidor que toca el borde sí cuenta.

El filtro conserva la evolución interna del rastreador ordinario. Nunca
sustituye la propuesta por la ubicación del competidor. Si la veta, devuelve
una observación vacía con motivo de apariencia o ambigüedad. La siguiente
observación aceptada inicia otro segmento aunque el flujo interno continúe.
El proveedor de medidas físicas no recibe las observaciones descartadas.

El coste adicional máximo por propuesta incluye una comparación rectificada
y tres búsquedas globales secuenciales. Se consume un mapa de puntuaciones
cada vez. Un giro, una deformación o un cambio de escala pueden reducir
la cobertura. Las copias superpuestas o fuera del banco de escalas pueden
pasar inadvertidas. La prueba no acredita identidad, oclusión ni contacto.

## Posiciones parciales de revisión

Con `seed_guard=True, partial_support=True`, consultar `tracker.partial`
justo después de cada actualización. En `stream_contact_transitions_lab`,
añadir también `diagnostics=True` para recibir `report.partials` únicamente
después del cierre y de comprobar permisos. El resultado contiene el reloj
nativo, el lado compatible de la semilla, sus cuatro esquinas en la imagen,
el menor NCC de los dos cuadrantes y el margen frente a competidores.
No se añaden imágenes al informe.

Se examina solo el flujo consecutivo que supera los controles ordinarios
y pierde la similitud global con la semilla. Deben coincidir exactamente
dos cuadrantes contiguos con textura suficiente. Se buscan tanto esa mitad
como la semilla completa en las tres escalas. Se descarta el resultado si
otra ubicación disjunta alcanza el mínimo NCC o no deja margen suficiente.
Se interrumpe al perder soporte, cambiar de lado o encontrar ambigüedad.
Cada posición describe una hipótesis de parecido local. No demuestra qué
oculta el resto, ni permite reconstruir la parte que falta.

La observación principal permanece vacía. No se asigna segmento a la
posición parcial ni se consulta al proveedor físico por ella. La primera
posición completa posterior sigue sujeta al corte de la versión anterior.
La opción se limita al laboratorio offline y no modifica Studio.

El análisis parcial puede requerir cuatro comparaciones locales y hasta
seis búsquedas adicionales por cuadro afectado. Se calcula un mapa cada
vez. Para cuadros consecutivos idénticos con el mismo parche y rectángulo,
se reutiliza el veto de semilla. La posición parcial exige además el mismo
polígono y se emite con el reloj actual. El flujo, el detector si lo hay,
los permisos y el cierre siguen sus comprobaciones habituales.
