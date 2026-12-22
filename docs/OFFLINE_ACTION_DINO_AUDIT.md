# Auditoría de decisiones DINO temporal 1

Complemento de [la evaluación histórica #288](OFFLINE_ACTION_DINO_EVALUATION.md).
No modifica el candidato, productor, replay, umbrales, contrato ni criterios.
Requiere exactamente los mismos manifiestos, sellos y autorización previa
que `replay_dino_clip`. Esta utilidad no concede acceso a ningún dato ni
autentica por sí sola el origen de las puntuaciones.

```python
from sanvic.offline_action_dino_audit import audit_dino_clip

audit = audit_dino_clip(clip, rows)
```

Antes de contar nada se reconstruye el replay causal completo y se
rechazan discrepancias. Cada fila de fotograma cae exactamente en una de
nueve categorías: levantar, depositar, fondo, calentamiento, incertidumbre
de scores, o rechazo del lector (ausencia, ambigüedad, oclusión, error).
El denominador de filas con scores es `scored_frames`; incluye las
decisiones admitidas y la incertidumbre de scores. No incluye calentamiento
ni incidencias del lector. No confundir fondo con abstención.

Los cortes y las discontinuidades se cuentan aparte, sin inventar
fotogramas dentro de un hueco. Los episodios entregados y los confirmados
pero censurados se reconcilian con el replay; los últimos se desglosan
por motivo del productor y desencadenante explícito (decisión, frontera
o EOF). Dos episodios con motivo `ambiguous` pueden corresponder a
incertidumbre de scores o a ambigüedad del lector. Una fila puede contener
una interrupción y una decisión: no sumar fronteras y decisiones como si
fueran fotogramas adicionales. EOF no es un fotograma.

La cobertura temporal procede exclusivamente del replay en nanosegundos
enteros; no se estima multiplicando fotogramas por FPS. Ni las decisiones
por fotograma ni los episodios censurados constituyen los FN de una
evaluación por referencia. Conservar las referencias y la cobertura
independiente para T03/T04. No inferir causalidad física, calibración o
rendimiento poblacional. El método no cambia el punto operativo ni hace
inferencias nuevas.

## Contraste local

11/11 pruebas focales, Python 3.13.5, 0,12 s y compileall correcto.
Blobs exactos del replay 6b16da06, productor bc7d9705 y segmentador
dc4c1cc9, y del nuevo módulo y sus tests. Dependencias de tipos temporales
y de evaluación reproducidas con dataclasses mínimas: no checkout integral
por DNS. Fixture fabricada con 37 filas, 12 puntuadas, 11 admitidas,
20 de calentamiento, cinco incidencias del lector, un episodio entregado,
cuatro censurados y 1,2 s de cobertura. Controles de alteración, ausencia
de scores, corte, reset, hueco, índice omitido, borde descubierto y EOF.
CI integral requerida. No se consultaron datos TEST reales ni se cambian
permisos, V4, M2 o criterios.
