# Cruce con veto visual por botella

Laboratorio local aislado. `OfflineMultiVisual` recibe un cuadro gris uint8
ya decodificado, de una a ocho botellas iniciales y un rectángulo de textura
interior por botella, sin solapes entre anclas. El origen debe tener índice
y PTS cero. Los cuadros siguientes usan el mismo reloj y cuadrícula.
El llamador controla permisos, retirada y cierre en finally.

Cada update comparte el cuadro y un lote de detecciones. Cada BottleTracker
conserva su propia copia previa y sus plantillas. El coste del flujo y las
búsquedas crece por ancla. No se realiza inferencia ni conversión de color.
Con ocho anclas y 921600 píxeles, las copias previas suman como máximo
7372800 bytes, sin contar temporales, plantillas ni memoria de OpenCV.

Solo el flujo completo dentro de la propuesta puede dejar pasar un
GeometrySupport externo. OfflineMultiCrossing comprueba la coincidencia del
enlace, la continuidad declarada y el cruce observado. Ninguna caja ni
textura genera geometría. La evidencia externa debe ser independiente y
válida para la cámara y la región. El módulo no certifica esos requisitos.

- evidence contiene la observación visual por semilla. last_full guarda la
  última ancla inicial o de flujo completo dentro del enlace, incluso sin
  geometría. No prueba continuidad física.
- partial_only conserva solo la región visible estimada. Una región parcial,
  una recuperación o un cuadro sin píxeles interrumpen la evidencia temporal.
  Pueden iniciarse observaciones posteriores, sin completar el intervalo roto.
- La pérdida de asociación cierra el tracker visual correspondiente. Los
  cortes de escena y de reloj terminan todas las asociaciones. Una entrada
  inválida cierra la composición. No hay evento en el cierre.
- El estado temporal distingue la ausencia de soporte admitido del motivo
  visual disponible en evidence. Una textura similar o el movimiento de la
  cámara pueden engañar al flujo. No se infiere identidad, contacto ni oclusión.

Prueba generada con dos texturas y cotas externas fabricadas:
`python -m pytest -q tests/test_offline_multi_visual.py`.
No activa el veto cinemático, Studio, runtime, TEST ni modifica criterios.
