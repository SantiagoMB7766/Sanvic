# Studio · del AVI generado a la revisión persistente

Usa el paquete local canónico de [#288](https://github.com/SantiagoMB7766/Sanvic/pull/288)
ya generado. `RUN` es el directorio absoluto que contiene `c3.avi`, `batch/`
y `generated/`. También sirve `Studio-ONE-288-r1.zip` con su sello externo.
En un checkout limpio POSIX con red autorizada, Python 3.12 y Node según
`frontend/.nvmrc`, desde la raíz (instalación única de desarrollo):

```sh
set -eu
test "$(node -v)" = "v$(cat frontend/.nvmrc)"
python3.12 -m venv .venv
export PYTHON="$PWD/.venv/bin/python"
"$PYTHON" -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
"$PYTHON" -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
"$PYTHON" -m pip install --only-binary=:all: --no-deps av==19.1.0
"$PYTHON" -m pip check
npm --prefix frontend ci
(cd frontend && ./node_modules/.bin/playwright install chromium)
```

En Linux hacen falta las bibliotecas de Chromium de la distribución. Si no
hay DNS o acceso a los paquetes, usar otro entorno POSIX autorizado. Para la
edición reducida, definir `CUSTODIA` con la ruta absoluta de la carpeta
privada que contiene ambos originales y ejecutar desde el checkout:

```sh
set -eu
umask 077
dest=$(mktemp -d "${CUSTODIA:?}/Studio.XXXXXXXX")
(cd "$CUSTODIA" && shasum -a 256 -c Studio-ONE-288-r1.sha256 &&
  unzip -q Studio-ONE-288-r1.zip -d "$dest")
export RUN="$dest/run"
```

Con ese RUN o el canónico, cotejo independiente de #340:

```sh
export PYTHON="$PWD/.venv/bin/python"
npm --prefix frontend run build &&
  SANVIC_PYTHON="$PYTHON" SANVIC_STUDIO_ONE="${RUN:?}" npm --prefix frontend run test:e2e -- studio-one.spec.ts
```

Exigir **1 passed y cero omitidas** y devolver el SHA de `git rev-parse HEAD`,
plataforma, versiones y resultado en #340. El ensayo omite Windows nativo.
La demo interactiva [del Mac](STUDIO.md#demo-rápida-en-macos) no requiere
PyAV; el cotejo del AVI sí. El ensayo complementario `action.spec.ts` usa
`SANVIC_GENERATED_280="$RUN/generated"` por separado.

`studio-one` decodifica el AVI FFV1 de 8 s (40 cuadros) por separado. Studio
usa los cuadros del lote y las predicciones DINOv2 selladas del mismo ejemplo.
El productor temporal y `deliver` vuelven a generar los cierres y enviarlos
a `/api/v1/action-events` por ASGI en cada arranque. No hay inferencia nueva.

1. En un HOME temporal, entrar con el acceso de revisión de ese arranque.
   Abrir **Acciones observables → Levantar → Ver acontecimiento**.
   El visor debe abrir en el cuadro 75, PTS `9007200254740993` ns del replay
   (origen `9007199254740993` ns). Se coteja el JPEG del visor con el obtenido
   al decodificar el AVI a `1000000000` ns, antes de mover el cursor.
2. Playwright simula **Preparar decisión → Enviar decisión** una sola vez.
   Abrir **Metadatos técnicos** y comprobar revisión 1 e ID contra SQLite.
3. Detener el proceso, reiniciar con la misma base y el nuevo acceso, y volver
   a abrir la evidencia. La consulta de solo lectura debe encontrar una única
   acción `lift`, con los mismos IDs, admisión, revisión y tiempos. `place`
   es otra acción. El ensayo complementario `action.spec.ts` comprueba
   HTTP 201 → 200, las dos abstenciones y una entrada de auditoría.

La prueba elimina el estado temporal. No constituye una anotación humana.
Para repetir con DEV falta una salida admisible de un clip autorizado para
este uso: vínculo clip/contexto, modelo y perfil, observaciones y cobertura
con PTS de confirmación y cierre verificables contra el medio, y permiso
vigente para mostrar esa evidencia. El cierre de anotación no concede ese uso.
El adaptador `tools.action_dino_demo.generated` solo admite el ejemplo
sellado; no sustituir su contenido ni ampliar su lista de confianza.
