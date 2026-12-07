# Experimento 013 — IoU solo entre cajas de la misma clase

En la supresión por clase usada por YOLOX-S y NanoDet, el código anterior calculaba IoU para todas las cajas pendientes y solo después comprobaba si tenían la misma clase. Ahora selecciona primero las de la clase actual. Cuando todas tienen una sola clase, mantiene el recorrido directo y evita crear máscaras adicionales. No cambia el orden de puntuación, el umbral estricto, el límite de salidas ni el contrato de detección.

Reproducción desde la raíz con el entorno fijado por `requirements-dev.lock`:

```bash
PYTHONPATH=. .venv/bin/python docs/experiments/013-nms.py reports/013-nueva-ejecucion.json
```

El script carga `sanvic/detection.py` exacto de main `817b04d504ed19764f186a2bacfbbb7cd74b3176`, registra los SHA de ambos módulos y rechaza diferencias en los índices seleccionados. Cuatro entradas sintéticas de semilla fija con 300 o 1.000 cajas de geometría válida y una, 20 u 80 clases; 100 salidas como máximo, umbral 0,45. Siete pares alternados por caso, 20 llamadas por ensayo, mismo intérprete/hardware, entradas construidas y salidas contrastadas antes de medir; sin aserciones dentro del intervalo. CPU y pared por separado, GC desactivado solo durante el cronómetro. `tracemalloc` en tres llamadas separadas, mide asignaciones Python y no RSS. Entorno Linux x86_64/Python 3.12.16/NumPy 2.5.5, nueve CPU lógicas accesibles; carga de un host compartido sin afinidad. [Datos completos](experiments/013-results.json) y [script](experiments/013-nms.py).

| Caso | CPU base, mediana por 20 llamadas | CPU candidata | Cambio de mediana | Pico Python base → candidata |
| --- | ---: | ---: | ---: | ---: |
| 300 cajas, una clase | 0,0422 s | 0,0392 s | −7,0 % | 36.227 → 36.643 B |
| 300 cajas, 20 clases | 0,0422 s | 0,0268 s | −36,6 % | 36.227 → 11.957 B |
| 1.000 cajas, 80 clases | 0,0957 s | 0,0304 s | −68,2 % | 115.327 → 33.120 B |
| 300 cajas solapadas, 20 clases | 0,0392 s | 0,0261 s | −33,5 % | 36.155 → 11.900 B |

Una primera versión, conservada solo en el registro local de desarrollo, era ~7 % más lenta en una sola clase. Se cambió el recorrido y se midió de nuevo; la tabla recoge **únicamente la versión final**. Los rangos y tiempos de pared completos están en el JSON. No se asigna incertidumbre estadística a fotogramas correlacionados ni se extrapola a cámaras reales.

Las pruebas contrastan NMS con un oráculo independiente de áreas racionales en una, dos, 20 y 80 clases y límites 1/12/64; comprueban además empate, contacto en umbral, y decodificación YOLOX/NanoDet preexistentes. Este control matemático no mide precisión del detector ni falsos avisos reales. Tampoco mide inferencia ONNX, latencia de alertas, RSS nativo, energía o almacenamiento. La memoria final es proporcional a las cajas pendientes con el límite previo; no añade historial ni dependencias. Los tests neuronales con pesos explícitos verifican compatibilidad funcional local.
