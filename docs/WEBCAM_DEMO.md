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

Windows, desde PowerShell en la carpeta Sanvic:

```powershell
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
no hace falta repetirla salvo que cambien las dependencias. Obtén el
modelo de forma explícita con los comandos y hash de [DETECTORES.md](DETECTORES.md)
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
no cambia los defaults de la CLI. El detector conserva el último resultado
visual 1,5 s y lo marca con edad. El contorno de hasta cuatro objetos es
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
Los lanzadores nuevos no lo modifican ni necesitan su caché.

Validación inicial: 13 pruebas unitarias aisladas del wrapper (Linux
CPython 3.13.5, sin lock); sintaxis Bash comprobada. No se ha probado aún
una cámara física, Windows CMD/PowerShell, interoperabilidad WSL real,
rendimiento neuronal ni una instalación completa de esta rama. No cerrar
O03 ni usar estas pruebas como evaluación representativa.
