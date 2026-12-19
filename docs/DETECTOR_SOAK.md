# Estabilidad repetida del adaptador neuronal (DEV, O03/R02)

Arnés opt-in: no descarga pesos, abre cámaras, usa vídeos privados,
envía alertas ni cambia el productor. Reutiliza los dos adaptadores
verificados y DetectionSession. Un proceso conserva un único detector
y una sesión, con tres entradas BGR generadas (negro, STOP, STOP
desplazado) y una cola acotada. Cada ciclo tiene tres forwards y tres
entradas intencionadamente limitadas por cadencia. El reloj de la
sesión es generado; no equivale a duración de pared ni tiempo real.

## Ejecución reproducible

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

## Pendientes independientes de T02

O03: reutilizar las campañas Linux/Windows 48417106094/48417288633
(12/12 casos por host con los pesos reales). Este arnés añade un
procedimiento de duración, huellas intra-proceso y memoria Windows,
pero no reemplaza la ejecución prolongada de un candidato identificado,
la validación física/portabilidad de los hosts objetivo ni el presupuesto
del flujo completo. Conservar evidencia de carga, versión, perfil,
duración y salida; repetir en condiciones comparables.

R02: la matriz de arranque anterior cubre retirada, corrupción,
selección incompatible, desactivación explícita y restauración.
Faltan actualización y revocación del proceso ya cargado según la
autoridad acordada, candidato final, degradación y piloto. No simular
revocación por borrar un archivo mientras la red conserva pesos ni
modificar el mecanismo de autoridad en este arnés.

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

El ensayo local de desarrollo con los dos exports en Linux verificó el recorrido breve y la publicación del resumen. Sigue pendiente una ejecución nativa en el Aorus. Ni el lanzador ni una sola ejecución otorgan O03 o R02.
