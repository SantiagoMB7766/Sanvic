# Cotejo de admisiones exportadas

Herramienta offline para preparar #51, sin modificar los criterios de aceptación
ni el contrato JSONL v1. Antes de interpretar diferencias de precisión, comparar
las claves exactas (sesión, índice de frame) de las dos predicciones sobre la
misma referencia. Dos informes con los mismos recuentos marginales pueden haber
procesado conjuntos distintos. Una fila de predicción vacía se conserva como
presente; una fila ausente se conserva como omisión.

```bash
python -m sanvic.compare_admissions \
  --annotations private/references.jsonl \
  --baseline private/yolox-predictions.jsonl \
  --candidate private/nanodet-predictions.jsonl \
  --report private/admissions.json
```

Usar ficheros locales ya exportados, ordenados y completos. La salida requiere
un nombre nuevo. Se rechazan predicciones sin referencia, claves duplicadas,
entradas inválidas y cierres incompletos; se consumen y validan los tres finales
y se conservan SHA-256 de las entradas. El diagnóstico no interpreta scores
como probabilidades, no calcula calidad, no abre medios ni ejecuta modelos.

## Matemáticas

Sea R el conjunto de claves anotadas, A y B los conjuntos de claves de
predicción exportadas, subconjuntos de R. La partición disjunta de R es
A∩B, A∖B, B∖A, R∖(A∪B). Las cardinalidades marginales pueden coincidir
sin que coincidan los conjuntos: A=B si y solo si ambas diferencias son
vacías. La igualdad de dos conjuntos vacíos es cierta, pero no aporta
evidencia; con R vacío, cobertura total se informa null. La existencia de
una fila no verifica que hubiera una inferencia nativa ni que se decodificara
el mismo contenido. El informe no sustituye un cotejo de bytes, admisiones
del scheduler ni un estudio de calidad. Un resultado desigual es un
diagnóstico, no un fallo de formato.

El merge de tres flujos ordenados consume cada registro exactamente una vez:
O(R+A+B) registros y O(1) filas simultáneas, además de los objetos por fila y
sus límites existentes. Frente a materializar los conjuntos, no se retiene
historial de claves. No es una medición de memoria nativa o de RSS.

Referencia metodológica: [MLPerf Inference Edge](https://mlcommons.org/benchmarks/inference-edge/)
separa calidad y rendimiento y controla la comparabilidad de los ensayos.
Adaptación propia al contrato Sanvic, sin incorporar código ni dependencia de
MLPerf. No se afirma conformidad MLPerf. Mantener la validación del corpus,
las huellas de medios, la política de admisión, los parámetros, la comparación
de informes y el análisis agrupado como comprobaciones complementarias.
