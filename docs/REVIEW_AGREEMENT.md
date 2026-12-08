# Cotejo offline de referencias humanas

Continuación de #50, PR #137. No es un evaluador de modelos ni una
fuente de referencias. A y B son dos anotaciones humanas del mismo
inventario, vocabulario y orden de decodificación, revisadas por separado
antes de consultar predicciones. Se requiere decisión humana de
adjudicación; los hashes y el cotejo no prueban independencia.

## Uso privado

Auditar cada referencia con corpus_audit y verificar medios/alineación
y grupos con el protocolo del corpus. Fijar previamente el umbral IoU
del cotejo (0,5 es solo un ejemplo, no un criterio acordado de calidad).
Crear un directorio privado de informes y elegir un destino nuevo:

```bash
python -m sanvic.review_agreement --manifest prepared/manifest.jsonl \
  --review-a review-a.jsonl --review-b review-b.jsonl \
  --min-iou 0.5 --report reports/review-differences.jsonl
```

Ambas entradas usan el JSONL reference existente. El lector comprueba
tipo, orden, capacidad, cierre, sesión y límites de frame contra el
manifiesto declarado. No verifica bytes de medios, procedencia, cruces
de grupos ni si las referencias corresponden al contenido del frame;
conservar los auditores y controles humanos anteriores. La herramienta
no decodifica vídeo, no infiere y no cambia los formatos existentes.

## Semántica

- reviewed_both, reviewed_a_only, reviewed_b_only, reviewed_neither:
  partición exhaustiva de los frames declarados. La fila vacía es una
  revisión declarada, no equivale a la falta de fila.
- both_empty: ambos anotaron explícitamente cero cajas.
- all_boxes_matched_frames: en ambos revisados, todas las cajas tienen
  par por clase e IoU suficiente (incluidas las dos filas vacías).
  No implica igualdad exacta de coordenadas ni etiqueta correcta.
- box_disagreement_frames: al menos una caja sin par en un frame
  revisado por ambos. Máxima cardinalidad uno a uno por clase, reutilizando
  ObjectEvaluator; score interno 1 para todas las cajas de B, sin inferir
  confianza. Se informa matched_boxes, unmatched_a y unmatched_b
  por clase y global, no falsos positivos/negativos ni precisión.
  Un cambio de clase deja una caja sin par en cada clase.
- reviewed_neither se calcula por diferencia, no se emite una fila
  por cada hueco. Los casos con solo una revisión no aportan al conteo
  de cajas discrepantes.

El resumen identifica SHA-256 de las tres entradas validadas; identical_inputs
avisa de archivos exactamente iguales, no acredita dos revisores distintos.
media_alignment_verified e independent_review_verified permanecen false.

El informe opcional es JSONL diagnóstico privado: cabecera, filas de
discrepancia (clave de sesión/frame y conteos, sin píxeles ni coordenadas),
footer con resumen. Para ambos ausentes usar el manifiesto y las entradas
originales; no se enumeran huecos. La CLI reutiliza new_output, publica
exclusivamente después del retorno correcto y no reemplaza archivos.
Los sinks de la API son provisionales hasta el footer; no son transacciones.
No subir manifiestos, referencias, informes ni hashes del corpus a Git.

## Recursos y validación

Lee incrementalmente una fila activa por revisión y una sesión declarada,
con el matching acotado existente (500 cajas por frame, 80 clases),
contadores y salida incremental. No almacena historia de frames ni
enumera índices ausentes; coste de recorrer sesiones y filas revisadas
más el matching por frame. No es un límite duro de RAM nativa, tiempo
o tamaño de archivo; no se midió RSS, CPU ni energía del nuevo flujo.

Prueba local aislada en Python 3.13.5: 15 pytest aprobadas en 0,07 s.
Módulo nuevo y sus tests ejecutados con transcripciones funcionales de
FrameReader, CorpusManifest, ObjectEvaluator y matching, no checkout
completo ni lock. Valida coincidencias y cambio de clase, ausencia vs
vacío, intercambio de A/B, duplicados, cajas disjuntas, inventario
declarado 2**63-1 sin enumeración de huecos, umbrales, orden, rango,
cierres y publicación exclusiva/limpieza en CLI. No se afirma CI
completa local, anotación real, calidad neuronal ni nueva puntuación.
La CI de la PR verifica integración con los módulos originales.

La revisión posterior de #137 evita construir un grafo de emparejamiento
cuando las listas de cajas por clase coinciden exactamente en el mismo
orden (incluidos duplicados). El umbral IoU y filtro de score se mantienen;
los casos restantes siguen el algoritmo general. Véase [Experimento 027](EXPERIMENTO_027.md).
No es una garantía de mejora para todas las anotaciones, ni de calidad
neuronal o ahorro de recursos del flujo completo.

La corrección de mantenimiento #144 evita crear un evaluador temporal y
resumen cuando ambas filas están explícitamente vacías. Se incrementan
los mismos contadores y el agregado recibe un frame vacío; no se cambia
el tratamiento de omisiones ni se omite una fila con cajas.
[Experimento 029](EXPERIMENTO_029.md): comparación aislada de ese bloque,
no del importador/lector completo ni del rendimiento neuronal.
