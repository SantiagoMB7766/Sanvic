# Huella, continuidad y evaluación de cruces

12/12/2026 · #48 y #52 · laboratorio de Santiago · base a4c278f

## Qué entra y qué sale

`ContactProvider` implementa la llamada que ya acepta
`evaluate_physical_pipeline`. Se crea uno por sesión y con la misma
PlaneProjection que el consumidor. Recibe una vista BGR de solo lectura y
pide a una función externa una predicción de contacto de esa observación.
Devuelve las dos regiones de PlaneEvidence o se abstiene. No conserva
fotogramas ni máscaras. El predictor tampoco debe conservarlos.

La máscara uint8 tiene la forma del plano de imagen. Cada valor no nulo
marca un centro (columna, fila) en coordenadas de la calibración. Se exige
una sola componente de ocho vecinos, sin recorte. Una isla dentro de un
hueco también genera ambigüedad. La huella física debe ser conexa.
El llamante debe justificar por separado el apoyo, la correspondencia
física de la máscara y la continuidad. Las tres afirmaciones son falsas
por defecto. El programa comprueba su presencia, no su veracidad.

Ni HSV, ni una caja YOLOX, ni el diámetro de Bottle acreditan la huella.
Se necesita una predicción independiente con error de localización
acotado en ambos sentidos. No usar la referencia de evaluación para
obtener esa predicción. El único predictor incluido en los tests lee
matrices binarias generadas. No se ha habilitado detección física real,
entrega de eventos ni otra escena.

## Cómo se acotan los extremos

Sean S los centros de máscara y H la huella verdadera en el plano de
imagen. Se presupone una [distancia de Hausdorff](https://www.cs.cornell.edu/~dph/hausdorff/hausdorff.html)
en norma infinita ≤ r píxeles. Es decir, cada punto de H está a distancia
≤ r de algún punto de S y viceversa. Incluir en r la discretización, el
espesor y cualquier error de localización aplicable. Usar un entero
conservador entre 0 y 32. Fuera de ese presupuesto, abstenerse.

Se calcula la envolvente convexa del contorno externo y se expande
mediante suma de Minkowski con el cuadrado de radio r. Los vértices de
la envolvente de S bastan porque la suma de dos polígonos convexos es la
envolvente de las sumas de sus vértices. Este polígono contiene H, pero
puede contener regiones vacías. No se declara contacto por pertenecer a él.

Sea F=N/Q la proyección nominal, Q positivo y E la cota uniforme en mm
de la calibración vigente. Se eligen dos centros testigo de S con valores
nominales mínimo y máximo. Para el primero se proyecta su cuadrado de
radio r. Su extremo superior U ya incluye E. Como ese cuadrado contiene
un punto de H, el mínimo físico no supera U. Su localización debe cumplir
F ≤ U+E. El segundo E cubre el error en otra localización, potencialmente
de signo opuesto. Para el máximo se obtiene F ≥ L−E de forma simétrica.
Cada desigualdad es un semiplano al multiplicar por Q. Se recorta el
polígono por separado para cada extremo, con signos enteros, intersecciones
racionales y redondeo hacia fuera al devolver rectángulos.

La proyección existente rechaza regiones fuera de dominio, orden no
garantizado y contacto incierto. Una geometría oblicua o cóncava puede
aumentar las abstenciones por la envolvente o los rectángulos. La cota
de [#263](OFFLINE_PROJECTION_CERTIFICATE.md) sigue siendo de diagnóstico.

## Seguimiento

Para cada una de las cuatro coordenadas extremas de imagen, el intervalo
viable se actualiza con la intersección de la observación ±r y el intervalo
anterior ampliado en velocidad máxima por tiempo transcurrido. Se opera en
mil millonésimas de píxel con enteros. Una intersección vacía descarta la
trayectoria aunque cada pareja aislada sea compatible. La velocidad se
refiere a los extremos, no al centro. La rotación también puede moverlos.

La prueba es una condición necesaria. No certifica identidad, ni resuelve
sustituciones u oclusiones. Un hueco, fallo, falta de apoyo o evidencia
ambigua interrumpe el seguimiento hasta una sesión nueva. No se cambia el
umbral temporal del consumidor. Máximo 256 observaciones, 2.764.800 bytes
BGR y 4096 píxeles por eje en este proveedor. Estado temporal constante.
Con A píxeles, P puntos de contorno y V vértices, el trabajo es
O(A + P log P + V log V), con memoria temporal O(A+P+V), sin contar
el predictor y dependiendo del tamaño en bits de los números.

## Evaluación independiente

`assess_physical` recibe dos flujos separados y ordenados por sesión.
El primero contiene Trial sin predicciones ni cobertura, una ventana
predeclarada desde cero por sesión. El segundo contiene PhysicalRun con
sesión, agenda y decisión congeladas antes de consultar la referencia.
El llamante debe comprobar procedencia, agenda y separación de grupos.
No se infiere independencia de los identificadores.

Se conservan los positivos sin salida como omisiones y se distinguen
sesiones ausentes, incompletas y con abstenciones. Estas dos últimas
pueden coincidir. Cada par verificado incluye el último instante observado
en la convención discreta de [replay](OFFLINE_CROSSING_REPLAY.md), sin
extender hasta el fin de ventana. Una ventana ambigua conserva las emisiones
para contar infracciones y recibe cobertura conocida cero. Se reutilizan
evaluate_windows y los soportes compatibles con group_sensitivity.
La demora se refiere al tiempo de vídeo, no al tiempo de notificación.
Es un diagnóstico para una sola oportunidad por sesión. No altera T01.

## Pruebas y coste

```bash
python -m pytest -q tests/test_offline_contact_provider.py tests/test_offline_physical_trial.py
```

85 pruebas nuevas. En 32 máscaras y tres radios se enumeran puntos de
cada cuadrado a paso de medio píxel, sin utilizar la envolvente para
decidir qué extremos deben quedar contenidos. Se ejercitan movimientos
en ambos sentidos, cambio de un píxel entre contacto y duda, error tardío,
huecos, perfiles inválidos, abstenciones, omisiones y falsos avisos.
Otros 1000 polígonos generados con semilla 52 dieron regiones idénticas
al construir la envolvente con todos los píxeles positivos.

CPU en µs por máscara, Linux x86_64, Python 3.12.16, NumPy 2.5.5,
OpenCV 4.14, un hilo y OpenCL desactivado. Mismo algoritmo y entradas.
La referencia sustituye la extracción de contorno por findNonZero de
la región y traslada las coordenadas antes de construir la envolvente.
Mediana de nueve bloques alternos de diez llamadas tras calentamiento.
El coste incluye validación geométrica, componentes, envolventes y recorte.
No mide inferencia ni el productor completo.

| Máscara | Píxeles positivos | Todos los puntos | Contorno | Reducción |
|---|---:|---:|---:|---:|
| Rectángulo | 14000 | 1528,0 | 210,1 | 86,25 % |
| Elipse | 11217 | 1024,4 | 281,2 | 72,55 % |
| Paralelogramo | 22876 | 1858,3 | 232,8 | 87,47 % |
| Elipse grande | 228324 | 18792,3 | 819,7 | 95,64 % |
| Trazo fino | 1465 | 351,6 | 291,5 | 17,10 % |

Reproducción con máscaras 700×720 de fondo cero y primer plano 255,
radio 1, dominio (0,0,719,699), coeficientes (1,−0.2,−330,1/8192,−1/16384,1)
y E=0.25. Rectángulo filas [250,450), columnas [325,395). Elipses rellenas
centradas en (360,350) con semiejes (35,100) a 0° y (245,296) a 24°.
Paralelogramo (300,220),(375,220),(435,520),(360,520). Trazo de (290,100)
a (450,600), grosor 2. Extremos observados de la variante de contorno
respectivamente 146–2262, 270–305, 207–462, 789–882 y 277–576 µs.
Hay variabilidad y la reducción no es universal. No se ha ensayado en el
Aorus ni medido precisión física. No repetir #241 o #254.
