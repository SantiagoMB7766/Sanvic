# Agrupación experimental de arcos basales

R2 offline, opt-in. Complementa `offline_base_rim` sin modificarlo ni
conectar una huella al productor físico. El resultado nunca selecciona un
anillo, ni siquiera si solo encuentra una hipótesis visual.

## Método y límites

- Canny y ROI explícita de hasta 256 × 256, con el perfil previo sin relajar.
- Grafo de píxeles: separar cadenas en uniones; suprimir diagonales redundantes
  cuando existe un paso ortogonal. No cerrar huecos ni inventar píxeles.
- Hasta 8192 píxeles de borde y 24 cadenas elegibles. Descartar cadenas de
  menos de 20 píxeles y dispersiones principales inferiores a 6 o 1 px.
  Son guardias experimentales, no tolerancias físicas.
- Hasta 300 semillas de una o dos cadenas, 64 muestras por cadena. Diseño
  cónico normalizado por RMS: exigir la segunda menor singular / mayor
  singular >= 0.005 (la menor puede ser nula en una cónica exacta).
  Semillas con 8/16 sectores como mínimo; la hipótesis final conserva 12/16.
- Asociar únicamente cadenas con >=90% de sus puntos originales dentro del
  residuo radial fijado, no solo muestras. Reajuste con el fitter de #356 y
  hasta 512 muestras. Verificar de nuevo cada cadena completa, la región y
  el acondicionamiento. Conservar conjuntos de asociación distintos, incluso
  cuando describan aproximadamente el mismo anillo. Hasta ocho candidatos;
  exceder un límite devuelve abstención explícita.
- El coste de las asociaciones está acotado por semillas por enlaces del
  grafo, y el espacio por ROI, grafo y candidatos. El contador de cadenas
  puede ser parcial si se agota el límite. No es un buscador exhaustivo
  de todas las cónicas posibles; puede omitir arcos cortos o semillas que
  necesitan más de dos fragmentos.

El acondicionamiento, residuo radial, sectores y pares de soporte por cadena
son diagnósticos visuales, no una cota certificada ni una probabilidad.
Los nominales 600×400, 135, 80 y 255 mm no se transfieren automáticamente
a píxeles ni sustituyen tolerancias, calibración o soporte independiente.
No llamar a PlaneProjection/FootprintEnvelope/PhysicalObservation con una
huella no corroborada ni modificar continuidad física durante huecos.

## Comprobaciones

`python -m pytest -q tests/test_offline_rim_fragments.py`

20 pruebas focales en Linux x86_64/Python 3.13.5/OpenCV 4.13.0/NumPy 2.3.5,
sobre el módulo anterior recuperado con blob exacto. Oráculos de centro y
ejes rasterizados, 2/4 fragmentos, soporte angular insuficiente, regla unida,
anillos concéntricos, traslación grande, degeneración y límites.

Dos imágenes DEV ya expuestas, originales cotejados con el informe anterior:
A0 sigue sin hipótesis (227 cadenas, 6 elegibles, 21 semillas); la fotografía
de base conserva dos asociaciones del anillo exterior, 13 y 15 sectores,
sin resolver su identidad física. El borde de A0 no está visible en todo
su contorno; la regla de la fotografía interrumpe o une anillos. No se
repiten los 614 cuadros, no hay evaluación TEST ni cierre T02.

En 30 pares alternados tras calentamiento, mismo host/entrada y un hilo
OpenCV, medianas baseline/nuevo: A0 3.840/10.356 ms; foto 12.296/28.737 ms.
Es un aumento de coste; no declarar ahorro, FPS de vídeo, RSS ni energía.
El informe y receta privados se conservan fuera de GitHub. Este entorno
no tiene checkout completo ni lock oficial; suite, CLI, Ruff y auditoría
integrales se dejan a los checks exigidos, sin afirmar su aprobación.

## Optimización exacta del grafo (17/12)

La versión posterior a #357 admite los ocho tipos de enlace por lotes
NumPy con halo falso y orden fijo. Se conserva el recorrido, la eliminación
de diagonales redundantes, los identificadores de cadenas y todos los filtros
posteriores. Espacio adicional O(ROI + píxeles de borde); no se altera ningún
presupuesto ni se elimina una hipótesis por coste.

Dos regresiones nuevas: oráculo independiente de enlaces y grados para las
512 máscaras 3×3 y orden exacto de ciclo/unión. Ambas ejecutadas sobre las
funciones extraídas. Comparación exacta adicional con la versión anterior:
512 máscaras + 1000 matrices generadas (incluye vistas invertidas y bordes
vacíos/llenos) y dos mapas Canny de las imágenes DEV previamente expuestas,
originales cotejados con el informe previo. Cero diferencias en cadenas y orden.

50 pares alternados por mapa, calentamiento excluido, mismo Linux local,
Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, un hilo OpenCV:

| Mapa | Cadenas | Anterior ms | Nuevo ms |
| --- | ---: | ---: | ---: |
| A0 | 227 | 6.214 | 3.442 |
| Foto basal | 1018 | 34.092 | 19.843 |

Medición exclusiva de extracción de cadenas (incluye comparación de salida);
no latencia total, RSS, energía, calidad física ni Aorus. El informe y driver
reproducible se conservan en custodia privada. El resto de `_group_edges`
permanece idéntico. No se repite la campaña de 614 cuadros ni se abre TEST.
