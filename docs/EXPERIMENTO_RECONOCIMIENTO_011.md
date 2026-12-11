# Fase 11: cabezas supervisadas sobre DINOv2 congelado

**Decisión experimental:** conservar los prototipos como referencia y
llevar el lineal como candidato a un próximo contraste con más grupos en
escena. La MLP no mostró una ventaja estable al igualar el rechazo. El test
reservado sigue cerrado.

## Datos y particiones

Se recuperaron los manifiestos y catálogos de fases 7–9 (53/307, 64/357
y 64/348). Se eligió el soporte de 64/357 para la comparación pareada,
sin combinar los tres inventarios. Los informes recuperados contenían
rankings y los catálogos contenían sumas, no embeddings individuales.
Los 612 recortes iniciales se extrajeron una sola vez; la ampliación
reutilizó los 612 vectores y extrajo 16 más. En el corte final, 3 referencias
históricas de KITchen etiquetadas como desconocidas quedaron pendientes
por ambigüedad con caja/envase; se reutilizaron los 625 vectores restantes.

| Partición final | Recortes | Grupos declarados | Origen |
|---|---:|---:|---|
| Entrenamiento | 365 | 362 | 132 ABO, 225 Commons históricos y 8 recortes nuevos |
| Validación de laboratorio | 94 | 62 | 30 ABO, 33 Commons y 31 YCB |
| Desarrollo | 166 | 135 | 63 ABO, 70 Commons, 25 KITchen y 8 recortes nuevos |

El legado conserva su separación entre ejemplos y consultas. Dentro de las
consultas históricas se asignó por hash de grupo con semilla `20261211`,
manteniendo el grupo de YCB en validación y KITchen en desarrollo. Son
grupos de un corpus ya utilizado para decisiones previas; el procedimiento
evita solapamiento declarado en esta fase y solo permite conclusiones
exploratorias. El manifiesto comprueba cruces por grupo, instancia, sesión,
familia de procedencia y bytes exactos. Los antiguos identificadores de
grupo se conservan como sustituto conservador de las dimensiones no
documentadas por separado. Esta comprobación no descarta instancias
visualmente repetidas cuya relación se desconozca.

Se obtuvieron 34 originales candidatos de Commons (19.186.176 bytes,
sin gastos), con licencia individual, autor, revisión, digest y criterios
de admisión registrados localmente. La inspección visual antes de puntuar
conservó 16 recortes de 15 fotografías: ocho recortes de siete fotografías
para entrenamiento y ocho fotografías para desarrollo. Las dos barajas
son desconocidos, fuera del entrenamiento. Diecinueve candidatos nuevos
no se admitieron. Quedaron 22 referencias fuera de las matrices contando
las tres históricas. Las cajas de recorte se marcaron manualmente o se usó
el encuadre íntegro; no se derivaron etiquetas de predicciones.

Soporte final prioritario: teléfono 9, calculadora 7, llaves 5, vaso 19,
taza 16, cuenco 8, lata 15, botella 20, caja 5, envase de cartón 4, libro 9,
cuaderno 5. Las 64 categorías y sus recuentos se registran en el artefacto.
La mayoría de clases prioritarias sigue lejos del objetivo de 20–50
ejemplos diversos y de tener ese soporte también en escenas.

## Arquitecturas, rechazo y coste

Un mismo DINOv2-Small FP32, revisión `ed25f3a31f01632728cabb09d1542f84ab7b0056`,
SHA-256 de pesos `ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1`.
Encuadre completo: BGR→RGB, resize y relleno del extractor `letterbox224`,
normalización ImageNet, token CLS de 384 componentes con norma L2 unitaria.
La caché identifica los bytes del recorte, pesos, preprocesamiento, salida,
normalización y versiones relevantes. DINOv2 y MobileNet conservan sus pesos.

Se comparó la media normalizada de `ObjectPrototypes`, una capa **384→64**
y una MLP **384→64→64** con GELU y dropout 0,20. Las cabezas se ajustaron
en CPU con entropía cruzada ponderada por frecuencia inversa, lote completo,
AdamW (LR 0,01; decaimiento de pesos 0,02), 200 épocas máximas y paciencia 20
según pérdida balanceada de clases conocidas de validación. Semilla
`20261211`, un hilo de Torch y algoritmos deterministas; sin barrido de
arquitecturas. La MLP eligió época 64 (paró en 84), el lineal llegó al límite
de 200. La repetición reprodujo parámetros, cortes y métricas.

Máximo y margen (softmax solo como puntuación para las cabezas),
coseno al prototipo de la **clase predicha** y producto de margen y coseno
reescalados forman cuatro reglas experimentales. El coseno sigue midiendo
respaldo visual aunque una cabeza prefiera otra clase. Para cada regla se
fija, exclusivamente en validación, el corte más permisivo que respeta
0%, 10% o 20% de falsas aceptaciones observadas entre desconocidos con
vector, usando `>` para preservar el presupuesto con empates. Con menos
de diez recortes de cinco grupos desconocidos no se fija umbral. Esta
validación tiene 17 desconocidos de 11 grupos; desarrollo, 29 de 16
grupos. Los presupuestos son empíricos y las puntuaciones no están calibradas
como probabilidades. Se conserva además el corte histórico conjunto del
prototipo como referencia.

En Apple M3/macOS ARM64, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0 y
Torch 2.15.0, los bucles de prototipo/lineal/MLP fueron de
5/97/48 ms pared (5/94/48 ms CPU). El proceso final completo
—importación, ajuste de ambas cabezas, métricas y escritura— empleó
1,85 s pared y 355 MiB RSS pico observados por `/usr/bin/time -lp`.
La extracción inicial de 612 vectores, incluida la carga del modelo,
tardó 24,43 s; la ampliación 4,28 s con reutilización, hasta 640 MiB RSS
pico observado. Solo las cabezas, 21 llamadas por lote de desarrollo
de 166 vectores: 1,30/3,61/5,41 µs de media por vector; incluye ranking
y puntuaciones, excluye decodificación y DINOv2. No es latencia en cámara.

## Resultados pareados

En desarrollo: 137 conocidos y 29 desconocidos. La siguiente política
(`cosine_10`) produjo **1/17** falsas aceptaciones para los tres en
validación y **0/29** en desarrollo. Predicción de primera clase se mide
antes de abstenerse.

| Método | Primera clase | Correctos aceptados | Clase errónea aceptada | FA | Abstenciones correctas / incorrectas | Cobertura | Precisión al aceptar |
|---|---:|---:|---:|---:|---:|---:|---:|
| Prototipos | 108/137 | 63 | 3 | 0 | 29 / 71 | 39,8% | 95,5% |
| Lineal | 110/137 | 63 | 0 | 0 | 29 / 74 | 38,0% | 100% |
| MLP | 105/137 | 64 | 1 | 0 | 29 / 72 | 39,2% | 98,5% |

Aceptación correcta / error de clase / FA de desarrollo con los cortes
coseno 0%: 39/1/0, 39/0/0, 39/1/0; al 20%: 80/5/4, 81/2/4, 80/3/4.
El corte histórico de prototipos dio 69/1/3. Con `combined_10` (también
1/17 FA en validación), resultaron **64/1/2**, **68/0/2** y **78/1/5**;
la MLP con `max_10` o `margin_10` llegó a 7/29 FA. Por tanto, sus mayores
aciertos al aceptar puntuaciones altas no conservan el presupuesto de
rechazo fuera de validación. A primer puesto, los aciertos
entrenamiento/validación/desarrollo fueron **353/365, 62/77, 108/137**
para prototipo; **365/365, 58/77, 110/137** para lineal;
**365/365, 63/77, 105/137** para MLP. El ajuste perfecto de ambas cabezas
con esa caída fuera de entrenamiento indica riesgo de sobreajuste.

Primera clase en desarrollo (prototipo / lineal / MLP): vaso
4/6/5 de 9, taza 6/7/6 de 7, cuenco 2/1/1 de 4, lata 8/8/8 de 10,
botella 4/6/5 de 6, libro 2/4/3 de 4, cuaderno 1/1/1 de 2,
caja 2/2/2 de 2 y envase de cartón 1/1/0 de 1. Por clase, grupo y
procedencia, las matrices de confusión antes y después del rechazo y las
métricas completas quedan en el expediente local.

## Foco y transferencia

- **Teléfonos con teclado, tres fotos/sesiones y grupos nuevos:** 1/3,
  3/3 y 3/3 primeras clases correctas; 1/3, 2/3 y 2/3 correctos aceptados
  al corte `cosine_10`. Los dos errores del prototipo fueron hacia
  calculadora. Sin añadir los ocho recortes al entrenamiento era 1/3,
  2/3 y 2/3 al primer puesto sobre esas mismas consultas y con los
  modelos congelados. Las dos calculadoras nuevas fueron bien clasificadas
  y aceptadas por los tres; el móvil moderno quedó primero en los tres y
  solo lo aceptó la MLP. Las dos barajas se rechazaron. En 127 conocidos
  históricos fuera del foco, al añadir soporte las primeras correctas
  pasaron 100→100, 99→100 y 92→95; las aceptaciones correctas
  58→58, 57→57 y 67→58. La mejora focal no resuelve la confusión.
- **Ocho consultas históricas de teléfono en una toma provisoria:** con
  las cajas del detector conservadas, primeras candidatas correctas
  3/8, 6/8 y 5/8; correctas aceptadas con `cosine_10`: 2/8 cada método.
  Frente al detector, 4/2/3 clases empeoradas y 2/4/3 abstenciones; no
  hubo recuperaciones porque las ocho referencias provisionales ya
  coincidían con YOLOX-S. El llavero no tenía caja. Estas referencias
  siguen separadas del entrenamiento y del recuento principal; la
  adjudicación ciega del lote de fase 10 sigue pendiente.
- **KITchen:** sobre los mismos exports de YOLOX-S y las 20 referencias
  humanas de dos escenas en un grupo histórico, IoU ≥ 0,5 sin usar clase
  emparejó 5; hubo 15 omisiones y 5 propuestas sin adjudicar. Los tres
  métodos se abstuvieron en las 5 cajas emparejadas, sin recortes
  insuficientes: cuatro conocidos omitidos por semántica y un desconocido
  rechazado. Antes del rechazo, ambos supervisados recuperaron la primera
  etiqueta de un vaso. El detector acertó 2 categorías comparables y erró
  1; quedaron 2 no comparables. Los recortes de referencia del mismo
  corpus también dieron 0 aceptaciones en 25 consultas con `cosine_10`.
  La limitación de localización y la abstención semántica siguen abiertas.

## Reproducción local

Ejecutar desde el checkout con el Python del entorno neuronal de fase 6
(`$PY`). En `$LAB`, el expediente privado conserva los CSV, la adjudicación
manual de los recortes, medios autorizados, matrices de características,
resultados pareados y el script `replay_scenes.py`. `$DINO` apunta al
archivo autorizado `model.safetensors` y `$CROP` a un recorte autorizado
PNG/JPEG. `prepare` también admite `--reuse` con un archivo de
características compatible; no descarga modelos. El CSV usa
`id,split` del legado como origen para `id,partition,label,source,review,path,group,instance,session,provenance`
en esta fase. `partition` admite `train`, `validation` o `development`;
solo `reviewed` pasa a extracción. `pending` no lee el medio.

```bash
"$PY" -m tools.dino_supervised_lab prepare --manifest "$LAB/augmented-reviewed.csv" \
  --weights "$DINO" --output "$LAB/features-repeat.json"
"$PY" -m tools.dino_supervised_lab train --features "$LAB/features-repeat.json" \
  --seed 20261211 --output "$LAB/heads-repeat.json"
"$PY" -m tools.dino_supervised_lab infer --artifact "$LAB/heads-repeat.json" \
  --weights "$DINO" --image "$CROP" --method linear --policy combined_10
```

Los JSON locales se crean con permisos privados y sin sobrescribir.
Contienen parámetros numéricos, clases ordenadas, versiones, huellas de
pesos/manifiesto/matriz, configuración, semilla y métricas. El artefacto
final ocupa 7.705.341 B incluyendo todos los informes. La herramienta
solo usa datos de laboratorio de confianza; no carga pickle ni ejecuta
contenido de los artefactos. No se requiere un nuevo contrato compartido
para reproducir este expediente. Si un candidato se valida y se propone
cargarlo como parte de Sanvic, abrir R3 para acordar identidad extractor
y artefacto, límites, compatibilidad, activación opt-in, política de
rechazo, fallback y rollback, con cotejo independiente y sin migrar el
catálogo existente.
