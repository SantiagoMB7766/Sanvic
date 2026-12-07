# Iluminación global, huecos y particiones

## Activar los controles del motor

```bash
python -m sanvic.cli --source synthetic --seconds 12 --compensate-lighting --motion-max-gap 1
```

Ambas opciones son explícitas. Sin ellas se conserva el comportamiento anterior. `--compensate-lighting` modifica el indicio de cambio visual; el vídeo y la imagen que recibe el detector neuronal no se alteran.

El motor toma una rejilla determinista de hasta 32 × 32 puntos de las imágenes de gris acotadas por ancho/alto. Calcula diferencias con signo, elige su mediana inferior y resta ese desplazamiento al comparar píxeles. Cuenta residuos con magnitud mayor de 24, el mismo umbral de píxel del método anterior. No convierte el frame completo a float ni ordena todos sus píxeles; las operaciones corregidas usan int16, suficiente para residuos de hasta 510. `illumination_shift` conserva el desplazamiento estimado y el informe cuenta frames compensados.

La hipótesis es que la mayoría de los puntos muestreados representa fondo estable. Un cambio dominante de primer plano puede parecer iluminación y quedar parcialmente cancelado; una rejilla espacial también puede estar sesgada. Hay una regresión explícita de esta limitación en las pruebas. No es una separación semántica entre fondo y objeto ni un filtro universal para movimiento de cámara, sombras o saturación. Por eso sigue desactivada por defecto.

`--motion-max-gap` acepta un umbral positivo finito hasta 3600 s. Al superarlo se reinicia la comparación con el frame anterior y la actividad retenida; no se interpreta la diferencia entre imágenes separadas por ese hueco como movimiento continuo. La CLI aplica el mismo umbral a episodios y ráfaga. El búfer mantiene sus límites/expiración normales: no inventa imágenes del intervalo perdido. Sin la opción, el motor conserva su tratamiento anterior y episodios/ráfaga sus valores anteriores.

## Presencia con huecos

`PresenceEvaluator(max_gap_seconds=1)` corta un tramo abierto si el salto temporal supera ese umbral. Lo cierra con `end_reason=observation_gap` y censura derecha; si el nuevo frame es positivo, abre un tramo con censura izquierda. Los índices de frames registrados siguen siendo consecutivos; no se generan etiquetas ni FN para frames desconocidos dentro del hueco.

Dos fragmentos observados separados por un hueco no demuestran dos apariciones físicas. El resumen declara su base de límites, el umbral y el número de huecos. `merge` exige el mismo umbral, además de evaluadores terminados y disjuntos. El valor predeterminado `None` conserva la definición anterior por etiquetas contiguas. Más detalles en [PRESENCIA.md](PRESENCIA.md).

## Validación por grupos

```bash
python -m sanvic.validation_experiment --output-dir reports/validation-run
python -m sanvic.validation_experiment --output-dir reports/validation-neural --model models/public/yolox_s.onnx --max-neural-forwards 240
```

Crear reports/ y elegir directorios nuevos. El corpus contiene 30 casos de 100 frames registrados: seis grupos visuales y cinco patrones (negativo, distractor, aparición única, dos apariciones y hueco). Los grupos 0/1/2 pertenecen a `validation` para ajuste; 3/4/5 a `test`. En este ensayo no se ajustan parámetros ni pesos: los dos métodos y sus constantes están fijados previamente.

Las traslaciones, texturas y amplitudes de iluminación cambian por grupo. Las anotaciones de la señal proceden de su geometría, sin consultar predicciones. La remapificación de colores evita saturar canales con los cambios globales previstos. La huella del flujo incluye timestamps y píxeles, sin ID: un clip idéntico renombrado no se convierte en un caso nuevo. `validate_partition_manifest` rechaza IDs/huellas duplicados y grupos compartidos entre particiones; admite como máximo 512 registros y valida su esquema.

Es una comprobación estructural y de duplicados exactos. No detecta todas las regrabaciones, transformaciones o relaciones ocultas y no acredita que el agrupamiento declarado sea correcto. Los casos comparten un dibujo y siguen relacionados: las particiones no establecen independencia estadística o precisión real.

Ambos perfiles usan reset de hueco a 1 s; solo cambia la compensación de iluminación. Cada frame se genera una vez y alimenta los dos motores en orden alternado; sus tres políticas reutilizan las reglas de producción. El tiempo de `Engine.process` se registra aparte, incluyendo JPEG y excluyendo red, evaluación, generación y hashing. Dos frames constantes pequeños por perfil inicializan las rutas nativas fuera del cronómetro del corpus. No confundir esos tiempos con coste neuronal o energía.

El contraste neuronal está fijado en los grupos test 3/5 y patrones negativo/único/repetido, seis casos. Un modelo local aprobado y un forward por frame de la unión de seis políticas, con máximo 240 intentos. No se comparten resultados entre frames. Agotar el presupuesto invalida la ejecución completa; no se publica una evaluación truncada.

Las salidas son experiment.json, cases.jsonl, reference.jsonl y, con modelo, neural-reference.jsonl/predictions.jsonl. El manifiesto de particiones incluye las huellas renderizadas. Las filas por caso conservan timestamps, índices, tramos/censuras y contadores. Para reconstruir una política, filtrar la unión de predicciones por sus índices y evaluar contra la referencia neuronal del subconjunto, conservando todas las omisiones. Los archivos permanecen provisionales hasta completar el resultado; se mantienen las limitaciones de enlaces duros y ausencia de transacción entre varios destinos.

Resultados, coste añadido del estimador y límites en [EXPERIMENTO_008.md](EXPERIMENTO_008.md). El filtro reduce ciertas activaciones, pero no es una mejora uniforme de CPU, cobertura o precisión.
