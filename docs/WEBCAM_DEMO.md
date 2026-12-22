# Demo local de webcam (Windows, Ubuntu y WSL)

Esta es una herramienta de desarrollo de la IA, no la consola de producto.
Abre la webcam con el motor de este checkout, YOLOX-S por defecto, cajas con
clase/score y contornos aproximados opcionales por color (GrabCut). Pulsa Q
en la ventana para terminar. El límite por defecto es una hora.
La demo no graba, exporta ni descarga nada; el motor mantiene su búfer
JPEG acotado en memoria. Usar solo una cámara y espacio autorizados.

## Preparación única

Si todavía no tienes el repositorio, clónalo. Si ya lo tienes, actualízalo
sin descartar modificaciones locales. Para probar una rama no integrada,
usar un checkout separado. Los lanzadores requieren el entorno Python
3.12. La demo de contornos necesita el modelo local. El [seguimiento de una
etiqueta](#paso-visual-de-una-etiqueta) funciona sin pesos. No reutilices
una .venv creada para otro SO.

### Windows: preparación en una sola acción

Usa el checkout de Git que ya tienes; no descargues otro ZIP para actualizarlo.
Si solo dispones de un ZIP, extráelo completo antes de ejecutar el CMD.
No descargues ni ejecutes un archivo individual aislado del repositorio.
Desde el Explorador, abre `tools/webcam/Prepare-Webcam.cmd` con doble clic,
o ejecútalo desde PowerShell (en la raíz del repositorio):

```powershell
.\tools\webcam\Prepare-Webcam.cmd
```

El preparador localiza la raíz desde su propia ruta, comprueba los archivos,
crea o reutiliza el entorno Python 3.12, instala los locks, verifica el modelo
YOLOX-S y comprueba imports. Requiere red y permiso para escribir en esa carpeta.
No abre la cámara ni descarga nada al usar posteriormente Run-Webcam.cmd.
Si ya existe un modelo con hash incorrecto, se detiene sin sobrescribirlo.
El parámetro `--no-pause` sirve para ejecución no interactiva.

### Windows: preparación manual (alternativa)

Abre PowerShell **en la raíz del checkout que contiene** `requirements-dev.lock`
y `pyproject.toml`. Comprueba ambos antes de crear el entorno; si estás en
`C:\Users\TU_USUARIO`, usa `Set-Location` hacia la carpeta Sanvic real.

```powershell
if (!(Test-Path -LiteralPath requirements-dev.lock) -or !(Test-Path -LiteralPath pyproject.toml)) { throw 'Abre PowerShell en la raiz del repositorio Sanvic' }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e ".[test,quality,backend]"
```

Ubuntu nativo, con cámara accesible como /dev/video0 y sesión gráfica:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
```

La instalación necesita red. Si ya tienes un entorno de este checkout,
no hace falta repetirla salvo que cambien las dependencias. Si usaste la
preparación manual, obtén el modelo de forma explícita con los comandos y hash de [DETECTORES.md](DETECTORES.md)
o [NANODET.md](NANODET.md). La CLI vuelve a verificar tamaño y SHA-256
antes de cargar el modelo, aunque exista en la ruta indicada.

## Abrir la webcam

Windows PowerShell (sin cambiar la política de ejecución):

```powershell
.\tools\webcam\Run-Webcam.cmd
```

También puedes hacer doble clic en `tools/webcam/Run-Webcam.cmd`, o
ejecutar `.\tools\webcam\Run-Webcam.ps1` si la política local lo permite.
Alternativa sin script PowerShell:

```powershell
.\.venv\Scripts\python.exe tools/webcam/run_demo.py
```

Ubuntu con cámara Linux:

```bash
bash tools/webcam/run-webcam.sh
```

WSL2 sin /dev/video0 (frecuente): prepara **un checkout en Windows** y su
entorno Windows. Desde Ubuntu ejecuta el lanzador con la ruta montada
real de ese checkout (sustituye el ejemplo por tu ruta):

```bash
bash tools/webcam/run-webcam.sh --windows-repo /mnt/c/Users/TU_USUARIO/Sanvic
```

El último modo invoca el Python nativo Windows y abre una ventana Windows;
no instala USB/IP ni simula un dispositivo Linux. Requiere interoperabilidad
WSL habilitada, permisos de cámara en Windows y el checkout Windows
actualizado con estos scripts. No se comparte la venv Linux con Windows.
Para rutas con espacios, entrecomilla la ruta; el modelo opcional debe ser
relativo al checkout Windows o una ruta Windows, no una ruta absoluta Linux.

## Opciones de la demo

| Opción | Uso |
| --- | --- |
| `--seconds 60` | Límite de tiempo, entre 1 y 3600 segundos. |
| `--fps 3` | Máximo de inferencias neuronales por segundo, entre 0,1 y 5. No garantiza ese ritmo. |
| `--boxes` | Solo cajas; evita GrabCut y permite comparar coste gráfico. |
| `--fast` | Perfil rápido de 64 px y dos contornos. |
| `--detail` | Contornos estándar a 96 px y hasta cuatro objetos (más coste). |
| `--threads 2` | Alternativa de dos hilos OpenCV (opciones 1, 2, 4); medir en tu equipo. |
| `--detector nanodet` | Modelo ligero opt-in, requiere nanodet_m.onnx local. |
| `--model "models/public/yolox_s.onnx"` | Ruta local aprobada alternativa, no cualquier export ONNX. |
| `--help` | Muestra opciones sin abrir cámara. |

Ejemplo en Windows:

```powershell
.\tools\webcam\Run-Webcam.cmd --seconds 60 --fps 3
```

Ejemplo desde WSL con la cámara Windows:

```bash
bash tools/webcam/run-webcam.sh --windows-repo "/mnt/c/Users/TU_USUARIO/Sanvic" --seconds 60 --boxes
```

La demo solicita un hilo OpenCV y usa 1 FPS neuronal máximo por defecto;
no cambia los defaults de la CLI. El perfil equilibrado prioriza personas
(96 px) y otros objetos (64 px), con hasta dos intentos por inferencia;
el resto conserva cajas. `--fast` usa 64 px y dos objetos; `--detail` usa
96 px y cuatro objetos. Los perfiles no alteran detecciones, scores ni la
cadencia; pueden variar la calidad visual de los polígonos. El detector
conserva el último resultado visual 1,5 s y lo marca con edad. El contorno es
una aproximación de primer plano; puede quedar desplazado, fallar o
volver a una caja. No es una máscara neuronal, un seguimiento de identidad,
una probabilidad calibrada ni detección de incidentes.

## Comprobar y medir

Al terminar correctamente, la CLI imprime un informe JSON con CPU, tiempo,
RSS donde está disponible, inferencias y otros contadores. Comparar solo
entradas y hardware equivalentes con repeticiones; la webcam en directo
es una prueba de uso, no una evaluación controlada de precisión/energía.
No publicar imágenes ni datos personales. Si la cámara está ocupada,
cierra otras aplicaciones; si Windows bloquea la cámara, revisa sus
permisos. Si falla el modelo, comprobar el hash de la guía, no cambiar
el código para admitir pesos desconocidos.

El ZIP histórico `build_webcam_bundle.py` y `Probar-Sanvic.cmd` siguen
siendo un artefacto separado de cajas, basado en una instalación anterior.
No ejecutar Probar-Sanvic.cmd directamente desde el árbol Git: requiere la
carpeta `runtime/` generada por el empaquetador. Los lanzadores nuevos no
necesitan su caché. Para una instalación actual usa Prepare-Webcam.cmd y
Run-Webcam.cmd.

Prueba física inicial (Santiago, Windows): imagen y silueta visibles, lag
percibido; sin medición controlada. Para comparar, ejecutar tres veces la
misma duración y escena con `--fps 1`, `--fps 1 --fast`,
`--fps 1 --detail` y `--fps 1 --boxes`; conservar FPS de entrada y tiempo máximo por frame del
JSON, sin publicar imágenes. El detector y la presentación siguen siendo
síncronos; reducir el coste del contorno no garantiza eliminar los tirones.

Validación inicial: 13 pruebas unitarias aisladas del wrapper (Linux
CPython 3.13.5, sin lock); sintaxis Bash comprobada. Esa evidencia histórica no incluía
cámara física ni instalación completa. La instalación Windows se verificó
posteriormente en el run 48163683915 (13 pruebas y smoke neuronal sintético).
El perfil rápido posterior pasó 148 pruebas focales en Windows y se midió
su coste visual en [EXPERIMENTO_033.md](EXPERIMENTO_033.md).
[#149](https://github.com/SantiagoMB7766/Sanvic/issues/149) se cerró
administrativamente durante la pausa solicitada por Santiago; nueva prueba
física de fluidez y WSL real pendientes. Reabrir al retomar validación o
si persisten tirones. No cerrar O03 ni usar estas pruebas como evaluación
representativa.

La segunda prueba física del perfil rápido mostró menos lag y pérdida de
siluetas. El perfil equilibrado posterior pasó 154 pruebas focales Windows
y dos ensayos sintéticos ([EXPERIMENTO_034.md](EXPERIMENTO_034.md)).
Falta repetir la prueba física con el perfil equilibrado. No se acredita
fluidez real ni se completa O03.


## Retest físico Windows — 10 de diciembre de 2026 (evidencia parcial O03)

Informe privado voluntario de una ejecución interactiva, revisado localmente; se conservan aquí exclusivamente estadísticas técnicas agregadas, sin detecciones individuales, identificadores privados, coordenadas, escenas ni archivo original. Python 3.12.10, NumPy 2.5.5, OpenCV 4.14.0, Windows AMD64, MSMF, OpenCL desactivado; YOLOX-S de hash aprobado en el registro, 640×480 de entrada observada, 640×640 neuronal, score 0,4/NMS 0,5, un hilo y máximo 1 inferencia/s. El perfil balanced y límite 900 s corresponden al comando de prueba facilitado; el informe no identifica por sí mismo el commit exacto ni el perfil visual. No se verificó independientemente el hardware concreto ni la duración programada.

| Métrica agregada | Resultado |
| --- | ---: |
| Tiempo de pared | 130,3076 s |
| Tiempo CPU del proceso | 60,4219 s |
| Frames decodificados/procesados | 2748/2748 |
| Throughput entrada | 21,09 fps (no tasa real de refresco ni fps nominal de cámara) |
| Seleccionados / inferidos / limitados por cadencia | 741 / 119 / 622 |
| Frecuencia neuronal efectiva sobre pared | 0,9132/s |
| Inferencia total / media / máxima | 39,6854 s / 333,49 ms / 392,95 ms |
| Lectura acumulada / máxima | 45,7824 s / 410,30 ms |
| Procesamiento medio / máximo por frame | 29,46 ms / 414,83 ms |
| Pico payload del búfer / límite | 665700 / 8388608 bytes |
| Descartes del búfer / reinicios por huecos del motor | 0 / 0 |
| Pico memoria rastreada Python | 10401587 bytes; RSS no disponible |
| Motivo de término de captura | consumer_stopped |

Conciliación: 741 = 119 + 622; 119 = 64 observaciones retenidas + 55 desalojadas por capacidad, no pérdidas de inferencia. La suma de lectura y procesamiento aproximado (2748 × media) es 126,746 s; la inferencia está incluida en procesamiento, no sumar dos veces. La inferencia supone 30,46% de tiempo de pared y la lectura 35,13%; CPU/pared = 0,464 núcleos equivalentes en promedio, no porcentaje de uso de todos los núcleos ni energía. Las 63 separaciones entre inferencias retenidas tienen mediana 1,062 s, p95 descriptivo 1,110 s y máximo 1,375 s; no equivalen a huecos de captura, precisión temporal o latencia extremo a extremo. 

El operador observó tirones al moverse y confusiones puntuales de clases. El bucle CLI síncrono ejecuta inferencia antes de `imshow/waitKey`; 333 ms medios de inferencia y lecturas de hasta 410 ms son candidatos a explicar pausas. No se dispone de tiempos separados de contorno/presentación ni de imágenes/verdad de referencia para asignar la causa exacta o medir precisión/recall. Las cajas retenidas son históricas, no seguimiento continuo. Clases fuera del vocabulario COCO no se corrigen por cambiar el umbral. No ajustar score ni sustituir modelo con esta sesión.

Siguiente comprobación, solo cuando se autorice y haya disponibilidad: repetir el ensayo de duración completa con la misma escena no personal, cámara, versión y pesos; comparar 1 y 2 hilos y, por separado, perfil balanced frente a solo cajas, con orden alternado y repeticiones. Registrar duración alcanzada, terminación, latencia, cadencia, CPU y RSS si se dispone de medición independiente. El experimento 043 ya ofrece evidencia sintética para 2 hilos; no extrapolarla al equipo físico. No cambiar defaults ni activar concurrencia R3. Este retest breve acredita ejecución física y evidencia parcial O03, no estabilidad prolongada, portabilidad de todas las plataformas, evaluación representativa o piloto. 

## Paso visual de una etiqueta

Con la cámara fija en un espacio autorizado, abre **`tools/webcam/Seguir-Etiqueta.cmd`**
con doble clic en Windows. Usa el entorno `.venv` del repositorio con NumPy
y OpenCV de escritorio. No hace falta activar el entorno ni instalar pesos.
En un entorno activado también puedes ejecutar `python -m tools.visual_live`.

Desde PowerShell, en la raíz del repositorio, puedes elegir otra cámara o
desactivar el espejo. Este ejemplo selecciona la segunda cámara.

```powershell
.\tools\webcam\Run-Webcam.cmd etiqueta --camera 1 --no-mirror
```

Para comprobar también la botella, usa el modelo YOLOX-S aprobado. Si falta,
`Prepare-Webcam.cmd` requiere Python 3.12 y red para preparar el entorno y
descargar el modelo. Los comandos de ejecución no descargan nada.
`--check-model` comprueba tamaño y SHA-256 y prueba un fondo negro y una
señal STOP generada sin abrir la cámara. No mide calidad de detección.

```powershell
.\tools\webcam\Run-Webcam.cmd etiqueta --check-model
if ($LASTEXITCODE -ne 0) { throw "YOLOX-S no verificado" }
.\tools\webcam\Run-Webcam.cmd etiqueta --botella
```

1. Elige la vista antes de empezar. La imagen se muestra en espejo. M alterna
   con la vista directa, también disponible con `--no-mirror`. La dirección se
   expresa según la pantalla. L cambia el lado inicial. M y L reinician el intento.
2. Haz clic sobre texto contrastado a un lado de la línea. Mantén la etiqueta
   quieta hasta ver el recuadro verde. Un clic válido toma un parche de 44 × 44
   en la siguiente imagen y reinicia el contador. Evita los bordes y la línea.
   También puedes centrar el texto en el cuadrado amarillo y pulsar espacio.
   Con YOLOX-S, mantén una única botella completa en la imagen.
3. Pasa el recuadro entero al otro lado de la línea azul y regresa sin pulsar
   nada. El contador visual debería pasar de cero a uno y después a dos.
   Tocar la línea o quedarse a un lado no debe sumar pasos.
4. Tapa la etiqueta un segundo y destápala a un lado de la línea. Espera al
   contorno verde. El contador debe conservar su valor incluso si has cambiado
   de lado mientras estaba oculta. Un nuevo paso visible sí suma.
5. R borra el intento, espacio elige una etiqueta nueva y Q cierra.
   Usa `--camera 1` para la segunda cámara.

La vista se limita a 640 × 480 y cinco minutos. Cada intento admite 600
lecturas en total. Una pérdida o un hueco de lectura superior a 80 ms rompe el
tramo. La vista busca la plantilla inicial durante un máximo de cinco segundos
desde la última observación válida, dentro del límite del intento. La vista
previa busca la etiqueta entre 31 y 57 píxeles de lado. Si al destaparla
la has acercado o alejado, mantenla visible a un lado de la línea hasta
que aparezca el contorno verde.

Si el cuadro es completamente uniforme en gris, se omite el barrido y se
espera al siguiente sin reiniciar el plazo de búsqueda.

La búsqueda recorre toda la imagen a resolución nativa en cinco tamaños
(31, 37, 44, 51 y 57 píxeles). Para los 22 tamaños intermedios busca en una
copia suavizada a un tercio de ancho y alto. Por tamaño propone hasta dos
zonas y comprueba hasta 7 × 7 posiciones por zona en la imagen original.
Solo las puntuaciones a resolución nativa deciden la coincidencia.
La búsqueda reducida puede pasar por alto una copia, especialmente con
varios distractores. Durante el seguimiento normal no se hace este barrido.

A partir de 230 400 píxeles (por ejemplo, 640 × 360), dos hilos calculan
los cinco mapas completos mientras el hilo principal busca las zonas
intermedias. Se comparan en el mismo orden y se termina el cuadro antes de
pasar al siguiente. Esto puede reducir la espera a costa de más CPU. En
imágenes menores el cálculo sigue en serie.

Para elegir los puntos de seguimiento, la vista previa calcula las esquinas
en una franja que incluye la etiqueta y hasta tres filas extra por lado.
Conserva el ancho de la imagen para mantener el orden en texturas repetidas.
La comprobación de copias sigue cubriendo toda la imagen.

### Contraste local de recuperación (candidato #489)

En la rama candidata, comparar el reparto anterior de dos trabajadores con
el método `_recover` de esa rama, sin abrir cámara ni cargar modelos:

```sh
python -m tools.preview_recovery_bench --size 640x480 --size 640x360 --size 240x160 --samples 54 --seed 1722
python -m tools.preview_recovery_bench --size 640x480 --samples 54 --seed 8722
```

La salida JSON conserva cada pareja, el orden AB/BA, tamaños, presencia de
copia, p50 y p95 de pared y CPU y recuento estrictamente superior a 80 ms.
La semilla se admite antes de medir; se calientan ambos caminos y se exige
igualdad exacta de polígono, puntuación y separación, sin mutar el cuadro.
No se mide captura, flujo óptico, inicialización, cámara ni inferencia. Las
pruebas no fijan umbrales de tiempo dependientes del host. No activar los
tres trabajadores por estos resultados aislados: repetir en un destino
representativo, con carga comparable y más de una semilla.

La recuperación exige tres observaciones consecutivas. En las dos siguientes
a la primera coincidencia, el mejor candidato debe seguir dentro del contorno
seguido por flujo óptico y distinguirse de las demás posiciones, incluso si
aparece otra copia a distinta escala. Si falla el contraste, la confirmación
vuelve a empezar. El recuadro debe quedar entero a un lado de la línea antes
de reanudar el seguimiento. La primera posición confirmada inicia otro tramo.
La búsqueda añade coste durante la pérdida y la confirmación. El archivo
mantiene su banco de tres escalas y su ejecución en paralelo opcional.
No se unen extremos de YOLOX-S ni se infieren pasos durante el hueco.
Si no reaparece, pulsa espacio de nuevo. El parecido no garantiza identidad
física. Una etiqueta idéntica puede confundirse con la original y un giro o
un gran cambio de tamaño pueden impedir recuperarla.

El margen visual es de dos píxeles y el intervalo de paso admite hasta dos segundos. Son
tiempos de lectura del equipo. No se estiman milímetros ni tiempos del sensor.

Con modelo, un trabajador comprueba si una única botella contiene la marca
en los dos fotogramas del intervalo mostrado. Se usa el último fotograma
con la marca entera en el lado de origen y el primero con la marca entera
en el opuesto. Si la mantienes quieta antes de cruzar, se descarta la imagen
antigua. Solo se mantienen en RAM los extremos necesarios para la comprobación
y el seguimiento. Si llega otro paso durante la inferencia, se indica que ha
quedado sin verificar. La salida espera a que termine el trabajo en curso.
Si reinicias el intento o llega otro paso con el detector ocupado, la
inferencia en curso puede terminar. Si aún queda por comprobar el segundo
extremo de la pareja descartada, se omite. No se encolan pasos.

El contador es visual, incluso cuando YOLOX-S no confirma la botella.
No se graba, exporta ni transmite vídeo. La comprobación de dos cuadros no
demuestra identidad continua, apoyo o cruce físico. Este modo es independiente
de Studio y de la demo general de contornos.

### Retirada local del detector durante la prueba

Con `--model`, pulsa **D** mientras sigues la etiqueta. Se bloquean las
comprobaciones nuevas y se descarta cualquier respuesta en curso. El recuadro
y el contador visual siguen activos. Si una llamada nativa ya está en marcha,
se espera a que vuelva sin publicar su resultado. No hay terminación forzada.
El modo «Solo etiqueta» tampoco reutiliza la imagen del tramo anterior.

Pulsa **V** para cargar de nuevo el modelo de la misma ruta. Si aún se está
retirando, espera y vuelve a pulsar V. Se reinicia el intento porque la carga
puede introducir un hueco. Se exigen de nuevo tamaño, SHA-256 y ambos controles
de inferencia. Si falla, continúa el modo visual. Al volver a «YOLOX-S listo» pulsa
espacio para iniciar otro intento. Un error de inferencia también desactiva
el detector.

Para comprobar retirada y recarga con el YOLOX-S local sin abrir la cámara,
desde la raíz en PowerShell, usa el modelo previamente verificado.

```powershell
$env:SANVIC_TEST_MODEL = (Resolve-Path .\models\public\yolox_s.onnx -ErrorAction Stop).Path
.\.venv\Scripts\python.exe -m pytest -q tests/test_visual_live.py
```

Esto cubre una retirada solicitada dentro de la demo. No revoca permisos de
otros procesos ni certifica liberación de memoria nativa o actualización del
servicio de producción. R02 permanece pendiente.


### Probar en macOS sin modelo

En un checkout actualizado, con Python 3.12 y permiso de cámara para la
terminal, ejecuta desde la raíz en un entorno separado.

```bash
python3.12 -m venv "$HOME/.venvs/sanvic-webcam"
"$HOME/.venvs/sanvic-webcam/bin/python" -m pip install --only-binary=:all: 'numpy>=1.26,<3' 'opencv-python>=4.8,<5'
"$HOME/.venvs/sanvic-webcam/bin/python" -m tools.visual_live
```

Solo la instalación requiere red. Usa una etiqueta propia sin información
personal. No se necesita un modelo para seleccionar, seguir o recuperar la
marca. El [ensayo R02](R02_WINDOWS.md#ensayo-local-con-yolox-s) es opcional.
