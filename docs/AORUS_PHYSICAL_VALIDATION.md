# Preparación de la validación en Aorus / Windows 11

Host elegido por Santiago el 11/12/2026. La preparación puede ejecutarse
sin nueva escena: no abre cámara, archivos de vídeo, modelos, API ni consola.
No descarga datos ni sustituye las validaciones acreditadas.

## Comprobación sintética disponible (referencia histórica)

Desde un checkout actualizado de Sanvic con Python de Windows de 64 bits y
el entorno existente, abre PowerShell en la carpeta del proyecto:

```powershell
git status --short
git rev-parse HEAD
.\.venv\Scripts\python.exe -m tools.physical_host_preflight
```

Para conservar un único informe pequeño, fuera del repositorio:

```powershell
$report = Join-Path $env:TEMP ("Sanvic-Aorus-preflight-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".json")
.\.venv\Scripts\python.exe -m tools.physical_host_preflight --report "$report"
$LASTEXITCODE
```

El destino debe ser nuevo y soportar enlaces duros; se reutiliza el escritor
exclusivo de Sanvic. Un error no reemplaza otro informe ni publica un JSON
parcial. No instalar otro modelo, copiar vídeos o repetir la webcam para
esta comprobación. Si falta `.venv`, seguir la instalación Windows del
[README](../README.md#instalación-y-prueba-básica), conservando el lock.

El comando registra SHA local, cambios rastreados/archivos sin seguimiento,
versiones y cinco controles sobre matrices generadas: A cruce, B movimiento
sin cruce, C ausencia de evidencia después del candidato, N ajuste nominal
sin calibración acreditada, F fallo de fuente después del candidato. A debe
tener un candidato offline; B/C/N/F, ninguno. Todos deben liberar su fuente.
Los tiempos de vídeo son un fixture generado para ejercitar la interfaz,
no PTS observados del equipo. No se publica ni envía ningún evento.

Salida `0`: controles aprobados, memoria disponible y procedencia local sin
cambios detectados. Salida `2`: comprobar el diagnóstico —por ejemplo Git
ausente, árbol modificado, API de memoria no disponible o fallo funcional—.
Un informe sintético puede guardarse con salida `2`, para conservar ese
diagnóstico. Ninguna de las dos salidas acredita el presupuesto físico.
La comprobación Git excluye archivos ignorados; no autentica el checkout.

## Memoria y alcance de las medidas

La herramienta aislada usa `K32GetProcessMemoryInfo` del proceso actual en
Windows; `WorkingSetSize` y `PeakWorkingSetSize` están en bytes. El pico es
de la vida del proceso, incluidos imports, no una diferencia entre dos
snapshots ni el máximo de una muestra periódica. No es memoria privada o
commit, payload de frames ni `tracemalloc`. Referencias oficiales:
[función](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo)
y [estructura](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters).
Las llamadas solo usan el pseudo-handle del proceso propio, sin permisos
elevados ni inspección de otros procesos. Fallo nativo → valores `null` y
estado explícito; nunca cero fingido o sustitución por otra magnitud.

Linux/macOS conservan `getrusage` para el ensayo de desarrollo y quedan
etiquetados con otro método. `sanvic/resources.py` y los informes existentes
no cambian. Tiempo CPU y pared describen únicamente los cinco controles
sintéticos; energía queda `null`. El JSON no contiene rutas, medios,
coordenadas de la escena, nombre del equipo, usuario o detecciones reales.

La ejecución nativa del preflight en el Aorus quedó **acreditada el
11/12/2026** mediante el informe entregado por Santiago: SHA declarado
`c02a494`, árbol local limpio, Windows 11 AMD64, Python 3.12.10, cinco
controles aprobados y fuentes cerradas. `win32_working_set` disponible,
residente/pico posterior 42.520.576 B (40,55 MiB), pared 6.268.300 ns,
CPU 0 ns reportado (no estimación válida del coste real), energía null.
No se publicó el informe privado. No repetir el preflight por rutina:
no acredita vídeo, productor completo ni presupuesto físico. Se mantiene
la prueba focal nativa para futuras regresiones de código/entorno, omitida
fuera de Windows; no se solicita ejecutarla otra vez ahora:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_physical_host_preflight.py
```

## Conexión matemática preparada (sin ejecución)

[#245](https://github.com/SantiagoMB7766/Sanvic/pull/245) y
[#246](https://github.com/SantiagoMB7766/Sanvic/pull/246) están integradas
en `691f8e8` y `5801e49`. La [calibración condicional](OFFLINE_STRIP_CALIBRATION.md)
produce los parámetros de `PlaneProjection`; falta justificar las cotas
externas, la huella y la continuidad. No pasar `calibration_verified=True`
solo porque el cálculo devuelve un resultado. La propuesta de medición
integral DEC-S-PRODUCER-MEASURE r1 recibió conformidad técnica de Miguel
([memoria viva, revisión de cierre](https://github.com/SantiagoMB7766/Sanvic/blob/0e6a1f55470af0526c3ee0b4bd3f338f5703650e/READ_BEFORE_WRITE.md)); solo el diseño de medición, no la escena ni la activación.
No modifica los límites de esta guía.

## Portabilidad matemática acreditada

El 11/12/2026 Santiago aportó la salida PowerShell sobre `311e04ce58cfdea932bf0e0496504f56c20fb0d6`:
33/33 pruebas de #245/#246/#249 en 0,53 s tras actualización fast-forward.
No repetir. El tiempo es el de pytest, no una medida de vídeo o latencia.

## Diagnóstico aislado del códec nativo (sin escena)

Comprobar una dependencia distinta: escritura y lectura MP4 con FFmpeg
sobre nueve matrices uniformes 64×64 a 25 Hz. No contiene objetos,
referencias, personas, cámara, medios privados, inferencia ni evaluación
de acontecimientos. Archivo temporal generado y eliminado por el proceso.
El criterio de este diagnóstico es contar nueve frames en orden y forma
correctos, media de intensidad dentro de 8 niveles de la entrada (códec
con pérdidas), posiciones reportadas 0..320 ms con tolerancia de 1 ms y
limpieza del archivo. Estos límites son del patrón técnico, no T01.

Desde el entorno existente en PowerShell, en la raíz del proyecto:

```powershell
@'
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import cv2
import numpy as np

levels = tuple(range(16, 209, 24))
with TemporaryDirectory(prefix='sanvic-codec-') as tmp:
    path = str(Path(tmp) / 'pattern.mp4')
    start = perf_counter()
    writer = cv2.VideoWriter(path, cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*'mp4v'), 25.0, (64, 64))
    try:
        if not writer.isOpened():
            raise RuntimeError('MP4 writer unavailable')
        for level in levels:
            writer.write(np.full((64, 64, 3), level, dtype=np.uint8))
    finally:
        writer.release()
    encoded_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    cap = cv2.VideoCapture(path, cv2.CAP_FFMPEG)
    observed, positions = [], []
    try:
        if not cap.isOpened():
            raise RuntimeError('FFmpeg reader unavailable')
        backend = cap.getBackendName()
        for _ in range(len(levels) + 1):
            ok, frame = cap.read()
            if not ok:
                break
            if frame.shape != (64, 64, 3) or frame.dtype != np.uint8:
                raise RuntimeError('Unexpected decoded frame')
            observed.append(round(float(frame.mean()), 3))
            positions.append(cap.get(cv2.CAP_PROP_POS_MSEC))
    finally:
        cap.release()
    decoded_ms = (perf_counter() - start) * 1000
    passed = len(observed) == len(levels) and all(abs(a-b) <= 8 for a,b in zip(observed, levels))
    timestamps_ok = len(positions) == len(levels) and all(abs(t - i*40) <= 1 for i,t in enumerate(positions))
    report = dict(opencv=cv2.__version__, backend=backend, expected=len(levels), decoded=len(observed),
                  mean_levels=observed, positions_ms=positions, pattern_passed=passed,
                  timestamps_passed=timestamps_ok, encode_ms=round(encoded_ms, 3),
                  decode_and_release_ms=round(decoded_ms, 3))
report['temporary_file_removed'] = not Path(path).exists()
print(json.dumps(report, indent=2, allow_nan=False))
raise SystemExit(0 if passed and timestamps_ok and report['temporary_file_removed'] else 2)
'@ | .\.venv\Scripts\python.exe -
$LASTEXITCODE
```

Salida 0 y los tres booleanos true: diagnóstico correcto. Si el códec no
está disponible, no sustituir silenciosamente backend ni instalar paquetes;
conservar el error. La prueba también depende del codificador local y
no demuestra decodificación del perfil H.264 de la escena, resolución real,
PTS físicos, comportamiento ante truncamiento ni presupuesto del productor.
Los tiempos incluyen apertura/cierre del escritor y lector respectivamente,
no compararlos como rendimiento de Windows frente a Linux. No se fuerza
ningún cambio de hilos/defaults.

Comprobación de desarrollo: Linux, Python 3.13.5, OpenCV 4.13.0,
NumPy 2.3.5, mismo script `90f10efa5ba5bd3a1982bb65cda13537122f6132`
por hash de blob, 9/9, posiciones exactas y limpieza correcta. Pared de
codificación 10,547 ms y lectura/cierre 10,127 ms en esa ejecución,
no benchmark repetido. Aorus acreditado por salida aportada por Santiago: OpenCV 4.14.0,
FFMPEG, nueve de nueve matrices con medias dentro de tolerancia, posiciones
0..320 ms exactas y limpieza correcta. Encode 117,631 ms y lectura/cierre
26,647 ms en una ejecución; no consta nuevo SHA local ni código de salida.
No repetir. No ejecutar nueva escena ni alterar contrato o decisión R3.

## Ensayo aislado de etapas nativo — 12/12/2026

Aorus acreditado por salida aportada por Santiago, HEAD declarado `6969215`:
120/120 PNG generados e inferencias YOLOX-S, un hilo, OpenCL off,
0 propuestas neuronales y 120 polígonos fixture. 57,296 s pared,
56,203 s CPU y 312.500.224 B de pico residente. Inferencia 98,47 % de
pared. El [comparador #256](AORUS_STAGE_COMPARE.md) integrado concilia
ambas ventanas; no repetir esta prueba de un hilo por rutina. No hay
medición de captura real, pantalla, energía, proveedor físico ni cierre
del productor completo. No sumar picos ni concluir cumplimiento de 512 MiB.

## Recorrido sintético API y consola — 12/12/2026

Evidencia comunicada por Santiago desde Aorus/Windows 11 y PowerShell 5.1
tras fast-forward hasta `3b76b8c` (SHA remoto consultado
`3b76b8c1efe3ca9c40d10d5a2416e777bdd7a0b1`). No se dispone de una verificación independiente del
árbol de trabajo local al finalizar. Desde `frontend` se ejecutó:

```powershell
npx.cmd --no-install playwright test tests/console.spec.ts -g "replay experimental A"
```

Salida aportada: 1 test, 1 worker, `ok 1` en 4.7 s;
`1 passed (8.1s)`. Se cotejó el test remoto
[`console.spec.ts:174`](https://github.com/SantiagoMB7766/Sanvic/blob/3b76b8c1efe3ca9c40d10d5a2416e777bdd7a0b1/frontend/tests/console.spec.ts#L174-L222)
(blob `d45b2cf2fadb6b84a9ddd3af937aaeee65f2caed`):
B/C sin candidatos persistidos, A con HTTP 201 y una alerta, revisión
humana simulada en consola, reinicio y reenvío A con HTTP 200, misma
identidad, una fila de evento y una de revisión, y auditoría de revisión 1.
Es un único test de integración con fixtures generados, no cuatro
escenas reales ni una segunda ejecución independiente.

Node.js 24.22.0, fuera de `^26.14.0` declarado en
[`frontend/package.json`](https://github.com/SantiagoMB7766/Sanvic/blob/3b76b8c1efe3ca9c40d10d5a2416e777bdd7a0b1/frontend/package.json).
El Chromium Headless Shell se descargó; Winldd dio errores de conexión
que no impidieron superar el test. No se acredita la instalación
completa, el runtime Node declarado, el gestor operativo POSIX en Windows,
la captura, la huella física, el presupuesto de recursos o I02.
No repetir por rutina; si una modificación relevante o la certificación
del entorno declarado exige repetir, justificarlo y separar ambas evidencias.
Se conservan 5/5 preflight, 9/9 códec, 33/33 matemáticas y 120/120
laboratorio de etapas ya acreditados. No autoriza nueva escena.

## Puertas para el productor físico completo

| Antes de ejecutar | Evidencia necesaria |
|---|---|
| Escena | Reutilizar la escena existente solo con huella/cota corroboradas. La alternativa [r1](PHYSICAL_DEMO_MINIMAL.md) requiere acuerdo conjunto antes de nueva captura o ejecución. No se aprueba por ejecutar este preflight. |
| Proveedor | Extremos físicos, calibración e incertidumbre y continuidad independientes de la referencia de evaluación. Un objeto dibujado, una caja o una silueta no lo acreditan. |
| Perfil | Conservar el perfil acordado cuando aplica: ≤256 observaciones, resolución 43.333.334 ns, hueco 80 ms, ventana 2 s y margen .08. Si cambia la fuente, comprobar el reloj efectivo antes de adoptar parámetros. |
| Medición completa | En un proceso nuevo de Windows, incluir decode, proveedor, proyección, decisión y cierre. Medir residente pico ≤512 MiB y cierre ≤2 s tras retorno nativo. Una llamada nativa bloqueada no tiene ese plazo garantizado. El preflight no mide decode/cierre nativo ni productor real. |
| Integración | Replay sintético API/SQLite/consola e idempotencia 1/1 comunicado por Santiago en Windows con Node fuera del rango declarado. Pendiente certificar entorno declarado y acordar recorrido del productor físico con Miguel. El gestor operativo documentado es POSIX; no ejecutar sus comandos como si estuvieran validados para Windows. Contratos y activación R3 intactos. |
| Evaluación | Referencia independiente congelada, cobertura, omisiones, desconocidos y cola censurada; después A/B/C y D reutilizando A. No repetir grabaciones o validaciones ya acreditadas. |

El informe declara siempre `physical_run_executed=false`,
`scene_approved=false` y `full_producer_budget_validated=false`. La selección
de host y este comando no cambian T01, los 25 criterios ni el 32 % oficial.
