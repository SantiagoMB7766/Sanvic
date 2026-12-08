# Experimento 035 — copia de identidad y validación del motor

Mantenimiento de la base consolidada, 8 de diciembre de 2026.
Cuando la imagen ya cabe en ambas dimensiones del presupuesto, resize
de identidad realiza una copia que no cambia los píxeles. El motor puede
usar la entrada prestada de solo lectura durante el procesamiento: cvtColor,
GaussianBlur e imencode producen sus propias salidas; el búfer guarda JPEG.
No se cambia el escalado de imágenes grandes ni se retiene el frame.

Las validaciones de tipos de tiempo/capacidad usan el predicado numérico
ya existente en cadencia. Rechazan booleanos, cadenas, valores no finitos
y enteros no representables como flotante con ValueError, antes de mutar
estado. No cambia contrato temporal de productor/backend.

Reproducir con el lock y `python docs/experiments/035-engine-copy.py`.
Siete repeticiones de 30 frames, orden alterno, un hilo, dos resoluciones
y misma semilla. La variante copia reproduce el antiguo resize de identidad
antes del motor actual; ambas incluyen JPEG, procesamiento y observaciones.
Se exige igualdad de estadísticas, resultados por frame y bytes JPEG
retenidos. Pruebas adicionales cubren entradas no contiguas.
La copia evitada no equivale a ahorro medido de RSS o energía; las
medidas de CPU se conservan en la PR. No extrapolar a frames grandes,
inferencia neuronal, webcams físicas o rendimiento comercial.
