# Cruces con referencia fija del fondo

Laboratorio opcional sobre [OfflineMultiVisual](OFFLINE_MULTI_VISUAL.md).
Una cámara que se desplaza puede alterar la relación entre las cajas y
un límite trazado en la imagen. GuardedCrossing permite vetar la escena
aunque el llamador haya indicado scene_valid=True. Nunca permite levantar
un veto externo ni aporta geometría física.

## Uso

Usar las entradas de OfflineMultiVisual y añadir dos argumentos obligatorios.

- origins es una tupla de cuatro pares enteros (x, y), esquinas superiores
  izquierdas de parches de 16 por 16 píxeles. En orden superior izquierda,
  superior derecha, inferior izquierda e inferior derecha. Cada parche debe
  quedar en el tercio exterior correspondiente en ambos ejes, con seis
  píxeles libres hasta el borde. Elegir fondo estático, texturado y autorizado.
- background_limit_px fija el desplazamiento máximo euclídeo permitido,
  entre 0 y 3 píxeles, incluida la igualdad. No hay umbral de producto.

Cuadro gris uint8 de al menos 84 por 84, hasta 921600 píxeles y 4096 por
lado. No se decodifica de nuevo ni se llama al detector. Cada update
devuelve el diagnóstico background y la salida visual de la composición.
El llamador controla permisos y debe cerrar la sesión en finally.
[Ejemplo y pruebas](../tests/test_offline_guarded_crossing.py).

## Decisión por cuadro

Se compara siempre contra el primer cuadro. Por región se buscan 169
desplazamientos enteros dentro de ±6 píxeles. Correlación normalizada con
desviación típica mínima 8, pico mínimo 0,85 y ventaja mínima 0,08 sobre
la segunda posición. Las plantillas son fijas, sin aprendizaje durante la
sesión. Una detección de botella que toque el interior de cualquier área
de búsqueda de 28 por 28 invalida esa referencia, incluso si sobra en el lote.

Si el pico no llega a 1 − 10⁻¹² se estima el resto subpíxel por mínimos
cuadrados sobre el interior de 14 por 14. Se ajustan ganancia, nivel y
dos gradientes centrales. Un sistema mal condicionado, ganancia no positiva
o corrección de más de medio píxel por eje causa abstención. La decisión
entera también debe ser favorable. offsets conserva los picos enteros y
corner_shift_px corresponde al ajuste que determinó la decisión cuando
fue posible calcularlo.

Cuatro desplazamientos iguales definen una traslación. En otro caso se usa
fit_similarity con las cuatro parejas obligatorias y residuo máximo 0,75 px.
Se contrasta el límite en cada parche y en las cuatro esquinas transformadas,
para detectar también cambios de escala o rotación. Un fondo incoherente,
ambiguo, sin textura, un cuadro ausente o un veto externo interrumpen todas
las pistas. Se validan los vínculos incluso durante el corte. Las filas
posteriores indican previous_cut hasta nueva inicialización explícita.
Un error de entrada cierra la composición. La referencia se libera al cortar.

El veto es deliberadamente global. Una oclusión local del fondo puede
costar la sesión entera. Un movimiento subpíxel, paralaje, objetos de fondo
móviles o un patrón repetido fuera de la ventana pueden engañarlo. No se
compensa la imagen ni se certifica una cámara fija. Los umbrales son de
desarrollo, sin calibración ni acreditación T03, T04 o I02.

## Comprobaciones generadas

```sh
python -m pytest -q tests/test_offline_background_guard.py tests/test_offline_guarded_crossing.py
```

La cuadrícula de 169 traslaciones se contrasta con distancia entera al
origen. La prueba de integración desplaza únicamente cuatro texturas
mientras conserva el ancla y fabrica cotas externas. Comprueba paridad
sin movimiento y corte con deriva 1, 2, 0 px para un límite de 1 px.

En la revisión entera inicial de desarrollo con Xeon Platinum 8573C y NumPy 2.3.5,
medianas de diez series de 100 comprobaciones tras dos de calentamiento,
cuadro de 192 por 192 del test, sin seguimiento, inferencia ni lectura de vídeo:

| Entrada | Ventanas centradas | Producto con plantilla centrada |
|---|---:|---:|
| Fija | 1127 µs | 432 µs |
| Traslación 3 px | 1141 µs | 423 µs |
| Sin textura | 262 µs | 93 µs |

Se conserva el diagnóstico en 2500 comparaciones generadas con desplazamiento,
ruido y modificaciones locales (semilla 55031). No acredita igualdad numérica
universal en los umbrales. El coste temporal y la memoria auxiliar de la
comprobación se limitan a cuatro búsquedas de tamaño fijo.

La revisión entera aceptó desplazamientos horizontales de 1,25 px con
límite 1 en 75 de 75 fondos nítidos generados (interpolación lineal).
Al añadir el ajuste subpíxel se rechazaron los 75. Las pruebas de regresión
incluyen ±0,75 y ±1,25 px sobre ambos ejes. Una media celda puede provocar
abstención aun dentro del límite. El desenfoque y el ruido restan cobertura.
Medianas finales para las tres entradas anteriores, en el mismo entorno:
438, 423 y 97 µs respectivamente. Son casos sin ajuste fraccional.
