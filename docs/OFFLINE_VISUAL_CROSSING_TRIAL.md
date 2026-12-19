# Decisión temporal visual por clip (DEV)

17/12/2026 · R2 offline. `visual_crossing_trial` consume intervalos visuales
ligados al segmento de seguimiento, no etiquetas de referencia, imágenes,
huellas físicas ni flags de contacto. Comparte los auxiliares de validación, signo y bracket de `conditional_brackets`.
Devuelve crossing, no_crossing o abstain con razón, observaciones,
ambigüedades, exposición de pares y, cuando procede, un intervalo de
cruce. No cambia el productor físico, contratos ni condiciones de TEST.

Un clip completo y continuo admite un cruce si empieza y termina en lados
estrictamente opuestos y tiene una única transición de lado definida con
bracket dentro de la ventana. No cruce exige todos los intervalos
estrictamente en un mismo lado. Ausencias, salto de índice, empate de PTS,
cambio de segmento, hueco, cierre ausente, múltiples cruces o extremos
ambiguos conservan abstención. No interpolar ni sumar la cola tras el último
PTS. La exposición visual no es cobertura física. El llamante suministra
el cierre, recuento e intervalos; no se autentican en esta función.

Coste O(n), memoria auxiliar O(1): una sola clasificación de cada intervalo,
una última observación de lado definido y como máximo un bracket candidato.
Hasta 4096 muestras; ninguna imagen ni dependencia adicional.
Comparaciones racionales sobre valores de entrada, no error físico medido.

## Replay DEV de las trazas reales

Se recuperaron del expediente privado los tres JSON existentes
T02_MONOCULAR_IDENTIFIABILITY_RESULT_20261217, T02_RECEPCION_20261216 y
T02_TRACKING_COMPARISON_20261216. Coinciden los SHA-256 de recepción y
seguimiento declarados en la traza monocular; los 614 índices y PTS
coinciden exactamente con la agenda de recepción. EOF y concordancia PTS
proceden del informe de seguimiento previamente archivado, no de nueva
decodificación. Reutilizar esos mismos ficheros, sin duplicarlos.

Escenario nominal ya registrado en OFFLINE_CHAIN_BRACKETS: eje 302,5 mm,
margen adicional cero, gap 80 ms, span 2 s. No ajuste con etiquetas,
ni selección de otro margen por resultado. Las referencias declaradas por
el fundador se comparan después del cálculo: A cruce, B no cruce,
C oclusión/abstención. La referencia de C es abstención esperada, no un
negativo físico.

| Clip | Observaciones visuales | Ambiguas de lado | Resultado condicionado | Exposición visual / span (s) |
| --- | ---: | ---: | --- | --- |
| A | 277/277 | 28 | crossing, izquierda a derecha | 11,498 / 11,498 |
| B | 97/97 | 0 | no_crossing | 3,960 / 3,960 |
| C | 122/240 | 0 | abstain, 118 pérdidas | 5,038 / 9,955 |

A: bracket de 1,208333333 s; no es error temporal medido. Coinciden las tres
salidas con las tres referencias de desarrollo declaradas, no 100 % de
precisión poblacional. Una única escena expuesta y sin reserva final.
No se afirma identidad física, apoyo o cota certificada por esta vía.

22 pruebas focales en Python 3.13.5, 0,10 s; compileall. Microensayo local
sobre las 614 muestras ya construidas: 3 calentamientos, 21 repeticiones;
mediana 3,878 ms, rango 3,274–11,266 ms; pico tracemalloc de una pasada
3468 B. Excluye carga JSON, decodificación, tracker y proyección; no RSS
total, benchmark Aorus, ahorro comparativo ni latencia de alertas.
El blob base de conditional_brackets cotejado es 2cce89fb162e44163012e099a87759ec0904227e.
No se ejecutó suite integral local; CI requerida.

## Reproducción privada

Desde el directorio raíz de Sanvic, con los tres JSON de custodia en un
directorio privado (no añadirlos a Git), ejecutar el siguiente código:

```python
import hashlib
import json
from pathlib import Path
from sanvic.offline_visual_crossing_trial import VisualSample, visual_crossing_trial

root = Path("PRIVATE_DEV")
mono = json.loads((root / "T02_MONOCULAR_IDENTIFIABILITY_RESULT_20261217.json").read_text())
receipt_name = "T02_RECEPCION_20261216.json"
track_name = "T02_TRACKING_COMPARISON_20261216.json"
for name in (receipt_name, track_name):
    if hashlib.sha256((root / name).read_bytes()).hexdigest() != mono["sources"][name]:
        raise ValueError("DEV source changed")
receipt = json.loads((root / receipt_name).read_text())
track = json.loads((root / track_name).read_text())
results = {}
for key, clip in mono["clips"].items():
    rows = clip["rows"]
    timeline = next(v for n, v in receipt["timeline"].items() if n.startswith("T02_" + key + "_"))
    if ([x["ns"] for x in rows] != timeline["pts_ns_nearest_even"]
            or [x["index"] for x in rows] != list(range(timeline["decoded_frame_count"]))
            or not track["clips"][key]["actual_pts_match"]):
        raise ValueError("DEV timeline changed")
    samples = (VisualSample(x["index"], x["ns"], x["segment"],
                           None if x["roi"] is None else tuple(x["roi"])) for x in rows)
    results[key] = visual_crossing_trial(
        samples, boundary_mm=302.5, uncertainty_mm=0,
        max_gap_ns=80_000_000, max_span_ns=2_000_000_000,
        expected_samples=track["clips"][key]["frames"],
        source_closed=track["clips"][key]["decoder_eof"])
# Compare only after all predictions.
expected = {"A": "crossing", "B": "no_crossing", "C": "abstain"}
print({key: report.outcome for key, report in results.items()})
print(sum(results[k].outcome == v for k, v in expected.items()))
```

Siguiente paso: conectar un productor visual en flujo sin depender de un
JSON exploratorio, y cotejar admisibilidad de la variante de punto material
con REQ-S-T02-OBSERVABLE-INTERVAL-r1. No solicitar al fundador demostrar de
nuevo el evento grabado ni pedir medidas/cámaras. T02 pendiente 8/25 hasta
acreditar el alcance acordado. Sin TEST/V4/M2 ni cambios de runtime.


## Refactor de pasada única (18/12)

Se elimina la doble clasificación racional, la creación de ChainSample por
fila y la acumulación de brackets de un clip que solo admite un candidato.
Los auxiliares de signo estricto, parámetros y bracket se comparten con
conditional_brackets. Se conservan validaciones, motivos, conteos, exposición
y consumo íntegro incluso tras una pérdida o una transición adicional.

12000 secuencias generadas: paridad exacta de informe o ValueError (incluido
mensaje) frente a ambos módulos originales, también de conditional_brackets,
con PTS grandes, pérdidas, orden y parámetros inválidos. Cuatro regresiones
nuevas ejecutadas y compileall correcto. Sin checkout integral ni suite
completa local por DNS.

Microensayo local aislado: 4096 metadatos preconstruidos, 12 pasadas medidas
por versión con orden alternado, una previa por versión, mediana CPU;
tracemalloc en una pasada aparte. Caso constante: 17,9150 a 8,2348 ms,
pico 2432 a 800 B. Alternante: 22,4336 a 8,9342 ms, pico 362616 a 904 B.
No incluye vídeo, proyección, tracking, RSS total ni latencia de producto.
No implica aumento de cobertura física ni acredita T02.
