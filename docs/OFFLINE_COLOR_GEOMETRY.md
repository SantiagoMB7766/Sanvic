# Proyección de color offline — preparación de la demo #48

Candidato aislado, 11/12/2026. **No es un productor físico**: proyecta una hipótesis de componente cromático sobre la normal horizontal fija del plano de imagen. No acredita que la región sea toda la botella, contacto, ocupación de mesa, identidad, continuidad física o evento. No usa predicciones de clase, anotaciones de referencia ni fixture; no se conecta a #230/#231. La preparación es de desarrollo, no un test independiente ni un algoritmo general de segmentación.

## Contrato interno experimental

`project_color` recibe un frame BGR uint8 de hasta 2.764.800 B y parámetros explícitos. Convierte a HSV, delimita una banda de tono sin wrap, usa umbrales de saturación/valor y componentes 8-conexos; conserva solo una región elegible por área. Dos componentes, área excesiva, borde o ausencia llevan a bounds ausentes. Ignorar componentes pequeños no prueba ausencia. Dos objetos unidos por píxeles pueden confundirse; sombras, reflejos, iluminación, oclusión o movimiento de cámara pueden alterar la máscara. El caller no debe certificar ocupación con esta salida. Las extensiones horizontales son [x,x+w), se expanden con padding explícito y se normalizan mediante (x-boundary_x)/scale_px. El padding no es intervalo de confianza ni cota del error calibrada. No se retienen imágenes entre llamadas. La conversión, máscara, etiquetas, stats y temporales nativos dependen del tamaño de frame; no se afirma RSS acotado solo a los bytes del frame.

## Diagnóstico privado de desarrollo

Clip autorizado de 33 frames consecutivos ya aceptado condicionalmente para #48. Se verificaron CRC de ambos expedientes recuperados, hash del derivado frente a su expediente local y correspondencia temporal. El expediente de referencia histórica contiene anclas de otra evaluación y el derivado carece de confirmación independiente de apoyo. No reutilizar estas referencias como predicciones ni como evidencia física.

Perfil fijado antes de las tres pasadas completas tras inspección de muestras del mismo clip: hue [90,135], saturación >=80, valor >=40 (OpenCV HSV); área 300..50000 píxeles, padding 2 px; normal horizontal, centro de franja roja del cuarto inferior del primer frame (columnas con >=80 % píxeles rojos, H<=10 o H>=170, S>=100,V>=60, banda contigua). Escala max(x, ancho-x), margen descriptivo .08. No publicar la posición exacta ni el vídeo. No se ajustó el perfil tras las pasadas; se había visto el clip, por lo que no se trata de validación ciega. Mantener `contact_verified` y continuidad física desconocidos en toda la sesión.

CPython 3.13, OpenCV 4.13.0, NumPy 2.3.5, Linux x86_64, un hilo solicitado a OpenCV, OpenCL off, 3 procesos aislados, decode CAP_FFMPEG; los 33 PTS por pasada coincidieron con el mapeo relativo del expediente privado. 33/33 hipótesis de color por pasada, 10 positivo, 5 proyecciones que incluyen 0, 14 negativo y 4 zona de margen; no se emitieron eventos físicos ni se ejecutó el productor completo. Cobertura de hipótesis no significa cobertura física. La franja es una referencia de imagen, no una calibración de superficie.

| Medida | Pasada 1 | Pasada 2 | Pasada 3 |
|---|---:|---:|---:|
| Mediana de proyección (ms) | 5.006 | 5.429 | 5.019 |
| p95 de proyección (ms, rango más cercano) | 6.170 | 7.451 | 7.206 |
| CPU del proceso durante captura+proyección+cierre (ms) | 607.727 | 609.550 | 567.660 |
| Tiempo de pared de la misma ventana (ms) | 247.501 | 229.517 | 212.838 |
| Pico RSS del proceso completo (MiB) | 135.730 | 135.719 | 135.727 |
| release captura (ms) | .893 | 1.324 | .867 |

No se mide host objetivo, latencia de alertas, coste del productor completo, energía ni precisión. CPU puede superar pared por hilos nativos. No hay evento positivo acreditado; ausencia de productor ejecutado no significa falso negativo del producto. No trasladar estas cifras al presupuesto operativo.

19 pruebas focales sintéticas aprobadas y compileall en entorno local sin lock oficial ni checkout completo; DNS directo GitHub no disponible. Código y tests publicados solo si los blobs coinciden con los archivos ejecutados. Suite integral, Ruff y auditoría quedan a CI. Sin cambios de contrato, criterios, dependencias, defaults o runtime.

Siguiente: confirmación humana de apoyo durante el cruce, referencia independiente de geometría/ocupación/contacto y continuidad, congelación del plano físico y cotejo R3 antes de usar cualquier hipótesis en un productor. No solicitar nuevas grabaciones por defecto. Mantener abstención.
