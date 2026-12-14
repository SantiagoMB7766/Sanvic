# Acciones observables · empezar y retomar (#280)

Recorrido experimental, comprobado con símbolos generados en macOS arm64.
Las piezas están en PR distintas. Desde un clon con `origin` de Sanvic,
crea solo los directorios que necesites (nuevos, junto al clon):

```bash
git fetch origin
git worktree add --detach ../sv-console a5215e922e2cee504e69162aa30387fc3209e751
git worktree add --detach ../sv-lab 9b64ba33f0eae7b8d1b89c4d0e093fb35ac74190
git worktree add --detach ../sv-eval 6612528eabe9bfaa804e6bc51a63e71a223e056b
```

`sv-console` incluye #284 y #285. `sv-lab` incluye #288, #290 y el
diagnóstico #291. `sv-eval` es #289 de Santiago. Para probar además el
salto entre clips y aviso de tamaño, solo en el `sv-lab` desechable recién
creado, compón localmente el delta del editor sin publicar ni crear commits:

```bash
git -C ../sv-lab merge --no-commit --no-ff 99b6962bee4cc53b2015279dd63e90c2e1117b00
git -C ../sv-lab write-tree
```

Debe dar `bdef077ed0e8716ea51946a380d4561702ff614b`. Conserva ambos SHA
y ese árbol en el registro del ensayo. La composición queda preparada en
el índice; al terminar, sin otros cambios, `git -C ../sv-lab merge --abort`
desde el clon inicial restaura #291.

Desde la raíz de cada checkout
que uses, con Python 3.12 (probado 3.12.15):

```bash
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
.venv/bin/python -m pip check
.venv/bin/python -m sanvic.cli --seconds 12
```

Detente al primer fallo. Si falta un módulo, comprueba el intérprete con
`.venv/bin/python -V` y repite solo el paso fallido. En Windows, diagnóstico
desde PowerShell: `py -3.12 -V`, `py -3.12 -m tkinter`, `node -v`,
`Get-PSDrive -PSProvider FileSystem`. Usa `py -3.12 -m venv .venv` y
`.\.venv\Scripts\python.exe` en vez del ejecutable POSIX. Este recorrido
de acciones no se ha verificado en Aorus.

## Hoy · consola

En `sv-console`, Node según `frontend/.nvmrc` (26.14.0):

```bash
node -v
npm --prefix frontend ci --no-fund --no-audit
npm --prefix frontend run build
.venv/bin/python -m tools.action_demo
```

Sigue [acceso y revisión de #285](https://github.com/SantiagoMB7766/Sanvic/blob/a5215e922e2cee504e69162aa30387fc3209e751/docs/ACTION_DEMO.md).
Tras una interrupción usa la misma carpeta de estado, las credenciales
nuevas y consulta la revisión antes de repetir una decisión. Para el replay
neuronal exacto añade `--generated "$OUT"` al arranque; solo admite el
export generado fijado. El ID de contexto identifica el fixture, no da
acceso a imágenes. Inicio, confirmación y borde exclusivo son instantes
distintos. Corte sin cierre respaldado o EOF no producen alta.

## Al recibir originales autorizados · laboratorio

En `sv-lab` prepara una vez el extra del anotador. Tk debe venir con Python.

```bash
.venv/bin/python -m pip install --only-binary=:all: --no-deps av==19.1.0
.venv/bin/python -m tests.test_action_annotate_desktop
```

La prueba abre Tk, genera y lee AVI FFV1, edita y exporta. Para iniciar
o reabrir el expediente, usa la misma carpeta privada local fuera de Git:

```bash
ROOT="$HOME/Sanvic-anotacion"
.venv/bin/python -m tools.action_annotate "$ROOT"
```

Comprueba el nombre: una ruta nueva crea un expediente vacío. Para reanudar,
comprueba antes `test -f "$ROOT/annotation.json"`. Sigue
[anotación y mapa](https://github.com/SantiagoMB7766/Sanvic/blob/9b64ba33f0eae7b8d1b89c4d0e093fb35ac74190/docs/ACTION_ANNOTATION.md).
←/→, I, primer cuadro fuera, O; **Pendiente** busca el hueco (P salta
entre clips con el delta opcional); doble clic
para corregir. En test solo visibilidad técnica. El editor produce la
entrada: omite la preparación manual de JSON y la segunda importación.

Antes de exportar, `df -k "$ROOT"`: reserva las copias más hasta
`3 × ancho × alto × cuadros` bytes BGR por clip, margen de trabajo y
versiones anteriores. 128 cuadros de 128²: hasta 6 MiB; 256 de 1280×720:
675 MiB por clip. Son cotas de payload, no RSS ni espacio libre garantizado.

| Último punto válido | Cómo retomar |
|---|---|
| Borrador | Restaura la fuente idéntica, corrige el tramo y exporta `v1` o un nombre libre. Ignora `.incomplete-*`. |
| Versión publicada | `V="$ROOT/v1"` y `.venv/bin/python -m tools.action_check "$V"`; si pasa, `BATCH="$V/batch"`. Si falla, recupera copia íntegra o vuelve al borrador. |
| Solo `batch/` bajo custodia del productor | `.venv/bin/python -m tools.action_dino_lab "$BATCH/clips.json"` valida estructura y ventanas, no píxeles. Exige cotejo de versión previo. |
| Extracción o ajuste interrumpido | No hay caché sellada de características. Repite desde el lote verificado con otro `OUT` inexistente. No reutilices una cabeza suelta. |
| Export completo | Verifica el sello fechado externo y ejecuta `--verify` abajo; no reajusta. Si cambia entrada, marca, código, entorno, perfil o peso, aísla el ensayo y prepara otro autorizado. |

En el entorno neuronal separado de [la receta #288](https://github.com/SantiagoMB7766/Sanvic/blob/a8534c112105326fae13c5eb9696e91807ce3ded/docs/ACTION_DINO.md),
define `PY` (Python), `DINO` (peso local) y `OUT` (directorio de export).
Verifica el artefacto **antes** de crear una salida. Si invocas el laboratorio
directamente sin peso puede dejar una carpeta vacía y el lector compartido
puede mencionar ONNX: aquí corresponde `model.safetensors`, nunca un ONNX.
Para el ensayo generado usa «Ensayo reproducible generado» de esa receta.

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 HF_HUB_OFFLINE=1
"$PY" - "$DINO" <<'PY'
from pathlib import Path
import sys
try:
    import torch, transformers, safetensors, cv2, numpy
except ImportError as exc:
    raise SystemExit(f"Revisa PY: entorno neuronal incompleto ({exc})")
from tools.dinov2_lab import MODEL_BYTES, MODEL_SHA256
from sanvic.detection import _verified_model_bytes
try:
    _verified_model_bytes(Path(sys.argv[1]), MODEL_BYTES, MODEL_SHA256)
except (OSError, ValueError):
    raise SystemExit("Revisa DINO: falta model.safetensors local o no coincide su tamaño/SHA-256")
print("DINOv2-Small verificado")
PY
```

Solo después del mensaje de verificación, elige **una** operación:

```bash
# Nueva ejecución, solo con destino libre:
"$PY" -m tools.action_dino_lab "$BATCH/clips.json" --weights "$DINO" --output "$OUT"
```

```bash
# Para verificar o retomar un export terminado:
"$PY" -m tools.action_dino_lab "$BATCH/clips.json" --weights "$DINO" --output "$OUT" --verify
```

Conserva en privado fecha, commit, comandos, versiones, perfil y digests
de fuente, mapa, lote, peso, cabeza, predicciones y sello. El peso base
no es la cabeza ajustada ni los BGR. En Linux usa `sha256sum`; el conector
puede consultar la ficha pero no instala el peso. Recupera la revisión
exacta por descarga explícita autorizada o transferencia privada permitida;
si los bytes no coinciden, detente. No se requiere espejo. [YOLOX-S](DETECTORES.md)
y [NanoDet](NANODET.md) conservan sus propias fichas y no son requisitos.

## Santiago · entrega de prueba entre checkouts

Solo para el ensayo **generado** de #288. Con `BATCH` y `OUT` absolutos,
tras verificar el export, copia cuatro archivos a una carpeta privada nueva
fuera de Git. No hacen falta vídeos, BGR, pesos ni referencias.

```bash
PACK=$(mktemp -d "$HOME/sv-generated.XXXXXXXX")
cp "$BATCH/clips.json" "$OUT/head.json" "$OUT/blind.json" "$OUT/sha256.json" "$PACK/"
```

En `sv-eval`, define `PACK` como la carpeta recibida. El digest de partida
es exclusivamente el publicado para los símbolos. No lo sustituyas por uno
calculado a partir del propio paquete recibido.

```bash
.venv/bin/python - "$PACK" <<'PY'
import hashlib, json, sys
from pathlib import Path
from sanvic.offline_action_dino_evaluation import replay_dino_clip

root = Path(sys.argv[1])
def checked(name, expected):
    p = root / name
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 256000:
        raise SystemExit(f"Archivo ausente o inválido: {name}")
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"Digest incorrecto: {name}")
    return json.loads(data)

seal = checked("sha256.json", "6925293d8d508f827de30b3a04b2a4cfafe1dcb420cc32b8b5dff77ec52dfe6e")
head = checked("head.json", seal["head.json"])
blind = checked("blind.json", seal["blind.json"])
clips = checked("clips.json", head["manifest"])
test = [c for c in clips if c["split"] == "test"]
pred = blind["predictions"]
if blind["model"] != seal["head.json"] or sorted(pred) != sorted(c["clip"] for c in test):
    raise SystemExit("Modelo o conjunto de clips distinto")
for clip in test:
    r = replay_dino_clip(clip, pred[clip["clip"]])
    print(len(r.predicted), r.abstentions, len(r.observed))
PY
```

Se espera `2 2 20`: cierres, abstenciones y celdas observadas. No es una
medida de calidad. Para un ensayo autorizado distinto, el custodio verifica
independientemente ambos sellos fechados, permisos, fuentes y perfil antes
de abrir las referencias. Sigue [#289](https://github.com/SantiagoMB7766/Sanvic/blob/6612528eabe9bfaa804e6bc51a63e71a223e056b/docs/OFFLINE_ACTION_DINO_EVALUATION.md):
solo filas de test al replay; cortes físicos independientes de scores,
desconocidos fuera de exposición revisada y cada bloque una sola vez.
Santiago conserva adjudicación, referencias y métricas.
