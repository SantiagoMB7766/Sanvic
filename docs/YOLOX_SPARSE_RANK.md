# Ranking disperso exacto de YOLOX-S

12/12/2026 · R2 · base `5aeb5a5` · sin cambiar modelo, configuración,
validaciones, admisión, contrato de salida, geometría ni NMS.

## Cambio matemático

La puntuación de una fila es objectness por el máximo de sus 80 clases.
Las filas bajo el umbral de objectness no pueden pasar el umbral final
porque las clases ya están validadas en [0,1]. Se conserva el filtro,
multiplicación en el dtype original y orden estable. En la ruta dispersa
(menos de 4.200 de 8.400 filas elegibles), se extraen solo las 80 columnas
de clase en lugar de las 85 originales, y se consulta objectness por
índice. El argmax de una matriz de clases contigua evita el posible
segundo buffer del corte no contiguo. Cero filas elegibles devuelve
directamente tres arrays vacíos con los dtypes anteriores. La ruta densa
y la de subclases de ndarray conservan la operación anterior. No se
omite la validación completa de finitud/rango en decode_output.

Para E filas elegibles FP32, el buffer de gather pasa de 340E a 320E
bytes de clases, más el vector de 4E bytes de objectness, sin contar
índices, temporales de NumPy o el posible segundo buffer del argmax.
Esto describe payload de arrays, no RSS ni ahorro total garantizado.

## Paridad y coste medido

204 pruebas focales, Python 3.13.5 / NumPy 2.3.5 / Linux x86_64,
3,78 s, compileall correcto. 200 combinaciones de cinco dtypes
(incluidos dos big-endian), ocho densidades y cinco layouts, cuatro
perfiles de umbral/top-k por combinación; igualdad de dtype y bytes
frente a implementación previa y ordenación completa estable. Casos
adicionales de redondeo, empates y subclase. Sin mutación de entrada.
Extracto local de ambas funciones cotejado con blob
`7a435c49245e6632d302224a43d4d2b9d5fbfab0`; tests
`e15f2f12ff4513afc3d2aef80d3aeaefabd77014`.
No checkout/lock completo por DNS ni ejecución de modelo real, CLI,
Ruff o auditoría local; CI del repositorio requerida.

Microensayo aislado de ranking: matriz FP32 8400x85, generador
default_rng(42), clases uniformes en [0,1), objectness .1 salvo E filas
aleatorias a .9; threshold .4, top-k 300. Siete pares alternando orden,
500 llamadas por brazo si E<1000 y 150 si E>=1000, mediana de CPU por
llamada de process_time_ns. Mismo proceso y matriz por caso, no
repeticiones independientes de hardware ni medida de energía.

| Filas E | CPU antes (µs) | CPU después (µs) | Reducción |
|---:|---:|---:|---:|
| 0 | 19,076 | 10,091 | 47,10 % |
| 1 | 23,619 | 24,013 | -1,66 % |
| 16 | 27,107 | 25,980 | 4,16 % |
| 128 | 38,908 | 35,072 | 9,86 % |
| 1.000 | 115,487 | 97,103 | 15,92 % |
| 3.000 | 302,439 | 254,785 | 15,76 % |
| 4.199 | 403,330 | 333,675 | 17,27 % |
| 4.200 | 659,147 | 659,325 | -0,03 % |
| 8.400 | 719,741 | 703,052 | 2,32 % |

No extrapolar estas diferencias a los 434 ms de mediana del detect
completo en el Aorus: el forward neuronal sigue siendo el objetivo
principal. Cero propuestas no implica cero filas elegibles. La densidad
del informe Aorus no se conoce. No se ha medido ahorro integral ni
se cambia el punto operativo.

## Siguiente decisión de ejecución neuronal

Conservar un hilo por defecto. El experimento 043 ya comparó 1/2/4
hilos en desarrollo; no repetirlo sin una nueva pregunta. En Aorus
la comparación controlada requerirá mismos pesos verificados, perfil,
código equivalente, entradas positivas y negativas, procesos nuevos,
repeticiones, latencia/CPU/RSS y cajas/clases/scores comparables;
la prueba #254 ya aportada queda conservada. No seleccionar un hilo
por un solo informe ni comparar macOS con Windows como optimización.
Un perfil alternativo de ONNX Runtime CPU o acelerador debe evaluar
disponibilidad efectiva, tamaño de entorno, coste, paridad y
regresiones de calidad antes de introducir dependencia o cambio de
backend (R3 si afecta contrato/defaults). La documentación oficial
describe el paralelismo intraoperador y sus opciones:
https://onnxruntime.ai/docs/performance/tune-performance/threading.html .
La cuantización estática de CNN necesita datos de calibración y
contraste independiente de calidad:
https://onnxruntime.ai/docs/performance/quantization.html .
Sin descargas, nuevas dependencias, pesos, ejecución física o
criterios oficiales en este lote.
