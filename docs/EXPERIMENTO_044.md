# Experimento 044 — antigüedad de información y cola acotada

Fecha: 2026-12-09. Base documental: `37031eb7382ac60e2ceb1308b6899eb630e9de36`. Responsable: Santiago.
Reserva RES-S-QUEUE-LAB-20261209. Laboratorio matemático offline, no implementación de concurrencia ni cambio del contrato, de la CLI o de valores por defecto. Continúa [Exp.043](EXPERIMENTO_043.md) y DEC-S-PREVIEW-LATENCY.

## Modelo e hipótesis

Una secuencia estrictamente creciente de tiempos de captura enteros no negativos
ofrece trabajos con duración positiva entera conocida por el simulador, en ms.
Un único servidor no expropiable; como máximo un trabajo pendiente además del
activo. Se compara: sin pendiente (rechaza durante servicio); conservar el
primer pendiente (rechaza nuevos si lleno); conservar el último (sustituye
pendiente, nunca cancela el activo). Al coincidir fin y llegada, completar y
promover la espera anterior antes de admitir la nueva. Horizonte [0,T): fin en
T cuenta como completado, pero no aporta duración observada. Un trabajo
promovido en T queda censurado; finish de un trabajo en vuelo es tiempo
planificado, no observación de finalización. No hay reloj de pared, hilos ni
procesos concurrentes, reinicio, errores, expiración real ni costes de copia.
Las duraciones no se conocen anticipadamente en un sistema físico.

Sea u(t) la captura del último trabajo completado al tiempo t, y A(t)=t-u(t).
Antes del primer resultado A no está definida. Para [a,b) sin resultado nuevo,
el área de A es (b-a)(a+b-2u)/2. Se acumula el doble del área con aritmética
entera exacta y solo se divide al informar la media condicional a tiempo
conocido. Se contabilizan por separado desconocido, conocido reciente
(A<F) y conocido antiguo; F=1000 ms es un umbral de laboratorio, no operativo.
Se conservan todos los trabajos ofrecidos, incluidos rechazados, sustituidos,
en vuelo y pendientes al final. No se interpreta omisión como resultado vacío,
negativo, detección o error de clasificación.

Complejidad: O(n) eventos y O(1) estado de planificación y acumulación, O(n)
registros para auditoría offline; no hay bucle por cada ms en el simulador.
El oráculo de pruebas sí recorre el reloj entero. No hay estimación de RAM
de imágenes: una futura implementación necesitaría medir bytes de copia,
entrada, pendiente, activo, temporales, red, resultados y memoria nativa.

**Proposición (servicio constante):** si todos los trabajos duran d>0, ambas
políticas con un pendiente generan idénticos instantes de inicio y fin.
Por inducción sobre llegadas y fines: con iguales estados de ocupación y d,
una llegada inicia, ocupa o mantiene un pendiente en ambos sistemas; en un
fin ambos promueven o quedan vacíos. La única diferencia es la identidad del
pendiente, cuyo tiempo de captura bajo keep_latest es mayor o igual al de
keep_first. El primer resultado y los instantes de los demás fines coinciden;
por tanto, en cada intervalo con información conocida, A_latest <= A_first.
Se conserva número de completados, no necesariamente los mismos frames.
La demostración no cubre no_pending, servicio variable, reinicios ni valor
semántico de las observaciones.

## Reproducción y resultados

Desde raíz, `python docs/experiments/044-queue-model.py` y
`python -m pytest -q tests/test_queue_model_experiment.py`.
Python 3.13.5 del entorno local (sin lock, solo stdlib y pytest), 17 pruebas
aprobadas en 0,08 s en el checkout aislado de estos archivos: 900 comparaciones
contra oráculo por ticks (300 trazas con 3 políticas), 300 comparaciones de la
proposición, empates, censura, vacíos, entradas inválidas y conservación.
Ruff no disponible localmente; CI del repositorio requerida. Los archivos
ensayados tienen blobs Git 702f01cf6b9df421f5d1c3cb6f4f798c61da98d6 y
de78a933b4833e58fc0818028dcd36708d969600.

Horizonte 10.000 ms. Duraciones constantes de 505/272 ms redondeadas como
parámetros ilustrativos inspirados en las medianas de Exp.043, no muestreo
de trazas empíricas. Última condición: duración 2000 ms en índices múltiplos
de 7, 272 ms en los demás. El umbral 1000 ms no está validado. La cadencia
ofrecida no representa la política de créditos de la CLI ni el FPS físico.

| Caso | Política | Ofrecidos | Completados | Rechazados | Sustituidos | En vuelo / pendientes | Edad media conocida (ms) | Fresco / antiguo / desconocido (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 FPS, 505 ms | las tres | 10 | 10 | 0 | 0 | 0 / 0 | 991,836 | 4950 / 4545 / 505 |
| 5 FPS, 505 ms | no_pending | 50 | 16 | 33 | 0 | 1 / 0 | 802,263 | 7920 / 1575 / 505 |
| | keep_first | 50 | 19 | 29 | 0 | 1 / 1 | 1130,752 | 2250 / 7245 / 505 |
| | keep_latest | 50 | 19 | 0 | 29 | 1 / 1 | 847,761 | 7650 / 1845 / 505 |
| 5 FPS, 272 ms | no_pending | 50 | 25 | 25 | 0 | 0 / 0 | 470,211 | 9728 / 0 / 272 |
| | keep_first | 50 | 36 | 12 | 0 | 1 / 1 | 573,171 | 9728 / 0 / 272 |
| | keep_latest | 50 | 36 | 0 | 12 | 1 / 1 | 506,066 | 9728 / 0 / 272 |
| 5 FPS, bloqueos | no_pending | 50 | 9 | 40 | 0 | 1 / 0 | 1244,800 | 3384 / 4616 / 2000 |
| | keep_first | 50 | 17 | 32 | 0 | 1 / 0 | 1360,800 | 3456 / 4544 / 2000 |
| | keep_latest | 50 | 12 | 0 | 36 | 1 / 1 | 1269,600 | 3336 / 4664 / 2000 |

En servicio constante de 505 ms, reemplazar el pendiente reduce 25,03%
la edad condicional frente a conservar el primero, sin aumentar
completados. Sin pendiente, se completan menos trabajos y la edad media
es menor en ese caso. Con servicio variable, reemplazar completa 12
frente a 17: no hay dominancia general en throughput ni en tiempo fresco.
La conservación de resultados de este modelo no equivale a recall.
No hay mediciones de CPU, energía, RSS, latencia real ni cámara.

## Referencias y siguiente paso

- Yates et al., *Age of Information: An Introduction and Survey*, IEEE
  JSAC, 2021 ([preprint](https://arxiv.org/abs/2007.08564)): edad de la
  información y control de congestión, distinguir latencia por trabajo
  de edad del último resultado.
- Costa, Codreanu y Ephremides, *On the Age of Information in Status
  Update Systems With Packet Management*, IEEE TIT 2016
  ([preprint](https://arxiv.org/abs/1506.08637)): políticas de descarte
  y sustitución. Sus supuestos estocásticos no se trasladan aquí.
- [GStreamer appsink](https://gstreamer.freedesktop.org/documentation/app/appsink.html)
  y [queue](https://gstreamer.freedesktop.org/documentation/coreelements/queue.html):
  límites de cola y estrategias de pérdida frente a bloqueo. Su código
  oficial se distribuye bajo LGPL según
  [licencias](https://gstreamer.freedesktop.org/documentation/frequently-asked-questions/licensing.html).
  No se copia ni incorpora código externo; no se añade dependencia.

Siguiente: acordar propuesta versionada y presupuestos con Miguel antes
de cualquier implementación asíncrona; retest físico 1/2 hilos cuando
esté autorizado, contención, edad, cadencia de presentación, expiración,
cancelación/reinicio y pruebas de omisiones. Comparar calidad con corpus
independiente. Sin nuevo criterio del MVP: 7/25, 28%.
