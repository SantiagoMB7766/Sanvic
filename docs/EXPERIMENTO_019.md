# Experimento 019 — estabilidad de la incertidumbre temporal

8 de diciembre de 2026 · #123 · base `d4fd5de`.

## Error comprobado

`ScalarForecast` calculaba la suma de residuos como `Syy − Sxy²/Sxx`.
En series casi lineales, la resta podía devolver cero aunque hubiera ruido.
Ejemplo: 32 observaciones `t=i/16`, `y=0.25+0.125*t ±1e-10`, horizonte
0.2 s. El módulo anterior aceptaba una consulta con `max_std=1e-11` y
desviación cero; el cálculo independiente obtiene aproximadamente
`1.11045e-10` y exige abstención. Al elevar señales pequeñas al cuadrado
también se perdía el residuo por underflow. Ambos errores afectaban a la decisión.

## Corrección matemática

Se mantienen las medias y un factor triangular de la dispersión centrada:
`r = sqrt(Sxx)`, `z = Sxy/r`, `q = sqrt(SSE)`. Al añadir una observación,
con diferencias `dt`, `dy` respecto de las medias anteriores, el centrado
añade la fila `sqrt((n−1)/n) × (dt,dy)` al factor existente.

Una rotación de Givens incorpora esa fila: `r_new=hypot(r,x)`,
`c=r/r_new`, `s=x/r_new`, `z_new=c*z+s*y`. La componente ortogonal es
`e=c*y−s*z`, con el `z` anterior; `q_new=hypot(q,e)`.
No se resta una varianza explicada de una varianza total. Mantener normas
evita cuadrar residuos diminutos antes de obtener su raíz.

La pendiente sigue siendo `z/r`. La desviación se calcula como
`q/sqrt(n−2) × hypot(sqrt(1+1/n), offset/r)`. Se conservan horizonte,
dominio, límites de segmento, validación y resultados públicos. El estado
y las operaciones por observación siguen siendo O(1), sin historial,
dependencias nuevas ni cambios en el motor o contratos de Miguel.

El cálculo sigue sujeto al redondeo: una línea matemática exacta puede
producir un residuo diminuto. No se aplica un suelo que lo convierta en
cero; `max_std=0` puede rechazar esos casos. No se recupera ruido perdido
al representar los valores de entrada.

## Comparación reproducible

```bash
git show d4fd5de:sanvic/scalar_forecast.py > /tmp/sanvic-forecast-baseline.py
PYTHONPATH=. .venv/bin/python docs/experiments/019-forecast-numerics.py \
  --baseline /tmp/sanvic-forecast-baseline.py
.venv/bin/python -m pytest -q tests/test_scalar_forecast.py tests/test_extract_frames.py
```

El script ejecuta el Python histórico local seleccionado por el operador.
Semilla 20261208, 40 segmentos de 32 muestras por condición, horizonte 0.2 s.
Oráculo batch Decimal de 90 dígitos sobre los valores float exactos recibidos.
Se contrastan 1.200 consultas con historia suficiente por condición.
Resultados completos y hashes: [019-forecast-numerics-results.json](experiments/019-forecast-numerics-results.json).

| Condición artificial | Desviación cero pese a residuo real, antes → después | Aceptaciones con límite inferior a la incertidumbre de referencia |
| --- | --- | --- |
| Ruido uniforme ±0.02 | 0 → 0 | 0 → 0 |
| Ruido uniforme ±1e-10 | 701 → 0 | 701 → 0 |
| Señal escalada por 1e-200 | 1.200 → 0 | 1.200 → 0 |

El límite de la última columna se fija en la mitad de la desviación del oráculo.
Son decisiones numéricas sintéticas, no tasas de falsos avisos de incidentes.
Error absoluto máximo de la desviación: con ruido ordinario `1.61e-15 →
5.55e-17`; con ruido pequeño `2.08e-9 → 4.06e-17`. No se exige igualdad
binaria con un cálculo cuyo error se corrige. Las regresiones cubren ruido
desde 1e-14, escalas hasta 1e-300, tiempos irregulares, origen próximo a
1e12, primeros intervalos subnormales, reinicios y entradas inválidas sin mutación.

Linux x86_64, AMD EPYC 9V74, Python 3.12.16 con lock del repositorio.
Nueve pares alternados: cada ejecución crea segmentos, actualiza y consulta
25.600 veces sobre los mismos datos con ruido ordinario. CPU mediana:
**46.542 → 47.018 ms (+1.0 %)**, rangos solapados; no se declara aceleración.
Pico de asignaciones Python en una pasada separada: **424 → 472 bytes**;
es `tracemalloc`, no RSS. Medición en el mismo proceso, sin modelo neuronal,
memoria nativa, energía ni hardware del cliente.

El ensayo 017 se volvió a ejecutar sin modificar su script: 3.200 consultas,
2.991 aceptadas, diferencia máxima con batch `3.89e-16`. Se conserva su
resultado desfavorable: tras un cambio de dirección no observado, RMSE de
la regresión 0.04390 frente a 0.02487 al mantener el último valor.
La mejora numérica no permite anticipar cambios no observados.

## Integridad de los datos y límites

Dos pruebas recorren vídeo artificial → extracción PNG → CVAT revisado →
verificación de bytes → preflight. Con paso 1 hay 12 anotaciones negativas;
con paso 5 solo 3 anotaciones y 9 huecos, sin convertir la sesión en negativa
completa. Verificar bytes no activa los indicadores de derechos o alineación.
El clip no aporta positivos ni satisface por sí solo los mínimos de un corpus.

No se mide precisión neuronal, cobertura estadística real, incidentes, energía
o piloto. No se retiran experimentos, licencias o archivos necesarios para
reproducción. `santiago-mvp-v1` mantiene F01–F05 y C01 integrados:
**24 % → 24 %**, 0 puntos preparados y 76 pendientes. Faltan corpus
autorizado, anotaciones independientes y acuerdos del evento.

## Fuentes contrastadas

- [NIST, incertidumbre de una nueva observación](https://www.itl.nist.gov/div898/handbook/pmd/section5/pmd512.htm): variabilidad de la nueva observación e incertidumbre de la media. Aquí no se declara un intervalo calibrado.
- [NIST, contraste de mínimos cuadrados](https://www.itl.nist.gov/div898/strd/lls/lls_info.shtml): los casos numéricos conocidos no garantizan cualquier dato futuro. El oráculo es propio, no un pase de esa colección.
- [LAPACK, DLARTG](https://netlib.org/lapack/explore-html/da/dd3/group__lartg_ga86f8f877eaea0386cdc2c3c175d9ea88.html): rotación de Givens y escalado. Se implementa la identidad matemática para el dominio acotado con `math.hypot`; no se copia código ni se añade LAPACK.

Consulta el 8 de diciembre de 2026. La implementación usa exclusivamente
la biblioteca estándar ya utilizada por el módulo.
