# Preparación técnica de Sanvic

El perfil sintético permite instalar, admitir eventos, revisar, auditar, hacer copias y restaurar, comprobar salud y gestionar versiones por separado. El [ensayo de una hora](LOCAL_STABILITY_3600.md) apoya este perfil en un host compartido; no mide capacidad de piloto.

| Clase | Qué queda y cuándo termina |
|---|---|
| Independiente de Santiago | Revisar las PR de mantenimiento y copias; verificar recuperación en cada plataforma admitida, integridad SQLite, conservación exacta de escrituras, parada y reproducibilidad. Mantener locks y auditorías. |
| Acuerdos concretos | Custodios y sitios, perfiles criptográficos de largo plazo, retirada y cuota; pares de backend aprobados y procedimiento si no se puede revertir; firma y revocación; contrato de diagnóstico, soporte y plataformas. |
| Motor de IA | Evidencia semántica sobre corpus independiente y autorizado, evento observable validado, omisiones, falsos positivos y calibración. Definir el adaptador y congelar versiones con Santiago. |
| Pruebas físicas | Una cámara autorizada; interrupciones de captura/red y recuperación; RSS, CPU, disco y capacidad en hardware piloto. Reservadas a una fase autorizada. |
| Antes del piloto | Privacidad y autorización, retención y borrado verificables, revisión humana, plan de recuperación y parada, alerta con contexto validado y límites operativos predeclarados. Issues #56 y #57 abiertas. |
| Antes de comercializar | Titularidad/licencias y permisos de redistribución, avisos por binario/plataforma, canal, claves de firma y soporte. Issue #58 abierta, sin release. |
| Opcional | UI de diagnóstico ampliado tras decidir el permiso; ensayos de 8/24 h cuando haya hipótesis y perfil predeclarados. |

El cierre del tramo independiente requiere aceptación de las PR nuevas y casos de fallo reproducibles en macOS/Linux. Llegar a ese punto permite una demostración técnica repetible; no habilita por sí mismo el piloto.

## Continuidad de la integración de #48

Base comprobada `37878aaf6795269f8d46c5d08aeef79d36886b7e`.
Orden de revisión e integración, con autorización de Miguel, base estricta
y CI verificada después de cada paso: [#139](https://github.com/SantiagoMB7766/Sanvic/pull/139)
→ [#142](https://github.com/SantiagoMB7766/Sanvic/pull/142)
→ [#143](https://github.com/SantiagoMB7766/Sanvic/pull/143)
→ [#152](https://github.com/SantiagoMB7766/Sanvic/pull/152) (prueba del watchdog)
→ [#141](https://github.com/SantiagoMB7766/Sanvic/pull/141).
#141 requiere primero la puerta B independiente. [#150](https://github.com/SantiagoMB7766/Sanvic/pull/150)
es entrega de Santiago posterior a la cola. Ver la [matriz operativa](MVP_CONTRACT_FREEZE.md#matriz-de-decisiones-operativas-de-48)
y [READMEAI.md](../READMEAI.md) para el relevo.

### Puerta B independiente: fuente y entorno verificables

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

### Issues abiertas en la revisión

| Issue | Dependencia y siguiente responsable |
|---|---|
| [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48) | Ambos: B independiente, aceptación de la cola y resolución explícita de la matriz operativa. Miguel publica el candidato; Santiago ejecuta la reproducción. |
| [#56](https://github.com/SantiagoMB7766/Sanvic/issues/56) | Ambos autorizan; prueba física de Miguel tras evento validado, privacidad, revisión humana y recuperación. |
| [#57](https://github.com/SantiagoMB7766/Sanvic/issues/57) | Miguel puede mantener el diagnóstico sintético; dimensión de despliegue depende de #56 y pruebas físicas. Se desconoce la causa de los dos fallos históricos. |
| [#58](https://github.com/SantiagoMB7766/Sanvic/issues/58) | Ambos; fase comercial tras #56/#57, hardware, SO y método de distribución; conservar inventario y evidencia de licencias. |
| [#93](https://github.com/SantiagoMB7766/Sanvic/issues/93) | Ambos: custodia, suplencia, ubicación, rotación y política de la base activa. Laboratorio age disponible. |
| [#103](https://github.com/SantiagoMB7766/Sanvic/issues/103) | Ambos: pares de backend y evidencias por plataforma; activación aplazada. Miguel conserva staging y barrera de admisión. |
| [#135](https://github.com/SantiagoMB7766/Sanvic/issues/135) | Canal permanente de ambos. |
| [#149](https://github.com/SantiagoMB7766/Sanvic/issues/149) | Santiago: #150 tras la cola y verificación física Windows/WSL solicitada; sin avance de O03 acreditado. |
| [#151](https://github.com/SantiagoMB7766/Sanvic/issues/151) | Santiago: auditoría offline opt-in por grupo/clase reservada; el expediente externo sigue sin localizarse. No depende del adaptador sintético. |

Los cierres administrativos de #50–#52 no acreditan corpus, evaluación ni
evento y no habilitan #56.
