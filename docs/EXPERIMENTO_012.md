# Experimento 012 — Descartar pares de cajas sin intersección

## Alcance y causa

Issue [#65](https://github.com/SantiagoMB7766/Sanvic/issues/65), rama `perf/santi-spatial-iou`, desde `main` `c677b3723a2e21e2546170ab4369a84174fe97a0` (incluye la captura de Miguel, PR #62). El evaluador calculaba el casco y normalizaba ambos ejes incluso para pares separados. Ahora devuelve cero al comprobar anchura o altura de intersección no positiva. Conserva el orden de las operaciones reescaladas cuando hay solape y la comprobación de subdesbordamiento del producto. No cambia matching, umbrales, formatos, detector, captura ni interfaces compartidas.

## Método reproducible

Desde la raíz, con el entorno fijado por `requirements-dev.lock`:

```bash
PYTHONPATH=. .venv/bin/python docs/experiments/012-spatial-iou.py \
  c677b3723a2e21e2546170ab4369a84174fe97a0 reports/012-nueva-ejecucion.json
```

El script se niega a sobrescribir su salida. Carga el módulo base exacto desde Git, sin descargar datos, y construye los mismos valores de entrada con los tipos de cada versión. Comprueba igualdad exacta de cada elemento de las matrices IoU y de los informes completos; una discrepancia impide publicar resultados. Ambos módulos usan el mismo matching, que no cambió.

Linux x86_64, Python 3.12.16; entorno virtual nuevo con lock, NumPy 2.5.5/OpenCV 4.14.0.94. CPU expuesta AMD EPYC 9V74, nueve CPU lógicas visibles en un entorno compartido, sin afinidad fijada. No equivale al portátil de Santiago. Siete repeticiones por versión, orden AB/BA alternado, un calentamiento y diez `update` por ensayo. Construcción de entradas/evaluador, resumen y GC fuera del intervalo. Sin otros benchmarks locales simultáneos durante la medición. Datos completos, hashes de módulos y tiempos de pared en [012-results.json](experiments/012-results.json); script en [012-spatial-iou.py](experiments/012-spatial-iou.py).

Una clase, score mínimo 0,4 e IoU mínimo 0,5. Controles: rejilla de 256 cajas frente a copia separada horizontal/vertical; rejilla coincidente dispersa; 128 cajas idénticas con grafo denso; 256 referencias sin predicciones o con todos los scores bajo el umbral. La separación vertical también contiene muchos pares separados horizontalmente; no es una medición aislada de una sola rama del código.

## Resultados

CPU en milisegundos por diez actualizaciones; mediana [mínimo, máximo] de siete ensayos:

| Caso | Base | Candidato | Cambio de mediana |
| --- | ---: | ---: | ---: |
| Separación horizontal | 506,821 [503,162; 538,882] | 130,887 [129,317; 141,769] | −74,2 % |
| Separación vertical | 511,683 [500,942; 518,793] | 136,742 [133,596; 139,001] | −73,3 % |
| Coincidentes dispersas | 516,154 [507,920; 527,798] | 137,979 [135,267; 144,503] | −73,3 % |
| Grafo denso | 189,626 [188,042; 207,000] | 178,025 [176,380; 179,167] | −6,1 % |
| Sin predicciones | 0,275 [0,254; 0,299] | 0,267 [0,254; 0,323] | Rangos solapados |
| Scores filtrados | 0,442 [0,426; 0,480] | 0,429 [0,424; 0,447] | Rangos solapados |

Los controles vacíos no pasan por IoU: no atribuimos sus pequeñas diferencias a esta optimización. Los rangos no son intervalos de confianza. Una ejecución exploratoria previa del mismo método mostró reducciones similares en dispersos (73,1–74,6 %), pero la tabla corresponde solo a la ejecución final registrada.

La memoria se midió aparte con tres actualizaciones bajo `tracemalloc`, sin contaminar tiempos. Pico Python: 24.760 → 24.664 bytes en separación horizontal y 24.760 → 24.688 en vertical; 55.632 → 55.632 en dispersas; 189.920 → 189.920 en densas; 3.784 → 3.784 en los controles vacíos. Las diferencias de decenas de bytes no justifican afirmar ahorro de memoria. No se midió RSS de proceso, memoria nativa de modelos, energía ni almacenamiento de vídeo. No hay nuevas estructuras retenidas, historial, dependencias o escrituras durante `box_iou`.

## Corrección y límites

Las matrices y los informes de las dos versiones son idénticos en los seis controles. Se añaden pruebas independientes con áreas racionales exactas sobre los extremos float: escalas normales, 1e−150, 1e−300 y subnormales; simetría, contacto y separación; un ULP a cada lado del contacto; 3.600 pares pseudoaleatorios de semilla fija. También se comprueban TP/FP/FN en una secuencia dispersa, separada, densa y omitida. Se conservan las pruebas previas de matching exhaustivo, límites de capacidad, merge y rechazo antes de mutar contadores.

Esta optimización reduce operaciones por par; la complejidad del evaluador sigue siendo cuadrática dentro de cada clase, con límites existentes. No añade un índice espacial ni cachés. No aumenta la precisión del detector y no mide calidad real, incidencias, latencia de alertas, throughput neuronal o rendimiento de webcam. No hay corpus externo autorizado representativo ni hardware Windows disponible para esas validaciones. No se completan criterios nuevos de `santiago-mvp-v1`.

## Verificación local de la entrega

784 pruebas aprobadas sin omisiones, incluidos ambos ONNX locales verificados, en un entorno nuevo instalado con hashes y `.[test,quality]`. Ruff (`sanvic tests` y el script del experimento), `pip check`, CLI sintética de doce segundos y auditoría estricta de todas las distribuciones instaladas aprobados. No se ignoraron vulnerabilidades ni se descargaron pesos.

En un checkout temporal de main c677b37 se aplicaron únicamente los cambios de código/tests de las PR #61 (2d619bb) y #64 (a2b279f) más esta optimización: **896 pruebas aprobadas sin omisiones**, Ruff y CLI aprobados. Es una comprobación conjunta de compatibilidad; no integra ni modifica esas ramas publicadas. El commit c677b37 ya contiene la captura de Miguel. No se ejecutó una webcam física, Windows, un piloto, corpus real ni una prueba prolongada de hardware.

Durante la entrega apareció la PR #66 de Miguel (`5263907ec9b6be7c9bbba8e9cc66479254e3594c`), de alertas sintéticas. Se añadieron también sus cambios de código/tests al mismo checkout temporal: **968 pruebas aprobadas sin omisiones**, Ruff y CLI aprobados. Se leyó el perfil mínimo aprobado de #53; no se modificó su rama ni se conectaron eventos reales. La nota local se numera ADR 0020 para no duplicar el ADR 0019 de esa PR.
