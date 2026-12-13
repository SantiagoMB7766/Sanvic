# Evaluación independiente de la salida DINO temporal 1 (#288)

Adaptador experimental de Santiago para el formato exacto de #288, head
`03c9cee28ed3132fca2e16717e875bb5869f31f6`. No es un contrato de producción,
no realiza inferencia ni cambia el candidato de Miguel. Reutiliza el productor
r1 y el evaluador offline integrado; no necesita NumPy ni pesos para el cruce.

## Procedimiento de evaluación

1. El custodio verifica autorización, parentesco y particiones, identidad de
   fuentes y modelo, hashes del manifiesto, `head.json`, `blind.json` y sello
   fechado independiente. Verificar los bytes originales antes de interpretar
   JSON, incluida la ausencia de claves duplicadas. El adaptador no autentica
   archivos ni permisos por sí mismo y no verifica que los scores provengan
   realmente del modelo. Usar solo clips `test` sin etiquetas y el perfil
   experimental congelado de #288. Otro perfil o formato requiere nuevo cotejo.
2. Para cada clip de test, cotejar exactamente una fila por PTS y una fila EOF:
   `replay = replay_dino_clip(test_clip, blind['predictions'][test_clip['clip']])`.
   No omitir clips o filas. El replay reconstruye decisiones desde scores
   finitos normalizados, calentamiento de cinco observaciones, bordes y
   discontinuidades, e invoca el productor r1. Compara los registros de
   resultados y abstenciones completos, con PTS decimales y tipos exactos.
   Cualquier discrepancia invalida el lote; no ajustar predicciones a posteriori.
3. Solo después de comprobar el sello, abrir las referencias independientes:
   `trial = replay.trial(reviewed, reference)`. El ID de clip es la identidad
   del ensayo, no el ID de sesión reutilizable del lector; conservar el grupo
   y deduplicar clips/derivados en el expediente. `reviewed` excluye intervalos
   desconocidos y debe ser exhaustivo para levantar/depositar si se calcula
   exposición negativa. Aplicar `partition_action_trial(trial, cuts_ns)` con
   los cortes físicos predeclarados y cotejados con el lector. No generar
   cortes de referencia desde scores, abstenciones o fallos de inferencia.
   Si una referencia atraviesa un corte físico, adjudicar antes de publicar
   métricas; no partirla ni borrarla automáticamente.
4. Agregar una sola vez los bloques de todos los clips con
   `evaluate_action_trials` y `evaluate_negative_exposure`. No combinar el
   ensayo original con sus bloques. Conservar TP/FP/FN/unknown por clase,
   transiciones, exposición y demora causal. La cobertura observada solo
   suma celdas respaldadas entre dos decisiones admitidas consecutivas del
   mismo bloque; calentamiento, incertidumbre, huecos, pérdida y EOF no
   añaden soporte. El denominador revisado permanece independiente. Los
   candidatos censurados no son predicciones entregadas, pero sus referencias
   permanecen y pueden resultar FN. Informar el número de abstenciones
   confirmadas por separado, no equipararlo al total de cuadros sin decisión.

El tiempo de inferencia, CPU y RSS debe medirse y sellarse durante la ejecución
neuronal, no durante este replay de scores. No hay medición de eficacia real.

## Comprobaciones

11 pruebas locales de regresión: un cierre, una omisión por oclusión, cuatro
PTS de calentamiento, exactitud superior a 2^53, cobertura y exposición
negativa, nueve alteraciones/filtraciones de etiquetas rechazadas y un corte
físico incompatible. Cotejo adicional local con cinco funciones extraídas de
`tools/action_dino_lab.py` de #288 (longitudes y FNV-1a coincidentes), productor
y segmentador exactos, usando 200 secuencias de 64 puntuaciones controladas
(12.800 observaciones, 430 cierres, 272 abstenciones, 3.558 celdas de cobertura):
concordancia en los resultados y cobertura calculada por oráculo de pares de
filas admitidas. Son pruebas de composición/compatibilidad, no inferencia
DINO, entrenamiento ni estimación de precisión. Sin nuevas dependencias.

Entorno local Python 3.13.5, pytest 9.0.2; 11/11 en 0,10 s y compileall.
Evaluador 73d4b443, productor bc7d9705, segmentador dc4c1cc9 y exposición
negativa 86bcd55b reconstruidos con hashes Git exactos; extracto temporal.
Sin checkout integral por DNS, Ruff, suite integral, CLI y auditoría locales
no ejecutados. CI requerida. Sin nuevos datos, permisos ni criterios oficiales.
