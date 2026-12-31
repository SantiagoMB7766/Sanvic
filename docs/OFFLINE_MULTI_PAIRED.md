# Comparación de seguimiento multibotella

`sanvic.offline_multi_paired.compare_motion` recibe un AssociationPlan
congelado, semillas explícitas en el orden adjudicado y una tupla de ReplayBatch
o None con una posición por cuadro. Exige max_shift_px, duplicate_iou,
max_gap_ns y motion_error_px. Ver [contrato del evaluador](OFFLINE_MULTI_BOTTLE_EVALUATION.md).
El custodio debe garantizar origen, orden de semillas, independencia y permisos.
Se cotejan índice y caja de cada botella, incluso las no utilizadas.
No se vuelven a decodificar imágenes ni a ejecutar el detector.

Un lote vacío observado es distinto de None. El segundo conserva la omisión,
sin inventar PTS. La siguiente observación detecta el salto. Al final truncado
se conserva el último enlace y no se inventa una pérdida observada. linked_ns
mide el tramo enlazado desde la semilla, incluso con referencia desconocida.
No acredita continuidad física. No sumar estas duraciones como tiempo de cámara.

Dos trackers independientes procesan los mismos lotes. La tercera salida
conserva solo coincidencias de ambos. Al ser terminal la pérdida en cada uno,
no hay reactivación. Si una semilla se descarta por movimiento, un competidor
puede quedar libre en un cuadro posterior. Exigir también el enlace base evita
ese nuevo error pero puede suprimir un acierto. En consensus_seeds el campo
motion describe la variante con coincidencia. Los cambios sobre referencias
desconocidas se registran aparte. El coste adicional en memoria es proporcional
a cuadros por (semillas + botellas), acotado por el plan de evaluación.

## Ensayo de desarrollo

Ejecutar `python -m pytest -q tests/test_offline_multi_paired.py`.
Para repetir los recuentos desde la raíz con Python 3.12:

```python
from runpy import run_path
walks = run_path("tests/test_offline_multi_paired.py")["walks"]
reports = list(walks(2000))
for name in ("baseline", "motion", "consensus"):
    print(name, [sum(getattr(getattr(r, name), key) for r in reports)
                 for key in ("correct_links", "false_links", "positive_misses")])
```

Random(3107), 2000 simulaciones de seis cuadros y tres objetos visibles,
pasos independientes de hasta 10 px, propuestas omitidas y distractores,
orden aleatorio. Referencia por origen de cada propuesta, incluso en solapes.
Desplazamiento máximo 14 px, veto 1 px, IoU 0,5. Son 36 000 posiciones
objeto-cuadro, sin inferencia ni evaluación reservada.

| Variante | Aciertos | Enlaces erróneos | Positivos sin acierto |
|---|---:|---:|---:|
| Base | 21673 | 126 | 14327 |
| Veto | 6617 | 26 | 29383 |
| Coincidencia | 6617 | 25 | 29383 |

Un enlace erróneo también cuenta como positivo sin acierto si el objeto
era visible. El veto añadió un error que la base no cometía. Con este
movimiento irregular, perder 15056 aciertos impide recomendar esta cota.

Coste local en microsegundos por cuadro, CPython 3.12.16, AMD EPYC 9V45,
100 cuadros estáticos por repetición, separación 22 px, PTS cada 10 ns,
dos calentamientos y diez repeticiones alternando orden. Mediana [mín, máx].
Los trackers incluyen creación y cierre. El comparador incluye ambos,
validaciones, coincidencia y evaluación. Tipo Detection extraído del módulo
original sin cargar OpenCV. Sin vídeo, red neuronal, Studio ni runtime.

| Objetos | Base | Veto | Comparador completo |
|---|---:|---:|---:|
| 1 | 3,60 [3,57–3,75] | 15,81 [15,70–16,41] | 31,64 [31,40–32,39] |
| 4 | 15,23 [14,91–22,73] | 64,14 [63,48–66,84] | 109,92 [106,17–114,75] |
| 8 | 44,32 [42,89–45,40] | 142,08 [137,68–150,27] | 237,45 [230,47–280,31] |

No modifica #550 ni el perfil por defecto. Falta contraste prospectivo
independiente antes de considerar uso real. TEST cerrado.
