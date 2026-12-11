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
integral DEC-S-PRODUCER-MEASURE r1 sigue pendiente de conformidad de Miguel
(consultar ambas memorias vivas); no modifica los límites de esta guía.

## Puertas para el productor físico completo

| Antes de ejecutar | Evidencia necesaria |
|---|---|
| Escena | Reutilizar la escena existente solo con huella/cota corroboradas. La alternativa [r1](PHYSICAL_DEMO_MINIMAL.md) requiere acuerdo conjunto antes de nueva captura o ejecución. No se aprueba por ejecutar este preflight. |
| Proveedor | Extremos físicos, calibración e incertidumbre y continuidad independientes de la referencia de evaluación. Un objeto dibujado, una caja o una silueta no lo acreditan. |
| Perfil | Conservar el perfil acordado cuando aplica: ≤256 observaciones, resolución 43.333.334 ns, hueco 80 ms, ventana 2 s y margen .08. Si cambia la fuente, comprobar el reloj efectivo antes de adoptar parámetros. |
| Medición completa | En un proceso nuevo de Windows, incluir decode, proveedor, proyección, decisión y cierre. Medir residente pico ≤512 MiB y cierre ≤2 s tras retorno nativo. Una llamada nativa bloqueada no tiene ese plazo garantizado. El preflight no mide decode/cierre nativo ni productor real. |
| Integración | Miguel confirma arranque local del arnés/API/SQLite/consola en Windows, permisos e idempotencia. El gestor operativo documentado es POSIX; no ejecutar sus comandos como si estuvieran validados para Windows. Contratos y activación R3 intactos. |
| Evaluación | Referencia independiente congelada, cobertura, omisiones, desconocidos y cola censurada; después A/B/C y D reutilizando A. No repetir grabaciones o validaciones ya acreditadas. |

El informe declara siempre `physical_run_executed=false`,
`scene_approved=false` y `full_producer_budget_validated=false`. La selección
de host y este comando no cambian T01, los 25 criterios ni el 32 % oficial.
