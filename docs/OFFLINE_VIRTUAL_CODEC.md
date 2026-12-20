# Propuestas visuales resistentes a compresión

Laboratorio R2 optativo, no productor físico. Ejecutar `python -m tools.virtual_codec --codec MJPG` (también FFV1, mp4v y VP80).

El proveedor usa luminancia, una marca de registro fija de la escena virtual,
correlación normalizada de una plantilla suavizada de 10x6 píxeles en una
ventana de ±3 píxeles, puntuación central >=0,85 y separación >=0,03
frente a todos los desplazamientos rivales. En la región inferior y>=103,
la mediana compensa iluminación aditiva de hasta 20 niveles; se rechaza
residuo absoluto medio >4 o media local 5x5 >12. La máscara superior se
obtiene con diferencia de luminancia absoluta >25. Son parámetros de
laboratorio exploratorios, no tolerancias externas de cámara. No se
corrige un desplazamiento: se abstiene. La textura de la marca debe tener
desviación típica >=5. El detector no reconoce cambios fuera de esas
regiones de forma universal.

El proveedor temporal de #426 reutiliza la selección de componente y
flujo LK sin cambiar el default. La comparación codifica la referencia
vacía por separado y ofrece idénticos BGR decodificados a ambos candidatos.
Evalúa después las máscaras frente al renderer, con IoU cero para objeto
omitido, errores de extremos solo para pares no vacíos, cobertura, pérdidas,
CPU, p95 de latencia por llamada y tamaño de referencia (no RSS). Los 48
clips por códec son correlacionados. No se calcula cruce físico ni se
transfiere una cota de medio píxel a máscaras comprimidas. La ausencia
terminal no es recuperación. Un códec puede producir diferencias incluso
sin desplazamiento; cambios locales, perspectiva y oclusión pueden
invalidar el modelo. Sin GPU, nuevos pesos, datos privados, TEST/V4/M2,
cambios de criterios ni integración de productor.

Contraste exploratorio previo en OpenCV 4.13/NumPy 2.3.5: rectángulos
generados (no los 48 clips de #426), 396 cuadros por códec y 72 controles
de desplazamiento horizontal de dos píxeles por códec. El prototipo de
segmentación admitió todos los cuadros y rechazó los 72 controles por
códec. IoU media FFV1 0,9917; MJPG 0,9361; mp4v 0,9508; VP80 0,9374.
No son métricas de seguimiento ni de cruce; se requiere el contraste
común del candidato exacto y los controles CI antes de integrar.
