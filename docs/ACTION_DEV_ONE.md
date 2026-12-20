# DEV: cotejo de una revisión y el soporte temporal

Diagnóstico aislado de [#280](https://github.com/SantiagoMB7766/Sanvic/issues/280).
[DEC-M-DEV-REVIEW-ONE r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7741619684)
permite una referencia humana de desarrollo DEV por comparación. No se
extiende a TRAIN, revisiones de imágenes ni evaluaciones finales. Se conserva
el protocolo de cada una. La adopción del diagnóstico requiere cotejo R3.

## Custodia previa

1. Verificar el permiso, el lote, el revisor y la selección originales. Con
   los bytes de la sesión cerrada, su hora y sal originales y el mismo
   serializador, el cierre debe reproducir el SHA del compromiso A. Verificar
   también el recibo, su vigencia al cierre y todas las filas. Conservar
   originales y declaraciones sin alterarlos. Si divergen, detenerse. El
   procedimiento DEV único genera una exportación separada; no necesita
   fabricar un compromiso B ni modificar el visor de revisión doble.
2. Conservar en privado la procedencia y la exposición declarada a
   predicciones. No deducir independencia de un sello. Congelar el cierre,
   recibo, agenda completa, límites, huecos, dudas y negativos observados.
   Si hay una duda material, pedir solo ese tramo. Mantener desconocidos;
   cualquier adjudicación posterior exige otra versión y otra comparación.
3. Proyectar exclusivamente los intervalos observables de la referencia
   congelada a `OriginalTimeline.reviewed`. No usar la agenda técnica como
   revisión. Excluir censura, rupturas, costuras y cola sin exposición. No
   inferir un corte físico de un límite de archivo.

## Comprobación offline, sin lector de archivos

`tools.action_dev_one.audit_support(source, blocks, max_gap_ns=...)` recibe
una única toma DEV. Reutiliza [el auditor de segmentos](ACTION_LONG_SESSIONS.md).
Cada `Block` lleva un `SegmentMap`, un `Frame` por PTS original (incluidos
los que carecen de huella) y los índices finales absolutos en **orden de
las filas existentes**. El custodio debe cotejar esa secuencia con el
inventario sellado; reconstruirla del mismo algoritmo sin una fuente de
contraste no verifica el orden de los descriptores. `has_digest` señala
disponibilidad de huella histórica, no igualdad de píxeles. Los bloques
siguen el orden del original. Usar el salto máximo de la receta congelada.

Se comprueban dos balances distintos:

- Cuadros = sin huella + calentamiento + filas de cinco cuadros. Una
  discontinuidad reinicia el historial. La primera fila posible requiere
  cinco huellas consecutivas en el mismo bloque. `fully_reviewed_rows`
  cuenta las filas cuyas cuatro transiciones están en tiempo revisado;
  las demás se conservan en `rows`. Una fila no es una decisión ni un evento.
- Límite exclusivo = prefijo + interior revisado + interior censurado +
  costuras + cola. El último punto no prolonga una observación. Los
  intervalos interiores deben comenzar y terminar en PTS originales.

Si existe un recibo nativo autenticado, `check_native_clock` coteja la
identidad, los ticks, la base racional y el final exclusivo, con redondeo
exacto a ns. No reconstruye ticks desde FPS o desde derivados. La igualdad
en ns no acredita por sí sola el origen del recibo.

Ambas funciones son de solo lectura y no reciben respuestas, predicciones
ni modelos. No autorizan inferencia, no validan la cadena neuronal ni
calculan eficacia. Vectores fabricados: `python -m pytest -q tests/test_action_dev_one.py`.
