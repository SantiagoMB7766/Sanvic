# Sanvic AutoLabel

Herramienta local para preparar anotaciones de **botellas visibles** en TRAIN.
El revisor recibe propuestas de dos detectores, ajusta las que correspondan y
busca omisiones. Al cerrar el lote obtiene una revisión asistida con sus
antecedentes. Una adjudicación posterior determina qué imágenes tienen
cobertura suficiente para una referencia.

## Probar el editor

Desde la raíz, con el [entorno de desarrollo](../SECURITY.md) activo en macOS o
Linux, ejecuta:

```sh
python tests/autolabel/demo.py
```

Abre el enlace en Chrome local. Contiene una credencial temporal: no lo compartas
ni guardes el terminal en registros públicos. Esta demo crea cuatro dibujos en RAM,
simula detecciones y elimina su directorio temporal al salir normalmente. Incluye
una foto sin propuestas y otra con muchas. La aplicación no necesita Node,
cuentas externas ni descargas. La demo vence en 15 minutos. En este modo,
**Guardar y salir** también termina la demo; el anfitrión persistente de una
campaña privada gestiona la reapertura.

### Revisar una imagen

1. Identifica la posición en el selector inferior. El código de la grabación
   puede repetirse. **F** encaja la imagen, la rueda amplía bajo el cursor,
   espacio y arrastre desplazan la vista. Pulsa **C** para centrar la selección.
   Las coordenadas usan la rejilla nativa incluso con escalado Retina.
2. Con el foco en el visor, **Tab** o **⇧ Tab** recorren primero las propuestas
   pendientes de la lista filtrada. Si se agotan, recorren los demás objetos.
   Los filtros afectan a la lista; las capas afectan al dibujo. Hay filtros
   por modelo principal, puntuación, estado, tamaño, solape y coincidencia de
   modelos. «Pequeñas» significa altura de la caja ≤ 1/8 de la imagen.
3. **A** acepta; **E** centra para editar. Arrastra bordes o esquinas para
   ajustar, el interior para mover. ⌥ y flechas desplazan un píxel; añade ⇧
   para diez. Ajustar confirma la caja. **U** restaura una propuesta.
   **⌘ Z** deshace, **⇧ ⌘ Z** rehace (Ctrl en otros teclados).
4. **D** descarta con motivo, **R** reclasifica como «Otro» y excluye,
   **Q** registra duda, **I** ignora. Explica las dudas. La incertidumbre
   pendiente impide declarar cobertura exhaustiva.
5. Con ⇧ o ⌘ y clic en el visor, añade o quita cajas. En la lista, ⇧ selecciona
   un intervalo. Con ⌥ y clic alterna cajas superpuestas. Revisa la selección
   antes de una acción conjunta: el editor pide confirmar una aceptación múltiple.
6. Despliega las alternativas de cada grupo. Si dos propuestas corresponden a
   objetos distintos, recupera la alternativa y ajusta la caja. **B** duplica como
   manual. **N** y arrastre añaden una botella omitida. Dibuja el rectángulo
   mínimo que contiene la parte visible de una única botella física. Excluye
   reflejos y dibujos; evita completar por intuición partes tapadas.
7. Usa **H** para ocultar las cajas y **G / ⇧ G** para ver zonas contiguas
   en ambos sentidos, también donde no hay predicciones. La vista se desplaza
   por filas en sentidos alternos, con margen. **F** reinicia el recorrido.
   Visitar una zona no certifica que se haya revisado.
8. En **Imagen**, indica oclusión, truncamiento, iluminación y alcance. Pulsa
   **Cerrar imagen** y confirma el barrido cuando proceda. Una edición posterior
   reabre la foto y exige repetir el cierre. **← / →** cambian de foto.
   Guarda con **⌘ S** o espera el indicador **Guardado**.

| Color | Interpretación |
|---|---|
| Amarillo | Propuesta pendiente |
| Naranja | Duda o propuesta pendiente con aviso de borde, solape o puntuación < 0,50 |
| Morado | Selección actual |
| Verde | Aceptada o corregida |
| Azul | Añadida manualmente |
| Rojo | Descartada; una marca roja en la esquina señala alternativas |
| Gris | Ignorada |

El panel también muestra el estado en texto. **?** abre la ayuda. Los atajos
de edición se suspenden al escribir y en diálogos. Las puntuaciones pertenecen
a cada red y carecen de calibración común.

### Decidir el alcance

| Elección | Obligación | Posible adjudicación |
|---|---|---|
| Exhaustiva | Barrido confirmado, ≥ 1 botella, propuestas resueltas | Positiva o hueco |
| Sin botellas | Barrido confirmado, cero botellas, propuestas resueltas | Negativa explícita o hueco |
| Parcial | Explicar qué parte queda pendiente | Hueco |
| Rechazada | Explicar el motivo de exclusión | Hueco |

Una imagen con cero propuestas comienza abierta. Una región ignorada, confusa o
fuera de alcance tampoco justifica una ausencia. Los objetos que el revisor
marcó en fotos parciales o rechazadas siguen en el historial de trabajo.
**Retener** suspende el lote y señala la posición a custodia; puede perderse
lo aún no guardado. Para una retirada real hay que comunicarla también al
custodio y seguir el procedimiento de exclusión de derivados.

## Integrar una campaña privada

El anfitrión de confianza controla el operador, los plazos, los originales y
los permisos efectivos por copia, operación y modelo. Antes de abrir, debe
comprobar la procedencia y la cadena de versiones, el compromiso de cada copia,
la exposición previa y la orientación. Una selección ya expuesta mantiene su
familia en TRAIN. Usa un directorio local nuevo por campaña, absoluto, resuelto,
propiedad del operador y modo `0700`. Evita sincronización, carpetas compartidas,
enlaces y copias automáticas. Los archivos contienen información privada.

```python
import cv2
from tools.autolabel.campaign import Campaign
from tools.autolabel.proposals import Engine
from tools.autolabel.server import serve

# Proceso dedicado. Comprobar el valor informado por la compilación local.
cv2.setNumThreads(0)
cv2.ocl.setUseOpenCL(False)
campaign = Campaign(folder, batch, items, scope_sha256, gate, read_png)
serve(campaign, expires_utc, open_private_tab,
      factory=lambda active: Engine(model_paths, active))
```

Este ejemplo indica los puntos de integración. El repositorio carece de
credenciales, lector de material privado y concesiones de acceso.

- `gate()` lanza una excepción si falla alguna comprobación, incluida la
  retirada. Tiene que funcionar en el hilo de inferencia y en el servidor.
  `scope_sha256` fija la autorización comprobada. Los hashes permiten detectar
  cambios; la autoridad se comprueba por separado.
- `items` contiene, por foto, `code`, `group`, `partition="train"`, `w`, `h`,
  `source` (origen), `pts` entero, `timebase` racional como `"1/600"`,
  `raw` (cuadro nativo), `copy` (PNG de entrada) y `bgr` (píxeles orientados).
  Las cuatro identidades son SHA-256 en hexadecimal minúsculo. Usa un reloj y
  una familia por origen, posiciones distintas y píxeles sin duplicar.
  Limita los metadatos adicionales a los que se puedan incluir en la entrega.
- `read_png(i)` entrega bytes verificados en orden del plan. Admite PNG de
  hasta 16 MiB, 8.192 píxeles por lado y 20 millones de píxeles. El anfitrión
  aporta PNG de confianza en la orientación final, sin metadatos que induzcan
  otro giro. Se cotejan dimensiones, bytes y BGR al preparar la inferencia.
- `model_paths` contiene rutas locales `Path` para `YOLOX-S` y `NanoDet`.
  El adaptador verifica tamaño y huella antes de cargar cada red. El acceso
  a los pesos, sus términos y los permisos sobre los datos se resuelven antes.
- `expires_utc` es el segundo Unix exclusivo. Se comprueba también un plazo
  monotónico. `open_private_tab` recibe un enlace efímero a `127.0.0.1`.
  Un acuse opcional `visible()` indica que el navegador cargó una imagen;
  `finished()` solo se invoca tras verificar una entrega sellada.

La cola admite preparar únicamente la primera foto con
`campaign.run(factory, report, first_only=True)` y continuar con `serve`.
Usa una imagen en vuelo y conserva cada resultado publicado. Si se solicita
parada, se comprueba entre llamadas y antes de publicar. Un fallo de motor
recuperable permite reintentar esa posición al acabar la cola. Las propuestas
ya guardadas se verifican y reutilizan. Una interrupción dentro de una foto
puede requerir repetir el cálculo de esa foto.

### Receta de propuestas

| Red | Entrada | Umbral experimental | Preprocesado RGB |
|---|---:|---:|---|
| [YOLOX-S](DETECTORES.md) | 640² | 0,17 | 0–255, ajuste lineal arriba a la izquierda, relleno 114 |
| [NanoDet FP32](NANODET.md) | 416² | 0,24 | Ajuste centrado, borde negro, media y desviación del adaptador |

OpenCV DNN CPU, [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models),
artefactos de noviembre de 2022 con licencia Apache-2.0. Cada llamada usa
top-k 300 antes de la supresión por clase, IoU 0,55 y máximo 50 salidas.
Después se conserva Bottle, índice Sanvic **39**. La receta guarda versiones,
huellas de pesos, parámetros, escala realizada y relleno. No cambia la
configuración de la aplicación general.

Cada modelo ve la imagen completa y, si cabe, hasta ocho recortes cuadrados
de `TilePlan` para extensiones de 384 × 160 (alto × ancho). Las vistas con
lado mayor ≤ 640 o plan inviable solo usan la pasada global. El adaptador
invierte el escalado local. Se suma el origen de cada recorte y se redondean
hacia fuera los bordes XYXY, derecha e inferior exclusivas. Se conservan las
coordenadas flotantes locales y nativas.

La agrupación favorece cajas interiores, luego YOLOX-S y luego la puntuación
de esa misma red. Se conserva la geometría de una detección concreta. Solo
se adjunta una alternativa cuando hay un único grupo compatible con IoU
≥ 0,72, desplazamiento de centro ≤ 0,16 del lado menor en cada eje y sin otra
salida de la misma pasada. No se encadenan fusiones transitivas. Se señalan
bordes interiores de recorte y solapes dudosos. El agrupamiento puede reunir
botellas contiguas y también dejar duplicados separados. El revisor decide.
No hay propagación temporal.

## Guardado, custodia y recuperación

El servidor local limita `Host`, `Origin`, pestaña, token, métodos y tamaño.
El navegador retira el fragmento de la barra y solicita `no-store`. La sesión
se limita a una pestaña con arrendamiento de 12 s. El servidor sale tras 20
minutos sin solicitudes válidas. Estos controles presuponen una máquina y
un perfil de navegador de confianza. No garantizan borrado físico del
intercambio, historial del sistema o memoria de extensiones.

- `campaign.json` fija el plan, receta y mandato. `machine-NNNN.json` conserva
  el resultado original. `review-NNNN-RRRRRRRR.json` encadena el estado de cada
  guardado con su predecesor; `ack-NNNN-RRRRRRRR.sha256` confirma su escritura.
  El índice de imagen comienza en cero y la revisión en uno. Un guardado puede
  reunir varias ediciones seguidas. Deshacer y rehacer son locales a la vista.
- Los registros se escriben en un temporal y se sincronizan antes de crear
  el nombre final sin reemplazo. Se sincroniza el directorio y se relee el
  resultado. Un solo escritor usa bloqueos POSIX. El reintento idéntico tras
  perder el acuse devuelve la revisión ya guardada. Un contenido diferente
  con revisión antigua se rechaza.
- **Sin guardar**: conserva la pestaña y reintenta. Si se pierde el proceso,
  el anfitrión puede volver a abrir la misma versión durante el permiso vigente.
  La recuperación verifica la cadena y puede completar un último recibo
  pendiente. Si falta un registro confirmado, hay un hueco interior o cambia
  la campaña, se detiene. Preserva el directorio para diagnóstico. La pérdida
  simultánea de archivos y sus recibos requiere evidencia externa para detectarse.
- **Guardar y salir** conserva en el directorio persistente los cambios
  confirmados. **Terminar y exportar** exige el cierre de todas las posiciones,
  vuelve a leer sus historiales y publica `review.json` y `review.sha256`.
  Si se interrumpe entre ambos, la reanudación exige igualdad byte a byte
  con el documento reconstruido antes de completar el sello.
- Hasta 1.000 posiciones, 900 detecciones originales y 1.500 regiones por
  imagen, 500 positivas al cerrar y 250 caracteres por nota. Entrega máxima
  16 MiB; el estado anuncia los bytes de las posiciones preparadas. El tamaño
  final depende de detecciones, notas y adiciones. Divide lotes grandes en
  planes autorizados independientes antes de revisar. Si se excede el presupuesto,
  conserva los borradores y pide a custodia otro plan. No recortes anotaciones.
- Guarda compromisos de plan y entrega en custodia independiente. Para archivo
  cerrado e inmutable, `audit.verify_archive(folder, campaign_sha256=...,
  review_sha256=..., gate=...)` verifica plan, propuestas, cadena, recibos y
  sello en modo lectura. Solo una versión anterior acreditada sin recibos usa
  `receipts=False`. Nunca abras con este editor un historial de otra versión.
  Conserva su software de origen y comprueba su exportación cerrada.

## De la entrega asistida a una referencia

El JSON sellado sigue marcado `assisted=true`, `partition=train`,
`adjudication=null`. La entrega conserva predicciones originales y alternativas,
decisiones, motivos, versiones, tiempos de actividad y el compromiso final de
cada cadena. Guarda el directorio completo para recuperar el historial.

1. Tras verificar el sello y la autorización, `metrics.workload` resume tiempo
   activo estimado, correcciones, aceptación, rechazos, dudas, adiciones y
   cobertura por alcance. El tiempo solo se acumula al guardar, con el visor
   enfocado y hasta 30 s tras actividad. Una adición puede rescatar una
   alternativa. `manual_saving` e `independent_accuracy` quedan sin determinar.
2. En la [preparación de referencias](BOTTLE_REFERENCE.md), conserva el orden
   `frame-0000`, `frame-0001`, etc., la rejilla nativa, copia de entrada, píxeles
   y linaje expuesto. `conversion.review_commitments` vincula cada posición a
   los bytes completos. El custodio aporta inventarios y resoluciones externas
   `BottleDecision` dentro de un `ReferenceScope` válido.
3. `conversion.export_reference` vuelve a ejecutar `build_reference` y genera
   JSONL de Sanvic e índice privado con exposición, condiciones, compromisos y
   huecos. Una resolución puede reducir cobertura. Para cambiar cajas hace
   falta una revisión compatible. Si se retira el permiso, se para el proceso.
4. `conversion.convert` exige además `ConversionScope` para ambos formatos y
   reproduce exactamente la referencia. COCO usa categoría **44** y XYWH;
   YOLO de clase única usa **0**, centro y dimensiones normalizadas. Se
   comprueba el viaje de vuelta al píxel. Solo un negativo explícito produce
   TXT vacío. Las imágenes con huecos quedan fuera de ambos formatos. Usa
   únicamente las imágenes enumeradas en COCO y sus TXT correspondientes.
5. `training.proposal_plan` prepara una propuesta de `BatchPlan` solo para una
   agenda íntegramente adjudicada, vinculando las cajas principales **originales**
   con la nueva referencia. `prepare_batch` requiere su autorización propia.
   No se ejecutan entrenamiento ni evaluación independiente.

## Verificación de desarrollo

```sh
python -m pytest -q tests/test_autolabel_*.py
python -m ruff check sanvic tests tools/autolabel
```

Si ya hay Chrome y Playwright para Node disponibles, desde la raíz de la copia
de desarrollo:

```sh
PYTHON="$(command -v python)" node tests/autolabel/browser.cjs
```

La prueba abre una sesión efímera con dibujos, comprueba los 15 encuadres de
una imagen de 2160 × 3840, una segunda pestaña, pérdida de respuesta de
guardado, teclado, ratón, filtros, selección conjunta, deshacer/rehacer y los
cuatro tipos de cierre hasta la exportación. No carga pesos o medios privados.
La suite Python contrasta transformaciones con los adaptadores, los 27 patrones
de cobertura de tres imágenes con la ruta CVAT, la conservación de cajas con
fracciones exactas y la reconstrucción de un lote de dibujos hasta `prepare_batch`.

Los controles sintéticos prueban la mecánica. Para estimar ahorro se necesita
una línea manual comparable con el mismo alcance, calidad y criterio de tiempo,
asignación previa y control del aprendizaje entre grupos. Para medir precisión
hacen falta referencias independientes reservadas por familia. No deducir
ninguna de las dos cosas de las propuestas aceptadas.
