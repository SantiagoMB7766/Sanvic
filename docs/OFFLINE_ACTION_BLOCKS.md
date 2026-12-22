# Partición temporal del evaluador de acciones r1 (13/12/2026)

La evaluación de #280 requiere separar cortes explícitos aunque las coberturas de dos bloques sean adyacentes. El evaluador histórico fusiona cobertura adyacente: usarlo sin partición podría acreditar una transición inexistente. Este módulo añade una operación offline a la evaluación existente, sin cambiar su matching, umbrales, referencias, contratos de entrega ni runtime.

`partition_action_trial(trial, cuts_ns)` recibe un ActionTrial del clip completo en nanosegundos enteros y una tupla estrictamente creciente de cortes interiores ya determinados por el lector/referencia independiente. No deduce cortes de las puntuaciones. Devuelve ActionBlock con clip_span original y trial local; para recuperar un PTS sumar clip_span.start_ns a su offset local. Los identificadores locales son únicos dentro del clip y conservan el grupo. El llamador debe conservar la identidad original del clip y no combinar el trial completo con sus bloques. Si hay un intervalo no observado entre bloques, incluir sus bordes como cortes y conservar la duración de ese hueco.

```python
blocks = partition_action_trial(clip, cuts_ns)
total, groups = evaluate_action_trials(block.trial for block in blocks)
```

El recorte de reviewed y observed conserva por separado sus exposiciones y su intersección. La duración programada también se conserva, incluso en bloques sin acciones ni observación. Cada acción íntegra pertenece a exactamente un bloque; las referencias revisadas sin predicción permanecen como FN, las predicciones no revisadas como unknown. Para r1 se exige confirmation_ns < end_ns. La puerta de entrega completa sigue correspondiendo al productor y al lector: esta función no verifica por sí sola el último PTS, el origen de la cobertura ni la evidencia de cierre.

Si una referencia o predicción cruza un corte se rechaza toda la partición con índice y razón; no se producen métricas parciales ni se muta el original. Hace falta adjudicar la incompatibilidad en el protocolo independiente y conservar el inventario original y su denominador. No cortar una referencia para fabricar dos positivos ni eliminarla silenciosamente. No interpreta distancia, identidad, contacto ni semántica física.

La búsqueda de bloque usa bisect sobre B cortes: O((R+P) log(B+1)) para asignar acciones; el barrido de cobertura cuesta O(B+C+K), siendo C el número de intervalos de cobertura y K los fragmentos. La validación y evaluación existentes añaden sus propios costes. No es benchmark de inferencia ni una mejora de FPS medida.

Evidencia local: 14/14 regresiones (0,09 s) con el evaluador base c562c743 reconstruido íntegro y hash Git coincidente, extracto de Interval/validadores, compileall. Conservación de 2 TP/0 transiciones con corte, 500/200/300/100 ns de exposición con FN=1 y unknown=1, offsets superiores a 2^53 y precisión de 1 ns, siete cortes inválidos, dos cruces incompatibles, extremo estricto r1 y paridad sin cortes. No checkout integral por DNS, no suite integral, CLI, Ruff ni auditoría locales; CI del candidato pendiente al publicar. Sin vídeo real, red neuronal, escena nueva, filtros, nuevo criterio ni autorización de integración.


## Ruta sin cortes (22/12)

Una partición vacía sigue creando un bloque local con identificador
`:block:0`, origen cero y la validación completa de `ActionTrial`. No
reconstruye los intervalos, referencias ni predicciones inmutables porque
sus coordenadas ya son locales. Se conserva la comprobación de extremo
exclusivo para todas las predicciones, incluido el índice del error.
Los originales con cortes siguen por el algoritmo de partición anterior.

Contraste aislado Linux/Python 3.13.5, evaluador base `9f09662c`,
comparador `a497dcd9` y negativos `86bcd55b` con hashes de blobs
verificados; extracto de Interval/uint63 del temporal. 6000/6000
particiones iguales (50 semillas, 30 originales por método, reloj
ordinario y >2^53, cortes vacíos y mixtos), con errores de extremo
exclusivo iguales. Cuatro cohortes de 1000 originales por método:
informes completos iguales; seis pares AB/BA por cohorte sin trazado.
Medianas del comparador, en ms:

| Semilla | Cortes | Antes | Después |
| --- | --- | ---: | ---: |
| 1722 | Ninguno | 167,13 | 119,11 |
| 1722 | Mixtos | 210,48 | 195,35 |
| 8722 | Ninguno | 161,85 | 115,46 |
| 8722 | Mixtos | 215,08 | 193,53 |

Son tiempos de evaluación de datos generados, no FPS, inferencia ni
latencia del motor. El checkout integral no estuvo disponible por DNS;
CI completa requerida. No se modifica la admisión ni se evalúan datos reales.
