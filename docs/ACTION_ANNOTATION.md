# Levantar / depositar · preparación privada (#280)

Desde la raíz del borrador sobre #288, con Python 3.12 y el entorno de
[desarrollo](../SECURITY.md). Tk es del intérprete. Solo para esta herramienta:

```bash
.venv/bin/python -m pip install --only-binary=:all: --no-deps av==19.1.0
.venv/bin/python -m tools.action_annotate "$HOME/Sanvic-anotacion"
```

En la máquina del ensayo ya está instalado. Se abre una ventana local y
se crea la carpeta privada si falta. Un editor por carpeta. Usa solo archivos
regulares locales de confianza, sin enlaces, fuera de Git y de carpetas
sincronizadas. En POSIX, directorio 0700. No hay servidor ni conexión con la
consola. El editor solo lee el expediente, los vídeos elegidos y sus mapas;
la exportación necesita espacio para copias de los vídeos y BGR sin comprimir.

## Miguel

1. Conserva los originales intactos. Pon copias idénticas autorizadas en esa
   carpeta. **Añadir vídeo** → partición `train`, `dev` o `test` → confirma
   el permiso documentado → escribe juntos tres IDs opacos, p. ej. `c1 s1 g1`
   (clip, sesión, grupo; 1–32 caracteres `a-z0-9`). Mismo grupo para cualquier
   parentesco conocido. Para una copia idéntica responde **No** a derivado.
   Verifica la correspondencia física: el hash no demuestra independencia.
2. Usa ←/→, barra, Inicio/Fin del teclado o **Ir a** (`#70` o segundos desde
   el comienzo). **I** fija el inicio incluido. Elige la clase, ve al primer
   cuadro que queda fuera y pulsa **O**. El fin se propone como siguiente
   inicio. `[4,12)` etiqueta 4…11 y usa 12 como borde. El último cuadro se
   adjudica con **Solo punto final** o queda ambiguo. Nunca suma exposición.
3. Usa los criterios de [ACTION_DINO](ACTION_DINO.md#qué-falta):
   levantar `lift`, depositar `place`, quieto `idle`, acercar/tocar `reach`,
   deslizar `slide`. Para test solo se habilitan visibilidad técnica y estados
   de observación. No codifiques acciones en IDs, estados, bordes ni nombres.
   Marca también oclusión, desconocido (`ambiguous`), ausencia o error donde
   corresponda. **Corte**, **Reset** y **Sin cobertura** se ponen en el
   primer cuadro posterior, aunque el reloj siga. Adjudica los extremos
   dudosos como desconocidos; una acción no se puede cerrar a través de una
   ruptura. **P** lleva al primer hueco del clip o, si está completo, busca
   en los siguientes y vuelve al principio. Omite el punto final opcional.
   Doble clic en la lista para
   sustituir una marca (ajusta I, clase y O); selección simple para retirarla.
4. Cada cambio confirmado reemplaza `annotation.json` de forma atómica.
   Repite el comando para retomar. Si moviste un vídeo, restaura los mismos
   bytes bajo el mismo nombre. **Exportar versión** → `v1` → confirma la
   continuidad revisada entre cuadros donde no señalaste rupturas. Antes de
   confirmar, compara el máximo para copias y BGR con el espacio libre. Deja
   margen para metadatos y otros procesos; cancela si no cabe. Se comprueba
   el soporte causal de cinco cuadros, se vuelven a leer las fuentes y se
   ejecutan `import_clips` y `validate`. Solo se publica un lote completo.
   Si falta una clase, comprueba los primeros cuatro cuadros tras cada
   ruptura: aún no forman ventana. Añade material si falta soporte, nunca
   cambies la verdad observada para pasar la comprobación.

En `v1/`: `marks.json` congela el borrador, `input.json` acompaña a las
copias con nombres opacos, `batch/clips.json` y BGR son la entrada del
laboratorio. **El productor solo necesita `batch/`**; no entregar borradores
ni mapas. `complete.json` lleva SHA-256 de los ficheros principales (cada
BGR tiene su digest en el manifiesto). Una carpeta `.incomplete-*` es
provisional incluso si contiene archivos completos. Tras interrupción,
reabrir y reintentar; si ya hay una versión publicada, comprobarla y elegir
otro nombre para correcciones. No hay bloqueo multiusuario ni garantía ante
fallos de disco; conservar copia privada y sello independiente.

Para retomar una versión **del productor**, desde la carpeta del editor:

```bash
V="$HOME/Sanvic-anotacion/v1"
.venv/bin/python -m tools.action_check "$V"
```

Comprueba inventario de `complete.json`, marcas, copias, mapa, soporte y
cada BGR por tamaño y SHA-256 sin decodificar vídeo ni escribir otra copia.
Si pasa, usa directamente `"$V/batch/clips.json"` en el laboratorio.
Comprueba por separado la fecha y el digest de `complete.json` con tu
registro privado: la coherencia local no autentica procedencia, permisos
ni demuestra que los píxeles provengan de la fuente. Si falla, recupera
una copia íntegra o reabre el borrador y exporta otra versión. Para
contrastar de nuevo la decodificación con las copias ya verificadas:

```bash
.venv/bin/python -m tools.action_dino_import "$V/input.json" "$V/reimport"
cmp "$V/batch/clips.json" "$V/reimport/clips.json"
```

## Santiago · antes de conocer predicciones

En otra custodia privada, con solo las fuentes de test autorizadas, su mapa
técnico y los mismos tres IDs:

```bash
.venv/bin/python -m tools.action_annotate "$HOME/Sanvic-custodia" --review
```

Anota de forma independiente, incluyendo negativos y discontinuidades.
Reabre con `--review`, corrige y exporta `v1`. Verifica tu versión:

```bash
V="$HOME/Sanvic-custodia/v1"
.venv/bin/python - "$V" <<'PY'
from pathlib import Path
import sys
from tools.action_annotation import load, digest
root = Path(sys.argv[1])
seal = load(root/'complete.json')
if set(seal) != {'marks.json', 'references.json'}:
    raise SystemExit("Inventario incorrecto")
for name, expected in seal.items():
    if digest(root/name) != expected:
        raise SystemExit(f"No coincide: {name}")
    print(name, expected)
PY
```

Conserva `marks.json`, `references.json` y `complete.json` bajo
custodia; registra fecha y digest en el registro privado independiente antes
del ensayo. Sin compartir con el productor. El modo de interfaz no sustituye
permisos del sistema ni autentica el sello. No sobrescribas un test congelado.

**Después del sellado**, cotejar según [#289](https://github.com/SantiagoMB7766/Sanvic/pull/289):
autorizaciones, hashes de fuentes, entrada, manifiesto, modelo y predicciones,
fecha y sello de ambos paquetes. Con los módulos de #288, #289 y este borrador
disponibles, para cada ID de test exactamente una vez, sin omisiones ni extras:

```python
from sanvic.offline_action_dino_evaluation import replay_dino_clip
from tools.action_annotation import after_seal

# test: fila de batch/clips.json; source: fila técnica de input.json
# ref: fila privada de references.json con el mismo clip
replay = replay_dino_clip(test, blind["predictions"][test["clip"]])
blocks = after_seal(source, test, replay, ref)
```

`after_seal` coteja identidad, reloj, índices, cortes y resets, convierte las
celdas `reviewed` y los intervalos `reference` (0 levantar, 1 depositar) a los
tipos existentes y particiona por cortes físicos. #289 recibe objetos Python,
no prescribe un JSON de referencias. Solo sumar los bloques, no el ensayo
entero además. Los desconocidos permanecen en el borrador, fuera de la
exposición revisada. Ante discrepancia detenerse, no adaptar marcas a scores.

## Correspondencia y límites

Ejemplo AVI generado: índice 4, tick 4 × 1/5 s → `pts:"800000000"`.
PyAV aporta ticks y base racional; se redondea una vez al ns más próximo
(empate al par) conservando ambos. `PhysicalVideoSource` comprueba orden,
forma y cada posición relativa de OpenCV. El cuadro mostrado se reduce en
memoria a partir de esa misma lectura, sin buscar por FPS. El límite superior
de pista usa la duración del último cuadro solo para `duration`. Ni dicho
límite ni EOF acreditan exposición. El humano aporta permiso, parentesco,
continuidad, estados y marcas. Las referencias de acción de test y su
exposición son exclusivas del evaluador. `extract_frames` aporta `snapshot`;
su muestreo PNG para CVAT, las anclas offline y la revisión operativa no
proporcionan este reloj ni edición temporal. No hacen falta cajas espaciales.

AVI/MOV/MP4/MKV, una pista de vídeo, 1–256 cuadros, dimensiones 16…1920,
≤921600 píxeles. Saltos mayores de 250 ms sin soporte. Si el original excede
el perfil, conserva sus bytes y guarda su plan íntegro en el expediente privado
antes de anotar o consultar predicciones:

```bash
.venv/bin/python -m tools.action_annot_pts "$ORIGINAL" --plan > "$EXPEDIENTE/plan.json"
.venv/bin/python -m tools.action_annot_pts "$ORIGINAL" --derive "$EXPEDIENTE/parte1" \
  --first "$PRIMER_INDICE" --count "$NUM_CUADROS"
```

Usa el inicio y recuento del plan para cada parte. La derivación exige una
carpeta nueva. Copia cada `clip.mp4` y `map.json` al expediente con nombres
únicos, marca el vídeo como derivado en el editor y adjunta su mapa.
Conserva también `orientation.json` si existe. El derivado es MPEG-4 con
pérdida, sin audio, hasta 1280×720 o vertical equivalente. Si hay una matriz
de presentación admitida, aplica la orientación antes de reducir. Comprueba
visualmente los detalles y aprueba el derivado por separado.

Un original puede aportar más de una parte solo dentro de la misma sesión,
grupo y partición. Se rechazan índices o tiempos solapados, archivos repetidos
y originales mezclados con sus derivados. El mapa guarda los SHA-256, el
índice inicial y los PTS absolutos. El importador coteja las filas contra el
mapa y relee los PTS relativos del contenedor. Mantén fuera de Git los mapas y
su evidencia de procedencia. La herramienta requiere parentesco y autorización
verificados por el custodio.

Cada parte comienza desde cero en el productor. La exportación por partes no
acredita exposición en el prefijo, las costuras ni la cola. La exposición y
las acciones revisadas de forma independiente en el original se conservan
en su reloj completo, también donde no hay observación del productor;
véase [evaluación de sesiones largas](ACTION_LONG_SESSIONS.md). El límite de un
archivo no se registra como corte físico. Guarda el plan completo para cotejar
qué partes entraron en el lote. En TEST el manifiesto del productor conserva
solo los datos técnicos y los estados permitidos. El expediente de revisión
independiente conserva las etiquetas y la exposición adjudicada.

PyAV 19.1.0 (BSD-3-Clause, FFmpeg incluido en la rueda con licencias propias)
se instala explícitamente solo para preparación; revisar rueda y avisos al
actualizar. Aporta ticks no expuestos por el lector y reducción trazable.
Proceso separado para evitar cargar dos versiones nativas junto a OpenCV.
No se redistribuye ni cambia el lock del motor.

## Ensayo reproducible sin vídeos reales

```bash
.venv/bin/python -m tests.test_action_annotate_desktop
.venv/bin/python -m pytest -q tests/test_action_annotation.py
```

Tk real con diálogos automatizados, tres AVI generados, 128 cuadros, 20
marcas finales, tres discontinuidades técnicas, reapertura, corrección,
archivo movido y reintento. 1,138 s automatizados en macOS arm64, sin contar
generación ni juicio humano. El trabajo manual son tres selecciones de fuente
y sus IDs/permisos, revisar y marcar tramos y confirmar versión; cero filas
JSON escritas a mano. Los símbolos prueban transporte, no reconocimiento.
Sin PyAV, las pruebas de CI aportan ticks explícitos a la prueba de importación.


### Búferes de decodificación con padding

PyAV puede entregar BGR con stride de fila mayor que anchura por tres.
`derive` normaliza ese búfer mediante `np.ascontiguousarray` antes de llamar
a `orient_bgr`; el contrato estricto de orientación permanece intacto. Los
píxeles conservan sus valores y el original no cambia. Si ya era contiguo,
esta normalización no necesita otra copia. No cambia PTS, índices, mapas,
segmentación ni exposición; no se vuelven a preparar grabaciones acreditadas.

La regresión usa únicamente un MP4 generado de 160×90, 265 cuadros a30FPS
y giro de cuarto de vuelta. Verifica los píxeles de entrada y su rotación
contra un oráculo de coordenadas, todos los PTS recuperados por relectura,
la procedencia y la reconciliación de exposición/costuras/prefijo/cola.
No certifica igualdad de píxeles después de la recodificación con pérdidas.
