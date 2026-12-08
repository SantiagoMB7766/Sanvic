# Experimento 016 — ranking de candidatos YOLOX
Base b6601623dd6c8c612aca37b32e9d04bf6bbcd515; issue #90. El bloque de ranking antiguo calcula argmax de 80 clases para todas las 8400 filas, aun cuando objectness no puede superar el umbral. La variante conserva la validación completa de todos los tensores y el producto en el mismo dtype, el criterio inclusivo y el orden estable. Si menos de la mitad de filas son elegibles, evalúa solo ellas; en caso denso conserva el camino completo. La geometría sigue indexada por las filas originales, las etiquetas y scores acompañan el mismo filtro de área y NMS. No cambia umbrales, modelos ni contratos.

## Ensayo aislado
Linux x86_64, Intel Xeon Platinum 8573C (5 CPU visibles), Python 3.13.5 y NumPy 2.3.5 disponibles en el contenedor (no el lock). DNS bloqueó checkout e instalación; se extrajeron manualmente las operaciones exactas de ranking de la base y de la propuesta, sin importar Sanvic completo. Semilla 90, tensor float32 8400x85, objectness 0.1/0.9, umbral 0.4, top-k 300. Nueve pares alternados de 30 llamadas, gc antes de cada bloque, mediana de CPU por llamada en microsegundos. Igualdad exacta de índices, clases y scores antes de medir. 72 casos focalizados también comprobaron float16/32/64, umbrales inclusivos, empates, vistas inversas, vacíos, frontera dispersa/densa y umbral diminuto.

| Filas elegibles | Base µs | Candidato µs |
|---:|---:|---:|
|0|933.12|30.01|
|50|934.97|42.04|
|840|971.23|182.04|
|2100|1114.67|517.80|
|4199|1225.78|1125.30|
|4200|1319.35|1331.59|
|8400|1671.48|1725.82|

Rangos min–max (base/candidato, µs): 0: 830.61–1236.21/23.99–38.38; 50: 873.30–1171.74/37.17–72.63; 840: 863.74–999.99/158.11–315.35; 2100: 1036.10–1333.27/470.04–553.00; 4199: 1136.90–1992.62/1003.49–1327.92; 4200: 1201.54–1438.16/1251.75–1984.22; 8400: 1488.68–1748.71/1684.33–1899.61.

Reproducir con `PYTHONPATH=. python docs/experiments/016-yolox-ranking.py` desde la rama, que usa la función de producción. La mejora observada es del ranking aislado, no incluye validación del tensor, geometría, NMS, forward ONNX ni captura. El caso denso cuesta aproximadamente 3.3% más en mediana; rangos se solapan. No se midió RSS ni energía; la selección dispersa crea una copia de filas, por lo que no se afirma reducción de RAM. Sin corpus autorizado no se acredita la frecuencia real de cada densidad ni precisión. Suite completa, Ruff, CLI, auditoría estricta y ONNX no ejecutados localmente; CI del candidato pendiente. Las pruebas publicadas incluyen equivalencia completa del decoder y rechazo de filas inválidas aun descartadas, además de la comparación focalizada; esas pruebas adicionales no se declaran ejecutadas localmente.
