# Asociación temporal de primer plano — laboratorio virtual

R2 optativo, no productor físico. Ejecutar `python -m tools.virtual_tracking`.
La comparación reutiliza los 48 clips correlacionados de #425 y su evaluador
temporal, sin alterar el comportamiento de `python -m tools.virtual_background`.

El proveedor recibe solo referencia BGR vacía y fotogramas consecutivos.
Conserva una imagen gris previa, el centro y el tamaño de la caja observada.
Inicializa únicamente con un componente. Después admite un único componente
a distancia euclídea <=12 px del anterior, con variación de anchura/altura
<=2 px entre observaciones. Si existen distractores, exige además flujo LK
directo/inverso (ciclo <=1,5 px), textura mínima 0,0001 y distancia <=2 px
entre predicción y centro de la caja observada. Más de 64 componentes,
ambigüedad, registro inválido, ausencia y fallo de flujo cierran la cadena;
no hay reinicialización implícita. No se reconstruyen píxeles ni extremos:
la salida contiene exclusivamente la máscara del componente seleccionado.

Las magnitudes son hipótesis exploratorias del fixture, no cotas acreditadas
para vídeo real. El consumidor sigue imponiendo PTS, geometría, dimensión
externa y continuidad condicionada. La prueba de comparación exige mantener
los resultados sin distractores, reducir omisiones con distractores separados
y no producir pasos extra ni decisiones erróneas. La oclusión completa
continúa como abstención. Un lookalike que sustituya al objeto dentro de la
ventana, una oclusión parcial, una unión de componentes o la compresión pueden
invalidar hipótesis; no se certifica identidad, ni soporte físico, ni uso
sobre medios reales. La comparación informa CPU acumulada; los bytes de
referencia no son RSS, ni coste total. No se cargan pesos ni se mide GPU.
T02, #387, TEST, V4 y M2 permanecen sin cambios.

Siguiente: contraste de máscaras y extremos en MJPG/mp4v/VP80/FFV1,
controles de unión y oclusión parcial, asociación por plantilla y detector
neuronal local bajo condiciones idénticas. No extrapolar el error de medio
píxel a un códec con pérdida sin evidencia independiente.
