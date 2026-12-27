# Estabilidad repetida del adaptador neuronal (DEV, O03/R02)

Arnés opt-in: no descarga pesos, abre cámaras, usa vídeos privados,
envía alertas ni cambia el productor. Reutiliza los dos adaptadores
verificados y DetectionSession. Un proceso conserva un único detector
y una sesión, con tres entradas BGR generadas (negro, STOP, STOP
desplazado) y una cola acotada. Cada ciclo tiene tres forwards y tres
entradas intencionadamente limitadas por cadencia. El reloj de la
sesión es generado; no equivale a duración de pared ni tiempo real.

## Ejecución reproducible

Usar un proceso dedicado. En el M3 con GCD de OpenCV 4.14.0, pedir un
hilo con `setNumThreads(1)` devolvía ocho, incompatible con el lector
de informes. El arnés usa ahora `setNumThreads(0)` como el custodio
de [archivo](ARCHIVE_COST.md) y comprueba la lectura efectiva de uno y
OpenCL inactivo antes de cargar. Si el perfil no es efectivo no publica
informe. El cambio no modifica los adaptadores ni valida por sí mismo
otra plataforma. [Plan Mac](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894941682).

Desde checkout limpio con los pesos locales ya verificados según
[DETECTORES](DETECTORES.md) y [NANODET](NANODET.md), una ruta de informe
nueva fuera de Git y el entorno de dependencias bloqueado:

    python -m tools.detector_soak --detector yolox-s --model models/public/yolox_s.onnx --blocks 3 --cycles 2 --report reports/yolox-smoke.json
    python -m tools.detector_soak --detector nanodet --model models/public/nanodet_m.onnx --blocks 3 --cycles 2 --report reports/nanodet-smoke.json

Usar la ruta real del archivo NanoDet verificado si difiere del ejemplo.
Para Windows usar el Python del entorno existente. Los informes requieren
directorio padre existente y filesystem con enlace duro, no se reemplazan.
Las pruebas ordinarias usan dobles y no cargan pesos ni descargan nada:

    python -m pytest -q tests/test_detector_soak.py

Tras un smoke correcto y ventana autorizada, repetir por detector y host
con 60 bloques de 20 ciclos (3600 forwards y 3600 limitaciones), luego
ampliar si la duración de pared observada no cubre el perfil acordado.
Máximo 1440 bloques, 120 ciclos por bloque y 100000 forwards. No lanzar
una campaña larga automáticamente ni suponer una hora física por 3600
timestamps. La función no impone timeout al forward nativo; la supervisión
externa del proceso y la interrupción siguen siendo necesarias.

## Informe y decisión

- Huellas de los tres inputs, identidad del modelo, versión y revisión local;
  los SHA de bloques resumen secuencias de detecciones, no imágenes.
- Primera tanda como referencia, sin eliminar calentamiento; las demás
  deben mantener el mismo hash dentro del proceso. Diferencias exactas
  se registran, no se redondean para ocultarlas. Comparación entre hosts
  requiere inputs, configuración y tolerancias predeclaradas; no se
  presupone identidad de floats entre backends.
- Contadores de forwards, limitaciones, retención y expulsión acumulada
  comprobados en cada bloque; detecciones totales por bloque. Tiempo CPU
  y pared incluyen llamada, cadencia y cálculo del hash; tiempo de
  inferencia se obtiene aparte de la sesión. No es energía ni latencia
  de alerta.
- Memoria antes/después de carga y por bloque mediante el preflight nativo:
  Windows working set actual/pico; macOS pico RSS de vida del proceso.
  Linux conserva el pico getrusage y añade RSS actual de smaps_rollup
  cuando está disponible. Si no, el valor actual sigue siendo nulo.
  El estado disponible puede significar solo pico. Los dos contadores
  Linux tienen distinto método e instante y no se exige orden entre ellos.
  Un pico estable no descarta fugas; el RSS actual tampoco las demuestra.
- Salida 0: determinismo intra-proceso y disponibilidad de medida.
  Salida 2 con informe: divergencia o memoria no disponible. Error de
  presupuesto, carga, forward, mutación o contabilidad: error y sin
  publicación completa; un destino existente se conserva.
- Los perfiles y límites son diagnósticos. No equivalen a O03 ni a R02.

## Contraste en Mac CPU del 20/12

[Plan previo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894941682)
y [contraste de salidas y archivo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7895403224).
M3 arm64, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0, CPU serial,
OpenCL desactivado. Revisión limpia `e785ebfd`, mismos adaptadores y
arnés que en `9c6141ae` de [#454](https://github.com/SantiagoMB7766/Sanvic/pull/454).
Comandos anteriores con `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`,
un proceso por modelo en secuencia. Primero 18 admisiones por modelo
correctas. Después `--blocks 60 --cycles 20 --retention 16`, conservando
el calentamiento. Límites externos respectivos de 180 y 2700 s.

| 60 bloques, entradas generadas | YOLOX-S | NanoDet FP32 |
|---|---:|---:|
| Pared de los bloques / CPU (s) | 707,310 / 703,523 | 113,048 / 112,637 |
| Inferencias/s | 5,090 | 31,845 |
| Media de inferencia / p95 de medias de bloque (ms) | 196,442 / 199,921 | 31,385 / 32,360 |
| Pico nativo de proceso (MiB) | 440,094 | 103,047 |
| Detecciones acumuladas | 2400 | 0 |
| Bloques idénticos al primero del proceso | 60/60 | 60/60 |
| Bloques con recuento idéntico a Linux y Windows | 60/60 | 60/60 |
| Bloques con SHA de salida idéntico a Linux y Windows | **0/60** | 60/60 |

Cada modelo admitió 3600 llamadas, limitó otras 3600, retuvo 16 resultados
y expulsó 3584. Ningún bloque superó 1,5 veces la mediana de pared del
modelo. En batería, sin aviso térmico. `getrusage` informa pico de vida.
Un observador externo por PID, nominalmente cada 250 ms, tomó 2774 y
442 muestras de RSS actual. Medianas de las primeras y últimas 40 muestras:
320,36→269,66 y 96,26→68,67 MiB. Incluyen arranque y salida. No descartan
fugas. Las salidas vacías de NanoDet no indican equivalencia de cobertura.
Los FPS aquí excluyen transporte, seguimiento y entrega.

SHA-256 de los informes privados completos:

- `yolox-s-60.json`: `75b7b34cb7c77aa088483b1afd82c7f66b54c3aff9b2df4f1c4979fbb395e390`
- `nanodet-60.json`: `74d2f56157f9ba4195f5bffc1645378fdeb6de9e6b50ed72079d67f52814efcb`

### Diferencia entre plataformas

**Actualización del 21/12:** [ciclo nativo ya cotejado](O03.md).
Se reproducen las huellas en ambas arquitecturas. El primer desacuerdo
medido es la salida FP32 de `forward`, con blob idéntico. La receta que
sigue documenta el diagnóstico inicial; no hace falta repetirla.

Se cotejaron los [originales Linux](#comparación-linux-del-1912) y
[Windows](#resultados-del-aorus-1912) por las huellas publicadas.
Coinciden los tres BGR, el export, el backend, los ajustes, la agenda y
las versiones de OpenCV y NumPy. Los hashes YOLOX-S son distintos aun con
el mismo número de detecciones. Los JSON históricos no guardan cada caja y
score; no se puede deducir la magnitud de la diferencia a partir de un hash.

Diagnóstico separado en el mismo Mac, `9c6141ae`, Python universal
3.15.0rc2, ruedas de las mismas versiones verificadas contra el lock,
una inferencia por dibujo en arm64 y x86_64 traducido. Los tres tensores
de entrada fueron idénticos entre esos dos procesos. Repetir la serialización
de un ciclo veinte veces reconstruyó el hash observado en los 60 bloques
del M3 nativo. La ejecución traducida produjo un tercer hash: no reproduce
la salida histórica de los equipos x86 ni valida esas plataformas.
No se redondeó ni se eligió una tolerancia posterior.

Para localizar los campos diferentes basta obtener **un ciclo nativo**
en cada entorno con permiso, sin repetir la campaña. En un proceso
dedicado desde la raíz con `SANVIC_TEST_MODEL` apuntando al ONNX aprobado:

```python
from dataclasses import asdict
from hashlib import sha256
import json
import os

import cv2
import numpy as np

from sanvic.detection import YoloXDetector
from sanvic.synthetic import stop_sign_frame

cv2.setNumThreads(0)
cv2.ocl.setUseOpenCL(False)
if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
    raise RuntimeError("Perfil CPU incorrecto")
detector = YoloXDetector(os.environ["SANVIC_TEST_MODEL"])
sign = stop_sign_frame()
cycle = bytearray()
for frame in (np.zeros_like(sign), sign, np.roll(sign, 64, axis=1)):
    frame.setflags(write=False)
    rows = [asdict(d) for d in detector.detect(frame)]
    cycle.extend(json.dumps(rows, sort_keys=True, allow_nan=False).encode() + b"\n")
print(sha256(cycle * 20).hexdigest())
print(cycle.decode(), end="")
```

Comparar los bytes reconstruidos solo si la primera línea coincide con
el `output_sha256` histórico del mismo perfil: Mac arm64
`d2533cb617f2110b0c1e667b5b021fe7a9746c9d41fc3f31480910e2330be4fe`,
Linux/Windows `61565e97ea185ad6e559699ad0bd1abce8393613d969068c10f0f6fb051f9484`.
Conservar los registros y cotejar clase, orden, score y coordenadas
sin convertir coincidencia de recuentos en igualdad de detecciones.

### Archivo sostenido en el M3

En `9c6141ae`, un único custodio de [archivo](ARCHIVE_COST.md) sin
reinicios, YOLOX-S, un lector aislado y un dominio, concesión y diario
vacío nuevos por entrega. Misma sesión autorizada de desarrollo, rotación
ABC/BCA/CAB hasta terminar la primera ronda con al menos 1800 s de
procesamiento, máximo 13 rondas y 2400 s de supervisor. Presupuestos
por archivo como en O01. [Plan previo y límites de deriva](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7895403224).
El reloj de cada archivo va desde la llamada a `run_local_archive`
hasta el acuse tras commit. No incluye la posterior retirada y drenaje,
que sí se comprobaron en todos los intentos.

| Indicador | Observado | Límite |
|---|---:|---:|
| Tiempo procesando / envolvente (s) | 1888,425 / 1891,191 | ≥1800 / ≤2400 |
| Mediana de las tres primeras → últimas tres rondas (s) | 148,626 → 146,830 (−1,21 %) | +25 % |
| Mediana RSS principal tras los primeros → últimos nueve archivos (MiB) | 318,64 → 320,33 (+1,69) | +64 |
| Pico RSS simultáneo observado (MiB) | 593,73 | 2048 |
| Núcleos medios por archivo, máximo | 1,093 | 2 |
| Desde fin de fuente al acuse, máximo (ms) | 40,46 | 2000 |
| Pared máxima A / B / C (s) | 67,347 / 25,781 / 58,723 | 113,8 / 41,8 / 99,0 |

13 rondas, **39 entregas y 7982 inferencias**, sin error ni omisión.
Contraste independiente de agenda, píxeles, testigos y cadena de 8021
recibos al reabrir las bases. Filas y cierres idénticos a O01, dominios
distintos y retirados. CPU conjunta 2048,110 s. Los 4,227 FPS observados
no miden una nueva optimización. Se muestreó cada ~25 ms en vez de los
~10 ms nominales de O01: 60 855 muestras y separación máxima 117,67 ms.
No comparar los picos como si fueran continuos. El RSS final del principal
osciló entre 303,30 y 377,95 MiB, con cuatro descriptores al enumerar
`/dev/fd` en cada cierre. En batería, presión libre mínima 36 % y sin
aviso térmico registrado.

Cumple el perfil sostenido local. Sigue pendiente **O03**: una sesión
repetida en este equipo no acredita estabilidad indefinida, persistencia
con diarios ya poblados ni portabilidad de lector, motor y publicación
del candidato completo en otra plataforma nativa.

## Pendientes independientes de T02

O03: reutilizar las campañas Linux/Windows 48417106094/48417288633
(12/12 casos por host con los pesos reales). Este arnés añade un
procedimiento de duración, huellas intra-proceso y memoria Windows,
pero no reemplaza la ejecución prolongada de un candidato identificado,
la validación física/portabilidad de los hosts objetivo ni el presupuesto
del flujo completo. Conservar evidencia de carga, versión, perfil,
duración y salida; repetir en condiciones comparables.

[R02 integrado para archivo Mac CPU](R02_WINDOWS.md#cierre-en-mac-cpu).
El arnés sintético no ejerce la autoridad de ese flujo. Conservar su
retirada y drenaje reales, sin simular revocación borrando el archivo.

No abrir TEST/V4/M2, ni cambiar criterios o defaults. El ensayo Linux del 19/12 se detalla más abajo.

## Sonda de RSS actual Linux (19/12)

16 pruebas focales locales, incluida lectura real de /proc/self/smaps_rollup.
En un proceso Python Linux sin modelos, RSS actual inicial 97.923.072 B,
114.708.480 B tras reservar y tocar 16 MiB, 97.927.168 B tras liberar;
el pico getrusage permaneció en 114.429.952 B tras liberar. Mediana de
50 lecturas combinadas: 290,596 microsegundos. Son medidas del proceso
local de prueba, no de inferencia ni una campaña de estabilidad. La lectura
es acotada a 16 KiB, rechaza unidades, duplicados y cifras inválidas;
si falla se conserva el informe nativo sin inventar memoria actual.
No se cambia el preflight compartido ni las claves del informe. No se
requieren dependencias nuevas. Ruff y suite integral pendientes de CI.

## Comparación Linux del 19/12

La campaña parte de `dc9771828390c4b902d08a689f5aa9206c8b3e74` limpio. Descarga explícita de los dos exports públicos fijados, con verificación de tamaño y SHA-256 antes de carga. Linux x86_64, Python 3.12.16, NumPy 2.5.5, OpenCV 4.14.0, CPU con un hilo OpenCV y OpenCL desactivado. Umbral 0,4 en ambos adaptadores. La misma cifra no implica calibración equivalente.

Primero se ejecutaron los dos ejemplos de 18 inferencias, ambos deterministas y con memoria disponible. Para el perfil ampliado se usaron los mismos comandos con `--blocks 60 --cycles 20 --retention 16`, archivo nuevo por ejecución, `OMP_NUM_THREADS=1` y `OPENBLAS_NUM_THREADS=1`. Procesos lanzados en paralelo con afinidad en CPU lógicas distintas (2 YOLOX-S, 6 NanoDet) y timeout externo de 2700 s. Hubo otras tareas en el equipo. Parte del recorrido de YOLOX-S transcurrió después de finalizar NanoDet. Una ejecución por modelo no mide variación entre arranques ni garantiza una tasa en equipos de destino.

### Resultados de 60 bloques de 20 ciclos

| Medida | YOLOX-S | NanoDet |
| --- | ---: | ---: |
| Tiempo de los bloques (s) | 1199,914 | 205,410 |
| CPU (s) | 1197,307 | 205,399 |
| Inferencias/s | 3,000 | 17,526 |
| Media por inferencia (ms) | 333,225 | 57,003 |
| p95 de medias de bloque (ms) | 350,866 | 61,570 |
| Pico de proceso (MiB) | 320,785 | 87,344 |
| Variación de mediana RSS (KiB) | -4468,000 | 128,000 |
| Detecciones acumuladas | 2400 | 0 |

Por proceso se admitieron 3600 inferencias y se limitaron otras 3600 entradas. Los 60 bloques coincidieron exactamente con el primero de su propio modelo. La sesión conservó 16 resultados y expulsó 3584. Se obtuvieron las 60 lecturas de RSS actual y pico en ambos procesos. No se puede descartar una fuga por estos datos.

NanoDet devolvió secuencias vacías en las tres entradas. La estabilidad de esas salidas no acredita detección. Los recuentos repiten los mismos dibujos, no son eventos independientes ni una estimación de precisión. Se conserva YOLOX-S por defecto. Falta validar el candidato y la duración en los equipos objetivo.

Informes originales en custodia, carpeta `O03-Linux-dc977182-20261219`. Se indican las huellas SHA-256 de los informes completos.

- `yolox-s-60.json` · `f8427676132c5e3869c4c21d26fe63260bc9ff60bfd78ab000ab7eee0126fc63`
- `nanodet-60.json` · `ae4d8424b9cf3c76692951591373d8ea1a765f97e219a1b751753f25c1a80b9f`

### Reproducir el análisis

El lector compartido rechaza claves repetidas, números no finitos y
documentos que no sean objetos JSON. El límite es 1 MiB por informe en la
ejecución pareada y 4 MiB en el cuaderno. Las muestras de memoria de antes
y después de la carga se verifican pero quedan fuera de las estadísticas
de los bloques. Al volver a ejecutar la celda de comparación se limpia
`summaries` antes de abrir los archivos.

El [cuaderno 05](../notebooks/05_detector_soak.ipynb) usa `tools.detector_soak_summary.compare_soaks`. Recibe informes locales v1 ya comprobados por el responsable. Contrasta los identificadores y huellas de export, la revisión declarada, los parámetros, la secuencia de entradas, el entorno registrado y la contabilidad. No autentica el equipo ni la procedencia. No guardar en Git las rutas privadas, los informes o las salidas del cuaderno.

- Inferencias/s divide los forwards por la suma de tiempos de bloque. No incluye carga, lectura de RSS entre bloques ni escritura del informe.
- La media de inferencia incluye calentamiento. El p95 es la observación 57 de las 60 medias ordenadas, no el percentil de 3600 latencias individuales.
- La variación de RSS resta la mediana de los diez primeros bloques a la de los diez últimos. Si el método cambia o faltan lecturas se deja sin estimar. Un pico y una muestra actual provienen de contadores distintos en Linux.
- La prueba de cambio en frío se ejecuta con las variables de ambos modelos de [NanoDet](NANODET.md) y `python -m pytest -q tests/test_detector_soak.py`. Entre las cargas YOLOX-S → NanoDet → YOLOX-S se rechaza un archivo incompatible sin publicar informe. Se comprueba que las referencias débiles a los adaptadores se extinguen, que la cola de tamaño uno expulsa cinco de seis resultados y que el hash de salida se recupera. No certifica liberación del asignador nativo ni revocación en caliente.

### Coste de huella de entrada

En una copia de trabajo separada del perfil base se sustituyó la copia de cada entrada contigua por una vista al calcular SHA-256, conservando el orden lógico para vistas con saltos. En un dibujo BGR de 640×640, mediana local de 11 tandas de 30 lecturas con un núcleo lógico, la huella pasó de 751 a 618 µs. Pico trazado por Python por lectura de 1.228.865 a 392 bytes. Estas cifras aíslan la huella, no la inferencia. Las dos ejecuciones breves de contraste conservaron exactamente entradas, salidas, recuentos y expulsiones. No se atribuye la velocidad del perfil largo a este cambio.

## Aorus y otros equipos con Windows

El [lanzador](../tools/detector_soak_pair.py) usa CPU, un hilo de OpenCV y entradas generadas. No abre la cámara, no lee los vídeos privados y no mide CUDA ni la RTX. Conecta el portátil a la corriente, conserva el mismo perfil de energía y evita otras tareas pesadas. Anota cualquier cambio de carga o temperatura que pueda explicar variaciones.

### Preparar una copia independiente

PowerShell con Git y Python 3.12 instalados. Estos comandos crean una carpeta nueva en el perfil del usuario y no cambian su copia habitual. Para repetir una revisión concreta, seleccionar su SHA con `git switch --detach` antes de instalar. No usar un ZIP del repositorio porque falta la información de Git.

```powershell
$destino = Join-Path $HOME ("Sanvic-O03-" + [guid]::NewGuid().ToString("N").Substring(0,8))
git clone https://github.com/SantiagoMB7766/Sanvic.git $destino
if ($LASTEXITCODE) { throw "No se pudo clonar Sanvic" }
Set-Location -LiteralPath $destino -ErrorAction Stop
py -3.12 -m venv .venv
if ($LASTEXITCODE) { throw "Revisa la instalación de Python 3.12" }
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
if ($LASTEXITCODE) { throw "No se instalaron las dependencias" }
.\.venv\Scripts\python.exe -m pip check
if ($LASTEXITCODE) { throw "Entorno incompatible" }
```

Desde la raíz se importan los módulos locales. No hace falta activar el entorno ni cambiar la política de ejecución de PowerShell.

### Medir

```powershell
.\.venv\Scripts\python.exe -m tools.detector_soak_pair --fetch-models --extended
```

- Sin `--fetch-models` se requieren ambos archivos locales. Con esa opción solo se descargan los exports públicos ausentes en `models/public`, unos 40 MB en total. El adaptador verifica los bytes que carga. Un archivo existente incorrecto detiene el ensayo sin sobrescribirlo.
- Sin `--extended` se ejecutan únicamente 18 inferencias por modelo. Con la opción se empieza por esas 18 y, si ambos perfiles breves son válidos, se realizan 3600 por modelo. Se ejecutan **en serie**, en procesos nuevos. El perfil Linux de referencia usó dos procesos simultáneos. No atribuir todas las diferencias al sistema operativo.
- Cada proceso tiene un límite de 180 segundos en la prueba breve y 45 minutos en la ampliada. Son límites operativos, no criterios de rendimiento. Un error o un cambio de revisión interrumpe el lote. No se publican resúmenes de parejas incompletas. Se conservan los informes anteriores. Las rutas se crean en una carpeta nueva de `reports` y requieren enlaces duros locales.
- Para un primer cotejo compartir solo `summary-60.json` de la carpeta que imprime el comando, o `summary-3.json` si solo se hizo la prueba breve. Incluye revisión, versiones, arquitectura y resultados. No incluye credenciales, vídeo, imágenes ni rutas personales. Conservar los JSON por modelo para verificación independiente. No hay envío automático.

El ensayo local de desarrollo con los dos exports en Linux verificó el recorrido breve y la publicación del resumen. La ejecución nativa del Aorus figura a continuación. Ni el lanzador ni una sola ejecución otorgan O03 o R02.

## Resultados del Aorus (19/12)

Seis informes recibidos del Aorus, revisión limpia declarada `2db81334b3ce591b5f779a3ff2d3758dcea3525b`. Windows AMD64, Python 3.12.10, NumPy 2.5.5, OpenCV 4.14.0 en CPU con un hilo y OpenCL desactivado. El nombre del equipo procede de la entrega. Los archivos no autentican el hardware. El lanzador #403 ejecuta los modelos en serie. No mide la GPU.

Ambos resúmenes se reprodujeron a partir de los cuatro informes originales. La prueba breve dio 12 y 0 detecciones en 18 inferencias por modelo. La ampliada dio los siguientes resultados, incluido el calentamiento.

| Medida | YOLOX-S | NanoDet |
| --- | ---: | ---: |
| Tiempo acumulado de bloques (s) | 1279,83 | 218,05 |
| CPU (s) | 1270,22 | 216,80 |
| Inferencias/s | 2,81 | 16,51 |
| Media por inferencia (ms) | 355,46 | 60,54 |
| Mediana de medias de bloque (ms) | 309,95 | 60,50 |
| p95 de medias de bloque (ms) | 555,11 | 61,44 |
| Mayor media de bloque (ms) | 1039,11 | 61,78 |
| Pico de memoria residente (MiB) | 299,57 | 70,36 |
| Detecciones repetidas | 2400 | 0 |

Por modelo, 3600 inferencias y 3600 entradas limitadas, 16 resultados retenidos y 3584 expulsados. Sesenta lecturas de memoria por proceso. Cambio de mediana del conjunto de trabajo entre las diez primeras y últimas muestras de −48 920 576 B y +542 720 B. No demuestra liberación efectiva ni ausencia de fugas.

Los tres hashes de entrada coinciden con Linux dc977182. En cada pareja del mismo modelo y presupuesto coinciden los hashes de salida, 126 de 126 bloques contando ambos perfiles y modelos. Son secuencias repetidas, no 126 escenas. NanoDet devuelve salidas vacías con estos dibujos. Tampoco se puede atribuir la diferencia de tiempo al sistema operativo, dadas las distintas máquinas, revisiones y ejecución concurrente en Linux.

### Dos periodos lentos

Ejecutar `python -m tools.detector_soak_review DIRECTORIO` sobre la carpeta privada con los seis JSON. Se cotejan ambos resúmenes y se agrupan medias de bloque superiores a 1,5 veces la mediana de cada proceso ampliado. Es un diagnóstico exploratorio elegido tras observar los datos. No modifica la admisión, elimina observaciones ni estima percentiles por fotograma.

En YOLOX-S, bloques 2–5 y 31–32 (base cero, inclusivos), de 37,05 a 219,23 s y de 684,04 a 777,31 s de tiempo acumulado de bloques. Esos seis bloques reúnen el 10 % de las inferencias y el 21,52 % del tiempo de inferencia. CPU/tiempo de bloque entre 0,974 y 0,991 en los seis. El coste en CPU también aumenta. Sin datos sincronizados de frecuencia, energía, temperatura o planificación no se conoce el motivo. NanoDet no presenta esos intervalos.

No repetir la campaña sin información adicional. Antes de medir de nuevo, fijar duración, presupuesto de latencia y condiciones de carga. Para discriminar causas, sincronizar frecuencia efectiva y estado de alimentación con los bloques en un ensayo controlado. Quedan la validación del candidato final y el flujo integral en los equipos objetivo. O03 sigue pendiente.

Custodia privada en `Continuidad-Santiago/O03-Aorus-Windows-2db81334-20261219`. SHA-256 cotejados con Drive.

- `nanodet-3.json` · `cad0a1326a7b3923ee1576429b4f1fd185a7b0ef7a25acf0f6daf4ec0520aa10`
- `nanodet-60.json` · `6ae1c3237b42e6aa3303831d67cf6f5035ac6c41b7ca1de26a14d340d87ab2a8`
- `summary-3.json` · `93bfdb7419f16428dc2380c04e620238dd3228a900883265b38d30978e8acae5`
- `summary-60.json` · `0b79bcc41d0c2e3eaf1ab9352ac9953c2e2d327c46d1a9eb31f400eb32d8a7df`
- `yolox-s-3.json` · `6908dca0c94870395da941d53267b3b0d21feaa71716240865c57d2db6b21537`
- `yolox-s-60.json` · `8182f06bf50a7115a244794dac6ac53261fd89a0a9d3f997a52b63b971c61d4f`

## Diagnóstico de reloj y contadores Windows (experimental)

`tools.detector_soak_trace` ejecuta el mismo YOLOX-S de CPU con un observador
opt-in de inicio/fin de cada bloque. Conserva el JSON v1 sin claves nuevas;
un segundo JSON de telemetría se vincula mediante SHA-256 del primero.
Los límites usan el mismo reloj monotónico que las colecciones PDH.
Los intervalos de contador solo se asignan si ambas colecciones quedan
dentro del bloque; se conserva cobertura de brackets sin doble conteo.
PDH en inglés evita depender del idioma de Windows. Registra porcentaje
de rendimiento, utilidad, frecuencia informada del sistema y alimentación
AC. La primera colección es referencia; los valores no disponibles son
nulos. No son frecuencia efectiva del hilo, temperatura, asignación P/E
ni energía. El tiempo CPU del hilo muestreador permite detectar parte del
coste añadido, no eliminar la perturbación. No cambia afinidad ni energía.

Primero, solo smoke en el entorno Aorus ya instalado, sin descargar:

```powershell
$dir = Join-Path "reports" ("trace-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
powercfg /getactivescheme
.\.venv\Scripts\python.exe -m tools.detector_soak_trace --model models/public/yolox_s.onnx --report "$dir/soak.json" --trace "$dir/trace.json" --blocks 3 --cycles 2 --period-ms 500
```

Si la copia anterior no está localizada, preparar otra desde Git en un único
bloque de PowerShell (no ejecutar líneas sueltas después de un error).
Desde el perfil de usuario, clonar la rama experimental, seleccionar el SHA
de adquisición aprobado en CI, crear el venv Python 3.12 e instalar el lock.
Para provisionar únicamente el YOLOX-S público ya aprobado, explícitamente:

    python -c "from pathlib import Path; from sanvic import detection; from tools.detector_soak_pair import _prepare; _prepare(Path('models/public/yolox_s.onnx'), 'yolox', detection, True)"

Usar el Python del venv desde la raíz Git y comprobar el código de salida
de cada proceso nativo. No es necesario ejecutar detector_soak_pair ni
descargar NanoDet. Una carpeta nueva conserva la copia anterior.

Revisión offline (sin cargar modelos ni repetir forwards):

    python -m tools.detector_soak_trace_review reports/trace-ID/soak.json reports/trace-ID/trace.json

El revisor verifica el SHA de los bytes, contabilidad del arnés, reloj y
cobertura recalculada, estados PDH y ausencia explícita de mediciones. Emite
medianas descriptivas y número de intervalos válidos por contador y bloque,
cobertura de brackets, latencia y cociente CPU/pared. La mediana no pondera
duración y el estado AC solo corresponde a observaciones puntuales. No
autentica hardware ni atribuye causas. Rechaza JSON duplicado, no finito,
incongruente o mayor de 8 MiB por archivo.

Salida 2 significa divergencia/memoria no disponible o cobertura/contadores
insuficientes (se exige al menos un intervalo válido de rendimiento por bloque); conservar ambos archivos cuando existan. Un error puede dejar
el informe base completo sin traza. Interrumpir externamente si el proceso
nativo no retorna. La prueba breve comprueba adquisición, no reproduce la
ralentización tardía. Antes de ampliar: fijar carga, energía, duración y
perfil de latencia; comparar con/sin instrumentación y repetir en procesos
nuevos. La campaña anterior no es control aleatorizado. Si hacen falta
temperatura o ubicación por núcleo, usar fuente de sensores validada y ETW
de planificación en otra fase; no identificar P/E por numeración.

Referencias: [PDH](https://learn.microsoft.com/en-us/windows/win32/perfctrs/using-the-pdh-functions-to-consume-counter-data),
[contadores WMI](https://learn.microsoft.com/en-us/windows/win32/wmisdk/monitoring-performance-data)
y [CPU sets](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_cpu_set_information).

### Aceleración candidata (sin instalación ni cambio de default)

Primera comparación: ONNX Runtime CPU FP32 y CUDA FP32 en entorno
experimental separado, mismo export verificado, pre/postprocesado y entradas,
perfil por operador y registro de proveedores efectivos/fallback. No basta
que CUDA aparezca como disponible. Comparar cajas, clase, score, orden,
cobertura y discrepancias al umbral antes de interpretar el coste.
Medir carga y calentamiento aparte, transferencia, forward, postproceso,
pared integral, CPU/RSS y VRAM; potencia/energía solo cuando haya sensor
válido. Alternar arranques independientes y conservar los resultados vacíos.
La licencia MIT de ORT no cubre automáticamente CUDA/cuDNN. Fijar versiones,
DLL, dependencias, avisos y términos de redistribución exactos antes de
instalar o proponer integración. [CUDA EP](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html).
TensorRT añade compatibilidad de runtime, compilación/caché y fallback;
evaluar después del baseline CUDA. [TensorRT EP](https://onnxruntime.ai/docs/execution-providers/TensorRT-ExecutionProvider.html).
OpenVINO CPU/Iris Xe (Apache 2.0 para el toolkit; revisar drivers y export)
es alternativa para despliegue sin NVIDIA, no garantía de aceleración.
[Requisitos OpenVINO](https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html).
Ningún ensayo GPU autoriza V4, M2, TEST ni cambios compartidos.


## Smoke PDH Aorus y campaña controlada (19/12)

#405 integrada: adquisición nativa en c9eb3796, informe y traza ligados por
SHA-256. 18 forwards/18 limitadas, 12 detecciones y 3/3 hashes de bloque
iguales, 16 retenidas/2 expulsadas. Media 309,571 ms; 3,2298 inf/s; pico
309,6875 MiB. Plan Equilibrado, 12 muestras AC; 3/3 contadores abiertos.
8 intervalos íntegros, cobertura de unión 73,3403% (53,98%, 86,11%, 80,67%
por bloque). Intervalo medio de muestreo 511,58 ms. El valor cero del
contador CPU del hilo muestreador no demuestra coste cero. Sin errores y
salida 0. No reproduce las ralentizaciones históricas. Cotejo independiente
de selección, unión, contabilidad y SHA; originales en custodia privada,
no publicados. [Evidencia #405](https://github.com/SantiagoMB7766/Sanvic/pull/405#issuecomment-7869192834).

El lanzador `tools.detector_soak_campaign` requiere Windows nativo, checkout
limpio, entorno ya instalado y el mismo YOLOX-S local verificado. Mantener
portátil conectado, mismo plan, sin otras tareas pesadas. No cambiar energía
ni afinidad. Primero ejecuta cuatro procesos nuevos en orden ABBA: control,
PDH, PDH, control; cada uno 3 bloques de 2 ciclos (18 forwards), 72 en total.
Valida hashes idénticos en los cuatro, contabilidad, revisión y entorno,
y GUID del plan antes/después de cada proceso. Las muestras AC solo cubren
los perfiles con PDH. Timeout externo 180 s por proceso. El resumen conserva
las cuatro medias, diferencia de medianas y orden; no es una prueba causal,
no hay aleatorización ni estimación de variabilidad poblacional.

    python -m tools.detector_soak_campaign

Con `--extended` solo después de superar la fase breve se ejecuta un
perfil nuevo de 60 bloques/20 ciclos con PDH a 500 ms, timeout 2700 s.
No se repite NanoDet ni el perfil largo sin instrumentar: el objetivo es
investigar las ventanas históricas 37–219 y 684–777 s, no demostrar que
volverán a ocurrir. El presupuesto 3600 forwards no garantiza cubrir
777 s reales; comprobar duración observada. Preservar todos los informes,
también si no hay anomalías; la campaña histórica no es control aleatorizado.
La primera fase informa del coste de instrumentación en arranques breves;
no garantiza igual coste durante toda la sesión. No fijar umbral de cierre
O03 con estos resultados, ni inferir temperatura o planificación P/E.

    python -m tools.detector_soak_campaign --extended

Los informes quedan en una carpeta nueva `reports/o03-pdh-*`; no se
sobrescriben los anteriores, ni se suben automáticamente. Se publican
resúmenes solo de fases completas. Si falla, conservar los parciales y el
mensaje, no reintentar a ciegas. Se necesita aprobación y validación del
perfil integral/candidato final antes de cerrar O03/R02.

## Aorus ABBA y cobertura por contador (19/12)

[#406](https://github.com/SantiagoMB7766/Sanvic/pull/406#issuecomment-7869998438),
fd3e16ab limpio según los cinco informes. ZIP y manifiesto de diez SHA-256
en custodia privada, cotejados con Drive. Recalculados ambos resúmenes y
los tres vínculos SHA-256 de traza. Coinciden los identificadores y ajustes
del modelo, las tres huellas de entrada, el entorno registrado y las 72
huellas de bloque frente al Windows histórico de igual longitud. La revisión
de los informes no autentica el equipo ni vuelve a medir el modelo.

| Proceso | Media ms | Mediana de medias ms | Rango de medias ms | inf/s | CPU s | Pico MiB |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 836,207 | 942,878 | 593,997–971,744 | 1,196 | 14,500 | 299,44 |
| B1 | 322,041 | 313,279 | 310,906–341,938 | 3,105 | 5,531 | 309,00 |
| B2 | 317,324 | 316,615 | 304,471–330,887 | 3,151 | 5,688 | 308,93 |
| A2 | 310,083 | 303,892 | 302,106–324,250 | 3,224 | 5,578 | 299,34 |
| Ampliada | 307,166 | 306,920 | 301,739–315,679 | 3,255 | 1098,469 | 310,30 |

Cada breve 18 forwards, 18 entradas limitadas, 12 detecciones, 16 retenidas
y 2 expulsadas. A1 lento en los tres bloques, CPU/pared 0,963. Espera sin
CPU por sí sola no explica el exceso. Sin PDH en A1 ni A2. B1 y B2 tienen
12 muestras AC y 8 intervalos cada uno, coberturas 69,78 % y 70,89 %.
Plan Equilibrado según el GUID del resumen y controles del lanzador. No hay
registro continuo del plan. Medianas A 573,145 y B 319,683 ms. El −44,22 %
depende del primer control y no mide el efecto de instrumentar.

Ampliada 3600 forwards, otras 3600 entradas limitadas, 2400 detecciones,
16 retenidas y 3584 expulsadas. 1105,955 s de bloques, CPU/pared 0,9932.
Mediana de RSS final menos inicial (10 bloques) −32,34 MiB. No descarta fugas.
Desviación poblacional 3,317 ms y p95 por rango más próximo 312,400 ms
entre 60 medias, sin percentiles individuales. Histórico 355,46 ms de media,
309,95 de mediana y 555,11 de p95 de medias. Ningún bloque supera 1,5 veces
la mediana nueva. Bloques que intersectan 37,05–219,23 s (2–11) y
684,04–777,31 s (37–42) en tiempo acumulado, máximos 315,679 y 310,122 ms.
No reaparecen episodios de esa magnitud a escala de bloque. No se descartan
picos breves ni se atribuye la diferencia a una optimización.

2179 muestras AC, tres altas correctas, salida 0, sin errores declarados.
Muestreador 0,609 s de CPU. Medianas de intervalos asignados 1897 MHz,
163,36 % de rendimiento y 10,37 % de utilidad. Correlaciones de Pearson
entre medianas por bloque y latencia media −0,183, −0,210 y +0,169.
No identifican temperatura, energía, frecuencia del hilo ni núcleo P/E.
2117 intervalos, cobertura conjunta de brackets 97,209 %. Falta rendimiento
en muestra 1328 del bloque 36 (base cero). Quedan 2116 válidos y 97,162 %
para ese contador. La herramienta siguiente valida los originales y calcula
la unión temporal por contador sin interpolar ni sumar dos veces los solapes.
Mantiene el formato anterior intacto.

    python -m tools.detector_counter_coverage RUTA/soak.json RUTA/trace.json

### Sonda ORT opcional

Solo laboratorio aislado con instalación ya revisada. Sin dependencia nueva.
Revisar antes las versiones exactas, procedencia, licencia MIT de ORT y
compatibilidad y términos de CUDA/cuDNN. No redistribuir binarios con esta
sonda. Ejecutar por separado en procesos nuevos desde la raíz.

    python -m tools.detector_ort_probe models/public/yolox_s.onnx
    python -m tools.detector_ort_probe models/public/yolox_s.onnx --cuda

Compara cada proveedor con OpenCV sobre los mismos bytes verificados,
tres imágenes generadas, tensor y decodificador. Conserva vacíos, diferencias
posicionales del prefijo común y recuentos completos. No empareja cajas ni
fija tolerancia. CUDA exige [TF32 desactivado](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html#use_tf32).
Desactiva el [fallback de ejecución](https://onnxruntime.ai/docs/api/python/api_summary.html),
comprueba proveedor de sesión y cuenta eventos Node terminados en
`_kernel_time` atribuidos por proveedor. Si falta evidencia del solicitado
o hay eventos de kernel sin atribuir, falla. Otros proveedores observados
dan salida 2 tras imprimir los resultados. El perfil temporal se elimina.
Salida 0 no garantiza paridad ni cobertura de operadores fuera del perfil.
Faltan ejecución nativa, distribución de diferencias, transferencias y
coste integral sin perfilado. No usar estos resultados para elegir backend.

### Medición por etapas en Aorus (19/12)

Desde un checkout Windows limpio del SHA revisado, usar
`./tools/aorus_ort.ps1 -Trace "$HOME/Sanvic-Trace" -Revision $sha`.
Por defecto no instala. Si falta ORT registra entorno y termina con error
explícito. Con `-Prepare` y sin ORT previo ni laboratorio existente crea
un venv en LocalAppData/Sanvic-ORT-122/env. Reutiliza en lectura los paquetes
de Sanvic-Trace mediante .pth. Conserva el venv y crea una carpeta nueva
de informes por ejecución. No sustituir paquetes de la aplicación.
Si el entorno previo es incompatible o queda una instalación parcial,
revisar el error antes de continuar.

El [wheel oficial](https://pypi.org/project/onnxruntime-gpu/1.22.0/#files)
para CPython 3.12 AMD64 pesa 214,9 MB. El script fija su SHA-256.
ORT tiene licencia MIT. Pip resuelve los requisitos Python restantes
solo con wheels y registra versiones relevantes. No es un lock completo.
No empaquetar ni redistribuir. No instala CUDA, cuDNN, drivers ni MSVC.
Para la compilación CUDA 12 se requiere cuDNN 9 y las DLL compatibles.
[Compatibilidad y precarga](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html).
La presencia en PATH es indicativa. La creación de sesión, sus opciones
y los eventos efectivos deciden si se observó CUDA. No inferir el runtime
instalado de la versión máxima que muestra el controlador.

CPU y CUDA se ejecutan en procesos consecutivos con timeout de 180 s.
Cada proceso compara las tres entradas, luego mide OpenCV y ORT en ese
orden. Un ciclo adicional de calentamiento y tres ciclos medidos por
adaptador, nueve observaciones útiles por combinación. Conserva las
diferencias iniciales, salidas ORT y SHA-256 del tensor de salida por
inferencia. El modo CUDA exige que la ruta con I/O Binding reproduzca el
tensor de la llamada ordinaria del mismo proveedor. Código 3 si cambia,
2 si hay mezcla de proveedores. Los resultados parciales quedan disponibles.
La estabilidad dentro de cada backend no acredita paridad entre backends.

Las marcas de pared son del host. En CUDA se mide creación del valor,
enlace y sincronización de entrada, ejecución y sincronización de salida,
y copia al host. Incluyen asignaciones y llamadas Python.
[API de I/O Binding](https://onnxruntime.ai/docs/api/python/api_summary.html).
Los campos de transferencia en CPU son nulos. El total incluye preparación,
backend y decodificación con NMS. Excluye huellas, generación de imágenes
y lectura de memoria. RSS y pico pertenecen al proceso con ambos modelos.
VRAM sin medir. Perfilado activo, orden fijo y muestra corta. No estimar
aceleración del producto ni confundir esta prueba con estabilidad integral.
## Resultados ORT del Aorus (19/12)

Revisión limpia declarada db4d0c0b. Cuatro originales y auditoría en Drive
privado, SHA-256 cotejados. Reproducir sin inferencia desde el entorno del proyecto
con `python -m tools.detector_ort_review DIRECTORIO`. El comando comprueba
los dos vínculos de status.json, modelo, revisión, entradas, proveedor,
orden, recuentos, estabilidad por entrada y contabilidad temporal. No autentica
el host ni reconstruye los tensores originales. Los datos no entran en Git.

| Proceso / adaptador | Media ms | Mediana ms | Desv. poblacional ms | inf/s en serie |
|---|---:|---:|---:|---:|
| CPU / OpenCV | 306,960 | 306,904 | 2,699 | 3,26 |
| CPU / ORT | 234,946 | 234,626 | 3,430 | 4,26 |
| CUDA / OpenCV | 300,685 | 298,200 | 6,343 | 3,33 |
| CUDA / ORT | 11,554 | 11,511 | 0,269 | 86,55 |

Nueve mediciones por fila después de tres calentamientos. ORT CUDA tardó
20,33 veces menos según el cociente de medias CPU/CUDA de ORT. Respecto a
OpenCV en el mismo proceso, cociente 26,02. Orden fijo, perfilado activo,
tres imágenes generadas, sin captura, colas ni seguimiento. No extrapolar
a vídeo, consumo energético, carga sostenida o selección de candidato.

En CUDA, medias en ms de preparación 2,057, enlace y subida 0,816,
ejecución sincronizada 7,111, vuelta 0,657 y decodificación 0,798.
La diferencia con el total incluye envoltura del backend. Los nueve
intervalos de CPU del proceso medidos alrededor de estas inferencias dan
cero, insuficientes para cuantificar uso de CPU. Picos de conjunto de
trabajo de proceso 476,84 MiB y 1200,62 MiB respectivamente, ambos con
OpenCV y ORT cargados. Sin medida de VRAM.

5265 eventos CPU y 3045 CUDA, sin otro proveedor observado en su respectivo
perfil. ORT GPU 1.22.0, runtime CUDA 12.9.79 y cuDNN 9.29.0.40 registrados.
La [tabla de compatibilidad](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)
sitúa esa compilación en CUDA 12.8 y cuDNN 9. Todas las búsquedas
históricas de DLL en PATH fueron negativas. No determinan qué bibliotecas
se precargaron. Ahora se distingue el fichero en PATH de la presencia por
nombre en el proceso Windows tras inferencia. No se divulgan rutas locales.
El nuevo diagnóstico de DLL aún requiere validación Windows.

Mismas entradas. Recuentos 0, 1, 1 y clase 11 en ambas detecciones. Sin
cambios de lado del umbral respecto a OpenCV. Diferencias máximas CPU/CUDA
ORT de 1,789×10⁻⁷ en score y 0,0000751 píxeles por coordenada. Cada ruta
mantuvo sus propias huellas en los doce pasos. Entre procesos coinciden
12/12 tensores OpenCV y 0/12 ORT. El máximo absoluto de tensor comunicado
frente a OpenCV fue 0,000186 en CPU y 0,000155 en CUDA (redondeo superior).
No se dispone de las matrices para calcular directamente la norma entre
ambos ORT. Sin tolerancias de aceptación nuevas ni equivalencia general.
Siguiente cuestión experimental: estabilidad de un candidato integral con
presupuesto previo, telemetría de memoria dedicada y tiempos sin perfilado.

## Flujo CUDA sin perfilado (19/12)

Desde checkout limpio y entorno experimental de #409, sin instalar paquetes:

    python -m tools.detector_cuda_flow MODELO INFORME --sha SHA

Usar una ruta de informe nueva fuera del checkout. CUDA 0, FP32 sin TF32,
sin fallback de sesión ni asignación permitida a CPU. Se exige el export
fijado y se reutilizan las dos asignaciones de entrada y salida con
[IOBinding](https://onnxruntime.ai/docs/api/python/api_summary.html).
Se conserva la copia al host del tensor de salida para el decodificador y
NMS comunes. Cinco posiciones de la escena moving se contrastan con OpenCV
y con la llamada ordinaria de CUDA antes de medir. Si cambia un umbral,
el orden de clases o el tensor entre rutas CUDA, conservar el informe parcial.
El control no fija tolerancia ni valida equivalencia general.

3000 imágenes generadas a 25 Hz en 120 s nominales, un solo consumidor,
sin descarte. Se fuerza muestreo 25/25 solo en este ensayo. Motor de movimiento,
anillo JPEG, episodios, sesión de 16 observaciones y evaluación contra las cajas
del generador. Se enlaza la única detección de clase 11 entre cuadros consecutivos
con IoU ≥ 0,5. Ausencia o ambigüedad rompe el enlace. Es un diagnóstico de
continuidad visual, sin identidad física, interfaz, cámara ni veredicto T01.

Los tiempos corresponden al host, incluido el coste de evaluación.
queue_wait mide retraso frente al calendario nominal, incluido el despertar
del hilo, sin cola de imágenes en memoria. response suma retraso y servicio.
late_frames cuenta respuestas superiores a 40 ms. Se conservan bloques de 250
servicios y percentiles por rango superior. Las muestras opcionales de
nvidia-smi cada segundo describen toda la GPU, no consumo exclusivo del proceso.
Los valores ausentes quedan nulos. No inferir energía total ni coste de producto.
Prueba nativa pendiente. Sin cambio de backend predeterminado.


## Resultado nativo CUDA del Aorus (19/12)

Base limpia `5561b07d21a0e86877f284345c2a8c150aa9c06b`, ORT 1.22.0,
export YOLOX-S fijado, cinco controles previos (cuatro hashes de imagen
distintos). 3000/3000 cuadros generados, 119.9832431 s de pared,
25.00349 cuadros/s con pacing, 102 respuestas >40 ms (3.4%); 3000 TP,
0 FP/FN a IoU 0.5 y score 0.4, 2999 enlaces, un fragmento, un episodio,
0 descartes y 16 observaciones retenidas. No identidad ni eficacia real.
No confundir throughput limitado por pacing con capacidad máxima.

| Etapa | Media ms | p95 ms | Máximo ms |
| --- | ---: | ---: | ---: |
| render | 3.369 | 6.367 | 12.813 |
| engine | 0.872 | 1.632 | 19.322 |
| prepare | 2.986 | 5.093 | 7.772 |
| upload | 0.922 | 1.686 | 7.784 |
| forward | 12.616 | 14.885 | 70.357 |
| download | 0.761 | 1.429 | 4.306 |
| decode | 1.021 | 2.325 | 4.849 |
| tracking/eval | 0.115 | 0.257 | 7.982 |
| service | 23.018 | 30.956 | 79.904 |
| queue_wait | 1.112 | 0.758 | 80.425 |
| response | 24.130 | 33.772 | 120.419 |

Los 12 bloques de 250 suman 3000; p95 de servicio más alto 35.966 ms
(bloque 6). Sin registros temporales individuales no atribuir cola o
picos a un factor, ni estimar p99 a partir de resúmenes. CPU/pared 0.52794
núcleos equivalentes. RSS inicial/final 836.594/842.379 MiB, pico
1099.156 MiB en ambos cortes; payload máximo JPEG 1482537 B.
120 muestras completas de dispositivo: VRAM 438–795 MiB, media 525.775;
potencia 15.59–26.63 W, media 17.549; utilización 0–79%, media 29.783%;
temperatura 47–49 C, media 47.533. No consumo del proceso, energía total,
estabilidad prolongada ni perfil de producto. Las cinco comparaciones
CUDA ordinaria/IOBinding coinciden bit a bit; OpenCV/CUDA 0 flips,
0/5 detecciones exactas, diferencia máxima de tensor 0.000262023,
score 1.193e-7, coordenadas 0.000110430 px. No tolerancia universal.
Original íntegro conservado privadamente en Continuidad-Santiago,
checksum remoto cotejado; no publicar identificadores privados.
No repetir este ensayo sin una hipótesis material nueva.

El candidato posterior reutiliza un tensor host FP32 para entrada 640x640,
con copia directa BGR a planos RGB y fallback al preparador común para otras
dimensiones. Preflight exige paridad exacta de entrada y mantiene el control
CUDA previo. No se toca el decodificador, NMS, seguimiento, sincronización
GPU o producción. La mejora de latencia/recursos en Aorus no está medida.

## Campaña CUDA prolongada optativa (19/12)

`--seconds` admite enteros de 1 a 1800; por defecto 120. Para una
ventana de 1800 s autorizada, se mantienen detector, motor, anillo,
sesión, evaluación y reloj global durante 45.000 cuadros. Las fuentes
se regeneran por tramos de hasta 120 s, múltiplos de la fase de 50 cuadros,
con comprobación del reloj y recuento por tramo; no son tomas independientes.
No se cambia el límite de los generadores compartidos ni la ejecución por defecto.

Los 11 vectores de tiempo usan enteros sin signo de 64 bits (3.960.000 B
de payload a 45.000 cuadros), sin retener imágenes ni objetos de detección
adicionales. La ordenación para percentiles usa memoria temporal aparte.
Por cada 250 cuadros se conserva huella SHA-256 de la secuencia exacta de
detecciones, tiempo transcurrido, muestra de memoria residente, y resúmenes
separados de servicio y respuesta. Un bloque parcial no participa en el
contraste de determinismo; menos de dos bloques completos devuelve null.
Divergencia exacta conserva el informe y produce salida no exitosa.

El hash forma parte de tracking_eval/servicio y la lectura de memoria se
hace tras el cierre temporal del bloque; su coste entra en pared y puede
afectar al siguiente retraso. Comparar únicamente mediciones con la misma
instrumentación, no atribuir la diferencia respecto al informe previo al
buffer host. RSS actual Linux se obtiene por la sonda existente; macOS
puede disponer solo de pico. GPU sigue siendo telemetría de dispositivo,
no atribución por proceso. No se garantiza timeout de llamada nativa ni
se define presupuesto de aceptación O03. Antes de ejecutar más de 120 s,
fijar ventana, alimentación, carga y presupuesto y conservar el informe.
Sin campaña nativa nueva, sin acreditación física ni cierre O03.

## Resultado CUDA prolongado Aorus (19/12)

PRE-S-O03-CUDA30-19, revisión limpia `49e1c3463213c1b66d6e4e8e0ccae8d36d7b6ef0`, ORT 1.22.0, YOLOX-S fijado. Original de 283.908 B en custodia privada Continuidad-Santiago, SHA-256 y tamaño verificados por lectura de metadatos de Drive. No divulgar identificadores privados. Cinco filas de paridad: 5/5 entradas y tensores CUDA exactos, 4 imágenes distintas, 0 cambios de umbral, orden de clases idéntico, 0/5 detecciones OpenCV/CUDA exactas; deltas máximos tensor 0,000262023, score 1,193e-7, caja 0,000110430 px. Siete DLL esperadas presentes. No equivalencia general.

45000/45000 cuadros, 1799,9777825 s de pared, 25,000309 fps con pacing, 45000 TP/0 FP/FN de la escena correlacionada, 44999 enlaces, un fragmento y episodio, 0 descartes/gaps, 16 retenidas/44984 expulsadas. 180/180 bloques completos y un único hash de salida. 1505 respuestas >40 ms (3,3444%); objetivo diagnóstico global p95 cumplido, no garantía de plazo por cuadro.

| Etapa | Media ms | p95 ms | Máximo ms |
| --- | ---: | ---: | ---: |
| render | 3,740 | 6,628 | 9,900 |
| engine | 0,913 | 1,432 | 7,819 |
| prepare | 0,901 | 1,415 | 4,825 |
| upload | 0,914 | 1,256 | 8,848 |
| forward | 13,227 | 15,129 | 77,665 |
| download | 0,754 | 1,177 | 5,664 |
| decode | 0,921 | 1,306 | 16,033 |
| tracking/eval | 0,130 | 0,195 | 2,665 |
| service | 21,654 | 26,747 | 88,460 |
| queue_wait | 1,046 | 0,785 | 94,138 |
| response | 22,700 | 27,990 | 134,130 |

Reconciliación: 180 bloques x250, medias ponderadas y máximos globales coinciden para servicio/respuesta. Mediana de p95 por bloque, primeros/últimos seis: respuesta 28,71035/27,3042 ms, servicio 26,86905/26,7348 ms. Cinco bloques p95 respuesta >40 ms (1, 78, 85, 104, 151), máximo de p95 76,8748 ms. No se conoce p99 ni recuento exacto de tardíos por bloque. CPU/pared 0,498843 núcleos equivalentes, anillo JPEG máximo 1482537 B, payload de tiempos 3960000 B.

Working set Windows: mediana primeros/últimos seis bloques 848,932/223,051 MiB; rango 218,242–850,078 MiB; pico de vida del proceso constante 1102,891 MiB. Caídas abruptas en bloques 31, 61 y 91, no prueba de liberación de asignaciones o ausencia de fugas: sin memoria comprometida ni datos de paginación. GPU: 1784 muestras completas (intervalo nominal 1 s, sin timestamps individuales), VRAM dispositivo 435–561 MiB, media 464,107; potencia 11,88–26,73 W, media 16,911; utilización 0–85%, media 33,486%; temperatura 45–51 C, media 47,021. No energía total ni memoria exclusiva de proceso. Sin confirmación instrumental de carga externa/AC. Comparación directa con prueba de 120 s no permite atribuir mejora causal al buffer por cambio de instrumentación y condiciones.

Auditor de solo lectura (no acredita procedencia ni modifica el informe):

    python -m tools.detector_cuda_audit INFORME_PRIVADO

Comprueba contabilidad, continuidad de rangos, reloj, hashes declarados, resumen ponderado/máximo y cotas de tardíos deducibles de p95/máximo. No reconstruye la traza, no estima p99 ni concede aceptación. No repetir el ensayo de 30 min ni el original. O03 gana evidencia de estabilidad sintética Windows CUDA, pero siguen pendientes producto/candidato final, portabilidad objetivo y validación física. T02/R02 no se cierran. TEST/V4/M2 intactos.

## Descomposición opcional de espera

El informe Aorus del 19/12 acota el p99 en (40, 98,9864] ms y el p99,9 en
[92,7437, 126,7201] ms. Entre 58 y 696 respuestas superaron 80 ms, y entre
13 y 156 superaron 120 ms. En 44 bloques el máximo de respuesta superó
80 ms sin que el máximo de servicio lo hiciera. [Cálculo por rangos](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7877671633).
Los resúmenes no recuperan el orden de los retrasos. No repetir la campaña.

En un futuro ensayo autorizado, la opción `--diagnose-wait` de
`tools.detector_cuda_flow` añade `flow.wait_diagnostic` a la ejecución
con cadencia. Por defecto el informe conserva su estructura. En cada cuadro
se separa la espera W=max(0,inicio−plazo de inicio) en la parte arrastrada
C=max(0,fin anterior−plazo de inicio), cero al empezar, y la adicional W−C.
La adicional incluye instrumentación, pausas, planificación y tiempo entre
iteraciones. No se atribuye a un proceso o dispositivo. Los inicios antes
del plazo se cuentan y no compensan los tardíos.

Cada respuesta >40 ms se cuenta una vez según la primera suma que supera
el plazo, en orden servicio, servicio+C y servicio+W. Se comprueban tanto
la suma de los tiempos de espera como la de los tres recuentos. Se conserva
la racha máxima a través de cambios de bloque, los recuentos >80 y >120 ms
y los rangos superiores p99 y p99,9 por techo sobre las respuestas completas.
Los contadores ocupan espacio constante. Una ordenación temporal adicional
tras el cronometraje usa O(n) memoria sin añadir vectores por cuadro al
informe. La instrumentación puede alterar la espera del cuadro siguiente.
Pruebas con reloj simulado, sin validación nativa del modo nuevo. Cuando aparece
`wait_diagnostic`, el [auditor](../tools/detector_cuda_audit.py) coteja
los totales de espera, el reparto de retrasos, la racha máxima posible y
los recuentos por encima de uno, dos y tres periodos con los bloques y
rangos. Para N muestras, el valor de orden k supera el umbral si hay más
de N−k valores que lo superan. Rangos iguales deben tener el mismo valor.
Los resúmenes no permiten reconstruir la secuencia ni autenticarla.
La ausencia del campo mantiene el tratamiento histórico y no acredita
que la espera se haya descompuesto. [Pruebas](../tests/test_detector_cuda_audit.py).
