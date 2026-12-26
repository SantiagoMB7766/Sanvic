# Propuestas en imágenes grandes: presupuesto y solapes

`tools.detection_tiles` permite preparar un experimento de laboratorio
antes de ver las imágenes o las referencias. Calcula qué recortes caben en
un presupuesto y combina detecciones locales ya disponibles. No abre
archivos, ejecuta modelos ni activa opciones del motor.

## Plan previo

```python
from tools.detection_tiles import TilePlan

plan = TilePlan(frame_size=(3840, 2160), object_size=(192, 64), max_tiles=6)
assert len(plan.tiles) == 6
assert plan.tiles[0].side == 1408
```

Los tamaños son `(alto, ancho)` en píxeles **del cuadro de entrada**.
En el ejemplo, cualquier rectángulo interior de hasta 192 px de alto y
64 px de ancho cabe entero en al menos un recorte. Una botella de 192 px
pasaría a medir aproximadamente 57 px en un lienzo cuadrado de 416,
frente a 21 px al adaptar el cuadro completo. Esta proyección no garantiza
que el modelo la detecte. Un objeto mayor puede quedar cortado en todos los
recortes. Las referencias y el cómputo de omisiones siguen abarcando el
cuadro completo.

`Tile(x, y, side)` representa `frame[y:y+side, x:x+side]`. El orden
es por filas y, en cada fila, de izquierda a derecha. No hay relleno.
Ambas dimensiones deben estar entre 1 y 8192; el presupuesto es de 1
a 128 recortes. Se elige el menor lado posible en una cuadrícula
cartesiana de cuadrados iguales. Si queda presupuesto libre, no se añaden
duplicados. La planificación falla si no existe solución. Contar aparte
cualquier llamada sobre el cuadro completo.

En un eje de longitud `D`, para lado `S` y extensión máxima `E`, los
orígenes extremos deben ser `0` y `D-S`. Cada recorte admite una caja
de ancho `E` cuyo inicio esté entre el origen del recorte y `origen+S-E`.
Para cubrir posiciones continuas, dos orígenes consecutivos deben distar
como máximo `S-E`. Si `D=S` basta uno. Si `D>S` se necesita `S>E` y el
mínimo es `1 + ceil((D-S)/(S-E))`. Repartiendo la distancia total en
pasos enteros que difieren a lo sumo en un píxel se alcanza ese mínimo.
El producto de los mínimos por eje no aumenta al crecer el lado. Esto
permite buscar el primer lado admisible por bisección.

## Fusión

```python
from sanvic.detection import Detection
from tools.detection_tiles import fuse_tiles

# Simulación: el detector solo produjo propuestas en el último recorte.
proposal = Detection(39, "bottle", 0.8, (1100, 900, 1140, 1040))
outputs = tuple((tile, (proposal,) if tile == plan.tiles[-1] else ())
                for tile in plan.tiles)
result = fuse_tiles(plan, outputs, center_only=True, nms_iou=0.5, limit=50)
assert result[0].box_xyxy == (1852, 3332, 1892, 3472)
```

Pasar una tupla por recorte **en el orden del plan**, con detecciones COCO
en píxeles locales `xyxy`, deshecho cualquier reescalado o relleno del
adaptador. Una salida vacía `()` significa que la llamada se completó sin
detecciones. Ante una llamada fallida o ausente, detener la fusión. El
programa comprueba coordenadas, orden y dimensiones. La vinculación de
cada salida a sus píxeles, versión, ejecución y permisos se verifica aparte.

- `center_only=False`: considerar todas las propuestas.
- `center_only=True`: conservar una propuesta solo si procede del recorte
  con centro más cercano al centro de **esa propuesta**. Los empates se
  asignan a la derecha y hacia abajo. Para una misma caja de tamaño
  cubierto, ese recorte la contiene: en cada eje minimizar la distancia
  al centro del recorte maximiza el margen disponible. Una predicción
  cortada puede cambiar de centro. Puede persistir un duplicado o perderse
  la única propuesta disponible.

Se aceptan como máximo 50 detecciones por recorte, 6400 en total. Se
mantiene la puntuación local. La ordenación global es descendente, con
empate por orden de recorte y luego de salida. Se aplica la misma supresión
por clase del detector (`IoU > nms_iou`, umbral en `(0, 1]`) y un tope
global de 1 a 50. Una caja degenerada al trasladar sus coordenadas a
binary64 detiene el experimento. No se corrigen las cajas fuera del recorte.

## Límites de uso

Exigir autorización de los originales y derivados para cada finalidad y
modelo. Predeclarar dimensiones, presupuesto, política de centro, umbrales
y orden. Conservar grupo, identidad, cobertura, fallos y coste por cuadro
original. No contar recortes como muestras independientes ni usar sus
predicciones como referencias. La salida de esta utilidad no es un export
del adaptador de cuadro completo. No introducirla en el circuito de
[entrega focal](BOTTLE_HANDOFF.md) como tal. La validación independiente,
el uso operativo y cualquier cambio de contrato siguen fuera de alcance.

Pruebas fabricadas: `python -m pytest -q tests/test_detection_tiles.py`.
