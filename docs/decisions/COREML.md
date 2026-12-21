# DEC-M-M321 r1 · YOLOX-S en Core ML para archivo local

21/12/2026. **Experimental, optativo, solo desarrollo.** Autorización de
Miguel, DEC-M-UNICA20 r1, [reserva y plan en #280](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7907106702).
Se contrasta la ruta de [custodia de archivo](VISUAL_DELIVERY.md) en el
M3. Solo CPU OpenCV serie es el perfil de referencia. No se modifica la
admisión de NanoDet. Ver [resultados y límites](../ARCHIVE_COST.md#core-ml-en-el-m3).

## Identidad y carga

1. Partir del [export verificado](../DETECTORES.md) de 35 858 002 bytes.
   `coreml_detector.convert` comprueba tamaño y SHA-256 antes de entregar
   los bytes al runtime. Solo el custodio local puede preparar y conceder
   un programa. No aceptar paquetes, cachés ni objetos `Program` externos.
2. ONNX Runtime 1.32.0 nativo arm64, MLProgram estático, unidades `ALL`,
   un hilo intra/inter, sin espera activa intra. Exigir asignación de **271
   nodos a Core ML y solo SpaceToDepth a CPU** antes de inferir. No basta
   listar los proveedores. Se desactiva el reintento automático de ORT tanto
   en la construcción como en la ejecución. El reparto interno de Core ML
   depende de Apple. Ni `ALL` ni el plan compilado prueban utilización de
   GPU o ANE en un instante dado.
3. La conversión puede cambiar de bytes. Por versión se conserva en memoria
   un snapshot privado de ficheros, incluidos los compilados. El SHA-256
   cubre el JSON compacto de ternas ordenadas de ruta relativa, tamaño y
   SHA-256. Máximo 32 ficheros y 96 MiB. No subirlos ni deserializarlos.
   Cada carga comprueba plataforma, versión, original y paquete, lo restaura
   en un directorio temporal exclusivo, valida los tensores y el reparto,
   vuelve a cotejar todos los bytes y elimina la caché de esa carga. El
   programa no es una credencial. No se confía en un ámbito aportado por
   el solicitante ni en que una licencia del runtime cubra los pesos.
4. `offline-ort-coreml/v1` sella la identidad del programa (incluidas
   opciones, versiones, plataforma y verificación), el plan incremental
   o su ausencia, el modelo, ajustes, límite y versiones de OpenCV y NumPy.
   Una nueva conversión distinta necesita otra concesión. `offline-opencv-parallel/v1`
   sella por separado la petición de hilos OpenCV (en el ensayo, GCD
   informa ocho; no es una medida de ocupación). El perfil serie preserva
   la preimagen exacta de `offline-opencv-cpu/v1`, sin campos adicionales.
5. Se usa el mismo preproceso y `decode_output`. Entrada `images`
   FP32 `[1,3,640,640]` y salida `output` FP32 `[1,8400,85]`.
   No se presupone la precisión interna. Tras **cada** forward de Core ML
   se relee el archivo completo en bloques de hasta 1 MiB, incluida
   comprobación de EOF, comparando todos los bytes con la entrada
   inmutable validada por SHA-256. No basta con comprobar la ruta,
   metadatos o una muestra. Se conserva una copia del ONNX por sesión.

## Autorización, confirmación y retirada

```python
from sanvic import coreml_detector, detection
from sanvic.detector_lifecycle import Candidate
from tools.visual_delivery import run_local_archive

# En el proceso dedicado del custodio. Entradas y ámbito previamente cotejados.
program = coreml_detector.convert(onnx_path)
candidate = Candidate(detection.MODEL_ID, coreml=program)
grant = owner.grant(idle, candidate, expires_ns=expires_ns)
try:
    created = run_local_archive(
        directory, profile, owner, grant, candidate, onnx_path, open_video,
        attempt=attempt, revision=revision, decoder_version=decoder_version,
        permitted=permitted, witness_sink=retain_seal,
    )
finally:
    state = owner.inspect()
    if state == grant:
        state = owner.stop(grant, "replaced")
    if (state.domain == grant.domain and state.generation == grant.generation + 1
            and state.phase == "draining"):
        idle = owner.drained(state)
```

Serializar la administración de la concesión con el responsable de la
retirada. Frente a un estado ajeno, no drenar ni reclamar su dominio.
Ante fallo de proveedor o de identidad, detener, contrastar el diario
y el testigo y drenar. Un retorno nativo tardío no cruza la barrera de
commit. Volver a CPU exige una concesión nueva con su propia receta; una
retirada `retired` afecta **al SHA del ONNX**, también para otras recetas
en ese dominio. Una sustitución admisible usa `replaced`. No recrear el
dominio para saltar una retirada. Los límites temporales se comprueban
en fronteras de ejecución, no cancelan una llamada nativa bloqueada.

El informe completo de `visual-observations/v1` sigue necesitando cierre,
testigo separado y confirmación de SQLite. La cabecera distingue el
backend. `verify` permite seguir cotejando entregas históricas. Un
consumidor exclusivo de CPU debe rechazar perfiles experimentales.
Para Core ML una omisión impide cerrar el archivo como válido, también
si falla la semilla. Una lista vacía es una llamada real.

### Detecciones individuales opcionales

Solo sobre una agenda **ya atestiguada** en custodia, con los SHA-256 de
píxeles BGR finales en orden. Antes de conceder, obtener
`frame_plan_digest(profile, pixels, attempt=..., revision=..., decoder_version=...)`.
Usarlo en `Candidate(..., coreml=program, frame_plan=plan)` y proporcionar
la misma tupla como `frame_pixels` a `run_local_archive`. El plan vincula
los metadatos de fuente, reloj, rejilla, píxeles, intento, revisión y lector.
Se admiten de 2 a 2047 cuadros: `2n + 1` recibos dentro del tope de 4096,
con comprobación del espacio real y presupuesto global de 64 MiB al publicar.

`local-detections/v1` es una unidad terminada distinta. Contiene plan,
dominio, generación, receta, modelo, medio, índice, PTS, ns, SHA de píxeles,
rejilla, detecciones y token de inferencia. Tras validar el cuadro y sus
cajas, `Authority.publish` comprueba el recibo y la autorización y escribe
la fila y su recibo en la misma transacción. Intento = SHA-256 del JSON
canónico `[plan, token]`. Solo se puede leer tras commit y bajo permiso
vigente de lectura. Una interrupción conserva esos registros, nunca publica
seguimiento parcial, soporte, episodio o EOF. No servir `staging`, callbacks
ni el recibo de inferencia en lugar de la entrega. No hay envío a Studio.

## DEC-M-FLUJO21 r1 · archivo solapado

21/12/2026, [mandato de Miguel y alcance](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7911147414).
Conceder `Candidate(detection.MODEL_ID, coreml=program, overlap=True)`
solo en el custodio dedicado. Para detecciones individuales añadir el
mismo `frame_plan` preatestiguado descrito arriba. El campo de receta
`schedule: bounded-archive/v1` solo existe al activar esta opción. Se
rechaza en CPU y exige otra concesión al pasar de ML serie a solapado.

El lector mantiene el descriptor, el decodificador y el cierre en un
único hilo. Se adelanta como máximo una lectura, comprobando permiso.
La rejilla BGR reducida del cuadro actual tiene memoria propia y se
comparte en solo lectura. El hilo principal sigue la plantilla mientras
un único trabajador hace la inferencia protegida. El híbrido exige el
resultado de ese mismo array; el cuadro siguiente no entra al detector
hasta terminar la observación actual. Si falla la semilla, se aborta
antes de otra inferencia. Una detección ya confirmada puede subsistir.

`permitted` debe admitir llamadas concurrentes y el lector debe poder
crearse y cerrarse en su hilo. Los trabajadores usan OpenCV en serie y
sin OpenCL. Al cancelar, cerrar el generador en el hilo del lector y
esperar a ambos trabajadores antes de descargar el modelo. Un bloqueo
nativo sigue requiriendo supervisión externa. No se mantiene una
transacción abierta durante el forward. [Resultados y coste](../ARCHIVE_COST.md#archivo-solapado-en-el-m3).

## Acuse concurrente

DEC-M-CADENCIA21 r1 · 21/12/2026, [alcance](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7913114294).
Opción experimental `overlap_delivery=True` en `Candidate`. Requiere
`overlap=True`, Core ML y `frame_plan` ya atestiguado. La receta cambia a
`schedule: bounded-delivery/v1`; requiere concesión nueva. Persiste una
sola inferencia en vuelo. Una vez confirmado su recibo y validadas las
cajas, un trabajador recibe los bytes inmutables de esa detección y
ejecuta `Authority.publish` mientras el consumidor calcula el seguimiento
híbrido privado. Esperar el commit **antes** del observador, de la siguiente
inferencia y del cierre. Una excepción se propaga incluso en el drenaje.
Un fallo de seguimiento puede dejar una detección individual ya confirmada,
nunca una decisión parcial. El permiso debe admitir llamadas concurrentes.

En un lector autorizado de archivo a reloj, crear `FrameClock(24)` de
`tools.archive_cost` una vez al inicio de decode. Tras preparar como
máximo el siguiente cuadro, ejecutar `tick = clock.wait(i)` antes de
cederlo al consumidor. La espera es monotónica y no desplaza la agenda
si ya se llegó tarde. Verificar el permiso también al consumir. Al final
pasar los ticks y los tiempos de retorno de cada publicación individual
a `cadence(ticks, commits, hz=24)`; excluir el acuse del archivo de esta
serie, incluirlo en la pared total. Mantener el PTS nativo por separado.
[Resultados y límites](../ARCHIVE_COST.md#cadencia-de-detecciones-en-el-m3).

### DEC-M-INTEGRAL21 r1 · Espera de laboratorio

21/12/2026, [alcance](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7926091076).
En el lector experimental, `FrameClock(24, split_wait=True)` deja margen
para el exceso de sueño del hilo. Con más de 500 µs pendientes duerme
3/4 del saldo hasta cuatro veces; después pide el saldo entero. Vuelve
a leer el reloj tras cada suspensión. Ni espera activa ni desplazamiento
de ticks. Por defecto sigue pidiendo todo el saldo desde la primera vez.

Registrar el modo en el protocolo del ensayo, junto con el momento de
crear el reloj y de salir de cada espera. Se conserva `wait_grid` y la
comprobación de permiso al retorno. El coste adicional de despertares
puede depender del sistema, carga y batería. Exigir contraste emparejado
antes de elegirlo para un perfil de archivo. [Resultados y límites](../ARCHIVE_COST.md#diagnóstico-de-plazos).

## Recuperación paralela

DEC-M-MAPAS21 r1 · [alcance y contraste](../ARCHIVE_COST.md#recuperación-con-tres-mapas).
`Candidate(..., parallel_recovery=True)` requiere `overlap_delivery=True`
y sus condiciones previas. La receta `bounded-recovery/v1` necesita una
concesión nueva. Al perder el flujo visual, dos trabajadores del archivo
calculan las correlaciones de las dos primeras escalas mientras el hilo
del consumidor calcula la tercera. OpenCV a un hilo y OpenCL apagado
también en los auxiliares. Esperar todos los mapas incluso tras error.
Reducir en orden de semilla, con los mismos vetos y umbrales de siempre.
Los dos seguidores se alternan sin compartir estado. No solapar bancos
ni adelantar el cuadro siguiente. El cotejo de un solo mapa sigue en el
consumidor. Cerrar el grupo de trabajo antes de abandonar el archivo.

Un fallo puede dejar una detección individual ya confirmada. Interrumpe
el seguimiento e impide el testigo y la entrega del archivo final. Ejecutar
`python -m pytest -q tests/test_archive_maps.py` para comprobar el cierre
y la separación entre recetas sin pesos ni medios.

## Reproducir la prueba nativa

Con el entorno aislado de [SECURITY.md](../../SECURITY.md), CPython 3.12 en
Apple silicon y el ONNX local aprobado:

```sh
python -m pip install --require-hashes --only-binary=:all: -r tools/coreml_requirements.txt
python -m pip check
SANVIC_TEST_COREML=/ruta/privada/yolox_s.onnx python -m pytest -q tests/test_coreml_detector.py
```

Repetir la auditoría estricta de todas las distribuciones instaladas.
Para el lector aislado y las sondas usar también `tools/o03_requirements.txt`.
ORT (MIT), FlatBuffers (Apache-2.0) y protobuf (BSD-3-Clause) se fijan
aparte para evaluar el proveedor nativo sin introducir dependencias en
CPU. El coste incluye compilación y el snapshot privado. Revisar versiones,
licencias, partición, contrato numérico y recursos antes de cambiar el
lock. Los controles portables usan entradas fabricadas: CI ordinaria no
certifica la aceleración ni descarga modelos.
