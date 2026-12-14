# Orientación de presentación sin pérdida de píxeles

13/12/2026, #280. Utilidad interna R2 en
`sanvic.offline_video_orientation`; no conectada al importador o al modelo.
DEC-S-LONG-SESSION r2 y su implementación transversal siguen pendientes de
aceptación/cotejo con Miguel. No sustituye las validaciones de #288/#290.

## Qué acepta

`rotation_ccw(matrix, width, height)` comprueba la matriz DISPLAYMATRIX
completa de FFmpeg: nueve enteros en orden nativo, escala 16.16 en el
plano y 2.30 en la coordenada homogénea. Solo acepta rotaciones exactas
0°, −90°, 180° o 90° con escala unitaria, sin reflexión, sesgo ni perspectiva.
La traslación debe ser cero o el desplazamiento exacto que coloca el rectángulo
rotado en un lienzo positivo según las dimensiones de origen. Se rechazan
traslaciones arbitrarias, matrices aproximadas y tipos ambiguos.

PyAV 19.1.0 documenta `VideoFrame.rotation` como ángulo antihorario. No basta
ese escalar para validar toda la transformación: la fuente TRAIN contiene
una traslación horizontal de 2.160 unidades de borde de imagen, coherente
con su altura y con la rotación −90°. La guarda valida ambas propiedades.
El semigiro se devuelve canónicamente como 180°, equivalente a −180°.

`orient_bgr(frame, matrix)` requiere un ndarray H×W×3 uint8 contiguo en C,
con cada lado ≤3.840 y ≤8.294.400 píxeles. Devuelve una asignación propia,
contigua, con los mismos valores de cada píxel/canal, en orientación de
presentación. Para cuartos de vuelta intercambia ancho y alto. Identidad
también devuelve una copia. No modifica la entrada ni comparte su memoria.
No interpola, recorta, reescala, escribe archivos o cambia tiempos.

La matriz corresponde a las **dimensiones originales**. Normalizar antes
de cualquier reducción; no pasar sin más la matriz original a una imagen
ya reducida, pues su traslación dejaría de corresponder a ese lienzo. Cualquier
reducción posterior y su procedencia requieren validación separada. El
llamador conserva matriz, dimensiones y el mapa original de ticks/PTS.
La función no lee contenedores ni acredita consentimiento, continuidad,
independencia, cobertura temporal o identidad física.

## Evidencia

```bash
python -m pytest -q tests/test_offline_video_orientation.py
```

38 pruebas: 576 combinaciones de tamaños pequeños, ángulos y traslación
frente a un oráculo escalar que asigna cada coordenada de píxel; rondas de
cuatro giros y dos semigiros exactas; fuente inalterada, salida independiente
y contigua; rechazo de matrices, tipos, canales, tamaños y disposiciones
no admitidas. Sin pesos, medios privados ni descargas en las pruebas.

Cotejo privado adicional: primer cuadro TRAIN ya autorizado, matriz completa
obtenida por PyAV. FFmpeg 7.1.6 produjo controles con/sin autorrotación,
un cuadro gris cada uno; tras repetir el gris en los tres canales BGR, el
normalizador coincide **exactamente** con la autorrotación de FFmpeg en los
8.294.400 píxeles. Salida 2.160×3.840, cero diferencias. No se consultaron
imágenes ni predicciones TEST, no se creó vídeo derivado ni BGR en disco.
Esta prueba comprueba orientación, no calidad de acciones ni integridad
de un futuro vídeo reencodificado.

Coste aislado sobre ese mismo BGR 4K, Linux x86_64/Python 3.12.16,
OpenCV 4.14.0/NumPy 2.5.5, un hilo OpenCV y OpenCL desactivado. Siete
parejas, alternando el orden, después de preparar las entradas y comprobar
igualdad. Referencia NumPy: `np.ascontiguousarray(np.rot90(frame, k=-1))`.

| Operación | Pared mediana | CPU mediana | Rango de pared |
|---|---:|---:|---:|
| Normalizador con OpenCV | 10,966 ms | 10,927 ms | 8,665–13,678 ms |
| Vista rotada NumPy + copia contigua | 41,244 ms | 41,224 ms | 40,345–42,980 ms |

CPU mediana −73,49 % en esta operación y entrada. RSS máximo del proceso
completo del cotejo: 217.776.128 B, incluidos decodificador y controles;
no memoria exclusiva de una función ni diferencia de RSS entre variantes.
No extrapolar a inferencia, FPS globales, energía, Aorus ni calidad neuronal.
No se cambia un camino operativo existente: #290 continúa rechazando estas
fuentes hasta la adaptación R3 acordada.

## Integración pendiente

Miguel puede reutilizar la función al preparar el delta de #288/#290 tras
aceptar la misma revisión r2: validar la matriz completa contra la geometría
original, normalizar cada cuadro, preservar todos los índices/ticks/PTS y
cotejar el vídeo resultante y su mapa. La rotación no aporta continuidad
entre segmentos. Mantener el plan de 32 segmentos y exposición de costuras
de [la admisión técnica](ACTION_LONG_SESSIONS.md); no cambiar FPS, grupos,
particiones o referencias para hacer pasar el lote.

Santiago conserva la adjudicación/sello de referencias TEST antes de abrir
predicciones. Sin aceptación R3, entradas admitidas y referencias independientes
todavía no procede comparar precisión/recall/F1 de modelos ni entrenar con TEST.
