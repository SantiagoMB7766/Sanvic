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
3.12 y el modelo local; no reutilices una .venv creada para otro SO.

### Windows: preparación en una sola acción

Descarga el ZIP **completo** del checkout que quieras probar y extráelo.
No abras el CMD desde el ZIP ni descargues solo el archivo individual de GitHub.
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

Abre PowerShell **en la carpeta extraída que contiene** `requirements-dev.lock`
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
