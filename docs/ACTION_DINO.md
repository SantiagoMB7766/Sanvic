# DINO temporal 1 · levantar y depositar (#280)

Experimento local de Miguel, sin entrenamiento ni resultados de vídeo todavía.
El inventario anterior de #280 y la búsqueda de nuevas entregas locales del
13/12 no identificaron sesiones autorizadas. Los montajes de fotografías Y17
no tienen continuidad física. Falta acceso al lote y al expediente privado;
no se presupone permiso para reutilizar vídeos históricos.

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
- Lector autorizado externo: preservar mapa al original, duración y PTS
  **del clip** en ns decimales canónicos, índices enteros de origen,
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

Desde el checkout, con rutas privadas fuera de Git y salida inexistente:

```bash
umask 077
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m tools.action_dino_lab "$PRIVATE/clips.json"
"$PY" -m tools.action_dino_lab "$PRIVATE/clips.json" --weights "$DINO" --output "$OUT"
```

La primera orden comprueba estructura y soporte, sin abrir medios. La segunda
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
