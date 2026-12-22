# Coste por archivo en el Mac

## Diagnóstico de plazos

Para un archivo solapado con Core ML, una inferencia, un acuse y una
observación por cuadro, conservar los ticks de `wait_grid` de la
[rejilla preparada](#rejilla-preparada). Al salir de `instrument()`:

```python
from tools.archive_deadlines import deadline_report

report = deadline_report(trace.events, trace.worker_events, ticks, hz=24)
```

`confirmation` y `observation` incluyen desde el primer cuadro. En ns,
`inicio = max(tick, fin_observación_anterior)`. `backlog_ns` mide
inicio menos tick; su suma es exposición acumulada a la demora, no
tiempo de ejecución. Si el tramo desde inicio hasta el retorno ya supera
un periodo, se cuenta en `late_own`; si se necesitó la demora previa para
incumplir, en `late_inherited`. Plazo exacto `latencia × Hz ≤ 10⁹`.
`longest_late` mide la peor racha. `worst_window` elige el primer máximo
de tiempo entre acuses u observaciones separados por tantos intervalos
como Hz (índice desde cero); sin ventana completa devuelve `None`.

`first_ns` y `subsequent_ns` separan el primer cuadro y los siguientes.
Tramos consecutivos hasta inicio de admisión, preparación y forward, fin
de forward, inicio y fin del cotejo del modelo, inicio y fin de publicación
y retorno del observador. Incluyen huecos entre sondas. `observation_before_commit_ns`
mide aparte cuánto antes del acuse entró el observador para esperarlo;
no sumarlo. El acuse del archivo se incluye en `archive_wall_ns`, no en
la serie individual. Tras la última observación se separan el tramo hasta
el acuse de archivo y el resto hasta salir de la instrumentación.
El reloj de CPU es de proceso, excluye el lector
externo. `instrument(detail=True)` añade sondas anidadas de sesión ORT,
lectura y resumen de caché, lectura del modelo, ranking y NMS. Separar
estas ejecuciones al comparar costes. Percentiles por rango superior y
desviación poblacional. El diagnóstico no autentica entregas.

### CPU en el cuadro del pico

```python
from tools.archive_deadlines import pressure_report

peaks = pressure_report(trace.events, trace.worker_events, ticks, hz=24,
                        worker_thread=trace.worker_thread)
print(peaks["model_check"]["peak"], peaks["publication"]["total"]["peak"])
```

Mismos requisitos que `deadline_report`. Con trazas antiguas omitir
`worker_thread`: se conserva la CPU de proceso sin estimar la del hilo.
`peak` elige el primer máximo de pared (índice desde cero) y muestra la
CPU **del mismo intervalo**, incluso si el máximo de CPU ocurrió en otro
cuadro. `forward`, `model_check` y `publish` son inclusivos. La transacción
`publication` está dentro de `publish`; `admission` y `receipt` son las
otras dos transacciones por cuadro.

Con `instrument(detail=True)` se distinguen `enter` (conexión, testigo,
PRAGMA e inicio), `body` y `commit_close` (incluye salida de contexto y
cierre, no solo sincronización a disco). Suman `total` por reloj; no
sumar percentiles ni máximos de distintos cuadros. Conservar también
`trace.worker_thread`: cada marca incluye un número local de hilo, acción,
etiqueta, pared y CPU del hilo en ns. Inferencia y publicación pueden usar
relojes de CPU distintos. La CPU de proceso incluye trabajo concurrente
y puede superar la pared. Las lecturas no son simultáneas: una diferencia
no permite identificar por sí sola disco, GIL, carga térmica o planificador.

### Contraste del reloj

21/12/2026 · [INTEGRAL21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7926091076).
Relectura de las marcas anteriores, 8808 cuadros, 42 archivos, sin nueva
inferencia. En rejilla ABC, 300 acuses tardíos por trabajo propio y 347
por arrastre. En C con mapas paralelos, 52 y 101. En este último hubo
94 inicios de deuda tras el primer cuadro: sin demora anterior al tick,
observación que cruza el tick siguiente del archivo. En los 94 el transporte
ya había terminado; desde tick hasta retorno de la puerta, p50 de 9,30 ms.
Este intervalo puede incluir transformación y contención además de sueño.

Control con `FrameClock(24)` frente a [espera fraccionada](decisions/COREML.md#dec-m-integral21-r1--espera-de-laboratorio)
en el hilo del lector, cuatro pares AB/BA/AB/BA. M3 con batería y uso
interactivo, Python 3.12.15, OpenCV 4.14 y PyAV 19.1, un hilo por biblioteca.
MOV generado PNG sin pérdida, 180×240, 25 cuadros, PTS `25·i` en 1/600.
Textura inmóvil de la prueba de archivo. Abrir el reloj al empezar decode,
anotar al volver de cada `wait(i)` y restar el tick devuelto. Comparar
los 24 intervalos por archivo; el tick inicial no programa un sueño.
Seguimiento, diarios y verificación de entrega reales, dobles de red,
decodificación de salida y cotejo de pesos.

| Retraso de salida respecto al tick (ms) | Entera | Fraccionada |
|---|---:|---:|
| p50 / p95 / máximo | 7,708 / 9,743 / 10,058 | 0,233 / 1,002 / 2,425 |
| p95 por ronda | 9,72 / 9,79 / 9,48 / 9,51 | 1,25 / 1,14 / 0,48 / 0,55 |
| CPU media del hilo por intervalo (ms) | 0,025 | 0,039 |

Supera los cortes exploratorios: reducir p50 y p95 ≥40 %, mejorar p95 en
≥3 pares, sin adelantos ni coste extra >0,3 ms de CPU por intervalo.
Mismas filas y cierre tras reapertura y reintento, 51 recibos por archivo.
PyAV y OpenCV juntos emitieron advertencias de clases Objective-C duplicadas;
conservar el lector aislado para datos reales. No mide cadencia neuronal,
consumo ni latencia de cámara. Siguiente paso: contraste de la cadena
protegida con autorización vigente. Regresiones sin medios:
`python -m pytest -q tests/test_archive_deadlines.py`.

## Recuperación con tres mapas

21/12 · [MAPAS21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7914063497).
En el [perfil de cadencia](#dónde-se-acumula-el-retraso), 175 pasos del
seguidor en C contenían al menos tres correlaciones de más de 1 ms; en
A y B, cero y uno. La recuperación de las tres escalas es independiente
hasta la reducción. En 32 pares alternos de ruido generado de 600×370,
la mediana para el banco pasó de 11,90 a 4,52 ms, con idénticos vértices,
score y separación. Superó la puerta del 25 % para ensayar en archivo.

**Contraste específico de C**, no una comparación con las tres agendas.
Prototipo externo en `d6083d7`, usando el mismo reductor, con la espera de
rejilla de #471 en ambos brazos. Procesos separados, paralelo primero en
pares 1 y 3. Mismo M3 y batería. 240 cuadros por archivo; en cada ronda
se ejecutaron 175 bancos de tres y 242 cotejos de un mapa por brazo.
Los dos seguidores conservan estados separados, sin reutilizar resultados.

| Tres rondas (720 cuadros por brazo) | Serie de mapas | Dos auxiliares |
|---|---:|---:|
| Pared hasta acuse final (s) | 31,497 | 31,200 |
| Conversión total aparte (s) | 1,188 | 1,488 |
| FPS con carga y cierre, sin conversión | 22,86 | 23,08 |
| FPS entre primer y último acuse | 23,94 | 24,22 |
| Mínimo en 24 intervalos de acuse | 20,30 | 21,90 |
| Acuses tardíos por ronda de 240 | 38 / 75 / 52 | 30 / 42 / 81 |
| Observaciones tardías | 374 | 248 |
| p95 hasta acuse / observación (ms) | 147,57 / 151,67 | 80,32 / 83,35 |
| Media de acuse a observación (ms) | 4,58 | 2,75 |
| CPU conjunta / RSS pico (MiB) | 157,25 % / 579,91 | 159,37 % / 576,97 |

Se cumplieron los cortes experimentales: reducir la media tras el acuse
≥15 % y el p95 de observación ≥10 %, sin más acuses tardíos en total
(165 → 153), sin regresión de pared >2 %, CPU <200 % y RSS <2 GiB.
El p95 mejoró en los tres pares, **los tardíos empeoraron en el último**.
Incluyendo conversión apenas cambia la pared. El `forward` superó un
periodo cuatro veces en cada brazo. No se cumplen 24 Hz protegidos.
Por brazo: 906 detecciones, 48 llamadas vacías, cero omisiones, 723 entregas
y 1443 recibos. Equivalencia y tolerancias como en CADENCIA21.

La [opción de archivo](decisions/COREML.md#recuperación-paralela) incorpora
el reparto con receta propia. El prototipo se contrastó en C; las pruebas
de la implementación integrada utilizan geometría fabricada, transacciones
reales y detector doble. No acreditan eficacia ni rendimiento en otras escenas.

## Cadencia de detecciones en el M3

21/12/2026 · [CADENCIA21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7913114294).
La reducción de plazos perdidos **no acredita 24 Hz**. El control de
`6e9ec6e7` y la opción `bc6bba7` incluyen, además del archivo final, una
transacción de entrega por cuadro. Los 25,11 FPS de FLUJO21 sin limitador
corresponden a una sola entrega de archivo: no son el control pareado.

M3 con batería, mismo entorno M321 y lector aislado. Tres rondas ABC,
BCA, CAB de la misma sesión DEV; proceso por brazo y ronda, sesión y
concesión por archivo. Primero conjunta en las rondas 1 y 3. Liberaciones
desde inicio de decode, `t0 + floor(i·10⁹/24)` ns, sin mover el origen,
sin adelantar inferencias. Misma carga, reducción y PTS. La variante
conjunta recibe y verifica los bytes BGR de un cuadro por adelantado,
espera su tick antes de cederlo, reutiliza un bloque por relectura completa
del ONNX y [solapa la publicación con el híbrido](decisions/COREML.md#acuse-concurrente).
«Preparación» mantiene el commit síncrono con las otras dos intervenciones;
se ensayó después, no es una comparación aleatorizada.

| Por brazo · 1842 cuadros | Control | Preparación | Conjunta |
|---|---:|---:|---:|
| Pared hasta acuse final (s) | 84,119 | 85,271 | 84,115 |
| FPS con carga y cierre, sin conversión | 21,898 | 21,602 | 21,898 |
| Conversión total aparte (s) | 1,535 | 1,234 | 1,495 |
| FPS entre primer y último acuse de cada archivo¹ | 23,125 | 22,743 | 23,160 |
| Mínimo en 24 intervalos de acuse contiguos | 18,103 | 14,976 | 18,255 |
| Acuses tardíos (> 1/24 s) | 1697 | 1324 | 1293 |
| Observaciones tardías | 1829 | 1719 | 1618 |
| Liberaciones pendientes máximas² | 33 | 46 | 31 |
| Acuse medio desde tick (ms) | 211,89 | 309,17 | 232,22 |
| Acuse p50 / p90 (ms) | 51 / 720 | 53 / 1061 | 47 / 721 |
| Acuse p95 / p99 / máximo (ms) | 1179 / 1484 / 1649 | 1545 / 2149 / 2331 | 1076 / 1315 / 1421 |
| Jitter p95 (ms)³ | 11,95 | 13,86 | 12,90 |
| CPU conjunta (100 % por núcleo) | 141,03 % | 141,69 % | 143,92 % |
| RSS conjunto máximo observado (MiB) | 582,61 | 572,03 | 574,91 |

¹ Suma de intervalos dividida por suma de duraciones, sin conectar archivos.
² Atraso virtual incluido el cuadro actual; solo hay una entrega individual
en curso y una lectura adelantada. ³ Cambio absoluto de latencia entre
acuses consecutivos. Rango empírico superior. Son repeticiones correlacionadas.

Control → conjunta por ronda: 576 → 414, 567 → 386 y 554 → 493 tardíos
de 614. Baja de 92,13 % a 70,20 %. Se supera el umbral experimental de
15 puntos de reducción o −10 % de mediana, sin más tardíos ni >2 % de
regresión de pared, CPU <200 % y RSS <2 GiB. La mediana por sí sola no
alcanza el −10 %. **Empeoran la media del acuse y el jitter p95**. El
tercer p50 conjunto fue 191 ms frente a 48 y 43 ms en las otras rondas.
No se atribuye toda la diferencia a la concurrencia. Una ronda conjunta
libre con acuse individual dio 22,23 FPS. Los nueve primeros acuses de
cada brazo a reloj fallaron el plazo. No procede prolongada ni 30 Hz.

### Dónde se acumula el retraso

Perfil separado ABC, 614 cuadros, no usado para elegir ganador. Medias
inclusivas por llamada en ms de pared / CPU del hilo: sesión ORT 198,85
de pared; `forward` 24,26 / 2,79, relectura 3,40 / 3,19, cotejo de diario
1,00 / 0,85, commit SQLite 0,64 / 0,47, publicación 2,73 / 2,19.
Decodificación 4,58 y conversión BGR 0,79 de pared, en proceso aislado.
Preparación 0,64 (blob RGB FP32 0,25 sin normalización adicional),
postproceso 0,39 y NMS 0,02 cuando se invoca. Un paso del seguidor tarda
6,92 ms de media. Las etapas están anidadas o solapadas: **no sumar**.
El `forward` síncrono incluye esperas y transferencias no desglosables
desde ORT. No mide tiempo GPU, consumo eléctrico ni ocupación ANE.

Con el cambio disminuye la espera media desde acuse hasta observación
de 6,46 a 4,20 ms en las rondas pareadas. Aún hay que completar lector,
red, comprobación de pesos, recibo y ambos brazos antes de la siguiente
inferencia. El propio `forward` superó 41,67 ms 15 veces en la conjunta.
Los excesos se arrastran: no basta con mejorar la mediana de la red.
En un microensayo previo alterno de 40 pares sobre bytes fabricados, la
mediana de relectura bajó de 3,67 a 3,02 ms. Conserva comparación completa
y prueba de EOF, incluidos bloques cortos.

Por brazo: 2025 detecciones, 51 llamadas vacías, cero omisiones, 1851
entregas y 3693 recibos. Relectura externa de diarios, planes, cadenas
y testigos. Coincidencia exacta con las salidas Core ML del control de
composición de #467. Frente a O01/Y1, Δscore ≤0,00000468, Δcaja ≤0,000755 px,
IoU ≥0,99999610, Δproyección 0 mm; orden, PTS, píxeles y decisiones iguales.
Retirada en el segundo forward sobre dibujo: dos recibos, un acuse
individual, ningún archivo final y dominio drenado. No mide eficacia.

### Rejilla preparada

Al cerrar un archivo se cuentan las llamadas del detector en serie bajo
`detector`. Solo el solapamiento de inferencia cambia esa clave a
`detector_wait`, que mide la espera del consumidor. Activar el reloj de
rejilla o paralelizar la recuperación visual por sí solos conserva el
contador de serie. Un cuadro sin llamada no incrementa el contador.

Ensayo posterior, mismo M3, mismas guardas y tolerancias. En vez de
liberar el BGR para **después** girar y reducir, completar también esas
operaciones en la única lectura adelantada antes de esperar. El reloj
arranca igual, al comenzar la decodificación. El detector no recibe la
rejilla antes del tick. Es anticipación en archivo, no latencia de cámara.

Prototipo externo en `3b71cc9`, con la espera al salir del generador de
rejillas y antes de cederlas al consumidor. La API `run_local_archive`
expone ahora el mismo punto con `wait_grid`, sin sustituir el generador:
crear un `FrameClock(24)` al entrar en `decode` del lector y pasar una
función `wait_grid(i)` que anote `clock.wait(i)` y regrese. Se llama en
el hilo lector; el custodio comprueba de nuevo el permiso al retorno.
No usar además una espera antes del BGR. Si se omite, no hay espera extra.
La conexión de la API se probó con dobles, incluida retirada durante la
espera; las cifras siguientes son del prototipo.

ABC dio 241 tardíos y mediana 38,41 ms, por debajo de los dos cortes
previos (414 y 47,86 ms). Se completaron BCA y CAB: 257 y 149 tardíos.
Contra la conjunta de la tabla, en rondas **posteriores, no intercaladas**:
1293 → 647 tardíos de 1842 (−35,07 puntos), p95 1076 → 578 ms, pared
84,115 → 82,840 s. Supera la puerta exploratoria de 10 puntos sin
regresión >2 % de p95 ni pared. El `forward` también resultó más rápido
en estas rondas; no atribuir toda la diferencia a la espera.

- 22,24 FPS integrales (conversión 1,353 s aparte), 23,46 entre acuses,
  mínimo de 18,14 en ventanas de 24 intervalos. CPU 147,62 %, RSS 575,1 MiB.
- Acuse p50/p90/p95/p99/máximo 38/371/578/857/1062 ms, jitter p95 12,39 ms,
  pico de 20 pendientes virtuales. 998 observaciones tardías. Los nueve
  primeros acuses volvieron a fallar el plazo. No admite prolongada.
- Mismos 2025 resultados, 51 llamadas vacías y cero omisiones. Se cotejaron
  los 3693 recibos contra [la cadena anclada](SUPPORT_AUDIT.md#acuses-individuales-de-archivo).

## Archivo solapado en el M3

21/12/2026, [FLUJO21 r1](decisions/COREML.md#dec-m-flujo21-r1--archivo-solapado).
Misma máquina, batería, entorno, lector y agenda que el estudio de Core ML
de abajo. Base `2c6fa843`, revisión medida `ac2c63bb`. Un grupo DEV, tres
archivos por ronda, ABC/BCA/CAB. Procesos separados, una conversión por
brazo y ronda, sesión por archivo. Primero solapado en rondas 1 y 3.
La pared incluye carga, lectura, doble seguimiento, validación, testigo
y retorno del commit. Las repeticiones son correlacionadas.

| Core ML sin limitador | Serie | Solapado |
|---|---:|---:|
| Segundos por ronda | 35,28 / 35,60 / 40,12 | 23,38 / 24,42 / 25,56 |
| Cuadros / omisiones | 1842 / 0 | 1842 / 0 |
| Pared total (s) | 111,00 | 73,36 |
| FPS / incluyendo conversión | 16,59 / 16,40 | 25,11 / 24,62 |
| CPU conjunta, 100 % por núcleo | 100,07 % | 165,14 % |
| RSS simultáneo máximo observado (MiB) | 569,45 | 581,50 |
| Petición a observación p50 / p95 (ms) | 53,22 / 81,20 | 69,95 / 103,81 |

Se cumple el umbral previo para archivo libre: **33,91 % menos pared**
(mínimo 10 %), sin regresión por ronda, fallo ni omisión; CPU conjunta
<200 % y RSS observado <2 GiB. La tasa por archivo solapado varió de
17,61 a 27,05 FPS. La lectura adelantada aumenta la latencia por cuadro.
`detector_wait` mide espera del consumidor. En `archive_cost`, separar
`events` y `worker_events`: los intervalos se solapan y el reloj CPU
es de proceso, no se suman los dos hilos.

Entre brazos coincidieron exactamente las 2025 detecciones emparejadas.
Respecto a O01/Y1, Δscore ≤0,00000468, Δcaja ≤0,000755 px, IoU ≥0,99999610
y Δproyección 0 mm, dentro de los límites previos 0,0001 / 0,01 px /
0,999 / 0,01 mm. Píxeles, PTS, decisiones discretas, soporte, segmentos,
cierres y abstenciones iguales. No es una medición de precisión.

### Entrega solapada con reloj de 24 Hz

ABC, `t0 + floor(i·10⁹/24)` ns desde el inicio de decode por archivo,
sin reiniciar en caso de atraso. Latencia desde el tick hasta confirmación;
primer acuse desde la entrada en el custodio, mediana de tres archivos.

| Acuse | FPS | Primero (ms) | p50 / p95 / p99 / máximo (ms) | Fuera de 1/24 s |
|---|---:|---:|---:|---:|
| Archivo completo | 22,09 | 11 387 | 4884 / 10 656 / 11 323 / 11 573 | 614/614 |
| Detección | 20,97 | 553 | 78 / 1938 / 2004 / 2016 | 609/614 |
| Detección tras #465, `0d61db5b` | 21,02 | 567 | 66 / 1626 / 2000 / 2141 | 579/614 |

La observación interna llegó tarde en 612, 614 y 609 cuadros,
respectivamente. En el primer control incremental, incluso descontando
la espera antes del adaptador, **123 de 614** commits tardaron más de
41,67 ms; solo el forward excedió el plazo 11 veces, ocho en caliente.
El p95 del tiempo desde el tick hasta entrar al adaptador fue 1908 ms.
Hace falta reducir tanto los picos de inferencia como la cola. No se
activó el ensayo de 1800 s a reloj: falló el filtro previo de plazos.
La prolongada anterior solo describe Core ML serie sin limitador.

Relectura independiente de la campaña, incluidos 192 cuadros de control
generados: 27 archivos, 5104 inferencias, 641 entregas y 5745 recibos.
Se reconstruyeron receta, reloj, trazas, agenda, cadena y testigo;
13 mutaciones rechazadas. Tras #465, otras 614 inferencias, 617 entregas
y 1231 recibos, con las mismas detecciones. En un control aparte se retiró
la concesión durante la segunda llamada real: solo quedó confirmada la
primera detección, sin entrega final; lector, trabajador y dominio drenados.

## Core ML en el M3

**15,63 FPS** de archivo hasta el acuse local. Es 3,93 veces la
capacidad de CPU serie de este contraste, pero no alcanza 24 FPS.
La tasa aislada de red no representa la del sistema. [Receta, barreras
y reproducción](decisions/COREML.md). Autorización de Miguel, 21/12/2026.

### Comparación emparejada

Base `40364555`, código medido `065322fa`. Mac M3 arm64 con batería,
macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0 sin OpenCL,
lector PyAV 19.1.0 aislado y ORT 1.32.0. Misma fuente, giro, dos
reducciones, píxeles, PTS nativos y doble seguimiento del estudio CPU.
Un grupo DEV, tres archivos, 614 cuadros por ronda. Orden ABC/BCA/CAB;
orden de perfiles ML/GCD/serie, GCD/serie/ML y serie/ML/GCD. Cada
perfil de cada ronda arranca en un proceso nuevo. Conversión previa a la
concesión, carga de sesión por archivo, diario nuevo y testigo externo.
Tres repeticiones correlacionadas; el rango describe la variación
observada, no un intervalo de confianza poblacional.

| Ruta | FPS por ronda | FPS total | CPU total¹ | Pico RSS² MiB | Observación p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| Serie | 3,95 / 3,98 / 4,01 | 3,98 | 106,98 % | 604,92 | 242,82 / 275,43 |
| GCD, 8 declarados | 8,34 / 8,15 / 8,46 | 8,32 | 315,39 % | 609,27 | 112,60 / 147,73 |
| Core ML ALL | 17,33 / 15,49 / 14,36 | 15,63 | 93,88 % | 573,45 | 63,71 / 82,20 |

¹ Custodio y lector; 100 % es un núcleo. GCD supera el presupuesto
orientativo de dos núcleos. No se midió consumo eléctrico. ² Máximo
simultáneo observado, muestreo nominal de 25 ms, puede omitir ráfagas o
contar páginas compartidas. Latencia desde petición al lector ya abierto
hasta observación interna. FPS = suma de cuadros / suma de tiempos desde
`run_local_archive` hasta retorno tras el commit, incluida la carga.
La preparación de ML costó 0,423 / 0,536 / 0,513 s; al sumarla a la
pared el resultado es **15,44 FPS**. La mediana del primer forward por
sesión fue 91,09 ms, frente a 24,22 ms en los sucesivos (p95 38,18 ms).
No se vaciaron cachés del sistema. La caída entre rondas no permite
atribuir una causa térmica.

| Tiempo propio medio, ms/cuadro | Serie | GCD | Core ML |
|---|---:|---:|---:|
| Lectura y transformación | 12,14 | 10,18 | 12,05 |
| Preparación | 0,59 | 0,40 | 0,58 |
| Forward | 203,56 | 73,58 | 27,94 |
| Decodificación de salida | 0,44 | 0,47 | 0,42 |
| Verificación del original | 16,14 | 16,44 | 3,94 |
| Seguimiento | 13,16 | 13,95 | 13,09 |
| Transacciones | 3,46 | 3,45 | 3,20 |

Tiempos de etapas seleccionadas sin sumar periodos anidados. En el
piloto con SHA tras cada llamada se obtuvieron 614 cuadros en 53,77 s.
En 15 pares alternos de relectura completa, la comparación de todos los
bytes con la copia inmutable pasó de 14,36 a 2,95 ms de mediana, cociente
mediano 0,196 (límite previo 0,8). Solo se aplica a la receta ML.
Un anticipo de lectura acotado a un cuadro tardó 40,97 s frente a la
mediana de 39,63 s: no alcanzó el 5 % de mejora exigido y se descartó.

### Plazo y publicación

Agenda virtual a partir de la apertura del lector, `t0 + floor(i·10⁹/24)`
ns, sin reiniciar al retrasarse. El archivo conserva su PTS variable.
Cada fila es una pasada completa de los tres archivos en orden ABC. El
acuse por cuadro solo corresponde a una **detección**. El acuse de archivo
incluye el cierre; no hay una decisión física en ninguno de los dos modos.

| Modo a 24 Hz | FPS de proceso | Primer acuse mediano¹ | Latencia de entrega p50 / p95 / máx.² | Plazos incumplidos |
|---|---:|---:|---:|---:|
| Cierre de archivo | 14,27 | 17,933 s | 11,204 / 16,965 / 17,620 s | 614/614 |
| Acuse por cuadro | 15,33 | 0,505 s | 1,995 / 6,008 / 6,469 s | 614/614 |

¹ Desde el comienzo de la llamada, incluida la sesión. ² Desde cada
liberación virtual, rango empírico `ceil(q·n)`. No confundir primer
resultado, tiempo de servicio, retraso acumulado ni commit. En modo
incremental, el último retraso de observación fue 6,475 / 1,166 / 5,757 s
con hasta 114 / 22 / 67 cuadros virtuales pendientes. Se observaron
411/614 antes de vencer la agenda de su archivo; se procesaron los 614.
En cierre de archivo fueron 386/614. Las pasadas no aíslan el coste
causal del commit incremental. El trabajo de lectura, red y seguimiento
ya suma 53,08 ms por cuadro en la serie ML libre frente a 41,67 ms
disponibles. Haría falta ahorrar 22,30 ms por cuadro en promedio. Incluso
restando todo el intervalo de lectura de la traza, quedan 50,34 ms de
servicio medio. El bloque protegido del detector por sí solo excede el
plazo en 816 de 1842 llamadas (807 sin contar las primeras de cada
sesión); solo el forward lo hace en 21. Esta resta describe el presupuesto,
no una medición de otro sistema. Para alcanzar el objetivo hacen falta
tanto solapamiento como menor latencia en la cola de la distribución,
sin debilitar admisión, verificación, entrega ni retirada.

### Equivalencia y alcance

Guardas anteriores al piloto: mismas admisiones, orden, clases, agenda,
píxeles, segmentos, pérdidas, decisiones y cierres, Δscore ≤0,0001,
Δcoordenada de caja ≤0,01 px, IoU ≥0,999, Δproyección ≤0,01 mm.
Con Core ML, 1842/1842 llamadas y 2025 detecciones emparejadas con el
control serie histórico de O01. Máximos 0,000004679 y 0,000755 px,
IoU mínimo 0,9999961 y proyecciones idénticas. 1908 scores cambiaron;
un umbral situado en el mayor valor de cada par desigual separaría
esos dos scores. Cinco pares por pasada quedaron a menos de 0,01 del
umbral 0,4. Es sensibilidad aritmética, no un nuevo barrido de NMS.
Sin cambios discretos. A conserva el cambio visual de lado; B y C, la
abstención. Los tres se abstienen sobre el hecho físico. En los dibujos
con la misma custodia se procesaron 192 cuadros en 8,28 s; no son los
archivos DEV ni acreditan eficacia.

El candidato publicado refuerza el rechazo previo de cachés no canónicas,
recursos insuficientes, agendas incompletas y fallos de proveedor al
construir la sesión. El candidato cronometrado ya rechazaba cualquier
reparto distinto y desactivaba el reintento de ejecución. No extrapolar
los tiempos a una nueva compilación, a vídeo en directo o a otros equipos.

### Ensayo prolongado de archivo, sin limitador

Se procesaron 50 bloques ABC en un proceso, 150 sesiones nuevas del
detector y 30 700 llamadas en 1828,07 s medidos (**16,79 FPS**). El
contraste independiente de SQLite, sellos y agenda reconstruyó 30 850
recibos, 150 entregas y 33 750 detecciones emparejadas. Cero omisiones o
cambios discretos. CPU media combinada 98,35 %, RSS simultáneo observado
máximo 565,94 MiB, batería de 91 a 79 %. Sin avisos de `pmset` en los
cortes por archivo. El mayor intervalo entre muestras RSS fue 127,41 ms.

La mediana de pared de los tres últimos bloques fue 0,878 veces la de
los tres primeros (límite 1,25). La mediana de RSS posterior subió
7,14 MiB entre los nueve primeros y últimos archivos (límite 64 MiB).
Se observaron 21–22 descriptores, 21 al final. El presupuesto descriptivo
de estabilidad se cumplió, **no el de tiempo real**. La observación tardó
50,92 / 85,88 / 106,86 ms en p50 / p95 / p99. La máxima de 1024,12 ms
incluyó unos 429 ms hasta completar lectura y transformación y 308 ms
en el primer seguimiento; no se atribuye la pausa al proveedor. Se conserva
en el recuento: 30 262 de 30 700 observaciones excedieron 41,67 ms
incluso sin simular una cola de entrada.

[Plan previo PRE-M-O01-MAC r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894647104)
de Miguel, DEC-M-UNICA20 r1. Criterio O01 de `santiago-mvp-v1`:
«Referencia de coste sobre datos/hardware representativos». El destino y la
frontera de publicación son los de [R02](R02_WINDOWS.md#cierre-en-mac-cpu).

## Referencia del 20/12/2026

[Dictamen](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894886014).
Base `d9338e92`, candidato `f32f5995`. El principal procesa **4,014 FPS**
incluyendo carga y entrega. Para 24 Hz haría falta aproximadamente seis veces
esa capacidad, además de un modo de entrega distinto: solo hay acuse tras
agotar el archivo. El trabajo no demuestra operación en tiempo real.

| 9 archivos por perfil | YOLOX-S | NanoDet FP32 |
|---|---:|---:|
| Leídos y procesados | 1842 | 1842 |
| Llamadas / omisiones | 1842 / 0 | 9 / 1833 |
| Entregas / errores | 9 / 0 | 9 / 0 |
| Pared total / fuente (s) | 458,879 / 76,380 | 37,616 / 76,380 |
| FPS de archivo / inferencias por s | 4,014 / 4,014 | 48,969 / 0,239 |
| Factor pared/duración | 6,008 | 0,492 |
| CPU principal + lector (s) | 444,035 + 43,398 | 34,465 + 43,781 |
| Utilización conjunta, 100 % por núcleo | 106,22 % | 208,01 % |
| Máximo observado principal / lector (MiB) | 477,72 / 124,39 | 157,09 / 125,78 |
| RSS simultáneo observado máximo (MiB) | 601,86 | 282,16 |
| RSS principal inicial / final, medianas (MiB) | 314,05 / 319,73 | 110,66 / 123,11 |
| Rondas (s), CV muestral | 153,76 / 151,72 / 153,40; 0,71 % | 12,52 / 12,56 / 12,53; 0,19 % |

NanoDet perdió la semilla al inicio de cada archivo. El custodio siguió
verificando los cuadros y las omisiones quedaron explícitas. Incumple la
previsión media de dos núcleos y no ofrece cobertura equivalente. Mantener
YOLOX-S. El principal cubrió el presupuesto por archivo. El RSS inicial
en frío fue 65,7–65,9 MiB frente a 313,2–325,7 MiB al reutilizar el
proceso YOLOX-S: no atribuir la diferencia a una fuga sin una serie larga.

| Latencia en ms | n | p50 | p90 | p95 | p99 | máx |
|---|---:|---:|---:|---:|---:|---:|
| Cuadro YOLOX-S | 1842 | 239,07 | 262,71 | 292,92 | 424,99 | 640,76 |
| Forward YOLOX-S | 1842 | 194,47 | 213,21 | 234,32 | 341,85 | 587,00 |
| Cuadro NanoDet | 1842 | 17,97 | 24,26 | 24,73 | 36,80 | 170,76 |
| Forward NanoDet | 9 | 30,50 | 31,58 | 31,58 | 31,58 | 31,58 |

En YOLOX-S, 81,10 % de la pared exclusiva en forward, 6,34 % al
revalidar el modelo, 5,23 % en ambos seguimientos, 4,83 % en lectura y
transformación y 1,33 % en transacciones. El resto incluye preparación,
postproceso, construcción, verificación y serialización. CPU del
supervisor externo: 7,985 s en las tres rondas, fuera del flujo.

| Etapa YOLOX-S (ms, inclusiva) | n | p50 | p95 |
|---|---:|---:|---:|
| Carga del modelo | 9 | 50,36 | 59,91 |
| Apertura del lector desde inicio de script | 9 | 77,56 | 81,93 |
| Decodificación en lector | 1842 | 3,27 | 6,58 |
| BGR y huella en lector | 1842 | 4,20 | 5,52 |
| Lectura y transformación en principal | 1842 | 10,72 | 13,42 |
| Preparación / setInput | 1842 | 0,54 / 0,16 | 0,74 / 0,21 |
| Primer forward / siguientes | 9 / 1833 | 245,14 / 194,45 | 275,25 / 229,97 |
| Postproceso | 1842 | 0,65 | 0,77 |
| Relectura verificada del export | 1842 | 14,93 | 19,44 |
| Detector protegido completo | 1842 | 215,08 | 258,84 |
| Observación | 1842 | 0,38 | 0,50 |
| Verificación de entrega | 18 | 4,78 | 12,76 |
| Publicación / última transacción incluida | 9 | 2,52 / 2,47 | 3,04 / 2,98 |
| Desde fin de fuente al acuse | 9 | 18,44 | 29,96 |

Primera inferencia terminada y primer recibo protegido desde entrada:
medianas 456,59 y 473,81 ms. Entrega por archivo A/B/C: medianas
69,89/23,58/59,69 s, tres valores por archivo, intervalo global
23,47–70,71 s. Todos los intentos se cerraron y se retiraron. En el
control B sin sondas internas, 23,76 s de mediana; con sondas −0,78 %.
El primer control pasó de red a batería; los restantes y todas las rondas
detalladas fueron en batería, sin avisos térmicos, presión libre 35–45 %
y sin anomalía por archivo según el protocolo. No hay medición directa
de temperatura. Los máximos de separación entre muestras y de intervalo
para consultar ambos PID fueron 160,78 y 10,83 ms en 37 797 muestras de
YOLOX-S. Las ráfagas submuestreadas pueden elevar el pico real.

Contraste independiente sin importar Sanvic: reconstrucción por diferencia
de intervalos hijos, tiempos de sistema y usuario frente al reloj de
proceso, RSS por pareja, agenda y BGR frente a I01, testigo nativo,
recibos de inferencia, cadena y BLOB frente a SQLite y ancla tras reapertura.
Igualdad exacta de filas y cierres con I01 para YOLOX-S, con B de R02
para NanoDet y entre repeticiones por perfil. 21 entregas incluidos tres
controles; 20 alteraciones rechazadas. Ninguna repetición de eficacia.

## Alcance y presupuesto

Un custodio local dedicado y un lector aislado. Un archivo HEVC corto de
desarrollo por turno, diario inicialmente vacío, dominio y concesión nuevos,
sin cola. Se usaron todos los perfiles disponibles de la sesión neutral DEV
del fundador, con permiso específico de medición local, sin reutilizar las
concesiones retiradas de I01 o R02. Los tres archivos cubren la misma ruta
que se quiere dimensionar: lector real, giro horario y dos reducciones,
detector y comparación con plantilla, pérdida y recuperación, observaciones,
abstención física, testigo externo, historial creciente y una publicación
completa. Son tres cargas, **un solo grupo**. No son una muestra de usuarios,
un test de precisión ni una prueba de cámara, diario poblado o multicámara.

| Archivo | Codificado → trabajo → rejilla | Duración MOV | PTS | Soporte en ambos brazos YOLOX-S |
|---|---|---:|---:|---:|
| A, trayecto visible | 1330×2160 → 1200×739 → 600×370 | 11,522 s | 277 | 277 |
| B, pérdida breve | 1276×2160 → 1200×709 → 600×354 | 3,962 s | 97 | 96 |
| C, oclusión | 1338×2160 → 1200×743 → 600×372 | 9,977 s | 240 | 120 |

Cadencia nominal 24 Hz, agenda variable 1/600. Los extremos de PTS suman
25,413 s; las duraciones de contenedor suman 25,460 s. Usar estas últimas
para el factor pared/duración. El presupuesto de planificación es 0,40 s
por cuadro + 3 s por archivo, cierre en 2 s desde EOF, media de dos núcleos
y 2 GiB de RSS simultáneo observado. Reserva para arranque y guardias sobre
0,242 s/cuadro del comparador parcial de I01 y 1/8 de la RAM. No se usaron
los tiempos con barreras de R02. Publicar los excesos; este presupuesto no
convierte el ensayo en validación de tiempo real ni es una meta de O02.

## Método reproducible

- M3 arm64, 8 núcleos y 16 GiB. Entorno del lock, Python 3.12.15,
  OpenCV 4.14.0 CPU (`setNumThreads(0)`, lectura 1, OpenCL inactivo),
  NumPy 2.5.5, SQLite 3.53.1 DELETE/FULL. PyAV 19.1.0 en intérprete
  separado. Usar los exports locales verificados, `Candidate` sin cambios
  y [custodio de archivo](decisions/VISUAL_DELIVERY.md#custodio-del-mvp-local).
- Comprobar permiso y titular, versión limpia, huellas de fuente, metadatos,
  agenda y modelos. Cada intento usa un directorio nuevo. Límite 180 s,
  ≥2 GiB de disco libre, corte de seguridad a 4 GiB observados. Interrumpir
  ante retirada, error de identidad o permisos. Guardar incluso las anomalías.
  Marcar presión libre inferior a 10 %, aviso térmico o ralentización superior
  al 25 % de la mediana homóloga. Si hay interferencia confirmada conservar
  la ronda y añadir una réplica de sensibilidad al normalizar.
- Procesos frescos T1=B sin sondas internas, Y1=ABC, Y2=BCA, T2=B,
  T3=B, Y3=CAB, N1=CAB, N2=BCA, N3=ABC. T/Y usan YOLOX-S, N usa
  NanoDet FP32. Primero en proceso frío, siguientes calientes; recarga
  obligatoria por archivo y lector nuevo. Primera llamada fría de red,
  demás calientes; ningún descarte ni vaciado de cachés del sistema.
  Comparar medianas B con y sin sondas (límite +10 %). La posición de B
  rota en Y y es fría en T: es un control de magnitud, no un aislamiento
  causal ni un intervalo de confianza.
- Desde el proceso custodio medir el intervalo de `run_local_archive`
  hasta su acuse tras commit. `Authority.publish` incluye la última
  transacción. Su retorno acota por arriba la disponibilidad; no hay
  entregas parciales. Cronometrar también preparación del dominio y
  relectura, retirada y drenaje por fuera del intervalo. Envolvente del
  proceso por ronda con arranque del intérprete y escritura del informe.
- El lector hereda solo el descriptor ya cotejado. Verificar una pista
  de vídeo y ninguna de audio. Por cuadro, registrar en el hijo `next`,
  conversión BGR y huella, y escritura en tubería con contrapresión.
  Validar PTS, tamaño y SHA en el receptor. Registrar último `next`,
  cierre y salida 0. No sumar esta pared en paralelo al tiempo del padre.
  CPU total = delta de `process_time_ns` del custodio + delta de usuario
  y sistema en `RUSAGE_CHILDREN` tras recoger el único lector. Contrastar
  con `RUSAGE_SELF` y el registro del hijo. 100 % es un núcleo.
- Supervisor externo, muestreo nominal de 10 ms con `proc_pidinfo`
  (`PROC_PIDTASKINFO`, bytes), bracket de ambos PID en reloj común,
  ráfagas entre muestras no observables. Máximo de las sumas por muestra,
  sin sumar picos de vida `ru_maxrss`; puede contar páginas compartidas.
  El supervisor de ensayo se informa aparte; el flujo no lo necesita.
- Percentiles empíricos de rango `ceil(q·n)`. No interpretar colas con
  tres rondas o nueve archivos como estimación poblacional. El servicio
  por cuadro incluye lectura y transformación (el primero también apertura
  y arranque del lector), ambos seguimientos y observación. No incluye
  carga del modelo ni el commit final. FPS = suma de cuadros / suma de
  pared de archivo. Inferencias/s usa solo las llamadas efectivas.

### Sondas optativas

En un único proceso síncrono sin otro trabajo, rodear exclusivamente el
custodio. El gestor instala y retira envoltorios temporales para ambos
adaptadores y el flujo de archivo. No gestiona permisos ni crea medios.

```python
from tools.archive_cost import instrument, resident, summarize
from tools.visual_delivery import run_local_archive

with instrument() as trace:
    created = run_local_archive(*args, **kwargs)
report = summarize(trace.events)
rss = resident(samples)  # (inicio_ns, fin_ns, RSS_padre_B, RSS_lector_B)
```

`wall_ns` y `cpu_ns` son inclusivos, `own_wall_ns` y `own_cpu_ns`
excluyen los hijos. Sumar solo los costes propios. El cronómetro de
`forward` no contiene preparación, NMS ni protección. `transaction`
incluye validación, diario, testigo y commit; `publish` ya contiene
su transacción. No reasignar todo `tracking` a seguimiento puro.
`summarize` comprueba estructura, no autentica el productor ni acredita
por sí solo que hubo entrega. Conservar los originales y cotejar por
otro método claves, agenda, salidas, recibos y testigo tras reapertura.

Regresiones sin medios: `python -m pytest -q tests/test_archive_cost.py`.
Con `SANVIC_TEST_MODEL` y `SANVIC_TEST_NANODET` explícitos se comparan
ambos ONNX con y sin instrumentación sobre cuadros generados. Para
reproducir la campaña se precisa el expediente privado y mandato vigente.
