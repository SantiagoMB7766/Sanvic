# R02 · Ciclo del detector y regresiones

## Cierre en Mac CPU

[Destino de Miguel](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894102223),
[prueba fijada](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894180779)
y [dictamen DEC-M-R02-DESTINO20 r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894274173).
R02 se acredita para el **consumidor local de archivo**. Su frontera es el
commit de `local_delivery`, no el retorno del detector, un fichero provisional
ni el informe de `tools.visual_crossing_execute`. El [custodio](decisions/VISUAL_DELIVERY.md#custodio-del-mvp-local)
usa `run_local_archive` en un proceso dedicado. No intervienen Jobs, Studio,
una cámara ni un servicio remoto.

**Equivalencia.** El informe original de #450 (`de67e1da`, mismo árbol que
`e822e78d`) se cotejó por SHA-256, ocho archivos fuente, dos exports, recetas
y agenda. El candidato `f133b8db` añade la composición de archivo y su prueba;
conserva los ocho archivos. Misma instalación local arm64, mismo arranque
del Mac según custodia y cronología local, Python 3.12.15, OpenCV 4.14.0
CPU sin regiones paralelas ni OpenCL, NumPy 2.5.5 y 51 distribuciones
coincidentes. El informe v3 por sí solo no identifica un equipo. El nuevo
expediente registra sistema, binarios, acceso, permiso de uso y plazo propios.
Mismos SHA de YOLOX-S y NanoDet FP32 y `Candidate` sin límite de forward,
score 0,4, IoU 0,5, top 300 y máximo 50. El presupuesto de 1 ns es solo
un control negativo. Cada ensayo tiene su propio dominio.

| Comprobación | Evidencia y resultado |
|---|---|
| Regresión al arrancar y desactivación explícita | [#58](https://github.com/SantiagoMB7766/Sanvic/issues/58#issuecomment-7567537581): 249 focales y 12 casos en cada plataforma Linux/Windows. En Mac, fuera de una concesión activa no se admite trabajo. |
| Ausencia, corrupción de igual tamaño, receta incompatible | V3: dos cargas fallidas pasan a `degraded`, la receta ajena se rechaza antes de cargar. Ninguna produce recibos. |
| Actualización, sustitución y retirada en vuelo | V3: dos hijos pausados tras el forward, antes del commit. Relevo en generación 7 y retirada terminal en 16. Denegados ambos resultados y la siguiente llamada; acuse, salida 0 y drenaje comprobados. |
| Degradación, recuperación y rollback | V3: se rechaza el diario atrasado incluso en la misma generación. El exceso de presupuesto degrada. Solo vuelve el export elegible con concesión nueva y paridad de resultados. El SHA retirado sigue vetado con otra receta. |
| Primera entrega pendiente y cancelaciones | Archivo real: tras retirar, dos órdenes repetidas con estado antiguo se rechazan. El bloqueo del trabajador impide drenar antes de salir; se deniega otra inferencia en una instancia cargada. |
| Persistencia, reinicio e integridad | Ni la primera entrega ni sus reintentos tras reapertura y drenaje crean fila o recibo. Se conserva la entrega anterior byte a byte; se rechazan la concesión antigua y la reactivación. Nueva concesión para NanoDet y segunda entrega válida. Al final ambos SHA quedan retirados. |

**Prueba de archivo.** Un solo original B de DEV, PyAV 19.1.0 aislado y
97 PTS por intento. Dos intentos YOLOX-S distintos en generación 1, con
las mismas 97 filas y el mismo cierre que el registro previo. El primero
se confirmó. En el segundo, una barrera síncrona después del EOF, del
cierre del lector y del guardado privado ordenó la retirada **antes de la
primera entrega**. Los tres rechazos fueron `Unavailable or obsolete detector`
con la misma carga y testigo, permiso válido y plazo sin agotar. La sustituta
en generación 4 efectuó una llamada y conservó 96 omisiones tras perder la
semilla. No se trató una omisión como detección negativa.

El contraste separado, sin importar Sanvic, reconstruyó las claves y huellas
de inferencia, los testigos de origen, la cadena y el ancla. Cotejó 23 cortes
(generaciones 0–6), `integrity_check`, `authority`, `receipts`, `local_delivery`
y `anchor` con SQLite de solo lectura. **195 recibos de inferencia, dos de
entrega y cero publicaciones indebidas**. Detectadas 19/19 alteraciones de
copias, además de las 19 de v3. Los nueve recibos de v3 son de otro dominio
y sus tres entregas son lotes de detecciones. Los ensayos IPC #321, #325,
#412 y #416 no se cuentan como entregas del MVP.

Regresión sin medios privados, con el export aprobado ya presente:

```sh
SANVIC_TEST_MODEL=/ruta/local/yolox_s.onnx python -m pytest -q \
  tests/test_visual_delivery.py -k first_pending_archive
```

Ese caso usa lector de prueba. Para revisar el ensayo de destino sin volver
a inferir, usar `contraste.py` y el compromiso del manifiesto del expediente
privado. Revalidar el alcance afectado si cambia el destino, export, receta,
autoridad o frontera de publicación. No acredita eficacia, O01 ni piloto.

## Regresiones del equipo Windows

La suite general se ejecuta en PowerShell desde la raíz con Python 3.12 y las
dependencias de desarrollo instaladas según [la guía](WEBCAM_DEMO.md).

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

El ensayo de distribución crea dos versiones locales con Git, comprueba los
archivos y el SBOM, detecta el cambio de almacenamiento, rechaza la versión
alterada, retira la copia dañada y vuelve a comprobar el original fijado.
No instala ni activa un backend. En Windows se usa lectura bloqueada sobre
NTFS local. Para probar la transferencia se calcula la huella de origen de
forma independiente antes de dividir. La prueba de medición simula un reloj
de supervisión sin avance durante una operación muy corta.

Las operaciones del supervisor que requieren UID, permisos Unix o entrega
de descriptores siguen probándose en Linux y macOS. El catálogo persistente
también requiere POSIX. Los bits Unix no certifican una ACL de Windows.
Los ensayos de sustitución cubren el cierre del descriptor en todos los
sistemas y la sustitución mientras está abierto en POSIX.

R02 sigue abierto. La regresión de archivos no demuestra la transición del
servicio en ejecución ni su retirada efectiva. Falta acreditar la matriz de
candidato final, autorización, host y degradación con la evidencia de retirada
de #412. No repetir por rutina las mediciones del Aorus ni abrir TEST.

## Ensayo local con YOLOX-S

Desde la raíz, con el modelo aprobado ya instalado, se puede comprobar el
ciclo completo de la demo sin abrir la cámara ni ejecutar toda la suite.

```powershell
.\.venv\Scripts\python.exe -m tools.r02_probe
```

En macOS o Linux usa el Python de tu entorno con `-m tools.r02_probe`.
El archivo por defecto es `models/public/yolox_s.onnx`. Para otra ubicación
local indica `--model`. No se descarga nada ni se cambia el archivo aprobado.

El ensayo exige ausencia de detecciones en negro y detección de STOP en el
dibujo de control. Retira el adaptador y comprueba su liberación en Python y
el bloqueo de nuevos envíos. Intenta cargar una copia temporal de ceros del
mismo tamaño, exige su rechazo y restaura el modelo aprobado. Vuelve a probar
ambos controles y compara las detecciones con las iniciales. Solo emite el
JSON de éxito si se cumplen todos los pasos. Un fallo sale con código distinto
de cero. No hay vídeo, rutas locales ni detecciones individuales en el JSON.

El informe es un diagnóstico local de esa ejecución. No acredita liberación
de toda la memoria nativa, retirada remota de un proceso, calidad con objetos
reales ni reversión de la base de datos. Para la retirada durante inferencia
hay pruebas con un detector bloqueado en `tests/test_visual_live.py`.

## Matriz de relevo CPU

`python -m tools.r02_matrix` desde un checkout con las dependencias del lock.
Admite `--yolox` y `--nanodet`; sin argumentos usa los dos exports exactos
de `models/public`. En Windows:

```powershell
.\.venv\Scripts\python.exe -m tools.r02_matrix
```

La matriz crea un dominio temporal exclusivo. No usar ubicaciones de un
servicio. El adaptador reutilizable está en `sanvic.detector_lifecycle`;
`Authority.load` devuelve un `ObjectDetector` dentro de su contexto. El
custodio conserva el `State` de la concesión. `inspect()` coteja el diario,
no decide por sí solo si se debe cargar el modelo. Ejemplo de consumidor:

```python
from sanvic.detector_lifecycle import Authority, Candidate
from sanvic.detection import MODEL_ID

authority = Authority(journal_path, witness_path)
with authority.load(grant, Candidate(MODEL_ID), model_path) as detector:
    detections = detector.infer(frame, attempt_sha256)
```

Solo el custodio inicializa (`provision`, una sola vez) y concede
(`grant` con estado esperado, perfil y caducidad absoluta en ns).
`infer` conserva un recibo por intento; `detect` crea un intento distinto
por llamada. Para reintentos usar siempre la misma clave con `infer`.
La inferencia sola no almacena imágenes ni cajas en el diario. Su recibo
no confirma la publicación de observaciones visuales. El consumidor externo
necesita su propia barrera atómica. No conectar esta vía a Jobs ni habilitar
el servicio por el mero resultado de la matriz.

- Un único trabajador por dominio. `stop` serializa la retirada contra las
  publicaciones sin esperar al forward. Con el contexto abierto `drained`
  falla; reintentar tras el cierre o la terminación comprobada. No forzar la
  interrupción de OpenCV dentro de otro hilo. `retired` bloquea el SHA del
  export aunque cambie la receta; `replaced` y `degraded` requieren otra
  generación y concesión explícita. Ni el reinicio ni el rollback las crean.
- El perfil liga export, ajustes, versión del adaptador, OpenCV, NumPy y
  presupuesto opcional de cálculo. La pérdida del recurso, un error del
  detector o superar el límite de `detect` degradan el perfil cargado. Si
  falla una transacción no hay salida; verificar el estado antes de reintentar.
  Una orden de parada fallida no puede darse por confirmada.
- Dos ubicaciones estables en almacenamiento local fiable con directorios
  privados, reloj de confianza, SQLite en modo `DELETE`, sincronización `FULL`
  y commit multidatabase. El testigo y su bloqueo `.host` quedan bajo custodia
  fuera de la restauración del diario. No sustituir archivos en uso. Con el
  host parado, restaurar solo una copia que coincida con el testigo y pase
  `inspect`. Una restauración conjunta del testigo y el diario, un reloj falso
  o un escritor con acceso a ambas ubicaciones exceden el modelo. No regenerar
  el testigo a partir del diario.
- Coste acotado: máximo 4.096 recibos por dominio; para confirmar se relee el
  modelo y se coteja la cadena completa de recibos. Al agotarse, denegar.
  No es un perfil de latencia de cámara ni hay rotación automática.

**Matriz v1 · Mac arm64 · 20/12.** Python 3.12.15, OpenCV 4.14.0, un hilo
solicitado (GCD no lo acredita como número efectivo), OpenCL
desactivado. Modelo ausente, corrupción de igual tamaño, receta incorrecta,
restauración atrasada con y sin cambio de generación: rechazados. El hijo
terminó un forward YOLOX-S antes de la barrera y no pudo publicar después
ni volver a inferir. Se exigió su cierre antes del relevo. NanoDet sustituyó
al original y quedó retirado por identidad. Un presupuesto deliberadamente
imposible de 1 ns provocó degradación. Una concesión nueva restauró YOLOX-S
con detecciones idénticas. Generaciones 0–12, seis recibos exactos y cero
inesperados por lectura SQL independiente. La corrida duró 2,07 s, pico del
padre 752.058.368 B, sin sumar el hijo. Son controles negro y STOP generados;
no miden calidad o estabilidad prolongada. El resultado acredita esta ruta
local, no que la autoridad del consumidor final ya la utilice.

## Entrega protegida y matriz v2

La matriz actual se ejecuta con el mismo comando. Desactiva las regiones
paralelas y registra la lectura de OpenCV. Ante un fallo al abrir el modelo
ya no basta restaurar los bytes: se registra `degraded` antes de abandonar
la carga. Para reintentar, comprobar la barrera, drenar y obtener otra
concesión. Una receta incompatible se rechaza antes de abrir el modelo.

El consumidor de [observaciones visuales](decisions/VISUAL_DELIVERY.md#extensión-opcional-de-custodia-local--2012)
puede entregar un resultado en la misma transacción de la autoridad:

```python
from tools.visual_delivery import capture_guarded, deliver_guarded

payload, report = capture_guarded(
    directory, profile, authority, grant, candidate, model_path, open_video,
    attempt=attempt, revision=revision, decoder_version=decoder_version,
    permitted=current_scope, witness_sink=save_separately,
)
created = deliver_guarded(authority, grant, candidate, payload, profile,
                          load_separately(attempt), permitted=current_scope)
```

Solo con permiso para **conservar** entregas en el diario privado: contienen
cajas, tiempos y huellas, sin imágenes. Máximo 16 MiB por entrega, 64 MiB
totales, 4096 recibos compartidos con las inferencias. `capture_guarded`
comprueba antes de cargar o decodificar que quepan todas las llamadas
previstas y un recibo de cierre (hasta 4095 cuadros en un diario vacío).
Es una comprobación conservadora, no una reserva frente a otras entregas;
cada commit vuelve a exigir capacidad. No cortar una trayectoria para
sortear el límite. Los reintentos idénticos no ocupan otro. Se cotejan todos
los bytes conservados al revisar la cadena; presupuestar esa lectura.
No hay migración de otras bases ni recuperación automática. La retirada
impide trabajo nuevo, no borra el historial del custodio.

En Mac arm64 la matriz v2 con ambos modelos verificó 19 estados (0–18),
incluidas dos degradaciones al cargar y otra al exceder presupuesto. Seis
inferencias publicadas y tres entregas, cada una con denegación inyectada
antes de confirmar y reintento tras reabrir. Nueve recibos exactos y cero
inesperados por SQL. El ensayo optativo `test_local_exports_bind_visual_calls_through_handoff`
con los dos ONNX conectó también el lector generado, pérdida de semilla,
omisiones y retirada antes de reentregar. No se repitió la sesión DEV.
El [cotejo en destino](#cierre-en-mac-cpu) cubre el flujo de archivo posterior.

Para **otro host autorizado**, desde un checkout limpio con los dos modelos
ya instalados y salida nueva fuera del repositorio:

```powershell
.\.venv\Scripts\python.exe -m tools.r02_matrix --report "$HOME\Sanvic-R02-v3.json"
```

La opción exige misma revisión limpia al principio y al final, escribe
sin sobrescribir, relee los bytes y muestra revisión y SHA-256. Conservar
la huella por separado en custodia. El JSON contiene versiones, modelos,
recetas, huellas de código, secuencia de estados y costes, no identifica
por sí solo al equipo ni autoriza su uso. Como en la v1, no se conecta a
la cámara ni al servicio.

Como contraste independiente de la transacción se partió de un único
recibo YOLOX-S de control. En 32 copias de laboratorio se cruzaron permiso
inicial y final, concesión activa o retirada, reloj vigente o caducado y
resultado coincidente o alterado. Por lectura SQL de filas, BLOB, cadena
y ancla: solo la combinación íntegra produjo alta, las otras 31 no dejaron
entregas ni recibos extra.

## Coste de la verificación por bloques

La carga de OpenCV necesita exactamente los bytes verificados. El control
posterior a cada inferencia solo necesita comprobar el tamaño y el SHA-256:
`_recheck_model` vuelve a leer el export completo con un búfer de 256 KiB y
permite leer un byte extra para detectar crecimiento. Una alteración o
ausencia antes del control provoca degradación y bloquea el recibo.

Dentro de la transacción, `_verify` comprueba tipo, longitud y presupuesto
de cada entrega anterior y calcula su SHA-256 con `blobopen` de solo
lectura en bloques del mismo tamaño. En Python 3.10 se conserva la lectura
completa de un BLOB cada vez. La entrega nueva se sigue releyendo y
comparando byte a byte. El coste de recorrer el historial y la posible
contención con una retirada siguen dependiendo de su tamaño.

**Mac arm64 · 20/12 · [protocolo previo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7893251229).**
Comparamos `44999c7c` (A) con el blob Git `a63f713e` de `detector_lifecycle.py`
(B). Python 3.12.15, OpenCV 4.14.0 sin regiones paralelas ni OpenCL. Por
export: ocho pares alternados AB/BA, un proceso nuevo y un dominio privado
por brazo y par. Calentar con negro y STOP generados, confirmar un BLOB
de 4 MiB ligado a ambas llamadas y medir `infer` sobre negro/STOP dos veces.
Son 32 llamadas medidas por brazo y export. Después, medir con `tracemalloc`
en ventanas separadas la comprobación del export y `inspect()` con siete
recibos y esa entrega. El máximo RSS corresponde al proceso hasta terminar
las llamadas, antes de trazar asignaciones.

| Máximo observado, bytes | A | B | Cambio |
|---|---:|---:|---:|
| Relectura YOLOX-S, Python | 35 864 212 | 264 297 | −99,26 % |
| Relectura NanoDet, Python | 3 807 168 | 264 301 | −93,06 % |
| Inspección con entrega previa, Python | 4 202 630 | 270 713 | −93,56 % |
| RSS YOLOX-S | 481 820 672 | 482 246 656 | +0,09 % |
| RSS NanoDet | 130 678 784 | 129 204 224 | −1,13 % |

| Export | Pared A → B, mediana ms | CPU A → B, mediana ms | Cambio de pared por par, mín / mediana / máx |
|---|---:|---:|---:|
| YOLOX-S | 218,31 → 215,85 | 217,56 → 214,85 | −3,82 / −1,49 / +3,27 % |
| NanoDet | 38,01 → 37,18 | 37,76 → 36,94 | −2,79 / −1,57 / −0,05 % |

Se superó la reducción prevista del 80 % en asignaciones temporales y
ninguna mediana de pared aumentó más del 10 %. Los 32 procesos devolvieron
las mismas salidas por export y agenda. Se contrastaron por SQL el orden,
los resultados recalculados para cada dominio, el BLOB, la cadena y el
testigo. Cotejo adicional de 13 tamaños entre 1 B y 16 MiB, incluida la
ruta sin `blobopen` por doble de interfaz; 39 alteraciones rechazadas.
No hay evidencia de una reducción comparable en RSS ni de aceleración
del cálculo neuronal. No es una evaluación de calidad ni de despliegue.

## Retirada terminal con trabajo activo

Con los mismos argumentos, `offline-opencv-cpu/v3` exige ahora **dos**
procesos hijos consecutivos. Cada uno termina una inferencia YOLOX-S y
se detiene antes del commit. En generación 7 el padre ordena sustitución;
en la 16, tras volver al export original, ordena retirada definitiva.
Se comprueba que el padre no pueda dar por drenado al trabajador activo.
El hijo tiene que recibir la señal para continuar: si falla el canal, el
ensayo falla aunque se haya rechazado la salida. En cada caso se exige el
rechazo de la publicación y de otra llamada, el cierre del hijo y el cotejo
del estado persistido y de todas las filas. Tras la retirada se reabre la
autoridad y deben fallar tanto el reintento de la entrega como una nueva
concesión para ese export. Siguen siendo nueve recibos; ninguno de los
dos resultados interrumpidos puede aparecer.

El informe sustituye `samples[].peak_rss_bytes` de v2 por `samples[].memory`
para el padre y añade `workers[].memory` justo después del forward de cada
hijo. Incluye método, estado y pico residente de la vida del proceso en bytes,
y en Windows también el conjunto de trabajo actual mediante la API nativa
del [preflight](../tools/physical_host_preflight.py). Un valor no disponible
no es cero. No sumar picos tomados en instantes distintos. Conservar los
informes v2 en su versión original.

Para comprobar también el camino con detecciones de botella, en un entorno
autorizado con el export ya disponible, desde la raíz en PowerShell:

```powershell
$env:SANVIC_TEST_MODEL = "models/public/yolox_s.onnx"
.\.venv\Scripts\python.exe -m pytest -q tests/test_visual_delivery.py::test_guarded_yolox_tracks_drawn_label_until_removal
```

La prueba usa un lector de prueba y cuatro cuadros generados. La botella
dibujada se eligió en desarrollo por activar el detector. En Mac, se comprobó
una botella en los tres primeros cuadros, un tramo 0–2 cerrado por pérdida
en el cuarto, abstención física y una entrega idéntica en disco. Una
generación nueva del mismo modelo no pudo volver a entregar ese resultado.
El dibujo, el reloj y el lector no son evidencia de calidad ni de captura
física. No confundir este ensayo con el expediente real de I01.
