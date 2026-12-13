# DINO temporal 1 · levantar y depositar (#280)

Experimento local de Miguel. Recorrido neuronal ejecutado con símbolos generados;
sin resultados de reconocimiento sobre acciones reales.
El inventario anterior de #280 y la búsqueda de nuevas entregas locales del
13/12 no identificaron sesiones autorizadas. Los montajes de fotografías Y17
no tienen continuidad física. Falta acceso al lote y al expediente privado;
no se presupone permiso para reutilizar vídeos históricos.

## Receta única para originales autorizados

En `feat/miguel-280-dino` (#288), desde la raíz con `.venv` del lock.
Definir `PRIVATE` como carpeta privada **fuera de Git** (0700), `PY` como
Python del entorno neuronal y `DINO` como ruta al peso verificado abajo.
Conservar los originales intactos. Inventario local, sin seguir enlaces:

```bash
umask 077
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 HF_HUB_OFFLINE=1
.venv/bin/python - "$PRIVATE" <<'PY'
from hashlib import file_digest
from pathlib import Path
import sys, cv2
seen = set()
for p in sorted(Path(sys.argv[1]).iterdir()):
    if p.is_symlink() or not p.is_file() or p.suffix.lower() not in {'.avi','.mov','.mp4','.mkv'}:
        continue
    with p.open('rb') as f:
        digest = file_digest(f, 'sha256').hexdigest()
    v = cv2.VideoCapture(str(p), cv2.CAP_FFMPEG)
    w,h,n = (int(v.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT))
    print(p.name, digest, w,h,n, 'duplicado' if digest in seen else
          'revisar' if not (16<=min(w,h) and max(w,h)<=1920 and w*h<=921600 and 1<=n<=256) else 'candidato')
    seen.add(digest)
    v.release()
print('Fuentes distintas:', len(seen), 'mínimo 3; comprobar sesiones y parentesco')
PY
```

El recuento del contenedor es orientativo. Preparar `input.json` en esa
carpeta según el ejemplo inferior, con los nombres locales, hashes, mapa
fiable de **cada** PTS e índice y límite exclusivo, autorizaciones, grupos,
cortes y evidencia de continuidad. No hay conversión automática desde FPS.
Sin mapa, detenerse aquí. Con un solo clip se puede importar para inspección.
Etiquetar solo train/dev. Santiago guarda aparte las referencias de test.

```bash
export BATCH="$PRIVATE/batch" OUT="$PRIVATE/export"
.venv/bin/python -m tools.action_dino_import "$PRIVATE/input.json" "$BATCH"
.venv/bin/python -m tools.action_dino_lab "$BATCH/clips.json"
# Solo si el validador anterior acepta el lote completo:
"$PY" -m tools.action_dino_lab "$BATCH/clips.json" --weights "$DINO" --output "$OUT"
"$PY" -m tools.action_dino_lab "$BATCH/clips.json" --weights "$DINO" --output "$OUT" --verify
git rev-parse HEAD
shasum -a 256 "$PRIVATE/input.json" "$BATCH/clips.json" "$OUT"/{head,blind,sha256}.json
```

Parar al primer error. El importador indica qué ventanas faltan; si falla
antes de publicar, corregir el plan y reintentar. Si ya existe el destino,
usar otro nombre nuevo para esa etapa; nunca completar a mano una salida
parcial. Con lote válido, reanudar en el laboratorio. Con sello completo,
usar `--verify` en el mismo entorno: relee hashes, modelo, código, perfil y
manifiesto y reproduce test sin ajustar ni escribir. Si difiere, aislar
el paquete; no sustituir un test ya congelado.

Antes de abrir referencias, registrar fecha, commit, versiones, costes y
digests en el registro privado inmutable. Dar a Santiago acceso autorizado
al sello, `head.json`, `blind.json` y `clips.json` autenticado para verificar
el vínculo con el export. Pasar al replay de [#289](https://github.com/SantiagoMB7766/Sanvic/pull/289)
solo las filas de test de ese manifiesto. Mantener fuera de Git originales,
mapas, expedientes, BGR, pesos, resultados y referencias. El envío del
paquete requiere canal privado autorizado; no adjuntarlo a la issue.

## Qué falta

Preparar **tres sesiones independientes como mínimo**, una por partición
`train`, `dev`, `test`, sin compartir originales, derivados ni grupo de
escena. Es un mínimo para ejecutar, no para establecer generalización.
En cada partición hacen falta estas escenas (pueden coexistir en un clip):

| Escena | Revisión |
|---|---|
| Mano retira una taza apoyada y queda separación visible | `lift` desde la pérdida de apoyo durante la elevación |
| Mano trae el objeto suspendido, lo baja y lo deja estable | `place` durante el descenso hacia el apoyo, hasta quedar apoyado |
| Superficie y objeto quietos, con y sin mano en el encuadre | `idle` |
| Mano se aproxima, toca y se retira sin levantar | `reach` |
| Mano desliza el objeto sin perder apoyo | `slide` |

Añadir una secuencia levantar→depositar con fondo final visible y una
oclusión o corte durante la acción para comprobar abstención. Variar objeto,
superficie y ángulo entre sesiones. Incluir antes de cada acción suficiente
contexto visible para cinco PTS; reservar dos observaciones de acción que
abarquen al menos 200 ms y un borde posterior observado cuando sea posible.
Conservar también los episodios cortos y omisiones. Desconocido no es fondo.
Santiago custodia por separado los intervalos `[inicio,fin)`, cortes,
exposición revisada y regiones desconocidas de test, sellados antes del ensayo.
No pasar sus etiquetas, nombres de escena ni límites de acción al productor.

## Peso y entorno

El 13/12 se cotejaron los bytes locales con el
[registro del modelo y LFS en la revisión exacta](https://huggingface.co/api/models/facebook/dinov2-small/revision/ed25f3a31f01632728cabb09d1542f84ab7b0056?blobs=true):
`facebook/dinov2-small` `model.safetensors`, 88 249 960 bytes, SHA-256
`ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1`.
La [ficha de esa revisión](https://huggingface.co/facebook/dinov2-small/blob/ed25f3a31f01632728cabb09d1542f84ab7b0056/README.md)
declara Apache-2.0. Conservar licencia, atribuciones y avisos aplicables.
No se distribuyen pesos. Se verificó la carga local de los 223 tensores.
Se reutiliza `DinoV2Embedding(letterbox=True)` de [#257](EXPERIMENTO_RECONOCIMIENTO_011.md):
BGR completo, letterbox 224, FP32 en evaluación, CLS unitario de 384 componentes.

Usar el entorno neuronal privado de #257 verificado (Python 3.12.15,
torch 2.15.0, transformers 5.27.0, safetensors 0.8.0, NumPy 2.5.5,
OpenCV 4.14.0), sin red. Conservar commit, plataforma, lock y versiones
con el expediente. El lock de desarrollo normal basta para validar el JSON.

## Importar vídeo local

Desde el checkout con el entorno de desarrollo del lock, sin pesos:

```bash
python -m pytest -q tests/test_action_dino_import.py::test_generated_cut
```

La prueba genera tres AVI FFV1 temporales de 12 cuadros a 10 Hz. En test
el salto visual y el corte declarado coinciden al entrar en el índice 76.
Verifica los BGR con `_pixels`, índices 70..81, origen declarado 2⁵³+1 ns,
las dos secuencias de seis cuadros y la admisión del lote por `validate`.
Es una prueba de transporte con mapa de origen simulado, sin inferencia.

Para material autorizado, preparar en privado `input.json` junto a los vídeos
locales de confianza. Ejemplo de formato para un vídeo de tres cuadros
(sustituir el digest por el SHA-256 del archivo completo):

```json
[{"clip":"c1","session":"s1","group":"g1","split":"test","permit":"approved:test",
  "video":"v1.avi","sha256":"<sha256>","width":64,"height":48,"duration":"7300000000",
  "frames":[{"index":70,"pts":"7000000000"},
            {"index":71,"pts":"7100000000","edge":"cut"},
            {"index":72,"pts":"7200000000"}]}]
```

- Salida nueva, fuera de Git. Se admiten lotes parciales para inspección;
  importar no acredita soporte para entrenar. Cada AVI, MOV, MP4 o MKV se
  lee entero una vez por el decodificador, sin selección ni remuestreo.
  Máximo 256 cuadros por vídeo y 2 764 800 bytes BGR por cuadro según
  `PhysicalVideoSource`. El digest vincula el fichero al plan; conservar
  el mapa y la autorización por separado. No modificar fuentes durante la lectura.
- Una fila por cuadro en orden de reproducción. Aportar índice y PTS exactos
  del original en ns, y `duration` como límite exclusivo en ese mismo reloj.
  Solo para cotejar la reproducción desde cero se resta el primer PTS con
  enteros. El lector compara posiciones de OpenCV redondeadas a ns; no
  autentica el origen, el EOF ni la continuidad. No usar FPS para rellenar
  tiempos. Sin mapa fiable o ante discrepancia no importar el clip.
- Primera entrada `start`; las demás sin `edge` quedan `uncovered`.
  Declarar `cut` en el primer cuadro tras cada corte. Usar `covered` solo
  con respaldo independiente: pasa a `uncovered` si falta un índice, hay
  más de 250 ms o algún extremo no es `ok`. No se detectan cortes por imagen.
- `status` por defecto `ok`. En train/dev añadir, por ejemplo,
  `"target":"lift"` a cada cuadro `ok`; si no se puede adjudicar, indicar
  `"status":"ambiguous"` sin etiqueta. En test, entregar al importador
  únicamente el plan técnico ciego. Se rechazan etiquetas y campos extra.
  Santiago conserva referencias y exposición revisada en su expediente
  privado; este comando no lo lee ni lo genera.

## Entrada privada

`clips.json`: lista JSON UTF-8 de hasta 64 clips, 256 observaciones por clip,
8 MB decimales en total para el manifiesto. Ejemplo de **un registro parcial**:

```json
{
  "clip":"c01","session":"s01","group":"g01","split":"train",
  "permit":"approved:train","duration":"12400000000",
  "frames":[
    {"index":0,"pts":"0","edge":"start","status":"ok","width":640,"height":480,
     "sha256":"<64 caracteres hexadecimales en minúsculas>","target":"idle"},
    {"index":1,"pts":"199999998","edge":"covered","status":"occlusion"}
  ]
}
```

- IDs opacos `[a-z0-9]{1,32}`. `permit` = `approved:` + partición, solo
  después de cotejar autorización para ese uso, derivados, acceso y retención.
  La marca no prueba consentimiento. Se rechazan cruces por sesión, grupo o
  digest de cuadro; comprobar también parentesco de fuentes manualmente.
- Preservar mapa al original, límite temporal y PTS
  en ns decimales canónicos, índices enteros de origen,
  estrictamente crecientes. Sin interpolar ni ordenar a posteriori.
  `edge` describe la entrada al cuadro: `start` al inicio, `covered` solo
  con respaldo independiente de la celda anterior completa, `cut`, `reset`
  o `uncovered` en otro caso. No deducir cobertura de FPS o duración.
- Para `ok`, guardar junto al JSON `<sha256>.bgr`: bytes BGR uint8 contiguos
  H×W×3 sin cabecera, cada lado 16..1920, digest de esos bytes. En train/dev
  indicar `target` revisado del PTS actual según tabla; test prohíbe esa clave.
  Para `absent`, `ambiguous`, `occlusion`, `error` usar solo los cuatro campos
  del segundo ejemplo y únicamente PTS conocidos. Sin PTS, marcar ruptura al
  siguiente cuadro real. En test usar solo incidencias del lector independientes
  de la referencia. Un error de integridad o extracción aborta el lote.

## Ejecución y sellado

La validación comprueba estructura y soporte, sin abrir medios. El entrenamiento
ajusta una única capa lineal causal 1920→3 con sesgo (5763 parámetros):
CLS actual y cuatro diferencias consecutivas en orden cronológico de cinco
cuadros. Último PTS como objetivo, clases levantar/depositar/fondo (los tres
negativos). Entropía cruzada con peso inverso a frecuencia de clase en train,
inicialización cero, lote completo en orden de entrada, 100 pasos de gradiente
0,5 con penalización L2 de coeficiente 0,001, primer mínimo de pérdida dev
sin ponderar. Sin muestreo aleatorio. Exigir los cinco tipos tras calentamiento
en train y dev. La presencia de todas las escenas ciegas la verifica Santiago.

Perfil experimental fijado antes de test: softmax ≥0,70 y margen ≥0,20,
dos observaciones, tramo mínimo 200 ms, hueco máximo 250 ms. Scores sin
calibrar. Cuatro PTS iniciales sin decisión. Ante incertidumbre, pérdida,
salto de índice, hueco, corte, reset o falta de soporte se vacía la ventana
y se interrumpe `ActionProducer`. Solo fondo admitido o cambio respaldado
cierra un intervalo; EOF no aporta borde. Conservar causa exterior y PTS
de inicio, confirmación y última admisión. Diagnóstico sin extremo: `end_ns=null`.

`head.json` incluye matriz, identidad del extractor, perfil y hashes de
manifiesto y código. Tras recargar y verificar igualdad se procesa test.
`blind.json` conserva por clip scores, decisiones, bloques, cierres y
abstenciones. Solo aceptar la salida completa con `sha256.json`; verificar
ambos SHA-256 y depositar el sello fechado en registro privado inmutable
**antes** de cualquier comparación. Un archivo local no garantiza inmutabilidad.
Después Santiago coteja por bloque con `partition_action_trial`, conservando
FN, desconocidos, exposición y cobertura incluso en calentamiento. Registrar
TP/FP/FN por clase, FP/h negativa revisada, retardo causal y de cierre,
pared/CPU y RSS. No ajustar con test ni publicar medios o hashes privados.

## Ensayo reproducible generado · 13/12

Solo para una `PRIVATE` **nueva, inexistente** con padre privado. Generar
antes de la receta y usar los mismos comandos de inventario, importación,
ajuste y verificación. `input.json` ya queda preparado.

```bash
.venv/bin/python -c 'from pathlib import Path; import runpy,sys; runpy.run_path("tests/test_action_dino_generated.py")["generate"](Path(sys.argv[1]))' "$PRIVATE"
```

Tres AVI FFV1, 128×128, 32/56/40 PTS, origen 2⁵³+1 ns, paso 200 ms,
índices desde 70. Son símbolos correlacionados, no escenas de acción.
macOS arm64, entorno anterior, una pasada: importación 0,32 s de pared,
extracción y ventanas train/dev 2,746/2,707 s pared/CPU, ajuste con selección
0,011/0,009 s, test incluida extracción 1,349/1,173 s. Proceso neuronal
7,52 s de pared, RSS máximo 561 758 208 B (`/usr/bin/time -lp`).
Recarga en otro proceso idéntica. SHA-256 **solo del ensayo generado**:

| Archivo | SHA-256 |
|---|---|
| head.json | `793cc13b3567a2f3db4de9925e8e9f5e5b7c2dcc50994d9e3e5919602b853b85` |
| blind.json | `0fb5c6d8767ce1417ad8b44e5eb3414e24a4c31e72f729210d9ee42fafeca8c1` |
| sha256.json | `6925293d8d508f827de30b3a04b2a4cfafe1dcb420cc32b8b5dff77ec52dfe6e` |

Con #289 `6612528e`, `replay_dino_clip` de c3: 40 filas + EOF, dos
cierres por fondo, dos abstenciones (reset y EOF), 20 celdas. Para repetir
el cruce tras verificar el sello: en unidades de paso desde el origen,
revisado [0,23) y [24,40), referencias del guion L [0,8), P [12,20),
L [24,32), P [32,40); partición física en 12. Dos bloques, dos omisiones,
7,8 s revisados / 4 s observados, exposición negativa 1,4 / 1,2 s.
Ni el guion ni la repetición técnica estiman calidad. La demo de #285
solo admite el replay exacto de este ensayo además del fixture sintético.
