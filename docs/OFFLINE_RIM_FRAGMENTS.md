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
