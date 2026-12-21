# Sensibilidad estadística agrupada de cruces offline

Santiago, 2026-12-10. Base `15f1052732ff045b2c3c4bc778263b6ea07762fc`. R2 de laboratorio, no criterio nuevo ni decisión operativa. Consume el mapa de métricas por grupo de #211. No carga imágenes, no modifica el evaluador ni el productor. El origen, independencia, partición y validez de los grupos deben estar definidos antes de la evaluación; la función no puede verificarlos.

Para precisión conocida, recall, cobertura y FP/h negativa se calculan cocientes de sumas de numerador y denominador, no medias de cocientes por grupo. Leave-one-group-out resta exactamente los soportes del grupo excluido. Bootstrap remuestrea G grupos completos con reemplazo en cada réplica, usando los mismos índices para las cuatro métricas, orden lexicográfico y semilla explícita. Los extremos descriptivos son los rangos ceil(B/40) y ceil(39B/40) de las B réplicas ordenadas (percentiles 2,5 y 97,5). No son garantía de cobertura poblacional; no deben interpretarse como certificación estadística con grupos dependientes, escasos o sesgados. Si un denominador es cero, el cociente es indefinido. Si alguna réplica es indefinida, no se presenta intervalo para esa métrica, se conservan ambos recuentos. Con menos de dos grupos no se ejecuta bootstrap. No hay intervalo de latencia, ni de métricas de seguridad, ni calibración; duplicados, omisiones y violaciones deben acompañar el informe original.

Validación de los soportes utilizados, enteros no negativos hasta 2^63-1 por campo y grupo; máximo 128 grupos, 10.000 réplicas y 1.000.000 extracciones. Complejidad O(G log G + BG + B log B) para cuatro métricas fijas; memoria O(G+B). Los contadores se acumulan en enteros Python; los cocientes se convierten a float. Sin dependencias nuevas. No se mide RSS ni energía.

## Ensayo reproducible

CPython 3.13.5 Linux x86_64. 21 pruebas nuevas, 50 regresiones de evaluación y replay, 71/71 total. Evaluador exacto blob 553b9d484543671546084f2143f02971b8ffd8bd; tipos temporales reconstruidos para regresiones por DNS, no checkout completo ni lock oficial. Candidato y pruebas exactos: c09976da10ea010965427b636ff5377d2b6a0b7a y 0a717ccc24949ddc1d2506a2a491e7dd794c7eb4. CI requerida.

Fixture de contadores deliberadamente concentrados, no detecciones reales: diez grupos g00..g09; g00 tiene TP90/FN0; g01..g08 TP0/FN1 cada uno; g09 TP0/FN2. FP0, exposición programada/evaluable 100 ns por grupo, cero exposición negativa. Los demás campos no utilizados se dejan en cero. Ejecutar group_sensitivity con B=2000 y seed=20261210. Recall global 90%, LOO al excluir g00 0%, máximo LOO 91,8367%; rango percentil descriptivo 0–97,4729%. Precisión conocida 100%, pero 661/2000 réplicas indefinidas, sin intervalo. FP/h negativa indefinida en todas. Veinte ejecuciones sobre los mismos contadores, perf_counter solo alrededor del módulo, mediana 12,788 ms. Esto prueba el cálculo y la sensibilidad a un grupo dominante, no la eficacia de Sanvic.

Siguiente: referencias anotadas de vídeo, independencia comprobada, intervalos agrupados y tratamiento de latencia/omisiones con protocolo predeclarado. No cerrar T02–T04; sin datos privados ni cambios de contratos, defaults o runtime.

## T03 · Retraso con omisiones y retirada de un grupo

Desde el resultado de `assess_physical`, usando el percentil fijado en el plan:

```python
report = assessment.delay_by_group(percentile=95)
print(report.point)
for result in report.leave_one_out.values():
    print(result)
```

Para ventanas ya evaluadas con `evaluate_windows`, usar
`delay_sensitivity(by_group, percentile=95)`. Mantener los identificadores
de grupo en custodia. El 95 es un ejemplo de diagnóstico. No establece
una regla de aceptación.

Cada fila conserva aciertos y omisiones. `conditional_ns` toma el rango
superior entero entre los aciertos. `including_missed_ns` incluye en el
denominador todos los positivos, con las omisiones detrás de cualquier
retraso finito. Si el rango cae en una omisión, devuelve `None`. Si ambos
contadores valen cero no hay positivos. No convertir ninguno de estos
casos a cero nanosegundos. La posición temporal puede ser negativa al
permitir adelantos. No estima el tiempo de inferencia ni el de entrega.

Ejemplo generado: A aporta 18 aciertos a 1 ns, B un acierto a 3 ns y C
una omisión. El p95 global alcanza el acierto 19 de 20. Si se retira B,
el p95 entre aciertos mejora a 1 ns, pero el rango 19 de 19 cae en la
omisión. Se pierde el p95 finito con omisiones. Conservar también los
falsos avisos, cobertura y violaciones del informe físico.

Se ordenan una sola vez los N retrasos. Para cada acierto del grupo que
se retira, su índice global menos su índice dentro del grupo (ambos desde
cero) da el número de aciertos retenidos anteriores. La cantidad de esos
valores estrictamente inferiores al rango solicitado permite saltar todos
los excluidos que le preceden, incluidos empates. Con G grupos, coste
O(N log(N+1) + G log(G+1)) y memoria adicional O(N+G). No se repite
inferencia ni se calcula un intervalo de confianza.

Cotejo local con 64 combinaciones de tres grupos, los cien percentiles
y las cuatro vistas (global y tres exclusiones), incluidos empates,
adelantos y grupos sin aciertos. En 128 grupos generados con 100 aciertos
y cuatro omisiones cada uno, mediana de siete mediciones de CPU Linux
Python 3.12 para ambos p95: 192,51 ms reconstruyendo y ordenando cada
muestra frente a 7,06 ms con el índice. Semilla 21, retrasos enteros de
−10 a 50 ns. El ensayo mide el resumen, sin acreditar T03 ni T04.
