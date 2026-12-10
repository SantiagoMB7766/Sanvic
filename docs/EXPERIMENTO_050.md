# Experimento 050 — asociación en material real y correlación centrada

Diagnóstico privado exploratorio, base `527b39265654b02474b5b3def4e1a78cd7c85904`. No corpus aprobado, prueba independiente ni decisión de despliegue. Los originales, nombres, rutas, hashes privados, imágenes, coordenadas, audio y predicciones individuales quedan fuera de Git. No seguimiento de personas, atribución de identidad, clasificación de conducta ni eventos. Material no conforme a las condiciones formales de adquisición, no admitir a validation/test.

## Método y decodificación

Cinco archivos adicionales al clip estático del experimento 049. FFprobe: 2.836 paquetes de vídeo y 2.836 PTS únicos no descartados; en cada una de las dos pasadas de los cinco clips, orden de PTS exacto respecto a showinfo de FFmpeg (misma base temporal), 2.836 frames decodificados por pasada. Separaciones 40–43,333 ms; no interpolación, audio excluido del pipeline. No inferir integridad universal por paridad PTS. Escala orientada 144 × 256 BGR y reducción INTER_AREA 72 × 128 del mismo frame, lectura secuencial sin conservar secuencias. Búferes de trabajo 110.592/27.648 bytes (−75% para el reducido, no RSS). Decodificación aún procesa el original.

Cuatro segmentos con semilla manual de parche de cuerpo del objeto (no caja completa ni referencia independiente); una semilla incluye parte de fondo por inclinación. Ventanas elegidas por inspección previa de muestras, no por predicciones; se excluye la oclusión ya presente al inicio y el resto de frames fuera de ventanas, sin negativos implícitos. Los cuatro segmentos contienen 1.063 frames, 4 semillas y 1.059 oportunidades posteriores por resolución; 1.773 frames fuera del ensayo algorítmico. Scene_valid=True solo hipótesis de laboratorio en ventanas; no certificación por frame. No recuperar tras pérdida ni convertir candidatos en continuidad positiva. Una pasada por variante; una sola secuencia por clip, grupo correlacionado conservador. No publicar ni abrir test.

Baseline: blob exacto `22f151d504213e075d5f01f480137fdfdb737273`, candidato `627b65443e6d0ceaf6b52e41095f77878dcd5074`. CPython 3.13.5, x86_64, NumPy 2.3.5, OpenCV 4.13.0, un hilo y OpenCL off; ObservationRef reconstruido, no checkout ni lock completo (DNS). SSD parámetros como exp049: radio 10/5, distinto 2/1, max_error .02, min_separation .005, min_texture .03, gap 100ms. Candidato con mismos parámetros espaciales y temporales, error de correlación (1−r)/2, max_error .10 y min_separation .04 predeclarados para este ensayo de desarrollo; no comparación de umbrales equivalentes ni calibración. Guarda adicional de textura de candidato. Correlación ideal invariante a ganancia positiva y offset, no a cambios geométricos. Cada variante usa las mismas ventanas y semillas.

## Resultados agregados (hipótesis, no aciertos)

| Variante / resolución | Candidatos aceptados / 1.059 oportunidades | Actualizaciones realmente llamadas | Pérdidas terminales |
| --- | ---: | ---: | --- |
| SSD 144 × 256 | 0 | 4 | 4 ambiguas |
| SSD 72 × 128 | 0 | 4 | 4 ambiguas |
| Correlación 144 × 256 | 134 | 138 | 1 ambigua, 3 apariencia |
| Correlación 72 × 128 | 106 | 110 | 1 ambigua, 2 apariencia, 1 textura |

Todas las sesiones iniciadas se pierden; ninguna mantiene toda su ventana. La nueva variante acepta hipótesis durante más tiempo en tres de cuatro segmentos (máximo 3,21 s tras semilla; una sesión sigue fallando en primera actualización), pero parte de ese tiempo corresponde a quietud inicial, no a desplazamiento confirmado. Ocho muestras de salida de mayor resolución inspeccionadas visualmente, sin referencias independientes densas, sin tasa de aciertos, falsos positivos o precisión. No medir latencia comparativa por sesión porque el SSD termina tras un único update; medianas candidato por sesión/resolución dependen de número de llamadas. Redimensionamiento mediano alrededor de 0,05 ms en ventanas. Sin RSS, energía, CPU de decodificación aislada o hardware objetivo. No adoptar candidato ni resolución reducida como punto operativo.

## Regresiones focales y decisión

35 pruebas locales aprobadas: 22 pruebas existentes transcritas, 12 nuevas de correlación y un cotejo separado de 120 secuencias pseudoaleatorias de SSD contra blob anterior (paridad exacta de referencias, cajas, motivos, error y separación). El archivo de pruebas existente local es una transcripción no byte idéntica al remoto; la CI debe ejecutar la suite oficial con el lock y archivo original preservado. Las pruebas nuevas cubren cuatro transformaciones afines de intensidad, ausencia, borde, competidor, orden/hueco, escena inválida y rechazo por textura. No afirmar suite completa, Ruff o auditoría local. Candidato opt-in, sin cambios de defaults, productor, contrato, API, identidad o cruce.

Siguiente: referencias privadas revisadas de parches/cajas y visibilidad, escenarios conformes e independientes, compensación geométrica acotada (escala/rotación) con control de distractores y coste; estudiar reacondicionamiento de observación únicamente tras nueva semilla verificada, nunca continuidad por relleno. No convertir nuevas aceptaciones en evidencia de identidad ni relajar guardas sin validación. T02/C03–C05/M01–M03/O01–O03 pendientes. No nuevos criterios del MVP.
