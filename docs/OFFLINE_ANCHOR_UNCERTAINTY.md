# Cota componente a componente de anclas — laboratorio T02

Utilidad aislada, R2 offline. No modifica `calibrate_strip`, sus defaults,
contratos compartidos ni el productor físico.

Si A es invertible, x0=A^-1 b, |D|<=E y b fijo, con B=|A^-1|E
se cumple |x-x0| <= B|x0| + B|x-x0|. Resolver (I-B)w=1 y exigir
w estrictamente positivo demuestra, por norma infinita ponderada,
rho(B)<1. Todos los A+D son invertibles y (I-B)^-1 es no negativa.
Por tanto r=(I-B)^-1 B|x0| es una cota componente a componente.
Una matriz singular o testigo no positivo produce rechazo. Aritmética
Fraction exacta, n<=8, eliminación de dos términos independientes a la
vez, O(n^3) operaciones racionales y O(n^2) elementos; el coste de cada
operación depende de la longitud de los racionales. No es estimación
estadística, ni determina E, ni autentica el sistema de anclas.

## Comprobaciones

`python -m pytest -q tests/test_offline_anchor_uncertainty.py`

6 casos locales (0,14 s), entre ellos 81 perturbaciones de una matriz 2x2
contrastadas por fórmula independiente, diagonal con respuesta exacta,
matriz nilpotente con suma de fila 2 pero espectro cero, rechazo singular,
inestabilidad y entradas inválidas. Compileall correcto. El testigo
ponderado evita confundir una suma de fila superior a uno con
inestabilidad demostrada.

## Sensibilidad sobre el expediente DEV existente

Reutilización de las cuatro esquinas nominales ya archivadas, no se abre
un vídeo ni se calcula una nueva referencia. Para foto y A/B/C, seis
escenarios hipotéticos de error absoluto por coordenada de ancla:
0,25/0,5/1/2/4/8 píxeles de la rejilla orientada original. Anchura nominal
600 mm tratada como exacta **solo para esta sensibilidad**; se excluye
distorsión, error de colocación y tolerancia de la referencia. Mismo
dominio completo y fórmula de proyección uniforme que la línea anterior.
La inversa nominal se calculó independientemente con SymPy 1.14 en el
driver privado (no dependencia nueva del producto).

En 24/24 escenarios el radio nuevo es componente a componente <= al
uniforme anterior. Para A, las cotas condicionales de error transversal
son 7,543→7,497 mm a ±1 px y 69,859→66,079 mm a ±8 px. Para foto,
7,933→7,882 y 73,952→69,793 mm. Ganancia modesta en estas anclas.
Las cifras son sensibilidad de un modelo con supuestos, **no cotas
físicas acreditadas**. Los residuos nominales previamente medidos tampoco
establecen tolerancia real. Informe y receta únicos en el índice privado;
no se publican coordenadas del expediente.

Siguiente: justificar los errores externos de referencia/localización,
distorsión y posición, y corroborar huella, apoyo e identidad continua
antes de usar PlaneProjection. No convertir una elipse ni un residuo
en evidencia física; no repetir 614 ni abrir TEST. T02 pendiente.
