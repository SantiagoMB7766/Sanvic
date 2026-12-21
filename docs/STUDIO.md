# Studio · #280 · borrador de integración local R3

## Demo rápida en macOS

Con el [entorno de desarrollo con backend](../SECURITY.md#comprobaciones-locales) en
`.venv` y Node de `frontend/.nvmrc`, prepara `npm --prefix frontend ci` y
`npm --prefix frontend run build`. Desde la raíz:

```bash
./Sanvic-Studio.command
# Paquete #288 en ~/.local/share/sanvic-generated-280/run:
./Sanvic-Studio.command --demo
# Otra ubicación del mismo paquete:
SANVIC_GENERATED_ROOT="$RUN" ./Sanvic-Studio.command --demo
# Si ya tienes el replay canónico generado de #288 en RUN:
./Sanvic-Studio.command --actions --generated "$RUN"
```

Elige **una** entrada. Sin PyAV, el lanzador omite la preparación larga y el
directo AVI. Para la misma demo revisable desde terminal sin abrir Finder ni
preparar vídeos largos: `.venv/bin/python -m tools.studio --actions --generated "$RUN"`.
Abre la URL impresa. Cada arranque usa puerto y credenciales nuevos.

1. En **Revisión** selecciona el `access.json` del arranque actual. El
   servicio y los recursos tienen reintento de lectura. Si cerraste el
   proceso, reinícialo y usa la URL y el archivo nuevos.
2. **Iniciar demo** reproduce la señal (50 cuadros, sin alertas) o, cuando
   está verificado, el replay de símbolos (40 cuadros, sin inferencia nueva).
   En **Perfil de análisis** también puedes elegir el dibujo geométrico.
   Los recursos ausentes o incompatibles se detallan en **Modelos disponibles
   y revisión**. En el AVI opcional puedes ver el avance y cancelar. Cambiar
   de vista conserva el flujo; recargar interrumpe la lectura y solicita
   cancelar el AVI propio. No se garantiza la entrega de esa solicitud si
   se pierde la conexión. Si el servicio está ocupado, espera a que se
   libere y vuelve a iniciar. No se reenvía un análisis automáticamente.
3. Con `--actions`, abre **Ver Levantar · cuadro 75** o **Ver Depositar ·
   cuadro 87**. Las propuestas se registraron al arrancar: repetir el replay
   no las duplica. Se busca una sola coincidencia de acción y reloj completo
   en la lista cargada, y se verifica la evidencia de esa alerta. Si falta
   o es ambigua, elige la entrada en la lista. Visualiza la confirmación y
   usa **Ir a revisión → Preparar decisión → Enviar decisión**. Comprueba
   el estado devuelto. **Volver al replay** conserva la posición del visor
   de la pestaña. Si falla el vídeo, **Reintentar evidencia** solo lee.
4. Tras recargar vuelve a entrar, abre **Historial de acciones y revisiones**
   y combina estado y tipo de acción. Las decisiones permanecen en la misma
   base local, sujetas a retención. El **Historial de esta pestaña** pierde
   sus cinco vídeos y hasta veinte resúmenes al recargar o cerrar sesión.
5. En un resultado, **Monitor → Copiar diagnóstico** copia solo perfil,
   número de ejecución en la pestaña, fecha, índices, PTS y tiempos para
   señal, dibujo geométrico, AVI o replay. Es texto de soporte local, sin
   vídeo, credenciales ni datos de revisión. No es un recibo de la decisión.
   Si el intento falla, **Copiar incidencia** identifica la etapa (solicitud
   o lectura), el perfil de demo, el resultado y los cuadros recibidos en ese
   intento, por separado del monitor del último éxito.

### Bandeja de revisión

En **Historial de acciones y revisiones** pulsa **Solo pendientes** y elige
el orden de alta del lote. Abre **Ver acontecimiento** con Intro. **Volver
a la lista** devuelve el foco y mantiene orden, página y filtros. Si el filtro
de pendientes oculta una decisión guardada, desactívalo para verla.
El borrador de decisión y motivo se conserva en memoria durante la sesión,
por alerta, evento y revisión. Al reabrir, vuelve a ver el cuadro y prepara
de nuevo el envío. Recargar, cerrar o perder la sesión elimina los borradores;
el navegador puede suprimir el aviso de salida. Nunca se reenvía al volver.

Si se interrumpe el envío, comprueba el historial o usa **Verificar estado
actual**. Si sigue pendiente, vuelve a preparar y enviar; si otra ventana
ya decidió, prevalece la revisión del servicio. Para reproducir con datos
generados, usa `SANVIC_GENERATED_ROOT="$RUN" npm --prefix frontend run test:e2e -- studio-inbox.spec.ts`
con Chromium y el build actual. Usa bases temporales y decisiones simuladas.

El lanzador comprueba presencia de módulos antes del único arranque que los
importa. Si falla una importación nativa, recupera el entorno del lock.
Mac ARM64 27.2.1, Python 3.12.15, #288 con `--actions --generated`, build
vigente, cinco pares alternos frente a `224b15ca`: tramo de shell hasta
`exec`, mediana (mín–máx) sin PyAV 316 (290–462) → 65 (59–73) ms;
con PyAV 19.1.0, 348 (332–396) → 108 (97–113) ms. Medición con reloj
monótono; excluye servidor y navegador, no estima energía ni arranque total.

Regresiones desde `frontend`: `npm run test:e2e -- studio-demo.spec.ts`.
Para incluir replay y AVI, usa `SANVIC_GENERATED_ROOT="$RUN"` (ruta absoluta)
y `SANVIC_IMPORT_REHEARSAL=1` con PyAV. Cada prueba crea un HOME aislado.

## Mesa MVP15

### Conexión al arrancar

Studio reserva su propio puerto libre en `127.0.0.1`. No reutiliza servicios
en puertos ocupados. Espera al arranque ASGI y comprueba salud, HTML y
recursos JS/CSS de entrada antes de anunciar la URL y abrir Finder y el
navegador en macOS. Si falta un recurso, corrige el build en otra Terminal
(`npm --prefix frontend run build`); el mismo proceso reintenta con pausas
de hasta 8 s. Si no hay puerto libre, espera y vuelve a lanzar el comando.
Un recurso de entrada JS/CSS con respuesta 200 y tamaño cero también bloquea
la apertura. Para soporte, copia solo el diagnóstico de arranque, por ejemplo
`Studio · arranque · replay · JS · VACÍO`. `HTTP 503` en servicio señala que
la API aún no está disponible. `SIN_JS` significa que el HTML no contiene la
entrada esperada; `SIN_TAMAÑO`, que el recurso no anuncia un tamaño válido.
La sonda comprueba disponibilidad, no ejecuta ni certifica el contenido del JS.

Reabre solo la URL de la Terminal activa y selecciona su `access.json`
(temporal). No compartas la salida privada. Ctrl+C detiene esa instancia.
El directorio privado de este lanzador requiere POSIX; no admite Windows nativo.

### Uso

Desde «Analizar vídeo», «Iniciar demostración con IA» selecciona V4 sin
autorizar ni ejecutar nada. Marca la base o usa los puntos iniciales del
dibujo; autoriza, analiza y revisa cierres en Acciones observables. Las
decisiones persistentes corresponden a los perfiles existentes de 50/265.
Preparar, muestrear, ejecutar V4 y reproducir historial son operaciones distintas.

**Propuesta R3 MVP15 r1, desactivada**. Solo el ensayo inyecta
`experimental=True` en `attach`; ni CLI ni navegador lo habilitan. Con los
recursos locales verificados del E2E V4, `SANVIC_EXPERIMENT=1` habilita el
caso «mesa experimental» en `frontend/tests/studio.spec.ts`. Requiere
PyAV también en el intérprete neuronal y frontend compilado. No descargar
artefactos ni modificar el entorno de referencia.

- `POST /studio/prepare` sin cuerpo, con la misma autorización de un uso,
  revisión explícita y `X-Studio-Sample: full` (dibujos anteriores) o `camera`
  (solo mesa del servidor). Mismo turno y límite de 60 s. La copia y los
  derivados permanecen en el espacio temporal. `GET /studio/pulse-{digest}`
  requiere la misma credencial reviewer y permiso activo. Un único JPEG de
  progreso sustituido atómicamente cada cinco cuadros o al final del tramo;
  sondeo a 350 ms, no reproducción de todos los cuadros. No se admiten
  fotogramas del navegador. La previsualización canvas sigue siendo independiente.
- Fuente finita: MP4 sintético producido en servidor, lectura bajo demanda a
  25 Hz como máximo en cámara, un cuadro en vuelo, sin saltar observaciones
  para recuperar tiempo. El reloj del material manda; si se retrasa el consumidor
  se ralentiza la captura. PTS incorrecto, truncamiento o excedente invalidan
  el análisis. Sin pausa ni reanudación que renueve el permiso. Tras una
  interrupción se requiere nueva autorización y se empieza desde cero.
- Reutilización del extractor dentro del trabajo. Anclaje inicial por tramo,
  reinicios de asociación y productor como en el ensayo generado; sin unir
  cierres entre segmentos ni modificar el perfil histórico. Se conservan
  temporalmente los JPEG de un tramo (máximo 256), y para cada cierre
  contrastado con `witnessed`, confirmación, caja y hasta 13 posiciones.
  La revisión local de estos resultados no escribe en el historial o API r1:
  no reutilizar los identificadores de 50/265. Falta acordar identidad de
  sesión, revocación y recuperación para persistencia larga.

### Diagnóstico generado, Mac M3 CPU

Una ejecución por condición, procesos nuevos, PyAV 19.1.0, reloj de 40 ms,
CPU con un hilo Torch. Tiempos en s, total del hijo con arranque y salida,
sin navegador ni generación inicial. Medición previa al refuerzo de EOF y
traza de trayectoria; no es una comparación de optimizaciones.

| fuente | generar | carga extractor | decode BGR | asociación/flujo/movimiento | DINO | cabeza | total | FPS | RSS máx. MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 600 | 0,27 | 2,77 | 0,18 | 1,33 | 18,32 | 0,063 | 24,31 | 24,68 | 517,5 |
| 1500 | 0,72 | 2,62 | 0,26 | 3,34 | 44,48 | 0,155 | 52,21 | 28,73 | 511,7 |
| mesa 600 | 0,40 | 2,63 | 0,19 | 0,88 | 15,90 | 0,073 | 27,35 | 21,94 | 515,2 |

Conteos de cierres por tramo: 10/10/3 y 10/10/10/9/10/8. Mesa:
subida y depósito confirmados en índices 27 y 106, sin cierre lateral;
76 ausencias desde la oclusión hasta el reinicio, subida final sin cierre
observado. 12 calentamientos, 413 fondos, 67 levantar, 32 depositar.
Latencia media captura→consumo local 32,6/23,0/31,3 ms por tramo, no
latencia hasta pantalla. Sin pérdidas en el reloj generado. CPU usuario+sistema
aproximada 22,37/51,17/19,85 s (incluye sondeo auxiliar); RSS instantánea
del hijo desde ~3,5 s hasta pico muestreado aumentó ~17/0,3/0,05 MiB,
sin concluir estabilidad prolongada. El muestreo de 25 cuadros por tramo no
se cuenta como vídeo completo. No hay medida de eficacia real.

Riesgo conocido: OpenCV y PyAV cargan libavdevice 61/63 en macOS. El control
en intérprete separado solo con PyAV coincidió en 600/600 PTS y BGR de los
mismos derivados sin aviso de clases duplicadas. El trabajador conjunto aún
produce el aviso; queda aislar bibliotecas antes de promoción.

Solo ejemplos generados. No habilita cámaras ni importación privada. Usa el
backend, permisos, SQLite y consola existentes. Desde la raíz en macOS, con
Python 3.12 y el entorno de [desarrollo](../SECURITY.md) y Node de `frontend/.nvmrc`:

```bash
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m tools.studio
```

Abre la URL impresa (127.0.0.1, puerto efímero), selecciona Revisión y pega
solo el valor `reviewer` del `access.json` temporal indicado. No publiques
ese archivo. `reader` es consulta; `audit`, auditoría. Cierra sesión y usa
Ctrl+C para parar. En cada arranque se renuevan credenciales; estado privado
POSIX `~/.sanvic-studio`, retención del backend. Windows no validado: el
lanzador exige comprobación POSIX; no omitirla. Las alertas del panel son
dos ejemplos independientes, nunca detecciones convertidas en alertas.

## Ensayo

1. Sin pesos, analiza **Señal · sin inferencia**. Pulsa en la imagen y usa
   espacio, flechas o Mayús+flechas. El ritmo del navegador es aproximado;
   los índices y PTS decimales pertenecen a los cuadros, no a `currentTime`.
   **Asociación** usa `OfflineTemplateAssociation` en el dibujo original
   con plantilla manual de las letras y parámetros de laboratorio; al perder
   apoyo termina la traza, no se recupera una identidad.
2. Con [PyAV 19.1.0](ACTION_ANNOTATION.md) opcional, añade `--example`.
   Se genera un `signal.mkv` FFV1 temporal de 50 cuadros con pasos 50/30 ms.
   Para cotejarlo arrástralo al selector desplegado. La selección comprueba
   la huella en el navegador; se procesa la copia local generada, también
   sin selección. Se verifica hash, reloj y agenda completa con
   `container_clock` y `PhysicalVideoSource`. El extremo del contenedor
   no acredita exposición. El archivo temporal desaparece al parar limpiamente.
3. Usa únicamente los ONNX fijados de [YOLOX-S](DETECTORES.md) y
   [NanoDet](NANODET.md) en `models/public/{yolox_s,nanodet_m}.onnx`.
   Ejecuta ambos y activa **Comparar**: exige mismo reloj, índices y vistas
   JPEG dentro de la misma sesión de la fuente fija. Las cajas conservan
   coordenadas del dibujo 640×640. Los scores no son probabilidades calibradas.
   Antes de contar el cuadro, el lector comprueba cada caja: etiqueta no vacía,
   score finito en [0, 1] y cuatro coordenadas finitas `x1, y1, x2, y2` con
   `0 ≤ x1 < x2 ≤ 640` y `0 ≤ y1 < y2 ≤ 640`. Admite decimales y listas
   vacías. Si una caja o su control opcional es incompatible, se interrumpe
   la lectura sin mostrar un resultado parcial ni omitir esa detección.
   Opcional: con el ONNX `mobilenetv3_small_100_Opset17.onnx` de
   `offline_object_recognition` en ese directorio, **+MobileNet** compara
   recortes exactos del generador y propuestas redondeadas hacia fuera.
   Prototipo en memoria de la misma señal, control de similitud 0,99 del
   test de reproducibilidad. Ni categoría operativa ni muestras independientes.
4. `--generated "$RUN"` admite el [ensayo generado canónico](ACTION_DINO.md)
   con `batch/clips.json`, BGR y `generated/{head,blind}.json` fijados.
   `c3.avi` y PyAV habilitan el directo simulado (1/2/4×, lectura de un
   cuadro por turno, sin descarte, retraso antes de JPEG). Reloj AVI desde
   cero; DINO usa índices desde 70 y origen 2⁵³+1 ns. **Replay** no infiere.
   Añade `--dino "$PYTHON_NEURONAL" "$SAFETENSORS"` exclusivamente con el
   entorno local de confianza de #288 y `generated/sha256.json` canónico.
   Se ejecutan extractor CPU, cabeza y productor en un proceso acotado a
   60 s; solo se muestran resultados si coinciden íntegramente con el sello.
   No se reutiliza el estado entre bloques. Los símbolos no son acciones
   humanas. El progreso de este perfil cuenta entrega tras verificación,
   no avance de la red. CPU excluye arranque del hijo y sondeo PyAV.
5. **Acciones observables** está integrada desde [#285](https://github.com/SantiagoMB7766/Sanvic/pull/285).
   Para mostrar ambas vistas, añade `--generated "$RUN" --actions` al lanzador.
   El replay canónico alimenta la API al arrancar (base
   `actions.db`, separada de `studio.db`); no ingiere resultados del usuario.
   Comprobar dos cierres y dos abstenciones, revisar un cierre, reiniciar,
   verificar la misma revisión y consultar auditoría con el rol correspondiente.
   No usar `--actions` en una rama sin esos módulos.

## Límites y cotejo antes de integrar

`tools.studio` añade solo a su instancia `GET /studio/models`, `GET
/studio/{perfil}` (NDJSON: cabecera, cuadros y medición terminal o error)
y `POST /studio/cancel` con `X-Studio-Job` de la ejecución y mismo principal.
Sin parámetros de ruta de disco ni subida. Un trabajo por proceso; tras
cancelación reiniciar desde cero. En la pestaña se conservan hasta cinco
resultados completos y hasta veinte resúmenes sin imágenes, vaciables. Revisiones y auditoría usan la persistencia existente;
no hay historial durable de vídeo ni reanudación. Validar R3 de integración,
autorización, cancelación, temporales, composición y retención antes de merge.
`VITE_STUDIO_PREVIEW=experimental` solo en una compilación aislada de prueba:
vista local `blob:` sin inferencia ni subida, dependiente de códecs, sin PTS
fiables. Desactivada en el build ordinario, pendiente de decisión de privacidad.

Para desarrollo autorizado únicamente, `python -m tools.studio_corpus
input.json --batch batch/clips.json` resume manifiestos exclusivos TRAIN/DEV
sin abrir vídeos. Reutiliza validación de origen, parentesco, mapas, grupos,
sesiones y hashes declarados de cuadros entre particiones. No acredita permiso,
integridad de bytes, independencia ni suficiencia estadística. Las ventanas
se solapan; presupuesto BGR antes de deduplicar, espacio del volumen de entrada.

Pruebas: `python -m pytest -q tests/test_studio*.py` y desde `frontend`
`npm run build && npm run test:e2e -- studio.spec.ts`. Sin descarga de pesos.
Siguiente puerta: cotejo independiente y admisión de entradas autorizadas antes
de conectar otros vídeos o nuevos modelos.

## Contrato del ensayo y mediciones C14

Límite 200 000 bytes por línea, incluso parcial. Decimal canónico de 0 a
2⁶³−1; nunca pasar por `Number` antes de restar. Señal y asociación: 50
índices desde cero a 40 ms; solo la señal admite además MKV 50/30 ms desde
cero, con extremo posterior al último PTS. AVI y símbolos: 40 cuadros a
200 ms con los dos orígenes distintos descritos arriba. Tiempo total positivo
y CPU, carga, inferencia y codificación finitos no negativos. Un fallo no
publica el análisis parcial. Cerrar sesión aborta el trabajo. Durante el
arranque se conserva la tarea que crea el hijo hasta recuperar su handle,
incluso ante cancelación directa de asyncio; se termina y recoge antes de
liberar el turno. Regresión con hijo real y pausa artificial en la entrega
del handle; no estima frecuencia de la carrera en un sistema sin instrumentar.

Medición local M3, PyTorch 2.15.0, un hilo CPU, eager, pesos fijados de
#288, c3 generado sin reentrenar. En el entorno neuronal, ejecutar en
procesos separados `python -m tools.studio_bench "$RUN" "$SAFETENSORS" cpu`
y lo mismo con `mps`. Una carga por dispositivo (incluye imports desde el
constructor, no arranque del intérprete; caché de disco sin controlar),
primera pasada y tres calientes de 40 cuadros cada una. Se conserva solo
el extractor congelado: `predict` crea productor e historia en cada pasada.

| Medida | CPU | MPS |
|---|---:|---:|
| Carga / primer embedding (ms) | 2638 / 56 | 2462 / 505 |
| Primera pasada sin carga (s) | 1,171 | 1,395 |
| FPS calientes, mediana [mín, máx] | 35,50 [35,12; 35,59] | 49,13 [45,57; 50,98] |
| Embedding p50 / p95 (ms, mediana entre pasadas) | 27,87 / 28,94 | 19,86 / 25,21 |
| RSS máximo del proceso (MiB, macOS) | 507 | 624 |

FPS incluye lectura BGR y productor, no HTTP/JPEG. Latencia incluye preparación
y normalización. MPS caliente: mediana de medianas ~0,54 ms de entrada
sincronizada, 12,60 ms esperando tras encolar (incluye cálculo en GPU),
0,40 ms de retorno y normalización. Memoria del driver al terminar ~107 MiB,
no sumarla al RSS. CPU reproduce todo el sello; MPS cambia scores hasta
3,24×10⁻⁶, sin cambios de argmax en los 24 cuadros puntuados ni en las
decisiones, cierres o abstenciones. Mantener CPU y aislamiento por trabajo;
un residente compartido exigiría R3 sobre vida útil, cancelación y aislamiento.

OpenCV CPU un hilo, OpenCL desactivado, mismo `synthetic_object_moving`
de 50 cuadros, tres cargas por detector, solo `detect`: mediana de p50/p95
194,4/211,5 ms YOLOX-S (5,06 FPS; 5,06–5,08) y 31,73/32,27 ms NanoDet
(31,38 FPS; 31,33–31,46). No comparar precisión ni extrapolar a V4.

## Ensayo V4 generado

El diseño r2 recibió conformidad técnica de Santiago; la implementación es
parcial y requiere cotejo separado. Solo POSIX, `--actions --generated ...`
con los recursos canónicos de #285, `--dino PYTHON PESOS` y la opción adicional
`--generated-v4-worker SCRIPT`. SCRIPT es código local de confianza, fuera de
Git, **no** un vídeo. No se distribuye con el repositorio. Usa un entorno con
PyAV 19.1.0, OpenCV, NumPy y el entorno neuronal existente, sin descargas.
Sin esa opción no se anuncia el perfil. La cuenta reviewer selecciona V4 y
pulsa el centro del borde inferior del cuadrado. Repetir el anclaje en cada
intento. El navegador no envía vídeo ni ruta.

El trabajador recibe por argumentos un directorio temporal nuevo y los
pesos DINO; por stdin, `x,y` del dibujo. `tools.studio_local.prepared` genera
el MP4, verifica una copia local y deriva por segmentos con el planificador
existente. Se cotejan huellas, geometría e índices/PTS. El permiso de ensayo
lo emite el propio generador: **no** acredita autorización externa. Solo el
dibujo de 50 cuadros, 180×320, 25 Hz, 2 s está disponible con el trabajador
anterior. Con el adaptador local `visual_adapter.py` verificado, el hijo
`tools.studio_batch` admite también 265 cuadros (256+9). Carga una vez DINO
y la cabeza por trabajo, crea un productor nuevo por segmento y traduce
las referencias ya validadas al PTS original. Sin decisión entre segmentos.
La costura y cola suman 80 ms fuera de cobertura entre observaciones.
Salida JSON: `rows` con índice, PTS decimal, JPEG en base64, `boxes`, diagnóstico
del productor y EOF en la última fila; `model` y `profile` identifican la
configuración; `load`, `cpu`, `encoding`, `inference` y `stages` en segundos.
Solo los cierres r1 se envían a la API interna, tras verificar la agenda.
En Acciones observables se pueden revisar; el cierre del dibujo se identifica
por cambio de clase. `generated-v4.db` separa la demo del lanzador anterior.
El reenvío es idempotente. Cancelar detiene el hijo y elimina su directorio;
no deshace entregas ya confirmadas. Ante fallo, reiniciar desde cero.

**Delta de recuperación generado (REQ-M-STUDIO-CANCEL r1).** V4, recuperación
y cancelación requieren una sola cabecera `X-Studio-Job` UUIDv4 canónica
en minúsculas. Cada petición del navegador genera una nueva; cancelar usa la
misma y el mismo principal. Cambiar la base invalida la autorización de la UI.
Salir de sesión o desmontar la recuperación cancela la petición. El servidor
observa la desconexión ASGI durante la recuperación y comprueba la cancelación
antes de cada POST. Una entrega en vuelo puede concluir; actualizar el historial
y reintentar explícitamente. No hay rollback de acuses ni reanudación parcial
del cálculo. Al reiniciar, solo se limpian directorios de sesión `studio-v1-*`
privados marcados y sin bloqueo vivo. Los temporales antiguos sin marca quedan
fuera. No garantiza terminar un hijo huérfano tras SIGKILL.

En el lanzador visual, el padre calcula al arrancar la identidad del adaptador
y cabeza, los hashes ordenados de los derivados y de cada JPEG de evidencia.
Los contrasta al guardar, servir y recuperar; en la recuperación comprueba
también el MP4 actual y el modelo. Incompatibilidad: no reenviar. El trabajador
local continúa siendo código de confianza: esto no autentica cada operación
neural ni aísla un proceso hostil. No usar con medios privados.

macOS: OpenCV 4.14 y PyAV 19.1 cargan libavdevice 61 y 63 con clases Objective-C
duplicadas. En tres lecturas de 265 cuadros generados por orden de importación,
los PTS y BGR fueron idénticos a PyAV aislado; no prueba estabilidad general.
Conservar la sonda de reloj aislada `tools/action_annot_pts.py`. No ocultar el
aviso ni sustituir bibliotecas empaquetadas; la ruta visual aún carga ambas.

DEC-M-VIS r1, propuesta R3 solo generada. `--open-local` abre el navegador y
revela el fichero en Finder; arrastrarlo al acceso valida el token del rol
elegido como antes. No se incluye en la URL. El servidor reconstruye el
productor desde puntuaciones y compara el registro completo por cuadro y EOF.
Perfil = SHA-256 de JSON Python con claves ordenadas de `[asdict(PROFILE), ROI]`;
ROI es `[x,y]` o `["drawing-265-r1",[x1,y1],[x2,y2]]`. El adaptador visual
añade a la lista antes de calcular la huella `"drawing-source-r1"` y la
lista ordenada de pares SHA-256 `[original,derivado]`. La identidad del
modelo incluye adaptador y cabeza. El archivo SQLite adyacente `.drawings.db`
guarda solo resultados generados V4, con clave por contenido (incluye JPEG,
reloj, trayectoria si existe, fuentes en el lote visual y eventos). Un mismo
evento no puede sobrescribir evidencia diferente. Se guarda antes de enviar;
si falta acuse, «Recuperar entrega pendiente» valida de nuevo el contenido
y el productor, y reenvía eventos sin recalcular la inferencia. No se reanuda
inferencia parcial: seleccionar de nuevo y autorizar desde el inicio.
Límite 32768 páginas; caducidad lógica al acceder según retención local
(7 días por defecto). Retirar elimina el resultado y sus repeticiones, no la
auditoría ni las copias ya abiertas en otras pestañas. El historial de otros
perfiles sigue en memoria. Solo reviewer con el perfil habilitado accede al
archivo; los símbolos de #285 se reconstruyen desde el ejemplo verificado.
En Studio se muestra la decisión al cargar la imagen de confirmación,
sin certificar atención humana ni cambiar la API de revisión independiente.

**Selector visual.** Al arrancar se crean `dibujo-50.mp4` y `dibujo-265.mp4`
junto al fichero de acceso. Arrastrar al selector o elegir una copia.
Se coteja en la pestaña con el catálogo de este proceso; el servidor exige
la huella correspondiente a la cantidad de bases, vuelve a verificar su
copia local antes de derivar y contrasta el origen devuelto. Solo hay una
fuente generada por longitud. No se envían rutas ni vídeos. La selección de
perfil directa utiliza esas mismas copias. TRAIN, DEV y TEST siguen fuera.

Medición adicional en M3, macOS 27.2.1, Torch 2.15, mismo trabajador r2 de
50 cuadros y base (90,200), un proceso con una pasada inicial por dispositivo
excluida y tres repeticiones intercaladas, recargando modelo. Pared del
trabajador sin arranque del proceso ni UI: CPU 1,663 s (1,653–1,687), MPS
1,301 s (1,288–1,325); inferencia mediana 1,551/1,088 s. Decisiones y cuadros
iguales, diferencia máxima de puntuación 2,27e-6. No equivalencia numérica:
Studio mantiene CPU. RSS máxima acumulada del proceso mixto 689 MB, no es
memoria atribuible a cada dispositivo. Sin extrapolación a vídeo real.

DEC-M-V4-COMPAT r1 aceptada solo para generados: plantilla 24×24 encima de la base manual,
correlación radio 14, rival 3, textura .025, error .18 y separación .001.
Pérdida o discontinuidad: abstención hasta nuevo segmento anclado. LK de
base bidireccional de 15 puntos, movimiento en ventana causal de cinco,
CLS DINOv2-Small normalizado con letterbox. Orden: 15 de movimiento
(asinh de 0–11 y 13 divididos por 4), 384 CLS ×.25, 1536 diferencias
ordenadas, 8 de anclaje y 12 de flujo ×4. Cabeza 1955→24 tanh→3 congelada.
Perfil del laboratorio sin cambios. No se carga el replay para inferir.
Desde descriptores DEV, 1865 ventanas, 1849 filas puntuadas, diferencia
máxima de probabilidad 4.03e-16, estructura idéntica. ZIP y cabeza cotejados
con las huellas externas: las cuatro matrices DEV y diez agendas coinciden.
Faltan píxeles y generador histórico de trayectorias para acreditar paridad.

Mac M3, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14, Torch 2.15, CPU un hilo,
Chromium local. Tres procesos tras cancelar un intento, mismo dibujo y base
(90,200). Desde pulsar hasta primera imagen decodificada y dos callbacks
de animación: 5.531/4.613/4.297 s (servidor 5.447/4.541/4.227). No incluye
selección humana, arranque del servidor ni reproducción posterior. Medianas
en s: carga 2.322, generación/copia/plan/derivación .036, lectura .009,
DINO 1.499, movimiento y flujo .109, cabeza .005, productor y auxiliares
.003, JPEG .010. Hay además arranque del hijo, IPC, persistencia y transporte.
No se suman medianas. Tres pares CPU/MPS previos con el mismo dibujo y
extractor, sin UI: diferencia máxima 2.27e-6, 4 calentamientos, 23 lift y
23 place por ejecución; no igualdad bit a bit. Mantener CPU. Un cierre y una
abstención EOF son salidas sobre un dibujo, no eficacia. macOS advierte de
clases AVFoundation duplicadas entre PyAV y OpenCV; aislar antes de promoción.

Pendiente: concesión real por material, aislamiento y revocación, selección
POSIX autorizada, auditoría y recuperación de residuos tras caída abrupta,
navegación global y reanclaje por segmentos, cadena de origen y paridad del
extractor completo. Sin TEST ni habilitación privada.

## Preparación temporal de vídeos generados

Con el entorno de desarrollo, PyAV 19.1.0, POSIX y la consola compilada, ejecuta desde la raíz en macOS

```bash
.venv/bin/python -m tools.studio --rehearse-import --open-local
```

En macOS también puedes abrir **Sanvic-Studio.command** desde la raíz.
Usa `.venv/bin/python` o `SANVIC_PYTHON` y recompila si faltan los archivos
de salida o el código de la consola es posterior. Requiere dependencias ya
instaladas. No descarga modelos ni evita el inicio de sesión.
En Linux omite `--open-local`. Elige **Revisión** y usa el archivo de acceso
de la sesión. En **Analizar vídeo** abre **Preparar un vídeo largo**, elige
un dibujo y autoriza una preparación. El cambio de vídeo borra la autorización.
Al terminar, compara los índices y los tiempos del primero y último cuadro
de cada tramo. Para 600 cuadros son 256 + 256 + 88, para 1500 son cinco
tramos de 256 y uno de 220. A 25 Hz quedan fuera de evaluación 40 ms por
unión y 40 ms de cola. Son tiempos de reproducción, sin etiquetas de acciones.

El servidor crea los ejemplos al arrancar en la carpeta privada de sesión.
La opción está apagada por defecto. El navegador recibe el catálogo con el
rol reviewer. Solo solicita una huella del catálogo con finalidad fija y
UUIDv4. El endpoint de preparación no recibe rutas, archivos ni pesos.
La operación queda ligada al principal y al contenido, con vigencia máxima de
60 s y límite de 1024 identificadores consumidos o cancelados por sesión de
servidor. Al agotarlos, reinicia Studio. Retirar el permiso cancela el trabajo en curso.
**Bloquear este vídeo** además impide prepararlo otra vez con ese usuario en
el mismo servidor, incluso en otra pestaña. **Volver a habilitar vídeo**
permite una autorización nueva. El servidor exige la revisión actual del
permiso en ambos cambios y descarta solicitudes anteriores. Si otra pestaña
ha cambiado los permisos, vuelve a iniciar sesión para actualizar el catálogo.
Una nueva preparación requiere otra autorización. La sesión comparte el
turno de procesamiento con los análisis y la recuperación.

Una copia verificada alimenta un proceso local que contrasta los mapas, la
geometría, los PTS y las huellas, manteniendo un derivado a la vez. El tamaño
mostrado corresponde al MP4 del tramo mayor. El tiempo cubre la comprobación
del hijo, sin arranque ni copia inicial. La respuesta contiene solo métricas
y tiempos. Se eliminan los temporales antes de devolver resultados. Si falla
la limpieza y persiste el directorio, se bloquean nuevas preparaciones hasta
reiniciar. Los dos originales generados se conservan hasta cerrar la sesión
del lanzador. No se escribe en el historial V4.

El ensayo no concede acceso a material privado. No implementa todavía la
autorización externa por titular y medio, auditoría persistente de permisos,
admisión de fuentes reales ni NTFS.
Se conserva la validación independiente de DEC-M-STUDIO-LOCAL r2.

### Muestreo opcional y cámara simulada

```bash
./Sanvic-Studio.command --dino "$SANVIC_NEURAL_PYTHON" "$SANVIC_DINO_WEIGHTS"
```

El intérprete neuronal necesita también PyAV y las dependencias de Studio.
Activa el muestreo antes de autorizar. Se decodifican los primeros 25 cuadros
de cada tramo para la red (75/600 o 150/1500). DINOv2 compara descriptores
normalizados de cuadros completos consecutivos y muestra la mayor distancia
euclídea por tramo. Un cambio alto no acredita una acción. Si ya usas el
lanzamiento de V4 con `--actions`, `--generated`, `--dino` y el adaptador
local `visual_adapter.py`, añade `--rehearse-import`. En este caso se usa
V4 con la base conocida del dibujo al inicio de cada tramo, reloj local,
reinicio y fin de muestra independientes. Se comprueba cada decisión y se
cuentan cuadros puntuados. Sin guardar eventos ni extrapolar al vídeo
completo. Se mantiene el límite de 60 s incluso en equipos lentos.

La cámara simulada genera un flujo de vídeo local desde un lienzo del
navegador, a 25 Hz nominales. Se detiene al pulsar el botón, al salir de
la vista o a los 60 s. No usa dispositivos ni se conecta a inferencia.

Con PyAV, ejecutar `python -m pytest -q tests/test_studio_import.py`.
Para la prueba de navegador, usar `SANVIC_IMPORT_REHEARSAL=1` al ejecutar
Playwright con Studio compilado y el intérprete local en `SANVIC_PYTHON`.

## Caducidad de la sesión en el laboratorio generado

Tras la espera por el turno se valida de nuevo la credencial antes de comenzar.
Durante la inferencia V4 o DINO-CPU, la espera se limita al tiempo restante y
se revisa el reloj como máximo cada 500 ms mientras el bucle pueda ejecutarse.
La caducidad cancela el trabajo, espera la recogida del proceso hijo y libera
el turno. El flujo comprueba la credencial antes de entregar cada fila. Una
respuesta ya iniciada puede terminar sin resumen final. No se retiran los
eventos admitidos previamente. Este control de caducidad no sustituye la
revocación por medio de la futura admisión DEV.

## DEC-M-STUDIO-LOCAL r2 (propuesta R3)

Ampliación de DEC-M-STUDIO r1, desactivada. Solicitud conjunta a Santiago:
aceptar o señalar discrepancias sobre este bloque completo antes de conectar
medios. El acuerdo de diseño no sustituye el cotejo del código ni el permiso
humano por material. No autoriza captura, piloto ni evaluación independiente.

1. Selección en proceso local POSIX, directorio privado propio 0700 permitido
   explícitamente fuera de Git/sincronización, archivo ordinario 0600. Rechazar
   enlaces, rutas externas o de red y cambios de identidad. Sin ruta o carga
   HTTP. Verificar permiso de uso, finalidad, titular, caducidad y SHA-256
   independiente antes de decodificar. Comprobar descriptor y camino al abrir
   y cerrar, SHA de copia y original, no modificar original. Identificador
   opaco por trabajo; denegar por defecto. Navegador solo loopback autenticado,
   sin tokens en URL, historial, logs o almacenamiento web. Para facilitar acceso,
   proponer que el lanzador abra la URL y señale el archivo temporal de acceso
   sin copiar credenciales al portapapeles. Mantener roles existentes; lectura
   de alertas no concede acceso a medios. Revalidar principal, concesión y
   revocación en cada lectura; auditoría sin imágenes.
2. Una sesión y una barra de tiempo original. `inspect_plan`/`plan_segments`
   de #299, `derive` y orientación #298, relectura y verificación de mapas con
   [sesiones largas](ACTION_LONG_SESSIONS.md). Una pista, matriz constante
   admitida, normalizar antes de marcar la ROI; conservar índice, ticks, base,
   PTS, hash, geometría, exposición y procedencia por segmento. Rechazar
   cambios de matriz, relojes ambiguos o no representables. Máximo 256 cuadros
   por derivado, primer índice ≤4096, total ≤4352 y demás límites vigentes.
   Mostrar duración y presupuesto antes de procesar. Una cola serial y un
   derivado temporal por turno; navegación global por mapa, regeneración
   verificada bajo demanda. Para más de 4352 rechazar antes de inferir;
   ampliar solo con otra revisión del planificador, nunca trocear a ciegas.
3. Prefijo, costura técnica y cola se contabilizan aparte, no son fondo ni
   cortes físicos. Documentar cortes reales por revisión de los dos lados con
   índice y PTS; ante duda interrumpir y marcar desconocido. Reiniciar historia,
   referencia y productor por segmento/discontinuidad sin enlazar decisiones
   ni extrapolar cobertura. No borrar FN de eventos completos entre costuras.
   No convertir confirmación en cierre sin borde válido. Censura r1 intacta.
4. V4 requiere paquete verificado, inventario NPZ sin pickle, formas y valores
   finitos, código/entorno congelados, paridad DEV desde descriptores sin fit,
   prueba causal sin etiquetas ni cuadros futuros, ROI inicial manual explícita
   y cotejo de reinicios. Única candidata `head-flowbase_strict.npz`. Sin
   autorización de promoción. Etiquetar procedencia por ejecución: replay,
   inferencia nueva generada o privada autorizada. Separar no cubierto,
   abstención, confirmación y cierre; entrega a revisión solo bajo contrato r1.
5. Un trabajo por proceso. Cancelar por propietario, desconexión, salida,
   caducidad o error: detener hijo, liberar detector, invalidar accesos,
   eliminar copia, derivados y ROI. Antes de reiniciar limpiar solo temporales
   propios identificados, reautorizar y recalcular desde cero. Sin guardar
   vídeo, embeddings ni historial adicional. Propuesta de registro mínimo
   de alta, denegación, cancelación, revisión y limpieza por ID opaco, sin
   rutas ni secretos; asociar persistencia e idempotencia a API/SQLite vigente,
   sin borrar auditoría al revocar medios. Aplicar retención y borrado lógico
   vigentes, registrar fallos de limpieza y bloquear reuso hasta resolverlos.
6. Aceptación previa: acceso cruzado denegado incluso tras revocación, fichero
   sustituido rechazado, reloj íntegro y exposición reconciliada, cancelación
   en arranque e inferencia sin hijos ni restos, reinicio y reenvío idempotentes,
   sin acceso externo. `tools.studio_segments.rehearsal` solo crea material
   generado; PyAV 19.1.0, 12/265/600 cuadros, 5/30/24 FPS, horizontal, giro
   de cuarto de vuelta y vertical. No es un importador privado.
