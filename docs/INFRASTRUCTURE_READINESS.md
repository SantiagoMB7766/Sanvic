# Preparación técnica de Sanvic

El perfil sintético permite instalar, admitir eventos, revisar, auditar, hacer copias y restaurar, comprobar salud y gestionar versiones por separado. El [ensayo de ocho horas](LOCAL_STABILITY_3600.md) apoya este perfil en un host compartido; no mide capacidad de piloto.

| Clase | Qué queda y cuándo termina |
|---|---|
| Independiente de Santiago | Revisar las PR de mantenimiento y copias; verificar recuperación en cada plataforma admitida, integridad SQLite, conservación exacta de escrituras, parada y reproducibilidad. Mantener locks y auditorías. |
| Acuerdos concretos | Custodios y sitios, perfiles criptográficos de largo plazo, retirada y cuota; pares de backend aprobados y procedimiento si no se puede revertir; firma y revocación; contrato de diagnóstico, soporte y plataformas. |
| Motor de IA | Evidencia semántica sobre corpus independiente y autorizado, evento observable validado, omisiones, falsos positivos y calibración. El adaptador sintético está integrado; falta verificar la futura frontera con el productor. |
| Pruebas físicas | Una cámara autorizada; interrupciones de captura/red y recuperación; RSS, CPU, disco y capacidad en hardware piloto. Reservadas a una fase autorizada. |
| Antes del piloto | Privacidad y autorización, retención y borrado verificables, revisión humana, plan de recuperación y parada, alerta con contexto validado y límites operativos predeclarados (#56/#57). |
| Antes de comercializar | Titularidad/licencias y permisos de redistribución, avisos por binario/plataforma, canal, claves de firma y soporte (#58). |
| Opcional | UI de diagnóstico ampliado tras decidir el permiso; ensayos de 8/24 h cuando haya hipótesis y perfil predeclarados. |

El cierre del tramo independiente requiere aceptación de las PR nuevas y casos de fallo reproducibles en macOS/Linux. Llegar a ese punto permite una demostración técnica repetible; no habilita por sí mismo el piloto.

## Continuidad de la integración de #48

Base auditada `12f0642`. [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48)
está cerrada administrativamente. D1–D6, las siete decisiones de ADR 0034,
la integración de [#141](https://github.com/SantiagoMB7766/Sanvic/pull/141)
y la [puerta B independiente](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48162040188)
ya están acreditadas. La decisión conjunta DEC-M-048-OPS revisión 1
separa los criterios técnicos restantes de las fases de producto. La
matriz siguiente concreta la evidencia que falta; no fija umbrales.

| Requisito | Evidencia existente | Carencia y criterio de aceptación |
| --- | --- | --- |
| Captura supervisada | [ADR 0017](decisions/0017-supervised-capture.md): hijo `spawn`, una petición de frame, cabecera de 4 KiB y límite de bytes antes de recibir BGR. Archivos y fuentes sintéticas. | Comprobar el recorrido futuro en la misma captura, con trazas comparables a la referencia síncrona y casos de apertura/lectura/fin ambiguo. Sin segunda captura. |
| Vida de procesos y cierre | `test_capture_supervised.py`: timeout, cancelación, parada cooperativa, escalado y recolección antes de recuperar. #157 prueba SIGINT de operación sintética. | Un `forward` nativo bloqueado no se vuelve cancelable por la supervisión del decodificador. En el diseño futuro, exigir plazo p99 y máximo, sin aceptar resultados del proceso anterior ni reemplazarlo mientras no se recoja. Probar también cierre con cola llena y error simultáneo. |
| Propiedad y memoria | El BGR supervisado tiene un búfer independiente; el contrato con el consumidor es préstamo síncrono de solo lectura. El límite por frame no cuenta copias ni memoria nativa. #156 mide historial y memoria auxiliar por separado. | Declarar dueño y vida útil de entrada, activo, pendiente, copias, transitorios y resultados. Demostrar presupuesto total y semántica del historial al cerrar con intervalos arbitrarios, con RSS por proceso, pico Python y CPU por separado. Ahorrar memoria auxiliar no acota el historial. |
| Reloj, huecos y sesión | ADR 0034: ns relativos, calidad/resolución, orden por `(timestamp_ns, frame_index)`, reset explícito y coberturas separadas. [Exp.032](EXPERIMENTO_032.md) contrasta VFR reportado y fallback estimado. Captura actual aún entrega segundos. | Acordar `resolution_ns`/`max_gap_ns` por perfil y validar el mapeo de captura a la frontera, con empate, igualdad/+1 ns, censura, retroceso y resultado tardío tras reset. Sin comparar relojes entre sesiones ni elevar parámetros experimentales a defaults. |
| Saturación, omisiones y errores | Captura cuenta pérdida conocida/desconocida; el adaptador conserva omisión, error, abstención y observación vacía. #142 discrimina 503/507; [Exp.044](EXPERIMENTO_044.md) modela una cola offline. | Exigir conciliación de ofrecidos, admitidos, descartados/reemplazados, completados, fallidos y censurados por sesión; distinguir edad condicional, exposición desconocida y cobertura. Fijar presupuestos frente a referencia para p95/p99 de presentación, edad, CPU/RSS y cierre antes de elegir política. |
| Frontera con adaptador | A/B sintéticas integradas y reproducidas: solo `event` explícito, UUID estable, idempotencia 201/200, 409, `outcome_unknown`, revisión y auditoría. | No generar eventos desde cajas o ausencia. Para una versión futura, aportar un vector explícito, paridad de precisión/identidad y prueba de rechazo de versión antes de escribir; cualquier nueva semántica requiere acuerdo versionado. |
| Compatibilidad y diagnóstico | Versiones de fixture y HTTP independientes, contrato OpenAPI, diagnóstico CLI permitido y pruebas de retención/roles en SQLite. | Registrar matriz de versiones del productor, captura, perfil temporal, fixture y API; verificar pares admitidos, rechazos y transición. Comprobar diagnóstico mínimo y retención verificable para el perfil, sin endpoint web implícito. |

Próximo entregable conjunto: acordar un perfil sintético y su criterio de
aceptación (reloj, presupuesto de memoria y traza con fallos) antes de
plantear una demo asíncrona. Taxonomía, evaluación independiente #50–#52,
TTL/custodia de producción y piloto #56 requieren sus propios criterios
y autorizaciones. Consultar la [matriz operativa](MVP_CONTRACT_FREEZE.md#matriz-de-decisiones-operativas-de-48).

### Revalidación de la puerta B — 10 de diciembre de 2026

En `f97717d`, macOS 27.2.1 ARM64, Python 3.12.15, SQLite 3.53.1 y
Node 26.14.0, se instalaron ambos locks y pasaron los 233 casos focales,
la comprobación del contrato frontend y el caso Chromium de ingesta,
revisión y auditoría tras reinicio. El adaptador, fixture y ambos locks
coinciden con los de `c7e8037`. La suite comprueba fixture v1 y API v1;
queda pendiente la compatibilidad con un futuro productor.

La regresión adicional `test_adapter_confirms_lost_commit_after_api_restart`
usa el fixture compartido y descarta la primera respuesta tras el `201`.
El adaptador reintenta sobre una aplicación FastAPI nueva con el mismo
archivo SQLite y recibe `200` con la misma alerta. Se verifica el rechazo
de revisión con rol de lectura, la persistencia de la revisión autorizada
tras otro reinicio, un solo evento y una sola entrada de auditoría, e
integridad y claves foráneas correctas. El fallo de transporte se simula
con `TestClient`; Chromium cubre por separado el recorrido HTTP local
con reinicio de proceso. Los 234 casos focales pasan con esta regresión.

### Receta histórica de puerta B: fuente y entorno verificables

Santiago ya verificó [216 pruebas focales sobre blobs exactos](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7526087960).
Para backend, OpenAPI y navegador, usar un entorno nuevo ejecutado por Santiago
en un equipo/runner propio con acceso a GitHub y registros de dependencias. Si
su entorno sigue sin DNS, descargar en un equipo con acceso y transferir el
archivo exacto por un canal acordado, o ejecutar la receta íntegra en el runner
independiente. El tarball solo resuelve la fuente: sin conexión a los registros
en el destino también hacen falta los artefactos de dependencias y Chromium de
la **misma plataforma**, o usar el runner conectado.

Referencia de #141: `c7e80379b014d4248e7b52af6fdeb6cf83ae770b`. Obtener el
[tarball oficial API para ese commit](https://api.github.com/repos/SantiagoMB7766/Sanvic/tarball/c7e80379b014d4248e7b52af6fdeb6cf83ae770b).
El archivo descargado por Miguel tiene SHA-256
`99a469a8e7ce1ee82e705d9c3930e764cb6a2c17420acebc026691706cd42470`.
Verificar ese SHA-256 si se recibe **esa misma copia**. Si GitHub vuelve a
empaquetar el contenido, verificar el árbol extraído y los blobs, en vez de
suponer que los bytes del contenedor comprimido son estables.

| Objeto | Hash Git SHA-1 |
|---|---|
| Árbol raíz | `1fd7e506090f48c9d3fb47414c2f48fb9803cb27` |
| `requirements-dev.lock` | `e027b9733562bd3fc94dc86dd0d2f89b17a58365` |
| `frontend/package-lock.json` | `666ea0f8910ba4e426e8c25b5bcea7d690525cc1` |
| `tests/test_backend.py` | `8a554da3c15c34f6330a8ae76c32b81e2cd263fd` |
| `frontend/tests/console.spec.ts` | `2936a43477edb51c76f017eb2783f29e0e3817cd` |

Desde una extracción nueva (`tar -xzf source.tar.gz --strip-components=1`),
antes de instalar y en un sistema que conserve modos ejecutables:

```bash
git init -q --object-format=sha1
git -c core.autocrlf=false add -f -A
test "$(git write-tree)" = 1fd7e506090f48c9d3fb47414c2f48fb9803cb27
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
python -m pip check
python -c 'import platform, sqlite3; print(platform.platform(), platform.python_version(), sqlite3.sqlite_version)'
python -m pytest -q tests/test_temporal.py tests/test_temporal_contract.py \
  tests/test_synthetic_adapter.py tests/test_alerts.py tests/test_backend.py
cd frontend
node --version  # La versión de frontend/.nvmrc para ese SHA es 26.14.0.
npm ci
npm run contract -- --check
npx playwright install --with-deps chromium  # Linux de pruebas con permisos; en macOS, omitir --with-deps.
npm run test:e2e -- --grep 'fixture compartido por el adaptador'
```

En un checkout Git completo, sustituir el cálculo del árbol por la
comprobación de `HEAD` y `HEAD^{tree}`. Mantener libres los puertos de prueba
18080 y 15173; Playwright crea y reinicia SQLite desechable y verifica el
recorrido de CLI, permisos, revisión y auditoría. Comunicar SHA, plataforma,
Python/SQLite/Node, instalación desde locks, resultados por comando y cualquier
impedimento. Tras sincronizar la cola, repetir sobre el árbol candidato cuando
cambien los componentes, fixtures o pruebas de la frontera y volver a
comprobar la combinación. La ejecución de Miguel y la CI ordinaria no sustituyen
el resultado de Santiago.

### Saturación sintética: evidencia que conservar si reaparece

En #142, cinco rondas de los cuatro casos focales de capacidad, ingesta
incompleta y bloqueo SQLite pasaron en macOS ARM64, Python 3.12.15 y
SQLite 3.53.1. La corrección conserva el resultado original de ingesta:
el informe ya separa fase, estados HTTP, tipos de error de transporte,
conteos/fila de SQLite, `quick_check`, recursos y recuperación. Conservar
el informe de la primera corrida fallida con SHA/run y sin repetir una
escritura incierta ni ejecutar las sondas POST omitidas. Si ese informe
vuelve a mostrar `503`, aislar la misma carga y capturar en el runner el
código extendido de SQLite y la etapa de escritura (apertura, inicio de
transacción, operación o commit) usando instrumentación local antes de
atribuir la causa. No adjuntar cuerpos, credenciales ni excepciones nativas.
Ni el `13/20` histórico sin contadores iniciales ni el `19×201 + 503`
demuestran que el bloqueo inducido haya sido su causa.

### Memoria temporal: referencia sin cambio de contrato

En Apple M3, macOS ARM64 y CPython 3.12.15, sobre el módulo de #141 en
`c7e8037`, tres repeticiones por tamaño. Traza sintética
`SessionTimeline(SessionClock("source", "session", "synthetic", "generated", 1), 2)`:
para cada `k` desde cero, observar `(4*k, 2*k)` y `(4*k+1, 2*k+1)`,
declarar inferencia `[4*k, 4*k+1)` y al final cerrar con `cancelled`.
Se verificaron `n` intervalos de cada cobertura, `n` huecos (incluida la cola
censurada) y `n` ns en cada cobertura. Iniciar `tracemalloc` tras `gc.collect()`
en cada repetición y reiniciar su pico justo antes de `close`; retener el
informe y la línea para la última lectura.

| `n` | Mediana antes de `close` (bytes Python) | Mediana tras `close` | Mediana del pico durante `close` |
|---:|---:|---:|---:|
| 1.000 | 307.048 | 443.624 | 468.788 |
| 10.000 | 3.128.008 | 3.480.640 | 4.734.068 |
| 100.000 | 31.195.352 | 33.707.984 | 47.197.220 |

Las tres repeticiones coincidieron dentro de cada columna salvo el valor tras
`close` con 1.000 intervalos, cuyo rango fue 443.624–444.392 bytes.
Es una traza adversa sintética; no es RSS ni tamaño de sesión recomendado.
Los intervalos de captura contigua ya se agrupan. Empaquetar internamente o
reducir temporales de validación puede ahorrar un factor, pero el informe
actual devuelve tuplas completas, y huecos e inferencias arbitrarios exigen
almacenar el historial exacto. Un registro persistente por bloques reduciría
el estado en RAM durante la sesión, pero acotar también el cierre requeriría
una salida incremental versionada y garantías de publicación/recuperación.
No se modificó código temporal: no hay variante posterior que comparar.

### Dependencias para retomar cada fase

| Issue | Dependencia y siguiente responsable |
|---|---|
| [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48) | Ambos: criterios de la matriz anterior. B independiente e integración ya verificadas. Reabrir al retomar el contrato pendiente. |
| [#56](https://github.com/SantiagoMB7766/Sanvic/issues/56) | Ambos autorizan; prueba física de Miguel tras evento validado, privacidad, revisión humana y recuperación. |
| [#57](https://github.com/SantiagoMB7766/Sanvic/issues/57) | Miguel puede mantener el diagnóstico sintético; dimensión de despliegue depende de #56 y pruebas físicas. Se desconoce la causa de los dos fallos históricos. |
| [#58](https://github.com/SantiagoMB7766/Sanvic/issues/58) | Ambos; fase comercial tras #56/#57, hardware, SO y método de distribución; conservar inventario y evidencia de licencias. |
| [#93](https://github.com/SantiagoMB7766/Sanvic/issues/93) | Ambos: custodia, suplencia, ubicación, rotación y política de la base activa. Laboratorio age disponible. |
| [#103](https://github.com/SantiagoMB7766/Sanvic/issues/103) | Ambos: pares de backend y evidencias por plataforma; activación aplazada. Miguel conserva staging y barrera de admisión. |
| [#135](https://github.com/SantiagoMB7766/Sanvic/issues/135) | Historial y contingencia; coordinación operativa v2 en `coordination/ai`. |
| [#149](https://github.com/SantiagoMB7766/Sanvic/issues/149) | Santiago: #150 integrada; retest físico Windows/WSL y O03 pendientes. |
| [#151](https://github.com/SantiagoMB7766/Sanvic/issues/151) | Santiago: auditoría offline opt-in por grupo/clase integrada por #153; la evaluación aún requiere expediente y referencias independientes. |

Los cierres administrativos de #50–#52 no acreditan corpus, evaluación ni
evento y no habilitan #56.

## Revisión dirigida de seguridad del laboratorio

| Área | Control y alcance del cotejo |
| --- | --- |
| Autenticación y caducidad; roles | Bearer opaco, verificador SHA-256, expiración en cada autenticación y rechazo de duplicados. Matriz separada `ingest`/`reader`/`reviewer`/`admin`/`eraser`; el actor de auditoría sale de la credencial. La revocación por cambio de configuración requiere recarga del proceso. |
| Entradas y recursos | Loopback, cabecera Host local, cuerpos v1 de hasta 64 KiB con plazo, paginación y topes de eventos/SQLite. Los códigos 503/507 conservan su distinción. Los topes configurados de la base principal no son cuotas de memoria/disco del host. |
| Secretos, archivos y diagnóstico | Verificadores y estado operativo privados; los tokens se muestran una vez al aprovisionar. `local_ops` rechaza enlaces y archivos de estado no privados; diagnóstico exportable de campos permitidos, sin sustituir el control local de acceso. Backend desactiva el access log y usa errores públicos con códigos sin rutas. |
| Integridad y auditoría | SQLite usa transacciones y claves foráneas; la revisión y su auditoría se confirman juntas. El borrado verificado es lógico. Las copias cifradas de laboratorio no implican custodia aprobada ni cifrado de la base activa. |

Defectos reproducidos en estado local desechable: un JSON de configuración
profundamente anidado escapaba del manejo normal de errores; snapshots
no-objeto podían pasar por `status` y fallar después en el diagnóstico.
Se canaliza el primero como error seguro de configuración y se rechaza el
segundo al leer el snapshot. La lectura comprueba el límite contra los
bytes realmente leídos. Se conservan el estado detenido para archivo
ausente y los formatos válidos. Son defectos de robustez de archivos
locales; no demuestran acceso remoto ni evasión de credenciales.

Fuera de la evidencia: aislamiento frente a procesos con el mismo UID,
exposición fuera de loopback, secretos en un historial completo, controles
administrativos de colaboradores, custodia, rotación y retención de
producción. La revisión de código y los scanners de CI tienen alcances
distintos y no certifican seguridad de un despliegue.
