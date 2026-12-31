# Evaluación diagnóstica de cruces multibotella

`evaluate_multi_crossing` compara la salida de `OfflineMultiCrossing` con
una agenda completa y una ventana de referencia por semilla. Cada ventana
abarca el mismo intervalo de vídeo y tiene etiqueta positiva (un solo cruce),
negativa o ambigua (abstención obligatoria). Las referencias y su cobertura
se fijan independientemente antes de observar predicciones; el evaluador
no autentica esa independencia ni habilita datos privados.

Se admite una salida ordenada y dispersa. Se conserva cada cuadro esperado,
incluidas omisiones y colas no procesadas. Cada semilla informa soporte
externo, abstenciones explícitas, cuadros faltantes y emisiones sobre
soporte discontinuo. El reloj original admite PTS iguales sin inventar
nanosegundos. Solo pares consecutivos con soporte y diferencia estrictamente
positiva dentro del límite forman exposición observada; el extremo derecho
se incluye como tick, igual que en los evaluadores físicos existentes.
No se extiende la cobertura hasta el final de una grabación. La cobertura
evaluable es la intersección con la cobertura de referencia. Los recuentos
de soporte y referencia quedan separados.

Se reutiliza `evaluate_trial` para el emparejamiento diagnóstico, precisión,
recall, duplicados, falsos avisos, violaciones y retardo superior. Un candidato
con índices o PTS inconsistentes invalida la salida. Un candidato bien
formado pero que cruza una ruptura de soporte se conserva como falso aviso
y violación (o emisión ambigua y violación), nunca como acierto, incluso si
los intervalos numéricos de cobertura se tocan por PTS repetidos.

La suma de tiempos de todas las semillas es **objeto-tiempo**, no tiempo de
cámara, y los falsos positivos por hora de exposición negativa se refieren
a hora-objeto. No tratar semillas de la misma grabación como grupos
independientes. El informe conserva sesión/grupo y tiempo de cámara por
separado. Límite de 4096 cuadros y 64 semillas; memoria de intervalos y
candidatos acotada por esa agenda, sin imágenes ni inferencia adicional.
No es un protocolo de aceptación ni acredita T03/T04/I02. No modifica
contratos, modelos, runtime, V4, M2 ni TEST.

```sh
python -m pytest -q tests/test_offline_multi_crossing_evaluation.py
```

## Agregación de una evaluación

`evaluate_multi_crossing_sessions` recibe una tupla de planes completos y
fuentes de salida, valida todas las agendas y rechaza sesiones repetidas
antes de consumir la primera predicción. Devuelve cada informe original,
recuentos globales y recuentos por familia declarada, sin promediar ratios.
Una sesión sin salida conserva sus ventanas positivas, negativas y ambiguas.
El tiempo de cámara se suma una vez por sesión; los tiempos de referencia,
soporte y evaluación por semilla se mantienen como objeto-tiempo.

Límites de agregación: 4096 sesiones, 32768 cuadros, 262144 posiciones por
objeto y 262144 tramos de referencia; por semilla se admiten hasta 4096
tramos. No se asigna independencia estadística a las familias declaradas
ni se generan intervalos de confianza. No se seleccionan umbrales sobre TEST.
