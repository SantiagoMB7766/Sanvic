# Cota uniforme de incertidumbre de coeficientes proyectivos

Candidato offline de Santiago, #48, R2 de preparación matemática. No cambia
contratos, modelos, productor, perfiles, criterios oficiales ni autoriza
una escena. Preflight Aorus ya acreditado; no repetir.

Para una proyección nominal P/Q = (a x + b y + c)/(d x + e y + f),
supóngase que una fuente externa aporta cotas absolutas de error para los
seis coeficientes, con idéntica normalización de escala en ambos mapas.
En un dominio rectangular cerrado de píxeles no negativos:

- E_P = ea*x1 + eb*y1 + ec y E_Q = ed*x1 + ee*y1 + ef.
- L = min de (d-ed)*x + (e-ee)*y + f-ef en las cuatro esquinas.
  Si L <= 0, no se puede garantizar denominador positivo; rechazar.
- M = max de abs(P/Q) en las cuatro esquinas (función lineal-fraccional
  con denominador positivo; su valor en cualquier combinación convexa es
  una media ponderada de los valores en las esquinas).
- Cota de error: (E_P + M*E_Q)/L, por la identidad
  (P+deltaP)/(Q+deltaQ) - P/Q = (deltaP - (P/Q)*deltaQ)/(Q+deltaQ).

El mínimo L exacto no mezcla extremos de puntos distintos, a diferencia
de min(Q)-max(E_Q). Se calcula una sola vez por dominio/calibración, con
Fraction para los valores binarios de entrada y redondeo final hacia
fuera. No requiere dependencias adicionales. Es una cota conservadora,
no necesariamente óptima. El caso de denominador constante y error solo
en a alcanza la cota exactamente.

El resultado cuantifica exclusivamente la incertidumbre de coeficientes.
No estima sus intervalos, no certifica el ajuste nominal de franja/juntas,
no cubre automáticamente distorsión, error del modelo físico, localización
de extremos ni continuidad. No convertir un residuo medido en puntos
finitos en cota uniforme sin hipótesis verificadas. No se conecta a
PlaneProjection hasta disponer de incertidumbres externas justificadas,
presupuesto de otros errores y validación independiente. No utilizar
referencias reservadas de evaluación para ajustar el proveedor.

## Verificación focal

Python 3.13.5 / pytest 9.0.2 en Linux de desarrollo, módulo nuevo aislado
sin checkout completo debido a DNS. 14 pruebas aprobadas y compileall
correcto; 729 perturbaciones de coeficientes por 9 posiciones (6.561
comparaciones racionales exactas), incluye valores interiores. Pruebas
de cota exacta, redondeo, polo posible, entradas inválidas y overflow.
No suite completa, Ruff (no instalado localmente), auditoría de lock,
benchmark ni nueva escena. CI del candidato pendiente al publicar.
25 criterios intactos, 8/25 integrados. DEC-S-PRODUCER-MEASURE r1 y
DEC-S-PHYSICAL-MINIMAL r1 requieren acuerdo conjunto antes de ejecución.
