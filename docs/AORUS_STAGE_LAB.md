# Laboratorio aislado de etapas Aorus

Desde la raíz, en una venv con las dependencias del repositorio:

```powershell
python -m tools.aorus_stage_lab --frames 120 --threads 1
python -m tools.aorus_stage_lab --frames 120 --threads 1 --weights models/public/yolox_s.onnx
```

La fuente es `BytesIO` con un PNG generado de 320×240, decodificado en
cada lectura. El contorno y la superposición usan una caja fija del
fixture para que el trabajo visual no cambie con las detecciones. La
presentación es dibujo en memoria: no incluye ventana, compositor ni
pantalla. Con pesos locales aprobados se mide `detect` completo
(preprocesado, inferencia y posprocesado), sin volver a atribuir esos
costes a las otras etapas. Sin pesos las inferencias se cuentan como
omitidas. Los errores invalidan la ejecución y se intenta cerrar la
fuente aun si falla una etapa. El cierre incluye soltar la referencia al
modelo; no mide una garantía de retorno ni de liberación del asignador.

Pared monotónica y CPU de proceso; el informe concilia los totales con
el residual (bucle, orquestación y medición). Importaciones,
configuración de OpenCV y muestreo RSS quedan fuera de la ventana.
Percentiles por rango más próximo con ≥2/20/100 muestras para p50/p95/p99;
la carga y el cierre de una sola llamada se expresan como total y máximo.
CPU cero puede quedar por debajo de la resolución. `process_memory`
informa pico RSS de vida de proceso y método; en Windows puede incluir
Working Set actual, en macOS `getrusage` da solo pico.

## Ensayo de desarrollo

Una pasada macOS ARM64, Python 3.12.15, OpenCV 4.14.0, un hilo, OpenCL
desactivado. 120 fotogramas e inferencias, cero omisiones:

| Etapa | Pared p50 / p95 / p99, ms | CPU p50 / p95 / p99, ms |
|---|---:|---:|
| Lectura y decode | 0,471 / 0,499 / 0,535 | 0,471 / 0,499 / 0,515 |
| YOLOX-S | 195,612 / 241,464 / 305,033 | 195,023 / 213,200 / 250,825 |
| Contornos | 2,303 / 2,608 / 3,747 | 2,303 / 2,586 / 2,757 |
| Dibujo en memoria | 0,067 / 0,086 / 0,104 | 0,067 / 0,086 / 0,103 |

Carga 72,600 ms pared / 61,017 ms CPU; cierre 1,289 / 0,589 ms. Total
24,846 s pared / 24,204 s CPU, residual 1,424 / 0,994 ms. Pico RSS
455.262.208 B. Es una medición del laboratorio en macOS, sin
validación nativa Aorus ni acreditación del presupuesto del productor.

## Recorrido sintético Windows de API y consola

El arnés existente de Playwright inicia el backend en loopback con SQLite
desechable, aprovisiona roles sin imprimir sus tokens, comprueba los casos
B/C sin altas, A con revisión y D tras reinicio con el mismo evento.
Puede intentarse con el binario nativo mediante `SANVIC_PYTHON`; no depende
del supervisor POSIX `local_ops` ni habilita `--synthetic-maintenance`.
Desde la raíz, con la venv Windows instalada según `SECURITY.md`, Node
compatible y Chromium local:

```powershell
$env:SANVIC_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
Set-Location frontend
npm ci
npx --no-install playwright test tests/console.spec.ts -g 'replay experimental A'
```

La receta queda pendiente de ejecución nativa; deben estar libres los
puertos locales 15173 y 18080 y usarse un directorio temporal con ACL de
usuario. El fixture actual termina los hijos que lanzó; Windows puede
tratar `SIGTERM` como terminación abrupta. El test de persistencia
comprueba el reenvío tras reinicio, no certifica el cierre ordenado ni
portabilidad del mantenimiento (`flock`/`O_NOFOLLOW`). Cualquier
adaptación de seguridad, persistencia o supervisión requiere acuerdo
R3. No ejecutar una escena física con esta receta.
