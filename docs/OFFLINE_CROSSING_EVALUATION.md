# Evaluación diagnóstica de ventanas de cruce offline

Santiago, 2026-12-10. Base `be81a40ad6f6dfce2d55da1ac05fb3fcb9ddc47b`. Herramienta experimental propia para #52/T02–T04; **no** cambia la taxonomía, métricas objetivo ni contrato aprobado. No se conecta a productores, alertas, persistencia o runtime. Una ventana preanotada contiene como máximo un cruce de objeto inanimado; no sirve todavía para secuencias con múltiples eventos o evaluación final.

## Entradas, cobertura y emparejamiento

Se requieren referencias independientes del detector. Todos los tiempos son enteros de posición de vídeo, no reloj de pared. Las ventanas y tramos evaluables son semiabiertos; los extremos del bracket de emisión están incluidos. La referencia positiva define un intervalo de posible instante de finalización y dirección. El orden de entradas es sesión, inicio de ventana, con grupo constante por sesión; no se permiten ventanas solapadas ni tramos evaluables fuera de ellas. Un tramo desconocido no equivale a negativo; una ventana enteramente ambigua no admite cobertura evaluable. Las emisiones deben estar dentro de su ventana y ordenadas por finalización; duplicados explícitos se cuentan, no se deduplican.

Se une cobertura adyacente, nunca a través de un hueco. Una emisión solo es elegible si ambos extremos y el intervalo completo caen en cobertura continua, coincide dirección y su tiempo de finalización cae en la ventana de referencia ampliada por una tolerancia explícita. Se empareja únicamente la primera elegible; las siguientes elegibles son duplicados y FP. Toda emisión no emparejada de una ventana conocida es FP. Positivo sin match es FN, incluso con cobertura cero. En ventana ambigua, toda emisión es violación de abstención obligatoria, contabilizada aparte, no un negativo conocido. Un evento a través de un hueco o con extremo fuera de cobertura es igualmente violación, además del FP en ventana conocida. No se acepta candidato por el mero hecho de tener caja, correlación o score.

Precisión sobre conocidos = TP/(TP+FP conocidos); recall = TP/positivos programados. Tasa negativa = FP en ventanas negativas / horas negativas evaluables (incluye avisos negativos fuera de cobertura como penalización conservadora). Si no hay exposición negativa conocida, es indefinida incluso si hay avisos. Cobertura = duración evaluable explícita / duración programada de ventanas declaradas (incluye ambiguas); no computa periodos que el llamante omita de la planificación. No confundir precisión sobre conocidos con seguridad en desconocidos: se exige reportar las violaciones por separado. El evaluador no impone umbrales de aprobación; el criterio formal sigue pendiente de protocolo predeclarado y validación.

Retraso superior firmado de posición de vídeo: instante de finalización del candidato menos inicio de la referencia de finalización. Puede ser negativo con tolerancia; no mide latencia física/CPU/red. Cuantiles por rango entero, condicionales a TP o incluyendo las omisiones al final del orden como no alcanzadas. `None` si no existe soporte o el rango alcanza una omisión; consultar soporte. Se devuelven contadores y retrasos por grupo, no IC95%, bootstrap ni leave-one-group-out todavía. La regla de emparejamiento y tolerancia son experimentales: no fijar a partir de test.

Coste por ventana O(C + E log(C+1)), donde C es número de tramos de cobertura y E número de emisiones, con memoria O(C); agregación incremental O(G+TP) adicional para G grupos y retrasos emparejados, más la ventana actual/anterior. No se almacenan imágenes ni frames. Ordenar entradas es responsabilidad del llamante. El cálculo de cuantiles ordena los retrasos de la métrica consultada.

## Pruebas y diagnóstico reproducible

CPython 3.13.5 Linux x86_64; módulo autónomo sin dependencias, 31/31 pruebas focales con pytest. Los blobs de módulo `553b9d484543671546084f2143f02971b8ffd8bd` y tests `0be4909536af330771e09edac659c63708237be8` corresponden a los bytes ejecutados localmente. DNS impide checkout/lock completo; CI oficial requerida.

Fixture sintético de 150 ventanas, 10 grupos con identificadores de ensayo arbitrarios. Orden de sesión s000...s149, grupo g(i mod 10). S=10^9 ns, H=3600S. i=0..59 positivos, ventana [0,10S), referencia [3S,3S+1) dirección +1. i<54 cobertura completa y emisión (S,3S,+1); i<6 dos emisiones idénticas. i=54..59 sin cobertura ni emisiones. i=60..119 negativos, ventana y cobertura [0,H/6), i<63 emisión (S,2S,-1). i=120..149 ambiguos, [0,10S), sin cobertura; solo i=120 emisión (S,2S,+1). Tolerancia 0. No imágenes ni inferencia, datos generados para ejercitar contadores, no corpus ni diez horas de vídeo real.

| Métrica | Resultado de fixture |
| --- | ---: |
| TP / FP conocidos / FN | 54 / 9 / 6 |
| Duplicados / emisiones ambiguas | 6 / 1 |
| Violaciones de abstención obligatoria | 1 |
| Precisión sobre conocidos | 85,7143% |
| Recall | 90% |
| Cobertura | 99,0244% |
| FP negativos / exposición negativa sintética | 3 / 10 h |
| FP/h negativa sintética | 0,3 |
| p95 condicional de retraso de vídeo | 0 ns |
| p95 con omisiones | No alcanzado |

40 repeticiones de evaluate_windows sobre tuple preconstruido, perf_counter solo alrededor del evaluador: mediana 0,677435 ms. No latencia de sistema ni estimación de eficacia. Caso deliberado de recall 90% y cobertura >95% que no satisface precisión, duplicados ni abstención y tiene p95 incondicional no alcanzado. No declarar cierre de T02–T04. Siguiente: adaptador offline desde CrossingDecision y referencias anotadas sin forzar continuidad de una caja; agregación de incertidumbre agrupada y protocolo predeclarado. No se procesaron vídeos privados en este ensayo.
