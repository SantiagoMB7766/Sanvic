# Acciones observables · demo local r1

[DEC-M-ACTION-DELIVERY r1](https://github.com/SantiagoMB7766/Sanvic/issues/280)
con el productor de #282 y la variante de API de #284. Entorno de desarrollo
macOS/Linux, Python 3.12 y Node según `frontend/.nvmrc`. Desde la raíz:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
npm --prefix frontend ci
npm --prefix frontend run build
```

Arranque (también para reiniciar):

```sh
.venv/bin/python -m tools.action_demo
```

1. Abrir la URL de loopback impresa, incluido `?actions=1`. En el archivo
   temporal `access.json` indicado, copiar el valor de `reviewer` al acceso
   de revisión. `reader` solo consulta; `audit` corresponde al área de auditoría.
   Las credenciales rotan en cada arranque, caducan en 24 h y no deben compartirse.
2. Entrar en **Acciones observables**. En una base nueva se muestra **Levantar**
   `[9007199254740993, 9007199454740993)` ns. Pulsar **Preparar decisión**
   y **Enviar decisión**. Con los valores iniciales queda **Confirmada**, revisión 1.
3. Ctrl+C y repetir el comando. Usar la nueva URL y credencial. La misma
   alerta conserva la revisión y hay una sola decisión de auditoría. SQLite
   reside en `~/.sanvic-action-demo/actions.db` con retención de siete días;
   `--state /ruta/privada/nueva` permite otra base aislada (directorio propio 0700).

## Evidencia y límites

El arranque llama por ASGI a `POST /api/v1/action-events` con la credencial
de ingesta interna y la misma aplicación que sirve la consola y la API.
La salida local registra HTTP 201 inicial, 200 al reenviar, fotogramas de
inicio/confirmación/último PTS, bloque, celdas cubiertas y abstención.
La consola usa `/api/v1/action-alerts` y su revisión, con el formulario
compartido, control de revisión y relectura ante respuesta incierta.
Sin el parámetro de demo no se añade la vista. `generic_test` sigue separado.

El fixture `synthetic-scores-r1` usa orden levantar/depositar, .60/.20,
dos observaciones, 100 ms mínimos y hueco máximo 150 ms. El primer PTS es
2^53+1 ns. Cuatro celdas contiguas declaradas de 100 ms: el fondo observado
en +200 ms cierra levantar; depositar confirmado en +400 ms se corta sin
borde, conserva `cut`, `end_ns=null` y no se envía. Después del corte no se
acredita cobertura hasta +500 ms. Solo se generan puntuaciones sin estado;
el productor reinicia el segmentador en las discontinuidades. El campo
`model_sha256` identifica la receta sintética y sus pares de puntuaciones,
no pesos. `profile_sha256` identifica orden y parámetros.

Cada arranque habilita exclusivamente el vínculo de su fixture. No hay acceso
a medios. La autorización se comprueba al admitir; retirar un vínculo no
revoca por sí mismo la lectura histórica. Antes de resolver medios habrá que
aplicar permisos y retención también en la resolución. Falta un ensayo real
con sesiones autorizadas, tiempos y cobertura acreditados y referencias ciegas.
Esta prueba no mide reconocimiento neuronal ni eficacia real.

Ensayo reproducible en estado desechable, tras el build y con Chromium
de Playwright instalado (`cd frontend && npx playwright install chromium`):

```sh
.venv/bin/python -m pytest -q tests/test_action_demo.py
npm --prefix frontend run test:e2e -- action.spec.ts
```

El primero incluye fondo, hueco, EOF, reset y cambio de clase. El segundo
arranca dos procesos sucesivos y comprueba la revisión en navegador, el ID,
la precisión de los tiempos y la auditoría única.

## Replay neuronal generado, opt-in

Desde `feat/miguel-action-console-r1`, tras generar y verificar el paquete de
símbolos con la [receta de #288](https://github.com/SantiagoMB7766/Sanvic/pull/288)
en su propio checkout, usar `OUT` absoluto de **ese ensayo generado**:

```sh
.venv/bin/python -m tools.action_demo --generated "$OUT"
# Prueba de ambos arranques, con estado temporal:
SANVIC_GENERATED_280="$OUT" npm --prefix frontend run test:e2e -- action.spec.ts
```

Solo se admite el `blind.json` exacto del ensayo (`0fb5c6d8…fafeca8c1`),
que fija `head.json` y el mapa de c3. Otro entorno numérico o versión
puede producir bytes distintos: no cambiar la huella para forzar la entrada.
No se leen imágenes, referencias ni pesos. El productor vuelve a procesar
las decisiones y puntuaciones admitidas de ese fixture; no se envían
directamente los intervalos del JSON. Orden lift/place/background, ventana
5, umbrales 0,70/0,20, mínimo 200 ms y dos observaciones, máximo 250 ms.
El modelo se identifica por el SHA-256 del export. Se conservan 20 celdas
y se entregan dos cierres por fondo (bloques 0 y 1). Reset y EOF no
entregan. Repetir con `generated.db` separada conserva la revisión.
Esta vía no habilita paquetes de vídeos reales ni resolución de medios.
