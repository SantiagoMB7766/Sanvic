# Núcleo matemático de comparación agrupada (laboratorio)

DEC-S-GROUP-EVAL, #51. Parte offline y aislada; no cambia el evaluador,
los contratos ni el runtime. Esta entrega **no** concilia todavía
manifiesto, anotaciones y ambos informes. No usar conteos no reconciliados
para inferencia estadística o decisiones de modelo.

Por grupo declarado g se conservan los enteros TP, FP y FN de ambos
modelos. Se exige igual TP+FN en cada pareja. Micro precisión =
TP/(TP+FP), recall = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN), sobre las sumas.
No se promedian ratios de grupos. Delta = candidato menos referencia.
Denominador cero produce null, nunca cero ni exclusión silenciosa.

Leave-one-group-out: si S = suma de c_g, excluir g equivale exactamente
a S-c_g por asociatividad de la suma de enteros. Tras acumular, el
cálculo cuesta O(G) en vez de O(G²) de volver a sumar cada exclusión.
Se conservan los deltas por grupo; no se interpreta como intervalo jackknife.

Bootstrap pareado: para cada réplica se extraen G índices uniformes con
reemplazo, aplicando los mismos índices a ambos modelos, y se recalcula
el delta micro sobre las sumas. Se ordenan los IDs, semilla explícita,
random.Random de Python; registrar versión de Python para reproducción.
Percentiles descriptivos 2,5/97,5 con interpolación lineal tipo 7.
Si alguna réplica es indefinida se informa cuántas y no se publica
intervalo para esa métrica. Con un grupo no se remuestrea. Un intervalo
degenerado tampoco demuestra certeza poblacional. El coste es O(BG +
B log B), espacio O(G+B); topes: 10.000 grupos, 10.000 réplicas y un
millón de extracciones. No se retienen fotogramas. No se añade SciPy.

Referencias metodológicas, no código copiado:

- MacKinnon, Nielsen y Webb, *Cluster-robust inference: A guide to
  empirical practice*, Journal of Econometrics (2023),
  https://doi.org/10.1016/j.jeconom.2022.04.001 (remuestreo de clusters;
  el artículo trata regresión, no garantiza cobertura de nuestro F1).
- SciPy, documentación de bootstrap, opción paired y límites de
  distribuciones degeneradas:
  https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html

Pruebas: oráculo de re-suma para exclusiones, remuestreo explícito,
casos indefinidos, orden estable, soporte desigual y presupuestos.
Ejecutar: python -m pytest -q tests/test_group_comparison_math.py

Siguiente: conciliación estricta del manifiesto/referencias/partición
con ambos SessionReportReader, cobertura, límites y cotejo independiente.
No acredita C03-C05, M01-M03, O02, eficacia ni independencia de grupos.
