# Fuente progresiva generada · #280

`python -m tools.generated_stream --frames 620` genera y consume localmente
cuadros BGR de la mesa existente. Ctrl+C interrumpe la espera y muestra
contadores. Presupuesto explícito de 1 a 4352 cuadros. No hay cola de
imágenes, vídeo intermedio, red, cámara física, pesos ni cambios en Studio.

`stream(count, consume, stop)` entrega un `Sample` por llamada. El consumidor
debe retornar y soltar la imagen. Si se bloquea, la fuente se ralentiza:
no puede interrumpir código arbitrario dentro del callback. Una excepción
propaga el fallo y se puede inspeccionar `stats=Stats()` suministrado por
el llamador. Para reintentar usar contadores nuevos; no hay continuación
implícita. El sondeo de dispositivos físicos requeriría su propio contrato
de pérdidas, reloj y permiso; no reutilizar la ralentización sintética.

El tiempo de contenido son ticks exactos de 40 ms, el de captura es monotónico
independiente. El mínimo entre entregas se mide desde la entrega anterior
incluso tras un bloqueo. Cada ciclo de 600 repite el dibujo, reinicia en
0/256/512 locales y mantiene el índice global. No unir trayectorias ni
ventanas entre bloques. Los ciclos no son sesiones independientes.

Ensayo M3, macOS, Python 3.12, una ejecución local de 620 sin inferencia,
callback que duerme 120 ms en el índice 255 y consulta `ru_maxrss` en
50/255/511/599/619. 620 entregados, cuatro segmentos iniciados, 26,735 s
de pared, 0,203 s de CPU de proceso; mínimo 40,029 ms, máximo 122,190 ms,
una llamada lenta. Máximo RSS acumulado 34 471 936 B en 50 y 34 488 320 B
en los cuatro cortes restantes. Sin afirmación estadística de estabilidad,
memoria instantánea, consumo neuronal ni latencia hasta pantalla.

## Banco de oclusión

`tools.mvp16_bench.hypotheses` aplica el [intervalo entero conjunto de
Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7732339677)
como oráculo de rechazo offline. Para `x0=v0=0`, dos pasos y `a=1`, el par
`(0,2)` pasa ambas cotas marginales pero `v=2` requiere `x=3`. Incluso
con una única copia plausible quedan ocultación y sustitución: asociación
sin decidir y nuevo bloque obligatorio. No hay umbrales físicos nuevos.

El banco incluye reposo y cruces con texturas distintas o idénticas. Las
pruebas de la vía simétrica usan coordenadas de la escena, no predicciones.
`reacquisition` sigue siendo el contraejemplo histórico por apariencia, **no**
una estrategia admitida. Informa cuadros con caja, sin caja, equivocados,
sin fila, calentamiento, ausencia, ambigüedad, puntuados y cierres espurios
por separado. `delay` es el primer solapamiento tras la ventana, no prueba
de identidad ni de pérdida anterior. No se repitió V4 ni el barrido de
programación dinámica. `python -m pytest -q tests/test_generated_stream.py`.
