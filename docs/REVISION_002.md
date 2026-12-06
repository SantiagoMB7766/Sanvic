# Revisión transversal 002 — errores y trabajo evitable

7 de diciembre de 2026. Base: `ca71b8920d6501065c0af15995ca15bfda015ea4`. Se revisaron los 18 módulos de `sanvic/`, las pruebas y las rutas de fuentes, procesamiento, red, evaluación y publicación. La entrega corrige los casos reproducidos siguientes; no añade un modelo ni cambia cadencia, umbrales o anotaciones históricas.

## Errores reproducidos

| Caso | Antes | Corrección |
| --- | --- | --- |
| Duración inválida, archivo inexistente o escena de objetos mayor de 120 s con `--model` | El modelo podía cargarse antes del rechazo. Una duración sintética enorme podía causar OverflowError. | Prevalidación sin abrir captura ni dibujar; se repite al abrir por si cambia el archivo. Errores numéricos explícitos. |
| Carpeta de export inexistente/no escribible | El fallo se descubría después del parser neuronal. | Temporal reservado antes de cargar la red; el fallo posterior del modelo elimina los temporales. |
| `destroyAllWindows` falla | Se podía omitir la limpieza de tracemalloc y sustituir un error anterior. | Limpieza en finally independiente; se conserva el error de procesamiento. Sin fallo anterior, el de cierre aborta publicación. Se conserva un perfil del llamante, incluso al fallar. |
| Destino es un enlace simbólico colgante | La comprobación de existencia lo ignoraba; se trabajaba hasta el fallo de publicación. | Rechazo previo, conservando el enlace y su destino. No se debilita la protección ante carreras. |
| Metadata del export no es un objeto JSON o crea claves duplicadas al serializar | El escritor podía producir un manifest que su lector rechazaba. | Validación antes de la primera escritura, incluida estructura anidada. Una vez por flujo. |
| Duración `nextafter(35/25, +inf)` a 25 FPS | El producto redondea a 35; se omitía el índice 35, cuyo timestamp sí es menor que la duración. | Techo racional exacto del producto como límite del bucle; cada timestamp flotante sigue comprobando el final exclusivo. Devuelve 36 frames. |

La regla del techo se obtiene con `seconds.as_integer_ratio()`: para duración n/d y frecuencia entera f, `(n*f + d - 1) // d`. Evita redondear el producto antes del techo. Los tests comprueban duraciones inmediatamente anteriores, iguales y posteriores a un timestamp a 3/7/25/30/60 FPS, además de las tres fuentes sintéticas de la CLI. Los corpus de 2/12 s anteriores conservan sus frames.

Los generadores rechazan duración/FPS inválidos antes de crear imágenes. El preflight de un archivo solo comprueba que existe; no garantiza que el decodificador vaya a abrirlo ni evita que cambie después. Captura y parser conservan sus errores propios. La limpieza de preview se probó con fallos simulados, no con todos los drivers de Windows. La publicación mantiene las limitaciones de REVISION_001: enlaces duros y ausencia de transacción entre varios destinos ante fallos de E/S.

## Evaluación sin un lado del emparejamiento

Cuando una clase no tiene predicciones admitidas o referencias, TP es cero por definición. Se calculan FN/FP directamente tras validar y filtrar los objetos; se evita crear listas de adyacencia y buscar caminos aumentantes inútiles. Los frames omitidos siguen evaluándose. Si ambos lados tienen cajas, se conserva exactamente el mismo IoU, orden de aristas y matching de cardinalidad máxima. `evaluation.py`, incluido su algoritmo compartido, permanece idéntico al de la base.

Comparación del `ObjectEvaluator.update` de la base y el candidato en el mismo intérprete Python 3.12.16/Linux x86_64. Se cargaron por separado los módulos base y su helper de matching, compartiendo las clases de entrada cuyo contrato no cambia. Siete repeticiones por versión, orden alternado, una actualización de calentamiento por caso/versión y GC antes de cada medición. Entradas, construcción de evaluadores, GC y resúmenes fuera del cronómetro. OpenCV un hilo/OpenCL desactivado; OPENBLAS_NUM_THREADS, OMP_NUM_THREADS y MKL_NUM_THREADS a 1 desde el arranque. Sin otra batería de CPU simultánea; no se controla toda la carga del host.

| Entrada artificial | Updates por ensayo | CPU base mediana [mín, máx] ms | CPU nueva mediana [mín, máx] ms | Pico Python base/nuevo bytes |
| --- | --- | --- | --- | --- |
| 500 referencias, sin predicciones | 1000 | 281.036 [275.738, 290.661] | 56.241 [54.747, 65.353] | 13888 / 7752 |
| 500 referencias, 500 predicciones bajo umbral | 1000 | 321.427 [315.035, 324.774] | 93.508 [90.426, 96.736] | 13888 / 7752 |
| Solo 500 predicciones | 1000 | 70.313 [69.164, 71.090] | 69.453 [68.224, 70.317] | 7992 / 7808 |
| Frame vacío | 1000 | 0.789 [0.762, 0.926] | 0.891 [0.808, 0.994] | 744 / 744 |
| 128 × 128 sin IoU elegible | 3 | 39.202 [38.262, 39.605] | 38.824 [37.837, 43.592] | 14040 / 14040 |
| 128 × 128 matching disperso | 3 | 39.566 [38.565, 40.500] | 39.693 [39.251, 40.881] | 29192 / 29192 |
| 128 × 128 todos contra todos | 3 | 54.504 [53.631, 55.710] | 54.785 [53.717, 56.678] | 189792 / 189792 |

Sin predicciones, CPU mediana aproximadamente 80 % menor; con todas bajo umbral, 71 % menor. En esos casos el pico Python de tres updates separados baja aproximadamente 44 %. Los demás casos no muestran una mejora clara: el vacío sube 0.102 ms por 1000 updates y el denso 0.281 ms por tres, con rangos solapados. No se ocultan esos resultados ni se afirma una mejora uniforme. Todos los resúmenes completos coincidieron en las catorce pasadas de cada caso. Datos individuales, tiempos de pared, parámetros y hashes de módulos en [006-review-cost.json](experiments/006-review-cost.json).

La memoria se midió en pasadas separadas con tracemalloc, tres updates por versión/caso. No mide RSS ni el modelo. Son estadísticas descriptivas de entradas construidas; no intervalos de confianza, energía o velocidad global de Sanvic. No cambia la precisión del detector ni hace más observaciones.

Para reproducir entradas: en los casos de 500 cajas, i=0..499, clase i%8, j=i%128, x=(j%16)/40, y=(j//16)/10, caja (x,y,x+.01,y+.02). Predicciones con score .1 para filtradas y .9 para solo predicciones; umbral .4 e IoU .5. En los casos de 128 cajas se usa j=0..127 y clase 0: mismas cajas para matching disperso, predicciones desplazadas +.6 en x para disjunto, y 128 copias de (0,0,1,1) por lado para denso. El vacío usa ambas listas vacías. Estado nuevo por ensayo, sin imágenes y con resúmenes fuera del tiempo.

## Validación y continuidad

- 549 pruebas locales aprobadas con pesos aprobados explícitos: 59 casos nuevos sobre los 490 de la base. Se conservan oráculos racionales de IoU, matching exhaustivo, cobertura y límites de memoria.
- CLI sintética de 12 s y smoke benchmark aislado de 1 s/una repetición aprobados. Ese smoke no se usa como estimación de rendimiento.
- Modelo real: export de escena breve a 5 FPS idéntico al del experimento 005, con ocho inferencias en [0,13,18,24,30,36,42,48]. Escena desplazada con ráfaga: idénticas tres inferencias [0,5,30], incluidas las cajas y scores.
- Ruff E9/F y auditoría estricta de todas las distribuciones instaladas aprobados. Sin dependencias nuevas ni pesos descargados. CI obligatorio requerido antes de fusionar.

El siguiente entregable sigue siendo el barrido de fases/duraciones/fondo cambiante: admisión sin red primero, subconjunto neuronal después y métricas de presencia/latencia separadas del recall por frame. No se modifican los ensayos históricos ni se presenta esta revisión como validación en comercios, energía/RSS o hardware del usuario.
